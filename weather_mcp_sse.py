"""
날씨 MCP 서버 (SSE 버전) - 이커머스 마케팅 인사이트 포함
Render, Railway, Fly.io 등 HTTPS 공개 URL 환경에 배포 가능.

실행:
    python weather_mcp_sse.py

기본 엔드포인트: https://<your-domain>/sse
"""

import os
import json
import httpx
from mcp.server.fastmcp import FastMCP

# FastMCP 인스턴스 생성 (SSE 서버로 동작)
PORT = int(os.getenv("PORT", 8000))
mcp = FastMCP(
    "weather-ecommerce",
    host="0.0.0.0",
    port=PORT,
)

CITY_KR_TO_EN = {
    "서울": "Seoul", "부산": "Busan", "인천": "Incheon",
    "대구": "Daegu", "광주": "Gwangju", "대전": "Daejeon",
    "제주": "Jeju", "수원": "Suwon", "울산": "Ulsan",
}

def translate_city(city: str) -> str:
    return CITY_KR_TO_EN.get(city, city)

def interpret_weather(temp_c: float, rain_mm: float, humidity: int) -> dict:
    """날씨 기반 이커머스 인사이트 생성"""
    insights = []
    categories = []

    if temp_c <= 0:
        insights.append("혹한 감지 - 방한 용품 수요 급증 예상")
        categories.extend(["패딩", "핫팩", "방한 장갑", "내복"])
    elif temp_c <= 10:
        insights.append("쌀쌀한 날씨 - 아우터 구매 의향 유저 타겟 적기")
        categories.extend(["코트", "후리스", "니트"])
    elif temp_c <= 20:
        insights.append("선선한 날씨 - 봄/가을 의류 세일 타이밍")
        categories.extend(["맨투맨", "가디건", "청바지"])
    else:
        insights.append("더운 날씨 - 여름 용품 및 쿨링 제품 수요 상승")
        categories.extend(["반팔", "쿨링 제품", "선크림"])

    if rain_mm > 5:
        insights.append("강수 감지 - 우산/방수 제품 즉시 캠페인 권장")
        categories.extend(["우산", "방수 재킷", "장화"])

    if humidity > 80:
        insights.append("고습도 - 제습 용품 수요 예상")
        categories.extend(["제습기", "제습제"])

    return {"insights": insights, "recommended_categories": categories}


async def fetch_weather(city_en: str) -> dict:
    """wttr.in에서 날씨 데이터 조회 (API 키 불필요)"""
    async with httpx.AsyncClient(timeout=10.0) as client:
        res = await client.get(f"https://wttr.in/{city_en}?format=j1")
        res.raise_for_status()
        return res.json()


@mcp.tool()
async def get_weather(city: str) -> str:
    """
    특정 도시의 현재 날씨를 조회하고, 이커머스 마케팅 인사이트를 함께 제공합니다.

    Args:
        city: 날씨를 조회할 도시명 (한국어 또는 영어, 예: 서울, Seoul)
    """
    city_en = translate_city(city)

    try:
        data = await fetch_weather(city_en)
    except Exception as e:
        return json.dumps({"error": f"날씨 조회 실패: {e}"}, ensure_ascii=False)

    current = data["current_condition"][0]
    temp_c = float(current["temp_C"])
    feels_like = float(current["FeelsLikeC"])
    humidity = int(current["humidity"])
    rain_mm = float(current.get("precipMM", 0))
    desc = current["weatherDesc"][0]["value"]

    weather_info = {
        "city": city,
        "temperature_c": temp_c,
        "feels_like_c": feels_like,
        "humidity_percent": humidity,
        "rain_mm": rain_mm,
        "description": desc,
    }

    intel = interpret_weather(temp_c, rain_mm, humidity)

    return json.dumps({
        "날씨_현황": weather_info,
        "이커머스_인사이트": intel,
    }, ensure_ascii=False, indent=2)


@mcp.tool()
async def get_weather_campaign_suggestion(
    city: str,
    platform: str = "카카오알림톡",
) -> str:
    """
    날씨 데이터를 기반으로 즉시 실행 가능한 이커머스 캠페인을 제안합니다.
    메시지 초안, 타겟 세그먼트 제안까지 포함합니다.

    Args:
        city: 도시명 (예: 서울)
        platform: 캠페인 채널 (카카오알림톡, 앱푸시, 이메일 등)
    """
    city_en = translate_city(city)

    try:
        data = await fetch_weather(city_en)
    except Exception as e:
        return json.dumps({"error": f"날씨 조회 실패: {e}"}, ensure_ascii=False)

    current = data["current_condition"][0]
    temp_c = float(current["temp_C"])
    humidity = int(current["humidity"])
    rain_mm = float(current.get("precipMM", 0))
    desc = current["weatherDesc"][0]["value"]

    intel = interpret_weather(temp_c, rain_mm, humidity)
    categories = intel["recommended_categories"]
    insights = intel["insights"]

    top_category = categories[0] if categories else "시즌 상품"
    top_insight = insights[0] if insights else "날씨 연계 캠페인 실행 권장"

    campaign = {
        "캠페인_타이밍": "즉시 실행 권장",
        "트리거": top_insight,
        "추천_채널": platform,
        "추천_카테고리": categories[:3],
        "메시지_예시": (
            f"[날씨 알림] 오늘 {city} {temp_c}°C {desc}\n"
            f"지금 딱 필요한 {top_category}, 특가로 준비했어요 👀\n"
            f"지금 앱에서 확인하세요 →"
        ),
        "타겟_세그먼트_제안": (
            f"최근 7일 내 '{top_category}' 카테고리 조회 후 미구매 유저"
        ),
        "날씨_근거": {
            "temperature_c": temp_c,
            "rain_mm": rain_mm,
            "humidity": humidity,
        },
    }

    return json.dumps(campaign, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    # SSE 트랜스포트로 실행 → /sse 엔드포인트에서 MCP 연결 수락
    mcp.run(transport="sse")
