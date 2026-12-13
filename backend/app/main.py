from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import CORS_ORIGINS
from .db import Base, engine
from .routers import auth, billing, clients, contracts, dashboard, invoices, quotes


@asynccontextmanager
async def lifespan(_: FastAPI):
    # MVP: 시작 시 테이블 생성. 스키마가 바뀌기 시작하면 Alembic으로 전환.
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

for r in (auth, billing, clients, quotes, contracts, invoices, dashboard):
    app.include_router(r.router)


@app.get("/api/health")
def health():
    return {"ok": True}
