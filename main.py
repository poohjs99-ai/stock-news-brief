"""실행 진입점.

  python -m brief.main --mode quotes   시세만 갱신 (장중 30분마다, AI 사용 안 함)
  python -m brief.main --mode brief    시세 + 뉴스 + AI 분석 (하루 2회)
  python -m brief.main --demo          예시 데이터로 미리보기 (preview/ 폴더)
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

from . import analyze, kakao, render, telegram

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
DATA = DOCS / "data"
KST = ZoneInfo("Asia/Seoul")
WEEKDAY = "월화수목금토일"


def load_config() -> dict:
    return yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))


def collect_quotes(cfg: dict) -> dict:
    from . import market

    now = dt.datetime.now(KST)
    indices = market.fetch_quotes(cfg["indices"])
    fx = market.fetch_quotes(cfg.get("fx", []), period="6mo", points=int(cfg.get("fx_trend_points", 65)))
    macro = market.fetch_quotes(cfg.get("macro", []))
    watch = market.fetch_quotes(cfg.get("watchlist", []))

    th = float(cfg.get("mover_threshold_pct", 3.0))
    movers = [dict(q, source="watch") for q in watch
              if q.get("change_pct") is not None and abs(q["change_pct"]) >= th]
    per = int(cfg.get("market_movers_per_side", 3))
    if cfg.get("include_kr_market_movers", True):
        movers += market.kr_market_movers(per)
    if cfg.get("include_us_market_movers", True):
        movers += market.us_market_movers(per)

    seen, uniq = set(), []
    for m in movers:
        key = str(m.get("symbol", "")).split(".")[0]
        if key and key not in seen:
            seen.add(key)
            uniq.append(m)

    return {
        "generated_at": now.strftime("%Y-%m-%d %H:%M"),
        "generated_iso": now.isoformat(timespec="seconds"),
        "date_label": f"{now:%m/%d}({WEEKDAY[now.weekday()]}) {'아침' if now.hour < 12 else '오후'}",
        "stamp": now.strftime("%Y-%m-%d_%H%M"),
        "threshold": th,
        "indices": indices,
        "fx": fx,
        "macro": macro,
        "watchlist": watch,
        "movers": uniq,
    }


def collect_news(cfg: dict, data: dict) -> dict:
    from . import news

    for m in data["movers"]:
        m["news"] = news.search(m.get("query") or m["name"], limit=5, lang=m.get("news_lang", "ko"))

    ith = float(cfg.get("index_move_threshold_pct", 1.5))
    data["big_indices"] = [q for q in data["indices"]
                           if q.get("change_pct") is not None and abs(q["change_pct"]) >= ith]
    for q in data["big_indices"]:
        q["news"] = news.search(q.get("query") or q["name"], limit=5)

    nc = cfg.get("news", {})
    per = int(nc.get("per_feed", 20))

    def gather(feeds):
        lists = []
        for f in feeds:
            lang = f.get("lang", "ko")
            lists.append(news.top(per, lang) if f.get("type") == "top" else news.topic(f["name"], per, lang))
        return news.merge(*lists, limit=45)

    data["headlines"] = {
        "domestic": gather(nc.get("domestic_feeds", [{"type": "top"}])),
        "world": gather(nc.get("world_feeds", [{"type": "topic", "name": "WORLD"}])),
    }
    return data


def run_quotes(cfg: dict) -> None:
    q = collect_quotes(cfg)
    render.write_json(DATA / "quotes.json", render.quotes_json(q))
    print(f"[ok] 시세 갱신: {q['generated_at']}")


def run_brief(cfg: dict, send: bool = True) -> None:
    data = collect_news(cfg, collect_quotes(cfg))
    index = analyze.assign_ids(data)
    analysis = analyze.run(data, cfg)
    view = render.build_view(data, analysis, index)

    brief = render.brief_json(view)
    quotes = render.quotes_json(data)
    render.copy_site(DOCS)
    render.write_json(DATA / "brief.json", brief)
    render.write_json(DATA / "quotes.json", quotes)
    render.write_archive(DATA, data["stamp"], data["date_label"], brief, quotes)
    print(f"[ok] 브리핑 갱신: {data['generated_at']}")

    if not send:
        return
    errors = []
    if os.environ.get("KAKAO_REFRESH_TOKEN"):
        try:
            kakao.notify(view, cfg["dashboard_url"])
        except Exception as e:
            errors.append(e); print(f"[error] {e}")
    if os.environ.get("TELEGRAM_BOT_TOKEN") and os.environ.get("TELEGRAM_CHAT_ID"):
        try:
            telegram.notify(view, cfg["dashboard_url"])
        except Exception as e:
            errors.append(e); print(f"[error] {e}")
    if errors:
        raise SystemExit(1)


def run_demo() -> None:
    sample = json.loads((ROOT / "sample" / "sample_data.json").read_text(encoding="utf-8"))
    data, analysis = sample["data"], sample["analysis"]
    data.setdefault("generated_iso", "2026-12-08T07:40:00+09:00")
    index = analyze.assign_ids(data)
    view = render.build_view(data, analysis, index)
    brief, quotes = render.brief_json(view), render.quotes_json(data)
    archive = [{"stamp": "demo", "label": data["date_label"], "headline": brief["headline"]}]
    out = ROOT / "preview" / "index.html"
    render.build_standalone(out, brief, quotes, archive)
    print(f"[ok] 예시 사이트: {out}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["quotes", "brief"], default="brief")
    ap.add_argument("--demo", action="store_true", help="예시 데이터로 미리보기")
    ap.add_argument("--no-notify", action="store_true", help="카톡/텔레그램 전송 생략")
    args = ap.parse_args()

    if args.demo:
        return run_demo()
    cfg = load_config()
    if args.mode == "quotes":
        run_quotes(cfg)
    else:
        run_brief(cfg, send=not args.no_notify)


if __name__ == "__main__":
    main()
