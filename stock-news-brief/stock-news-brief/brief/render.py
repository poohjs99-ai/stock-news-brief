"""분석 결과를 대시보드 HTML로 만든다."""
from __future__ import annotations

from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

TEMPLATES = Path(__file__).resolve().parent.parent / "templates"


def fmt_price(v):
    if v is None:
        return "—"
    if abs(v) >= 10000:
        return f"{v:,.0f}"
    return f"{v:,.2f}"


def sparkline(values, w=120, h=32):
    if not values or len(values) < 2:
        return ""
    lo, hi = min(values), max(values)
    rng = (hi - lo) or 1
    step = w / (len(values) - 1)
    pts = " ".join(f"{i*step:.1f},{h - 2 - (v - lo) / rng * (h - 4):.1f}" for i, v in enumerate(values))
    return pts


def _resolve(ids, index, fallback=None, limit=3):
    out = [index[i] for i in (ids or []) if i in index]
    if not out and fallback:
        out = fallback
    return out[:limit]


def build_view(data: dict, analysis: dict, index: dict) -> dict:
    def deco(q):
        q = dict(q)
        q["price_fmt"] = fmt_price(q.get("price"))
        q["spark_pts"] = sparkline(q.get("spark"))
        q["trend_pts"] = sparkline(q.get("spark"), 300, 90)
        for k in ("high", "low"):
            q[k + "_fmt"] = fmt_price(q.get(k))
        return q

    notes = {n.get("symbol"): n for n in analysis.get("index_notes", [])}
    indices = []
    for q in data["indices"]:
        q = deco(q)
        n = notes.get(q["symbol"])
        if n:
            q["note"] = n.get("reason", "")
            q["note_news"] = _resolve(n.get("news_ids"), index)
        indices.append(q)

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
                out.append({**src, "title": n.get("title_ko") or src["title"], "orig_title": src["title"],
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
        "indices": indices,
        "fx": [deco(q) for q in data.get("fx", [])],
        "fx_note": analysis.get("fx_note", ""),
        "macro": [deco(q) for q in data["macro"]],
        "movers": movers,
        "threshold": data.get("threshold"),
        "domestic_news": news_list("domestic_news"),
        "world_news": news_list("world_news"),
        "watch_points": analysis.get("watch_points", []),
    }


def write_archive_index(folder: Path) -> None:
    files = sorted((p.name for p in folder.glob("20*.html")), reverse=True)
    rows = "\n".join(f'<li><a href="{f}">{f[:10]} {f[11:13]}:{f[13:15]}</a></li>' for f in files)
    folder.joinpath("index.html").write_text(
        '<!DOCTYPE html><html lang="ko"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1"><title>지난 브리핑</title>'
        '<body style="font-family:-apple-system,\'Malgun Gothic\',sans-serif;max-width:640px;margin:30px auto;padding:0 16px">'
        f'<h1>지난 브리핑</h1><p><a href="../">← 최신 브리핑</a></p><ul>{rows}</ul></body></html>',
        encoding="utf-8")


def render(view: dict, out_path: Path, archive_href: str = "archive/") -> None:
    env = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=select_autoescape(["html", "j2"]))
    html = env.get_template("dashboard.html.j2").render(v=view, archive_href=archive_href)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html, encoding="utf-8")
