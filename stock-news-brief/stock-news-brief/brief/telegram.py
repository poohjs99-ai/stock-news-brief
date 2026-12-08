"""텔레그램 봇 알림 (선택). 카카오 '나에게 보내기'는 푸시 알림이 울리지 않으므로
알림 소리가 필요하면 텔레그램을 함께 쓰는 것을 권합니다.

필요한 환경 변수
  TELEGRAM_BOT_TOKEN  @BotFather 에서 만든 봇 토큰
  TELEGRAM_CHAT_ID    내 채팅 ID (README 참고)
"""
from __future__ import annotations

import html
import os

import requests


def _pct(v):
    return "" if v is None else f"{v:+.2f}%"


def compose(view: dict, url: str) -> str:
    e = html.escape
    L = [f"<b>📊 {e(view['date_label'])} 브리핑</b>", e(view.get("headline", "")), ""]
    if view.get("overview"):
        L += [e(view["overview"]), ""]
    L.append("<b>지수</b>")
    L += [f"{e(q['name'])} {q['price_fmt']} ({_pct(q.get('change_pct'))})" for q in view["indices"] if q.get("change_pct") is not None]
    if view.get("fx"):
        L += ["", "<b>💱 환율</b>"]
        L += [f"{e(q['name'])} {q['price_fmt']} {e(q.get('unit',''))} ({_pct(q.get('change_pct'))}, 1개월 {_pct(q.get('chg_1m'))})" for q in view["fx"]]
        if view.get("fx_note"):
            L.append(e(view["fx_note"]))
    if view["movers"]:
        L += ["", "<b>🔥 급등락과 원인</b>"]
        for m in view["movers"]:
            L.append(f"• <b>{e(m['name'])}</b> {_pct(m.get('change_pct'))} — {e(m.get('reason', ''))}")
    for key, title in (("domestic_news", "🇰🇷 국내 주요 뉴스"), ("world_news", "🌍 해외 주요 뉴스")):
        if view.get(key):
            L += ["", f"<b>{title}</b>"]
            for n in view[key]:
                cat = f"[{e(n['category'])}] " if n.get("category") else ""
                L.append(f"• {cat}<a href=\"{e(n['link'])}\">{e(n['title'])}</a>")
                if n.get("summary"):
                    L.append(f"  {e(n['summary'])}")
    L += ["", f"<a href=\"{e(url)}\">📈 대시보드 전체 보기</a>"]
    return "\n".join(L)


def notify(view: dict, url: str) -> None:
    token, chat = os.environ["TELEGRAM_BOT_TOKEN"], os.environ["TELEGRAM_CHAT_ID"]
    text = compose(view, url)
    # 텔레그램 메시지 한 통은 4096자 제한 → 줄 단위로 나눠 보냄
    chunks, cur = [], ""
    for line in text.split("\n"):
        if len(cur) + len(line) + 1 > 3900:
            chunks.append(cur)
            cur = ""
        cur += line + "\n"
    chunks.append(cur)
    for c in chunks:
        r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                          data={"chat_id": chat, "text": c, "parse_mode": "HTML",
                                "disable_web_page_preview": "true"}, timeout=15)
        if r.status_code != 200:
            raise RuntimeError(f"텔레그램 전송 실패: {r.status_code} {r.text}")
    print("[ok] 텔레그램 전송 완료")
