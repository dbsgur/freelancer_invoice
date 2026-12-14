from typing import Annotated, TypeVar

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .db import Base, get_db
from .models import User
from .security import decode_token

bearer = HTTPBearer(auto_error=False)
DB = Annotated[Session, Depends(get_db)]


def get_current_user(
    db: DB, cred: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]
) -> User:
    user_id = decode_token(cred.credentials) if cred else None
    user = db.get(User, user_id) if user_id else None
    if not user:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "로그인이 필요합니다.")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]

T = TypeVar("T", bound=Base)


def get_owned(db: Session, model: type[T], obj_id: int, user: User) -> T:
    """현재 사용자 소유의 객체만 반환한다. 남의 것은 존재하지 않는 것처럼 404."""
    obj = db.get(model, obj_id)
    if obj is None or getattr(obj, "user_id", None) != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "찾을 수 없습니다.")
    return obj


def require_pro(user: CurrentUser) -> User:
    if user.plan != "pro":
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, "프로 플랜 전용 기능입니다.")
    return user


ProUser = Annotated[User, Depends(require_pro)]
