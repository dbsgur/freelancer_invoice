import os

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./lancer.db")
SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-secret-change-me-in-production-0000")
TOKEN_EXPIRE_HOURS = int(os.getenv("TOKEN_EXPIRE_HOURS", "72"))
CORS_ORIGINS = os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")

# 요금제 한도: 무료 플랜은 거래처 수를 제한한다.
FREE_CLIENT_LIMIT = int(os.getenv("FREE_CLIENT_LIMIT", "3"))
VAT_RATE = 0.1
