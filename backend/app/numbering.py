from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session


def next_number(db: Session, model, user_id: int, prefix: str, on: date) -> str:
    """사용자별·연도별 일련번호. 예: Q-2026-0003

    문자열 max는 '9999' > '10000'이 되므로 숫자로 바꿔 최댓값을 구한다.
    삭제가 있어도 번호가 겹치지 않는다. (user_id, number) 유니크 제약이 최종 방어선.
    """
    year_prefix = f"{prefix}-{on.year}-"
    numbers = db.scalars(
        select(model.number).where(model.user_id == user_id, model.number.like(f"{year_prefix}%"))
    ).all()
    seq = max((int(n.rsplit("-", 1)[1]) for n in numbers), default=0) + 1
    return f"{year_prefix}{seq:04d}"
