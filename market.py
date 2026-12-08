"""시세 수집: 지수·환율·관심종목 시세와 시장 전체 급등락 종목."""
from __future__ import annotations

import requests
import yfinance as yf

UA = {"User-Agent": "Mozilla/5.0 (compatible; stock-news-brief/1.0)"}


def _num(v):
    if v is None:
        return None
    try:
        return float(str(v).replace(",", "").replace("%", ""))
    except ValueError:
        return None


def _chg(closes, n):
    if len(closes) > n:
        base = closes[-1 - n]
        return (closes[-1] / base - 1) * 100 if base else None
    return None


def fetch_quotes(items: list[dict], period: str = "2mo", points: int = 20) -> list[dict]:
    """설정 파일의 항목마다 최근 값, 전일 대비 등락률, 추이(points개)를 붙인다.
    scale: 표시 배율 (엔화는 100엔 기준으로 보이게 100)"""
    out = []
    for it in items:
        q = dict(it)
        scale = float(it.get("scale", 1))
        try:
            hist = yf.Ticker(it["symbol"]).history(period=period, interval="1d", auto_adjust=False)
            series = hist["Close"].dropna()
            closes = [float(x) * scale for x in series.tolist()]
            dates = [d.strftime("%m/%d") for d in series.index]
            if len(closes) >= 2:
                last, prev = closes[-1], closes[-2]
                window = closes[-points:]
                q.update(
                    price=last,
                    prev=prev,
                    change=last - prev,
                    change_pct=(last / prev - 1) * 100 if prev else None,
                    chg_1w=_chg(closes, 5),
                    chg_1m=_chg(closes, 21),
                    chg_period=(window[-1] / window[0] - 1) * 100 if window[0] else None,
                    high=max(window),
                    low=min(window),
                    spark=[round(x, 4) for x in window],
                    dates=dates[-points:],
                    as_of=series.index[-1].strftime("%Y-%m-%d"),
                )
            else:
                q["error"] = "데이터 없음"
        except Exception as e:  # 한 종목 실패가 전체를 멈추지 않게
            q["error"] = str(e)[:120]
        out.append(q)
    return out


def kr_market_movers(per_side: int = 3) -> list[dict]:
    """코스피·코스닥 상승/하락 상위. 네이버 증권 모바일의 비공식 엔드포인트라
    구조가 바뀌면 조용히 빈 목록을 돌려준다."""
    res = []
    for market in ("KOSPI", "KOSDAQ"):
        for kind in ("up", "down"):
            try:
                r = requests.get(
                    f"https://m.stock.naver.com/api/stocks/{kind}/{market}",
                    params={"page": 1, "pageSize": per_side},
                    headers=UA,
                    timeout=10,
                )
                r.raise_for_status()
                for s in r.json().get("stocks", [])[:per_side]:
                    pct = _num(s.get("fluctuationsRatio"))
                    if pct is not None and kind == "down" and pct > 0:
                        pct = -pct
                    res.append({
                        "symbol": s.get("itemCode"),
                        "name": s.get("stockName"),
                        "price": _num(s.get("closePrice")),
                        "change_pct": pct,
                        "market": market,
                        "source": "market",
                        "news_lang": "ko",
                    })
            except Exception as e:
                print(f"[warn] 국내 급등락 조회 실패 ({market}/{kind}): {e}")
    return res


def us_market_movers(per_side: int = 3) -> list[dict]:
    """미국 시장 상승/하락 상위 (야후 파이낸스 스크리너)."""
    res = []
    for key in ("day_gainers", "day_losers"):
        try:
            data = yf.screen(key, count=per_side)
            for q in data.get("quotes", [])[:per_side]:
                res.append({
                    "symbol": q.get("symbol"),
                    "name": q.get("shortName") or q.get("longName") or q.get("symbol"),
                    "price": q.get("regularMarketPrice"),
                    "change_pct": q.get("regularMarketChangePercent"),
                    "market": "US",
                    "source": "market",
                    "news_lang": "en",
                    "query": f"{q.get('symbol')} stock",
                })
        except Exception as e:
            print(f"[warn] 미국 급등락 조회 실패 ({key}): {e}")
    return res
