from datetime import date, timedelta

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from ..deps import DB, CurrentUser, get_owned
from ..models import Client, Contract, Invoice, Quote, QuoteItem, User
from ..numbering import next_number
from ..schemas import ContractOut, InvoiceOut, QuoteIn, QuoteOut, StatusIn

router = APIRouter(prefix="/api/quotes", tags=["quotes"])

QUOTE_STATUSES = {"draft", "sent", "accepted", "rejected"}


def _apply(quote: Quote, body: QuoteIn) -> None:
    quote.client_id = body.client_id
    quote.title = body.title
    quote.issue_date = body.issue_date
    quote.valid_until = body.valid_until
    quote.apply_vat = body.apply_vat
    quote.notes = body.notes
    quote.items = [
        QuoteItem(position=i, **item.model_dump()) for i, item in enumerate(body.items)
    ]


@router.get("", response_model=list[QuoteOut])
def list_quotes(user: CurrentUser, db: DB):
    return db.scalars(
        select(Quote)
        .where(Quote.user_id == user.id)
        .options(selectinload(Quote.items), selectinload(Quote.client))
        .order_by(Quote.issue_date.desc(), Quote.id.desc())
    ).all()


@router.post("", response_model=QuoteOut, status_code=201)
def create_quote(body: QuoteIn, user: CurrentUser, db: DB):
    get_owned(db, Client, body.client_id, user)
    quote = Quote(user_id=user.id, number=next_number(db, Quote, user.id, "Q", body.issue_date))
    _apply(quote, body)
    db.add(quote)
    db.commit()
    return quote


@router.get("/{quote_id}", response_model=QuoteOut)
def get_quote(quote_id: int, user: CurrentUser, db: DB):
    return get_owned(db, Quote, quote_id, user)


@router.put("/{quote_id}", response_model=QuoteOut)
def update_quote(quote_id: int, body: QuoteIn, user: CurrentUser, db: DB):
    quote = get_owned(db, Quote, quote_id, user)
    if quote.status == "accepted":
        raise HTTPException(status.HTTP_409_CONFLICT, "승인된 견적서는 수정할 수 없습니다. 복제해서 새로 만드세요.")
    get_owned(db, Client, body.client_id, user)
    _apply(quote, body)
    db.commit()
    return quote


@router.patch("/{quote_id}/status", response_model=QuoteOut)
def set_status(quote_id: int, body: StatusIn, user: CurrentUser, db: DB):
    if body.status not in QUOTE_STATUSES:
        raise HTTPException(422, "알 수 없는 상태입니다.")
    quote = get_owned(db, Quote, quote_id, user)
    quote.status = body.status
    db.commit()
    return quote


@router.post("/{quote_id}/duplicate", response_model=QuoteOut, status_code=201)
def duplicate_quote(quote_id: int, user: CurrentUser, db: DB):
    src = get_owned(db, Quote, quote_id, user)
    today = date.today()
    copy = Quote(
        user_id=user.id,
        number=next_number(db, Quote, user.id, "Q", today),
        client_id=src.client_id,
        title=src.title,
        issue_date=today,
        valid_until=today + timedelta(days=14),
        apply_vat=src.apply_vat,
        notes=src.notes,
        items=[
            QuoteItem(position=i.position, description=i.description, quantity=i.quantity, unit_price=i.unit_price)
            for i in src.items
        ],
    )
    db.add(copy)
    db.commit()
    return copy


@router.delete("/{quote_id}", status_code=204)
def delete_quote(quote_id: int, user: CurrentUser, db: DB):
    db.delete(get_owned(db, Quote, quote_id, user))
    db.commit()


def contract_template(user: User, quote: Quote) -> str:
    lines = "\n".join(
        f"  - {i.description}: {i.quantity} × {i.unit_price:,}원" for i in quote.items
    )
    vat_note = "부가세 포함" if quote.apply_vat else "부가세 별도 없음"
    provider = user.business_name or user.name
    client = quote.client.company or quote.client.name
    return f"""제1조 (목적)
본 계약은 의뢰인 {client}(이하 "갑")이 수급인 {provider}(이하 "을")에게 아래 업무를 위탁하고, 을이 이를 수행함에 있어 필요한 사항을 정한다.

제2조 (업무 범위)
{lines}

제3조 (계약 금액)
총 {quote.total:,}원 ({vat_note})

제4조 (대금 지급)
갑은 을이 발행한 청구서의 지급 기한 내에 을의 계좌({user.bank_account or "별도 안내"})로 대금을 지급한다.

제5조 (검수 및 수정)
갑은 결과물 수령 후 7일 이내에 검수하며, 범위 내 수정은 2회까지 무상으로 한다.

제6조 (저작권)
결과물의 저작재산권은 대금 완납 시 갑에게 이전된다. 을은 포트폴리오 용도로 결과물을 사용할 수 있다.

제7조 (계약 해지)
일방이 본 계약을 위반하고 시정 요구 후 7일 이내에 시정하지 않으면 상대방은 계약을 해지할 수 있으며, 해지 시점까지 수행한 업무에 대한 대금은 정산한다.

제8조 (기타)
본 계약에 정하지 않은 사항은 상호 협의하여 정한다.
"""


@router.post("/{quote_id}/contract", response_model=ContractOut, status_code=201)
def to_contract(quote_id: int, user: CurrentUser, db: DB):
    quote = get_owned(db, Quote, quote_id, user)
    contract = Contract(
        user_id=user.id,
        client_id=quote.client_id,
        quote_id=quote.id,
        title=quote.title,
        body=contract_template(user, quote),
        amount=quote.total,
    )
    if quote.status in ("draft", "sent"):
        quote.status = "accepted"
    db.add(contract)
    db.commit()
    return contract


@router.post("/{quote_id}/invoice", response_model=InvoiceOut, status_code=201)
def to_invoice(quote_id: int, user: CurrentUser, db: DB):
    quote = get_owned(db, Quote, quote_id, user)
    today = date.today()
    invoice = Invoice(
        user_id=user.id,
        client_id=quote.client_id,
        quote_id=quote.id,
        number=next_number(db, Invoice, user.id, "INV", today),
        title=quote.title,
        amount=quote.total,
        issue_date=today,
        due_date=today + timedelta(days=14),
    )
    if quote.status in ("draft", "sent"):
        quote.status = "accepted"
    db.add(invoice)
    db.commit()
    return invoice
