from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select

from ..config import FREE_CLIENT_LIMIT
from ..deps import DB, CurrentUser, get_owned
from ..models import Client, Contract, Invoice, Quote
from ..schemas import ClientIn, ClientOut

router = APIRouter(prefix="/api/clients", tags=["clients"])


@router.get("", response_model=list[ClientOut])
def list_clients(user: CurrentUser, db: DB):
    return db.scalars(select(Client).where(Client.user_id == user.id).order_by(Client.name)).all()


@router.post("", response_model=ClientOut, status_code=201)
def create_client(body: ClientIn, user: CurrentUser, db: DB):
    if user.plan == "free":
        count = db.scalar(select(func.count()).select_from(Client).where(Client.user_id == user.id))
        if count >= FREE_CLIENT_LIMIT:
            raise HTTPException(
                status.HTTP_402_PAYMENT_REQUIRED,
                f"무료 플랜은 거래처 {FREE_CLIENT_LIMIT}곳까지입니다. 프로 플랜으로 업그레이드하세요.",
            )
    client = Client(user_id=user.id, **body.model_dump())
    db.add(client)
    db.commit()
    return client


@router.get("/{client_id}", response_model=ClientOut)
def get_client(client_id: int, user: CurrentUser, db: DB):
    return get_owned(db, Client, client_id, user)


@router.put("/{client_id}", response_model=ClientOut)
def update_client(client_id: int, body: ClientIn, user: CurrentUser, db: DB):
    client = get_owned(db, Client, client_id, user)
    for k, v in body.model_dump().items():
        setattr(client, k, v)
    db.commit()
    return client


@router.delete("/{client_id}", status_code=204)
def delete_client(client_id: int, user: CurrentUser, db: DB):
    client = get_owned(db, Client, client_id, user)
    in_use = any(
        db.scalar(select(func.count()).select_from(m).where(m.client_id == client.id))
        for m in (Quote, Contract, Invoice)
    )
    if in_use:
        raise HTTPException(status.HTTP_409_CONFLICT, "견적서·계약서·청구서가 있는 거래처는 삭제할 수 없습니다.")
    db.delete(client)
    db.commit()
