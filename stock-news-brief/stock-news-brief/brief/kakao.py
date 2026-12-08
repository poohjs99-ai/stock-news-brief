"""카카오톡 '나에게 보내기' 알림.

필요한 환경 변수
  KAKAO_REST_API_KEY   카카오 디벨로퍼스 앱의 REST API 키
  KAKAO_REFRESH_TOKEN  get_kakao_token.py 로 한 번 발급받은 리프레시 토큰
  KAKAO_CLIENT_SECRET  (선택) 앱에서 Client Secret을 켠 경우만
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import requests

TOKEN_URL = "https://kauth.kakao.com/oauth/token"
MEMO_URL = "https://kapi.kakao.com/v2/api/talk/memo/default/send"
TEXT_LIMIT = 200  # 텍스트 템플릿 최대 길이


def get_access_token() -> tuple[str, str | None]:
    data = {
        "grant_type": "refresh_token",
        "client_id": os.environ["KAKAO_REST_API_KEY"],
        "refresh_token": os.environ["KAKAO_REFRESH_TOKEN"],
    }
    if os.environ.get("KAKAO_CLIENT_SECRET"):
        data["client_secret"] = os.environ["KAKAO_CLIENT_SECRET"]
    r = requests.post(TOKEN_URL, data=data, timeout=10)
    if r.status_code != 200:
        raise RuntimeError(f"카카오 토큰 갱신 실패: {r.status_code} {r.text}")
    j = r.json()
    # 리프레시 토큰 만료가 1개월 미만 남으면 카카오가 새 토큰을 함께 준다
    return j["access_token"], j.get("refresh_token")


def send_text(access_token: str, text: str, url: str, button: str = "대시보드 보기") -> None:
    template = {
        "object_type": "text",
        "text": text[:TEXT_LIMIT],
        "link": {"web_url": url, "mobile_web_url": url},
        "button_title": button,
    }
    r = requests.post(
        MEMO_URL,
        headers={"Authorization": f"Bearer {access_token}"},
        data={"template_object": json.dumps(template, ensure_ascii=False)},
        timeout=10,
    )
    if r.status_code != 200 or r.json().get("result_code") != 0:
        raise RuntimeError(f"카카오 메시지 전송 실패: {r.status_code} {r.text}")


# ── 메시지 구성 ───────────────────────────────

def _pct(v):
    return "" if v is None else f"{v:+.2f}%"


def _arrow(v):
    if v is None:
        return "·"
    return "🔺" if v > 0 else ("🔻" if v < 0 else "▪️")


def _fit(header: str, lines: list[str], limit: int = TEXT_LIMIT) -> str:
    out = header
    for ln in lines:
        if len(out) + len(ln) + 1 > limit:
            break
        out += "\n" + ln
    return out


def _short(s: str, n: int) -> str:
    s = (s or "").replace("\n", " ").strip()
    return s if len(s) <= n else s[: n - 1] + "…"


def compose(view: dict) -> list[str]:
    msgs = []

    # 1) 시장 요약
    head = f"📊 {view['date_label']} 시장 브리핑\n{_short(view['headline'], 60)}\n"
    lines = [f"{_arrow(q.get('change_pct'))} {q['name']} {_pct(q.get('change_pct'))}"
             for q in view["indices"] if q.get("change_pct") is not None][:6]
    msgs.append(_fit(head, lines))

    # 1-2) 환율
    fx = [q for q in view.get("fx", []) if q.get("change_pct") is not None]
    if fx:
        lines = [f"{_arrow(q['change_pct'])} {q['name']} {q['price_fmt']} "
                 f"({_pct(q['change_pct'])}, 1개월 {_pct(q.get('chg_1m'))})" for q in fx]
        if view.get("fx_note"):
            lines.append(_short(view["fx_note"], 70))
        msgs.append(_fit("💱 환율", lines))

    # 2) 급등락 + 원인
    if view["movers"]:
        # 관심종목을 먼저, 시장 상·하위는 그 다음. 200자가 넘으면 최대 2통으로 나눔
        ordered = [m for m in view["movers"] if m.get("source") != "market"] + \
                  [m for m in view["movers"] if m.get("source") == "market"]
        lines = [f"{_arrow(m.get('change_pct'))}{m['name']} {_pct(m.get('change_pct'))}: {_short(m.get('reason', ''), 28)}"
                 for m in ordered]
        for part in range(2):
            if not lines:
                break
            header = "🔥 급등락 종목과 원인" + (" (2)" if part else "")
            text = _fit(header, lines)
            used = text.count("\n")
            msgs.append(text)
            lines = lines[used:]

    # 3) 주요 뉴스 (국내 / 해외 각각 한 통)
    for key, header in (("domestic_news", "🇰🇷 국내 주요 뉴스"), ("world_news", "🌍 해외 주요 뉴스")):
        lines = [f"· {('[' + n['category'] + '] ') if n.get('category') else ''}{_short(n['title'], 36)}"
                 for n in view.get(key, [])]
        if lines:
            msgs.append(_fit(header, lines))
    return msgs


def notify(view: dict, url: str) -> None:
    access, new_refresh = get_access_token()
    if new_refresh:
        # GitHub Actions가 이 파일을 읽어 저장소 Secret을 자동 갱신한다
        Path(".new_refresh_token").write_text(new_refresh)
        print("[info] 새 카카오 리프레시 토큰을 받았습니다 (.new_refresh_token)")
    for text in compose(view):
        send_text(access, text, url)
    print("[ok] 카카오톡 전송 완료")
