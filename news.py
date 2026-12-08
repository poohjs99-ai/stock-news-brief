"""뉴스 수집: 구글 뉴스 RSS (API 키 불필요)."""
from __future__ import annotations

import html
import urllib.parse

import feedparser

BASE = "https://news.google.com/rss"
LOCALE = {
    "ko": "hl=ko&gl=KR&ceid=KR:ko",
    "en": "hl=en-US&gl=US&ceid=US:en",
}


def _parse(url: str, limit: int) -> list[dict]:
    feed = feedparser.parse(url, agent="Mozilla/5.0 (compatible; stock-news-brief/1.0)")
    items, seen = [], set()
    for e in feed.entries:
        title = html.unescape(e.get("title", "")).strip()
        source = (e.get("source") or {}).get("title", "")
        # 구글 뉴스 제목 끝의 " - 언론사" 제거
        if source and title.endswith(f" - {source}"):
            title = title[: -(len(source) + 3)]
        key = title[:40]
        if not title or key in seen:
            continue
        seen.add(key)
        # 구글 뉴스는 같은 사건을 다룬 다른 기사들을 description에 묶어 준다 → 보도량 지표
        coverage = max(1, (e.get("summary") or "").count("<li>"))
        items.append({
            "title": title,
            "coverage": coverage,
            "link": e.get("link", ""),
            "source": source,
            "published": e.get("published", ""),
        })
        if len(items) >= limit:
            break
    return items


def search(query: str, limit: int = 5, lang: str = "ko", when: str = "1d") -> list[dict]:
    q = urllib.parse.quote(f"{query} when:{when}")
    return _parse(f"{BASE}/search?q={q}&{LOCALE[lang]}", limit)


def top(limit: int = 15, lang: str = "ko") -> list[dict]:
    return _parse(f"{BASE}?{LOCALE[lang]}", limit)


def topic(name: str, limit: int = 15, lang: str = "ko") -> list[dict]:
    """name: WORLD, NATION, BUSINESS, TECHNOLOGY ..."""
    return _parse(f"{BASE}/headlines/section/topic/{name}?{LOCALE[lang]}", limit)


def merge(*lists: list[dict], limit: int = 40) -> list[dict]:
    """여러 피드를 합치고 같은 기사는 하나로. 여러 피드에 동시에 뜬 기사는 coverage를 더한다."""
    out, by_key = [], {}
    for lst in lists:
        for it in lst:
            key = it["title"][:30]
            if key in by_key:
                by_key[key]["coverage"] = by_key[key].get("coverage", 1) + 1
                continue
            it = dict(it)
            by_key[key] = it
            out.append(it)
    out.sort(key=lambda x: -x.get("coverage", 1))
    return out[:limit]
