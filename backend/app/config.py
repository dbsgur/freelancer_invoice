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

# 메일: SMTP_HOST 가 없으면 보내지 않고 서버 로그 + 메모리(OUTBOX)에만 남긴다 (개발·테스트용)
SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
SMTP_TLS = os.getenv("SMTP_TLS", "starttls")  # starttls | ssl | none
MAIL_FROM = os.getenv("MAIL_FROM", "랜서노트 <no-reply@lancernote.local>")
# 메일 안의 링크(비밀번호 재설정, 문서 바로 가기)가 가리킬 프론트엔드 주소
APP_URL = os.getenv("APP_URL", "http://localhost:5173").rstrip("/")
