import os
from datetime import date, datetime
from zoneinfo import ZoneInfo

APP_ENV = os.getenv("APP_ENV", "production")  # 개발할 때만 APP_ENV=development 로 명시
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./lancer.db")
_DEV_SECRET = "dev-only-secret-change-me-in-production-0000"
SECRET_KEY = os.getenv("SECRET_KEY", _DEV_SECRET)
TOKEN_EXPIRE_HOURS = int(os.getenv("TOKEN_EXPIRE_HOURS", "72"))
CORS_ORIGINS = os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")

if APP_ENV != "development" and (SECRET_KEY == _DEV_SECRET or len(SECRET_KEY) < 32):
    raise RuntimeError("운영 환경에서는 32자 이상의 SECRET_KEY 환경 변수를 반드시 설정해야 합니다.")

# 요금제 한도: 무료 플랜은 거래처 수를 제한한다.
FREE_CLIENT_LIMIT = int(os.getenv("FREE_CLIENT_LIMIT", "3"))
FREE_SPLIT_LIMIT = 2  # 무료: 착수금·잔금 2회까지, 프로: 최대 12회

# 금액 상한(원). 1조 — JS 안전 정수·BigInteger 범위 안.
MAX_AMOUNT = 1_000_000_000_000

# 업무 기준 시간대: 연체·이번 달·발행일은 모두 한국 시간 기준.
TZ = ZoneInfo(os.getenv("APP_TZ", "Asia/Seoul"))


def today() -> date:
    return datetime.now(TZ).date()
