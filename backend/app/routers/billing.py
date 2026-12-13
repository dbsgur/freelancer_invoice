"""요금제. 실제 결제(토스페이먼츠·포트원 등) 연동 전까지는 데모용으로 플랜만 바꾼다."""
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

from ..config import FREE_CLIENT_LIMIT
from ..deps import DB, CurrentUser
from ..schemas import UserOut

router = APIRouter(prefix="/api/billing", tags=["billing"])

PLANS = [
    {
        "id": "free",
        "name": "무료",
        "price_monthly": 0,
        "features": [f"거래처 {FREE_CLIENT_LIMIT}곳", "견적서·계약서·청구서", "입금 기록"],
    },
    {
        "id": "pro",
        "name": "프로",
        "price_monthly": 9900,
        "features": ["거래처 무제한", "견적서·계약서·청구서", "입금 기록·미수금 대시보드", "우선 지원"],
    },
]


class PlanIn(BaseModel):
    plan: Literal["free", "pro"]


@router.get("/plans")
def plans():
    return PLANS


@router.post("/plan", response_model=UserOut)
def change_plan(body: PlanIn, user: CurrentUser, db: DB):
    # TODO: 결제 대행사 웹훅으로 결제 확인 후에만 pro로 바꾸도록 교체
    user.plan = body.plan
    db.commit()
    return user
