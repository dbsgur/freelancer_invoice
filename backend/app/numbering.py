from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session


def next_number(db: Session, model, user_id: int, prefix: str, on: date) -> str:
    """사용자별·연도별 일련번호. 예: Q-2026-0003 (삭제가 있어도 번호가 겹치지 않게 최댓값 기준)"""
    year_prefix = f"{prefix}-{on.year}-"
    last = db.scalar(
        select(func.max(model.number)).where(
            model.user_id == user_id, model.number.like(f"{year_prefix}%")
        )
    )
    seq = int(last.rsplit("-", 1)[1]) + 1 if last else 1
    return f"{year_prefix}{seq:04d}"
