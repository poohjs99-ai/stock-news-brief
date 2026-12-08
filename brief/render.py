"""수집·분석 결과를 사이트가 읽는 JSON으로 만든다.

docs/
  index.html                 탭 방식 사이트 (site/index.html 복사본)
  data/quotes.json           시세 — 장중 30분마다 갱신
  data/brief.json            AI 분석·뉴스 — 하루 2회 갱신
  data/archive/index.json    지난 브리핑 목록
  data/archive/<시각>.json    그 시점의 brief + quotes 스냅샷
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site" / "index.html"

QUOTE_KEYS = ("symbol", "name", "unit", "price", "change_pct", "chg_1w", "chg_1m", "chg_period",
              "high", "low", "spark", "dates", "as_of", "source", "market", "error")


def fmt_price(v):
    if v is None:
        return "—"
    if abs(v) >= 10000:
        return f"{v:,.0f}"
    return f"{v:,.2f}"


def _r(v):
    return round(v, 4) if isinstance(v, float) else v


def slim_quote(q: dict) -> dict:
    return {k: _r(q[k]) for k in QUOTE_KEYS if q.get(k) is not None}


def _resolve(ids, index, fallback=None, limit=3):
    out = [index[i] for i in (ids or []) if i in index]
    if not out and fallback:
        out = fallback
    return [{"title": n.get("title", ""), "link": n.get("link", ""), "source": n.get("source", "")}
            for n in out[:limit]]


def build_view(data: dict, analysis: dict, index: dict) -> dict:
    """분석 결과와 시세를 합친 화면용 데이터 (사이트 JSON과 카톡/텔레그램 알림이 함께 씀)."""
    def deco(q):
        q = dict(q)
        q["price_fmt"] = fmt_price(q.get("price"))
        return q

    notes = {}
    for n in analysis.get("index_notes", []):
        notes[n.get("symbol")] = {"reason": n.get("reason", ""), "news": _resolve(n.get("news_ids"), index)}

    reasons = {m.get("symbol"): m for m in analysis.get("movers", [])}
    movers = []
    for t in data["movers"]:
        m = deco(t)
        a = reasons.get(t["symbol"], {})
        m["reason"] = a.get("reason", "")
        m["confidence"] = a.get("confidence", "")
        m["related"] = _resolve(a.get("news_ids"), index, fallback=t.get("news"))
        movers.append(m)
    movers.sort(key=lambda m: abs(m.get("change_pct") or 0), reverse=True)

    def news_list(key):
        out = []
        for n in analysis.get(key, []):
            src = index.get(n.get("news_id"))
            if src:
                out.append({"title": n.get("title_ko") or src["title"], "orig_title": src["title"],
                            "link": src.get("link", ""), "source": src.get("source", ""),
                            "category": n.get("category", ""),
                            "summary": n.get("summary", ""), "why": n.get("why_it_matters", "")})
        return out

    return {
        "generated_at": data["generated_at"],
        "date_label": data["date_label"],
        "headline": analysis.get("headline", ""),
        "overview": analysis.get("market_overview", ""),
        "ai": analysis.get("ai", False),
        "demo": data.get("demo", False),
        "index_notes": notes,
        "indices": [deco(q) for q in data["indices"]],
        "fx": [deco(q) for q in data.get("fx", [])],
        "fx_note": analysis.get("fx_note", ""),
        "macro": [deco(q) for q in data["macro"]],
        "movers": movers,
        "threshold": data.get("threshold"),
        "domestic_news": news_list("domestic_news"),
        "world_news": news_list("world_news"),
        "watch_points": analysis.get("watch_points", []),
    }


def brief_json(view: dict) -> dict:
    keep = ("generated_at", "date_label", "headline", "overview", "ai", "demo", "index_notes",
            "fx_note", "threshold", "domestic_news", "world_news", "watch_points")
    out = {k: view.get(k) for k in keep}
    out["movers"] = [{
        "symbol": m.get("symbol"), "name": m.get("name"), "price": _r(m.get("price")),
        "change_pct": _r(m.get("change_pct")), "source": m.get("source"), "market": m.get("market"),
        "reason": m.get("reason", ""), "confidence": m.get("confidence", ""), "related": m.get("related", []),
    } for m in view["movers"]]
    return out


def quotes_json(q: dict) -> dict:
    return {
        "updated_at": q["generated_at"],
        "updated_iso": q["generated_iso"],
        "threshold": q.get("threshold"),
        "indices": [slim_quote(x) for x in q["indices"]],
        "fx": [slim_quote(x) for x in q.get("fx", [])],
        "macro": [slim_quote(x) for x in q.get("macro", [])],
        "watchlist": [slim_quote(x) for x in q.get("watchlist", [])],
        "movers": [slim_quote({k: v for k, v in m.items() if k != "spark" and k != "dates"}) for m in q["movers"]],
    }


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def write_archive(data_dir: Path, stamp: str, label: str, brief: dict, quotes: dict, keep: int = 400) -> None:
    arc = data_dir / "archive"
    write_json(arc / f"{stamp}.json", {"brief": brief, "quotes": quotes})
    idx_path = arc / "index.json"
    try:
        items = json.loads(idx_path.read_text(encoding="utf-8"))
    except Exception:
        items = []
    items = [i for i in items if i.get("stamp") != stamp]
    items.insert(0, {"stamp": stamp, "label": label, "headline": brief.get("headline", "")})
    write_json(idx_path, items[:keep])


def copy_site(docs: Path) -> None:
    docs.mkdir(parents=True, exist_ok=True)
    shutil.copy(SITE, docs / "index.html")
    (docs / ".nojekyll").write_text("")


def build_standalone(out: Path, brief: dict, quotes: dict, archive: list) -> None:
    """데이터를 HTML 안에 넣은 단일 파일 (내 컴퓨터에서 바로 열어보는 미리보기용)."""
    html = SITE.read_text(encoding="utf-8")
    inject = ("<script>window.__BRIEF__=" + json.dumps(brief, ensure_ascii=False) +
              ";window.__QUOTES__=" + json.dumps(quotes, ensure_ascii=False) +
              ";window.__ARCHIVE__=" + json.dumps(archive, ensure_ascii=False) + ";</script>\n")
    html = html.replace("<!--DATA-->", inject)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
