# 📊 매일 시장·뉴스 브리핑 (카카오톡 알림)

평일 아침·오후에 자동으로:

1. **주요 지수**(코스피·코스닥·S&P500·나스닥·다우·닛케이·상하이), **환율(달러·유로·엔화) 3개월 추이**, 금리·유가·금·비트코인을 모으고
2. **급등락 종목**(관심종목 ±3% 이상 + 코스피·코스닥·미국 시장 상승/하락 상위)을 찾아
3. 종목마다 관련 뉴스를 검색한 뒤 **Claude가 "왜 올랐고 왜 내렸는지"를 분석**하고
4. 증시뿐 아니라 정치·경제·사회·국제·IT·생활 전반에서 **오늘 꼭 알아야 할 국내·해외 뉴스**를 골라 요약해서
   (구글 뉴스 여러 섹션에서 후보를 모으고, 많은 언론이 다룬 기사를 우선)
5. 웹 대시보드(GitHub Pages)를 갱신하고 **카카오톡 '나와의 채팅'** 그리고/또는 **텔레그램**으로 요약을 보냅니다.

> ⚠️ 카카오 "나에게 보내기" 메시지는 메모 용도라 **푸시 알림이 울리지 않습니다** (나와의 채팅방에 조용히 쌓임).
> 알림 소리가 필요하면 아래 **텔레그램 설정**을 함께 하세요. 둘 다 설정하면 둘 다 보냅니다.

서버가 필요 없고, GitHub 무료 기능만으로 돌아갑니다. 비용은 Claude API 사용료뿐입니다 (하루 2회, 소액).

```
GitHub Actions (평일 07:40 / 16:10 KST)
   ├─ Yahoo Finance ─ 지수·환율·관심종목 시세, 미국 급등락 상위
   ├─ 네이버 증권 ─── 코스피·코스닥 급등락 상위
   ├─ Google News ─── 종목별 뉴스, 국내·해외 헤드라인
   ├─ Claude API ──── 등락 원인 분석, 중요 뉴스 선별·요약
   ├─ docs/index.html → GitHub Pages 대시보드
   └─ 카카오톡 나에게 보내기 (메시지 3통 + "대시보드 보기" 버튼)
```

---

## 설정 순서 (처음 한 번, 약 20분)

### 1. GitHub 저장소 만들기
1. GitHub에서 새 저장소 생성 (이름 예: `stock-news-brief`)
   - **Private 저장소**를 쓰려면 GitHub Pages가 유료 플랜에서만 됩니다. 무료라면 Public으로 만드세요. (비밀 키는 Secrets에 저장되므로 공개되지 않습니다.)
2. 이 폴더의 파일을 전부 올립니다. (`.github` 폴더 포함)
3. `config.yaml`의 `dashboard_url`을 `https://내아이디.github.io/저장소이름/` 으로 바꿉니다.

### 2. GitHub Pages 켜기
저장소 **Settings → Pages → Build and deployment**
- Source: `Deploy from a branch`
- Branch: `main` / 폴더 `/docs` → Save

### 3. Claude API 키
1. https://console.anthropic.com 에서 API 키 발급 (결제 수단 등록 필요)
2. 저장소 **Settings → Secrets and variables → Actions → New repository secret**
   - `ANTHROPIC_API_KEY` = 발급받은 키

> 키가 없어도 동작은 합니다. 그때는 AI 분석 없이 수치와 뉴스 제목만 보냅니다.

### 4. 카카오 디벨로퍼스 설정
1. https://developers.kakao.com 로그인 → **내 애플리케이션 → 애플리케이션 추가하기**
2. 앱 설정에서 **REST API 키**를 확인해 둡니다.
3. **플랫폼 → Web 사이트 도메인**에 다음 두 개 등록
   - `https://내아이디.github.io`
   - `https://localhost`
4. **카카오 로그인** 활성화 → **Redirect URI**에 `https://localhost` 등록
5. **동의항목 → 카카오톡 메시지 전송(talk_message)** 을 "선택 동의"로 설정
6. 내 컴퓨터에서 토큰 발급:
   ```bash
   pip install requests
   python get_kakao_token.py
   ```
   안내대로 로그인하면 카톡 '나와의 채팅'에 테스트 메시지가 오고, `KAKAO_REFRESH_TOKEN` 값이 출력됩니다.
7. GitHub Secrets에 추가
   - `KAKAO_REST_API_KEY` = REST API 키
   - `KAKAO_REFRESH_TOKEN` = 위에서 출력된 값
   - `KAKAO_CLIENT_SECRET` = (보안 → Client Secret을 켠 경우만)

