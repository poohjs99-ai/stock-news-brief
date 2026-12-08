"""Claude로 등락 원인 분석 + 주요 뉴스 선별·요약.

AI에게는 숫자를 만들게 하지 않는다. 시세는 코드가 수집한 값을 그대로 쓰고,
AI는 '왜 움직였는지'와 '무엇이 중요한지'만 판단한다.
"""
from __future__ import annotations

import json
import os
import re

SYSTEM = """당신은 한국 개인투자자에게 매일 시장 브리핑을 써 주는 애널리스트입니다.
규칙:
- 반드시 한국어로, 짧고 명확하게 씁니다.
- 등락 원인은 제공된 뉴스 제목에서 근거를 찾아 설명합니다. 근거 뉴스의 id를 news_ids에 넣습니다.
- 뉴스에 근거가 없으면 지어내지 말고 "뚜렷한 개별 뉴스 없음 — 업종/시장 흐름 영향 가능성" 처럼 솔직하게 쓰고 confidence를 "낮음"으로 둡니다.
- 수치(가격, 등락률)는 새로 만들지 말고 제공된 값만 인용합니다.
- 매수/매도 권유는 하지 않습니다.
- 주요 뉴스는 증시 뉴스에 한정하지 말고, 정치·경제·사회·국제·IT/과학·생활 전반에서
  '오늘 꼭 알아야 할' 뉴스를 고릅니다. 기준: 많은 사람의 삶이나 돈에 영향을 주는 일,
  여러 언론이 크게 다루는 일(coverage 값이 클수록 보도량이 많음), 계속 전개 중인 큰 이슈,
  새로 시행·발표되는 정책·제도. 같은 사건은 하나만 고르고, 연예·스포츠·가십·단순 사건사고는 뺍니다.
  분야가 한쪽에 몰리지 않게 섞어 주세요. 영어 기사는 제목을 자연스러운 한국어로 옮겨 title_ko에 씁니다.
- 출력은 JSON 하나만, 설명 문장 없이 냅니다."""

SCHEMA = """{
  "headline": "오늘 시장을 한 줄로 (40자 이내)",
  "market_overview": "국내·미국 증시와 환율(달러·유로·엔)·금리 흐름을 3~5문장으로",
  "fx_note": "달러·유로·엔화 환율의 최근 흐름과 원인을 2~3문장으로",
  "index_notes": [{"symbol": "지수 심볼", "reason": "크게 움직인 지수의 원인 1~2문장", "news_ids": ["N1"]}],
  "movers": [{"symbol": "종목 심볼", "reason": "등락 원인 2~3문장", "confidence": "높음|보통|낮음", "news_ids": ["N3"]}],
  "domestic_news": [{"news_id": "N10", "category": "정치|경제|사회|국제|IT·과학|생활|산업 중 하나", "title_ko": "한국어 제목(한국어 기사면 원제목을 짧게 다듬어도 됨)", "summary": "핵심 1~2문장", "why_it_matters": "왜 중요한지 1문장"}],
  "world_news": [{"news_id": "N20", "category": "...", "title_ko": "...", "summary": "...", "why_it_matters": "..."}],
  "watch_points": ["다음 거래일에 지켜볼 점 3개"]
}"""


def _fmt_pct(v):
    return "n/a" if v is None else f"{v:+.2f}%"


def assign_ids(data: dict) -> dict:
    """모든 뉴스에 N1, N2 ... id를 붙이고 id→뉴스 사전을 돌려준다."""
    index, n = {}, 0

    def tag(items):
        nonlocal n
        for it in items:
            n += 1
            it["id"] = f"N{n}"
            index[it["id"]] = it

    for group in ("big_indices", "movers"):
        for t in data.get(group, []):
            tag(t.get("news", []))
    for key in ("domestic", "world"):
        tag(data["headlines"].get(key, []))
    return index


