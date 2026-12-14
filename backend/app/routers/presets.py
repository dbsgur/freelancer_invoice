from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select

from ..deps import DB, CurrentUser, get_owned
from ..models import ItemPreset
from ..schemas import PresetIn, PresetOut

router = APIRouter(prefix="/api/presets", tags=["presets"])

FREE_PRESET_LIMIT = 5


@router.get("", response_model=list[PresetOut])
def list_presets(user: CurrentUser, db: DB):
    return db.scalars(
        select(ItemPreset).where(ItemPreset.user_id == user.id).order_by(ItemPreset.description)
    ).all()


@router.post("", response_model=PresetOut, status_code=201)
def create_preset(body: PresetIn, user: CurrentUser, db: DB):
    existing = db.scalar(select(ItemPreset).where(
        ItemPreset.user_id == user.id, ItemPreset.description == body.description
    ))
    if existing:  # 같은 이름이면 단가만 갱신
        existing.unit_price = body.unit_price
        db.commit()
        return existing
    if user.plan != "pro":
        count = db.scalar(select(func.count()).select_from(ItemPreset).where(ItemPreset.user_id == user.id))
        if count >= FREE_PRESET_LIMIT:
            raise HTTPException(
                status.HTTP_402_PAYMENT_REQUIRED,
                f"무료 플랜은 자주 쓰는 품목을 {FREE_PRESET_LIMIT}개까지 저장할 수 있습니다.",
            )
    preset = ItemPreset(user_id=user.id, **body.model_dump())
    db.add(preset)
    db.commit()
    return preset


@router.delete("/{preset_id}", status_code=204)
def delete_preset(preset_id: int, user: CurrentUser, db: DB):
    db.delete(get_owned(db, ItemPreset, preset_id, user))
    db.commit()
