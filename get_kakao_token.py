"""카카오 리프레시 토큰을 처음 한 번 발급받는 도우미.

사용법 (내 컴퓨터에서):
  pip install requests
  python get_kakao_token.py

1) 출력된 주소를 브라우저에서 열고 카카오 로그인 + [카카오톡 메시지 전송] 동의
2) 이동한 페이지(https://localhost/?code=...)의 주소창 전체를 복사해 붙여넣기
   (페이지가 안 열려도 정상입니다. 주소창의 code 값만 있으면 됩니다.)
3) 출력된 refresh_token 을 GitHub Secret KAKAO_REFRESH_TOKEN 에 저장
"""
import urllib.parse

import requests

REDIRECT_URI = "https://localhost"

rest_key = input("카카오 REST API 키: ").strip()
secret = input("Client Secret (사용 안 하면 그냥 Enter): ").strip()

auth_url = "https://kauth.kakao.com/oauth/authorize?" + urllib.parse.urlencode({
    "client_id": rest_key,
    "redirect_uri": REDIRECT_URI,
    "response_type": "code",
    "scope": "talk_message",
})
print("\n아래 주소를 브라우저에서 여세요:\n" + auth_url + "\n")

pasted = input("로그인 후 이동한 주소 전체(또는 code 값)를 붙여넣으세요: ").strip()
code = urllib.parse.parse_qs(urllib.parse.urlparse(pasted).query).get("code", [pasted])[0]

data = {"grant_type": "authorization_code", "client_id": rest_key,
        "redirect_uri": REDIRECT_URI, "code": code}
if secret:
    data["client_secret"] = secret
r = requests.post("https://kauth.kakao.com/oauth/token", data=data, timeout=10)
j = r.json()
if "refresh_token" not in j:
    raise SystemExit(f"발급 실패: {j}")

# 바로 테스트 메시지 한 통 보내기
import json
requests.post(
    "https://kapi.kakao.com/v2/api/talk/memo/default/send",
    headers={"Authorization": f"Bearer {j['access_token']}"},
    data={"template_object": json.dumps({
        "object_type": "text",
        "text": "✅ 시장 브리핑 알림 연결 완료!",
        "link": {"web_url": "https://developers.kakao.com"},
    }, ensure_ascii=False)},
    timeout=10,
)
print("\n카카오톡 '나와의 채팅'에 테스트 메시지를 보냈습니다.")
print("\nKAKAO_REFRESH_TOKEN =", j["refresh_token"])
print("(이 값을 GitHub 저장소 Settings → Secrets → Actions 에 저장하세요. 남에게 보여주지 마세요.)")
