from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from ..config import today
from ..deps import DB, CurrentUser, get_owned
from ..models import Client, Contract, Invoice, Payment, Quote
from ..numbering import next_number
from ..schemas import InvoiceIn, InvoiceOut, PaymentIn

router = APIRouter(prefix="/api/invoices", tags=["invoices"])


def _validate(db, body: InvoiceIn, user, self_id: int | None = None) -> None:
    get_owned(db, Client, body.client_id, user)
    for model, ref_id in ((Quote, body.quote_id), (Contract, body.contract_id)):
        if ref_id is not None and get_owned(db, model, ref_id, user).client_id != body.client_id:
            raise HTTPException(422, "연결한 견적서·계약서의 거래처가 청구서 거래처와 다릅니다.")
    if body.quote_id is not None:
        quote = db.get(Quote, body.quote_id)
        others = sum(i.amount for i in quote.invoices if i.id != self_id)
        if others + body.amount > quote.total:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                f"견적서 금액을 넘겨 청구할 수 없습니다 (남은 금액 {max(quote.total - others, 0):,}원).",
            )


@router.get("", response_model=list[InvoiceOut])
def list_invoices(user: CurrentUser, db: DB):
    return db.scalars(
        select(Invoice)
        .where(Invoice.user_id == user.id)
        .options(selectinload(Invoice.payments), selectinload(Invoice.client))
        .order_by(Invoice.due_date.desc(), Invoice.id.desc())
    ).all()


@router.post("", response_model=InvoiceOut, status_code=201)
def create_invoice(body: InvoiceIn, user: CurrentUser, db: DB):
    _validate(db, body, user)
    invoice = Invoice(
        user_id=user.id,
        number=next_number(db, Invoice, user.id, "INV", body.issue_date),
        **body.model_dump(),
    )
    db.add(invoice)
    db.commit()
    return invoice


@router.get("/{invoice_id}", response_model=InvoiceOut)
def get_invoice(invoice_id: int, user: CurrentUser, db: DB):
    return get_owned(db, Invoice, invoice_id, user)


@router.put("/{invoice_id}", response_model=InvoiceOut)
def update_invoice(invoice_id: int, body: InvoiceIn, user: CurrentUser, db: DB):
    invoice = get_owned(db, Invoice, invoice_id, user)
    _validate(db, body, user, self_id=invoice.id)
    if body.amount < invoice.paid_amount:
        raise HTTPException(status.HTTP_409_CONFLICT, "청구 금액이 이미 받은 금액보다 작을 수 없습니다.")
    for k, v in body.model_dump().items():
        setattr(invoice, k, v)
    db.commit()
    return invoice


@router.delete("/{invoice_id}", status_code=204)
def delete_invoice(invoice_id: int, user: CurrentUser, db: DB):
    db.delete(get_owned(db, Invoice, invoice_id, user))
    db.commit()


@router.post("/{invoice_id}/payments", response_model=InvoiceOut, status_code=201)
def add_payment(invoice_id: int, body: PaymentIn, user: CurrentUser, db: DB):
    invoice = get_owned(db, Invoice, invoice_id, user)
    if body.paid_at > today():
        raise HTTPException(422, "아직 오지 않은 날짜로 입금을 기록할 수 없습니다.")
    if body.amount > invoice.balance:
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"남은 금액({invoice.balance:,}원)보다 많이 입력할 수 없습니다."
        )
    invoice.payments.append(Payment(**body.model_dump()))
    db.commit()
    db.refresh(invoice)
    return invoice


@router.delete("/{invoice_id}/payments/{payment_id}", response_model=InvoiceOut)
def delete_payment(invoice_id: int, payment_id: int, user: CurrentUser, db: DB):
    invoice = get_owned(db, Invoice, invoice_id, user)
    payment = next((p for p in invoice.payments if p.id == payment_id), None)
    if payment is None:
        raise HTTPException(404, "입금 기록을 찾을 수 없습니다.")
    invoice.payments.remove(payment)
    db.commit()
    db.refresh(invoice)
    return invoice


@router.post("/{invoice_id}/reminded", response_model=InvoiceOut)
def mark_reminded(invoice_id: int, user: CurrentUser, db: DB):
    """입금 안내를 보냈다고 기록 (메일 앱·문구 복사 버튼에서 호출)."""
    from datetime import datetime, timezone

    invoice = get_owned(db, Invoice, invoice_id, user)
    invoice.reminded_at = datetime.now(timezone.utc)
    db.commit()
    return invoice