def build_prompt(data: dict, cfg: dict) -> str:
    L = [f"기준 시각(KST): {data['generated_at']}", "", "## 주요 지수"]
    for q in data["indices"]:
        L.append(f"- {q['name']} ({q['symbol']}): {q.get('price') or 'n/a'} / {_fmt_pct(q.get('change_pct'))}")
    L.append("\n## 환율 (값 / 전일비 / 1주 / 1개월 / 3개월)")
    for q in data.get("fx", []):
        L.append(f"- {q['name']} ({q.get('unit','')}): {q.get('price') or 'n/a'} / {_fmt_pct(q.get('change_pct'))} / "
                 f"{_fmt_pct(q.get('chg_1w'))} / {_fmt_pct(q.get('chg_1m'))} / {_fmt_pct(q.get('chg_period'))}")
    L.append("\n## 금리·원자재·코인")
    for q in data["macro"]:
        L.append(f"- {q['name']}: {q.get('price') or 'n/a'} / {_fmt_pct(q.get('change_pct'))}")

    L.append("\n## 크게 움직인 지수와 관련 뉴스")
    for t in data["big_indices"] or []:
        L.append(f"### {t['name']} ({t['symbol']}) {_fmt_pct(t.get('change_pct'))}")
        for nw in t.get("news", []):
            L.append(f"  [{nw['id']}] {nw['title']} ({nw['source']})")
    if not data["big_indices"]:
        L.append("(없음)")

    L.append("\n## 급등락 종목과 관련 뉴스")
    for t in data["movers"]:
        tag = "관심종목" if t.get("source") != "market" else f"시장 상위({t.get('market')})"
        L.append(f"### {t['name']} ({t['symbol']}, {tag}) {_fmt_pct(t.get('change_pct'))}")
        for nw in t.get("news", []) or []:
            L.append(f"  [{nw['id']}] {nw['title']} ({nw['source']})")
        if not t.get("news"):
            L.append("  (관련 뉴스 없음)")

    for key, label in (("domestic", "국내 뉴스 후보 (coverage=보도량)"), ("world", "해외 뉴스 후보 (coverage=보도량)")):
        L.append(f"\n## {label}")
        for nw in data["headlines"].get(key, []):
            L.append(f"  [{nw['id']}] {nw['title']} ({nw['source']}, coverage={nw.get('coverage', 1)})")

    nc = cfg.get("news", {})
    L += [
        "",
        "## 작성 지시",
        f"- movers에는 위 '급등락 종목' 전부를 symbol 그대로 넣으세요.",
        f"- index_notes에는 '크게 움직인 지수'만 넣으세요 (없으면 빈 배열).",
        f"- domestic_news는 국내 후보 중 {nc.get('pick_domestic', 6)}개, "
        f"world_news는 해외 후보 중 {nc.get('pick_world', 6)}개를 중요도 순으로 고르세요. 증시 뉴스만 고르지 마세요.",
        "- 아래 JSON 형식으로만 답하세요:",
        SCHEMA,
    ]
    return "\n".join(L)


def _extract_json(text: str) -> dict:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("JSON 응답을 찾지 못함")
    return json.loads(m.group(0))


def run(data: dict, cfg: dict) -> dict:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("[info] ANTHROPIC_API_KEY 없음 → AI 분석 없이 기본 요약으로 대체")
        return fallback(data, cfg)
    import anthropic

    llm = cfg.get("llm", {})
    client = anthropic.Anthropic()
    try:
        msg = client.messages.create(
            model=llm.get("model", "claude-sonnet-5-5"),
            max_tokens=llm.get("max_tokens", 6000),
            system=SYSTEM,
            messages=[{"role": "user", "content": build_prompt(data, cfg)}],
        )
        text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
        result = _extract_json(text)
        result["ai"] = True
        return result
    except Exception as e:
        print(f"[warn] AI 분석 실패 → 기본 요약 사용: {e}")
        return fallback(data, cfg)


def fallback(data: dict, cfg: dict) -> dict:
    """API 키가 없거나 실패했을 때: 숫자와 뉴스 제목만으로 간단히 구성."""
    parts = [f"{q['name']} {_fmt_pct(q.get('change_pct'))}" for q in data["indices"][:4] if q.get("change_pct") is not None]
    nc = cfg.get("news", {})
    return {
        "ai": False,
        "headline": " · ".join(parts[:3]),
        "market_overview": ", ".join(parts) + ". (AI 분석이 꺼져 있어 수치만 표시합니다.)",
        "index_notes": [
            {"symbol": t["symbol"], "reason": (t["news"][0]["title"] if t.get("news") else "관련 뉴스 없음"),
             "news_ids": [n["id"] for n in t.get("news", [])[:2]]}
            for t in data["big_indices"]
        ],
        "movers": [
            {"symbol": t["symbol"], "confidence": "-",
             "reason": ("관련 뉴스: " + t["news"][0]["title"]) if t.get("news") else "관련 뉴스를 찾지 못했습니다.",
             "news_ids": [n["id"] for n in t.get("news", [])[:3]]}
            for t in data["movers"]
        ],
        "fx_note": "",
        "domestic_news": [{"news_id": n["id"], "summary": "", "why_it_matters": ""}
                          for n in data["headlines"].get("domestic", [])[: nc.get("pick_domestic", 5)]],
        "world_news": [{"news_id": n["id"], "summary": "", "why_it_matters": ""}
                       for n in data["headlines"].get("world", [])[: nc.get("pick_world", 5)]],
        "watch_points": [],
    }
