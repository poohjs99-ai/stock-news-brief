"""실행 진입점.

  python -m brief.main            실제 데이터 수집 → 분석 → 대시보드 → 카톡 전송
  python -m brief.main --no-kakao 카톡 전송 없이 대시보드만
  python -m brief.main --demo     인터넷/키 없이 예시 데이터로 화면 확인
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
KST = ZoneInfo("Asia/Seoul")
WEEKDAY = "월화수목금토일"


def load_config() -> dict:
    return yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))


def collect(cfg: dict) -> dict:
    from . import market, news

    now = dt.datetime.now(KST)
    indices = market.fetch_quotes(cfg["indices"])
    fx = market.fetch_quotes(cfg.get("fx", []), period="6mo", points=int(cfg.get("fx_trend_points", 65)))
    macro = market.fetch_quotes(cfg.get("macro", []))
    watch = market.fetch_quotes(cfg.get("watchlist", []))

    th = float(cfg.get("mover_threshold_pct", 3.0))
    movers = [q for q in watch if q.get("change_pct") is not None and abs(q["change_pct"]) >= th]
    per = int(cfg.get("market_movers_per_side", 3))
    if cfg.get("include_kr_market_movers", True):
        movers += market.kr_market_movers(per)
    if cfg.get("include_us_market_movers", True):
        movers += market.us_market_movers(per)

    # 중복 제거 (관심종목이 시장 상위에도 들어간 경우)
    seen, uniq = set(), []
    for m in movers:
        key = str(m.get("symbol", "")).split(".")[0]
        if key and key not in seen:
            seen.add(key)
            uniq.append(m)

    for m in uniq:
        m["news"] = news.search(m.get("query") or m["name"], limit=5, lang=m.get("news_lang", "ko"))

    ith = float(cfg.get("index_move_threshold_pct", 1.5))
    big_indices = [q for q in indices if q.get("change_pct") is not None and abs(q["change_pct"]) >= ith]
    for q in big_indices:
        q["news"] = news.search(q.get("query") or q["name"], limit=5)

    nc = cfg.get("news", {})
    per = int(nc.get("per_feed", 20))

    def gather(feeds):
        lists = []
        for f in feeds:
            lang = f.get("lang", "ko")
            if f.get("type") == "top":
                lists.append(news.top(per, lang))
            else:
                lists.append(news.topic(f["name"], per, lang))
        return news.merge(*lists, limit=45)

    headlines = {
        "domestic": gather(nc.get("domestic_feeds", [{"type": "top"}])),
        "world": gather(nc.get("world_feeds", [{"type": "topic", "name": "WORLD"}])),
    }
    return {
        "generated_at": now.strftime("%Y-%m-%d %H:%M"),
        "date_label": f"{now:%m/%d}({WEEKDAY[now.weekday()]}) {'아침' if now.hour < 12 else '오후'}",
        "stamp": now.strftime("%Y-%m-%d_%H%M"),
        "threshold": th,
        "indices": indices,
        "fx": fx,
        "macro": macro,
        "movers": uniq,
        "big_indices": big_indices,
        "headlines": headlines,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", action="store_true", help="예시 데이터로 실행")
    ap.add_argument("--no-kakao", action="store_true", help="카톡 전송 생략")
    ap.add_argument("--out", default=None, help="대시보드 출력 경로")
    args = ap.parse_args()
    cfg = load_config()

    if args.demo:
        sample = json.loads((ROOT / "sample" / "sample_data.json").read_text(encoding="utf-8"))
        data, analysis = sample["data"], sample["analysis"]
        index = analyze.assign_ids(data)
    else:
        data = collect(cfg)
        index = analyze.assign_ids(data)
        analysis = analyze.run(data, cfg)

    view = render.build_view(data, analysis, index)

    if args.demo:
        out = Path(args.out or ROOT / "preview" / "index.html")
        render.render(view, out)
        print(f"[ok] 예시 대시보드: {out}")
        print("\n── 카톡으로 갈 메시지 미리보기 ──")
        for m in kakao.compose(view):
            print(m, f"\n({len(m)}자)\n")
        Path(ROOT / "preview" / "telegram.txt").write_text(telegram.compose(view, cfg["dashboard_url"]), encoding="utf-8")
        return

    docs = ROOT / "docs"
    render.render(view, docs / "index.html")
    render.render(view, docs / "archive" / f"{data['stamp']}.html", archive_href="./")
    render.write_archive_index(docs / "archive")
    (ROOT / "data").mkdir(exist_ok=True)
    (ROOT / "data" / "latest.json").write_text(
        json.dumps({"data": data, "analysis": analysis}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("[ok] 대시보드 갱신: docs/index.html")

    if args.no_kakao:
        print("[info] 알림 전송 생략")
        return
    sent, errors = False, []
    if os.environ.get("KAKAO_REFRESH_TOKEN"):
        try:
            kakao.notify(view, cfg["dashboard_url"]); sent = True
        except Exception as e:
            errors.append(e); print(f"[error] {e}")
    if os.environ.get("TELEGRAM_BOT_TOKEN") and os.environ.get("TELEGRAM_CHAT_ID"):
        try:
            telegram.notify(view, cfg["dashboard_url"]); sent = True
        except Exception as e:
            errors.append(e); print(f"[error] {e}")
    if not sent and not errors:
        print("[info] 카카오/텔레그램 설정이 없어 알림 전송 생략")
    if errors:
        raise SystemExit(1)  # Actions에서 실패로 표시되어 메일로 알 수 있게

if __name__ == "__main__":
    main()