> 카카오 콘솔의 메뉴 이름은 가끔 바뀝니다. 위치가 다르면 같은 이름의 항목을 찾아 주세요.

### 4-1. (선택, 알림 소리 원하면 권장) 텔레그램 봇
1. 텔레그램에서 `@BotFather` 검색 → `/newbot` → 이름 정하기 → **봇 토큰** 받기
2. 방금 만든 봇과의 대화방을 열고 아무 메시지나 보내기 (예: `안녕`)
3. 브라우저에서 `https://api.telegram.org/bot<봇토큰>/getUpdates` 열기 → `"chat":{"id":123456789` 의 숫자가 **채팅 ID**
4. GitHub Secrets에 `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` 추가

텔레그램은 한 메시지에 4천 자까지 보낼 수 있어 시장 요약·원인 분석·뉴스 요약까지 전부 담아 보냅니다.

### 5. (권장) 카카오 토큰 자동 갱신
카카오 리프레시 토큰은 약 2개월마다 새로 발급됩니다. 새 토큰을 Secret에 자동 저장하려면:
1. GitHub **Settings(내 계정) → Developer settings → Fine-grained tokens → Generate**
   - 이 저장소만 선택, 권한 **Secrets: Read and write**
2. 저장소 Secret `GH_PAT` = 그 토큰

이걸 안 하면 두 달쯤 뒤 알림이 멈추고 Actions에 경고가 뜹니다. 그때 `get_kakao_token.py`를 다시 실행하면 됩니다.

### 6. 첫 실행
저장소 **Actions → daily-brief → Run workflow**. 1~3분 뒤 카톡이 오고 대시보드 주소가 열리면 완료입니다.

---

## 원하는 대로 바꾸기 (`config.yaml`)

| 항목 | 설명 |
|---|---|
| `watchlist` | 관심 종목. 국내는 `005930.KS`(코스피)/`.KQ`(코스닥), 해외는 티커 |
| `mover_threshold_pct` | 관심종목 급등락 기준 (기본 3%) |
| `index_move_threshold_pct` | 지수가 이만큼 움직이면 지수 원인도 분석 (기본 1.5%) |
| `include_kr_market_movers` / `include_us_market_movers` | 시장 전체 상승·하락 상위 포함 여부 |
| `fx` | 추이를 볼 환율 (기본: 달러·유로·100엔) |
| `news.pick_domestic` / `pick_world` | 국내·해외 뉴스 개수 (기본 6개씩) |
| `news.domestic_feeds` / `world_feeds` | 뉴스 후보를 모을 구글 뉴스 섹션 |
| `llm.model` | 분석에 쓰는 Claude 모델 |

알림 시간은 `.github/workflows/daily-brief.yml`의 `cron`에서 바꿉니다 (UTC 기준, 한국시간 −9시간).
GitHub 스케줄은 혼잡할 때 5~15분 늦게 실행될 수 있습니다.

## 비용 (월 기준, 평일 하루 2회 ≈ 월 44회)

| 항목 | 비용 |
|---|---|
| GitHub Actions + Pages | 무료 (Public 저장소) |
| 카카오 나에게 보내기 | 무료 |
| 텔레그램 봇 | 무료 |
| 시세·뉴스 (Yahoo, 네이버, 구글 뉴스) | 무료 |
| Claude API — Sonnet 5.5 (기본) | 1회 약 $0.04 → **월 약 $2 (약 2,800원)** |
| Claude API — Haiku 5.5로 바꾸면 | 월 약 $0.1 (약 150원), 분석 품질은 다소 낮아짐 |

모델은 `config.yaml`의 `llm.model`에서 바꿉니다 (`claude-haiku-5-5`). API는 선불 충전 방식입니다.

## 내 컴퓨터에서 실행해 보기
```bash
pip install -r requirements.txt
python -m brief.main --demo        # 예시 데이터로 화면만 (preview/index.html)
python -m brief.main --no-kakao    # 실제 데이터, 카톡 전송 없이
```

## 알아 둘 점
- 코스피·코스닥 급등락 상위는 네이버 증권의 **비공식** 주소를 씁니다. 네이버가 구조를 바꾸면 이 부분만 빠지고 나머지는 계속 동작합니다.
- 등락 원인은 **뉴스 제목을 근거로 한 AI 추정**입니다. 근거가 약하면 "근거 낮음"으로 표시합니다. 투자 판단은 본인 책임입니다.
- 카톡 텍스트 메시지는 한 통에 200자 제한이 있어 요약 3통으로 나눠 보내고, 자세한 내용은 대시보드에서 봅니다.
