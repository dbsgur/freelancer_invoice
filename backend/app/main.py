from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import CORS_ORIGINS
from . import migrate
from .db import Base, engine
from .routers import auth, billing, clients, contracts, dashboard, invoices, presets, quotes, recurring, reports, sharing


@asynccontextmanager
async def lifespan(_: FastAPI):
    # 새 테이블 생성 + 기존 DB에 필요한 변경 적용 (Alembic 도입 전까지)
    migrate.run(engine, Base.metadata)
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="Lancer Invoice API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for r in (auth, billing, clients, quotes, contracts, invoices, dashboard, presets, recurring, reports, sharing):
    app.include_router(r.router)


@app.get("/api/health")
def health():
    return {"ok": True}
