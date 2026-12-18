from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select

from ..config import FREE_CLIENT_LIMIT
from ..deps import DB, CurrentUser, get_owned
from ..models import Client, Contract, Invoice, Quote, RecurringInvoice
from sqlalchemy.orm import selectinload

from ..schemas import ClientIn, ClientOut, ClientSummaryOut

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
        for m in (Quote, Contract, Invoice, RecurringInvoice)
    )
    if in_use:
        raise HTTPException(status.HTTP_409_CONFLICT, "견적서·계약서·청구서·정기 청구가 있는 거래처는 삭제할 수 없습니다.")
    db.delete(client)
    db.commit()


@router.get("/{client_id}/summary", response_model=ClientSummaryOut)
def client_summary(client_id: int, user: CurrentUser, db: DB):
    client = get_owned(db, Client, client_id, user)
    quotes = db.scalars(select(Quote).where(Quote.client_id == client.id)
                        .options(selectinload(Quote.items), selectinload(Quote.invoices))
                        .order_by(Quote.issue_date.desc())).all()
    contracts = db.scalars(select(Contract).where(Contract.client_id == client.id).order_by(Contract.id.desc())).all()
    invoices = db.scalars(select(Invoice).where(Invoice.client_id == client.id)
                          .options(selectinload(Invoice.payments)).order_by(Invoice.issue_date.desc())).all()
    # 완납된 청구서만: 발행일 → 마지막 입금일
    # 환불 기록(음수)은 '입금을 마친 날'이 아니므로 뺀다
    paid = [(i, max(p.paid_at for p in i.payments if p.amount > 0))
            for i in invoices if i.status == "paid" and any(p.amount > 0 for p in i.payments)]
    days = [(done - i.issue_date).days for i, done in paid]
    late = [(done - i.due_date).days for i, done in paid]
    return ClientSummaryOut(
        client=client, quotes=quotes, contracts=contracts, invoices=invoices,
        invoiced=sum(i.amount for i in invoices if not i.is_cancelled),
        received=sum(i.paid_amount for i in invoices),
        outstanding=sum(i.balance for i in invoices),
        avg_days_to_pay=round(sum(days) / len(days), 1) if days else None,
        avg_days_late=round(sum(late) / len(late), 1) if late else None,
    )
