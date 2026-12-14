from datetime import timedelta

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from .. import transitions
from ..config import FREE_SPLIT_LIMIT, today
from ..deps import DB, CurrentUser, get_owned
from ..models import Client, Contract, Invoice, Quote, QuoteItem, User
from ..numbering import next_number
from ..schemas import ContractOut, InvoiceOut, QuoteIn, QuoteOut, StatusIn, ToInvoiceIn

router = APIRouter(prefix="/api/quotes", tags=["quotes"])


def _apply(quote: Quote, body: QuoteIn) -> None:
    quote.client_id = body.client_id
    quote.title = body.title
    quote.issue_date = body.issue_date
    quote.valid_until = body.valid_until
    quote.tax_mode = body.tax_mode
    quote.notes = body.notes
    quote.items = [
        QuoteItem(position=i, **item.model_dump()) for i, item in enumerate(body.items)
    ]


def _convertible(quote: Quote) -> None:
    if quote.status == "rejected":
        raise HTTPException(status.HTTP_409_CONFLICT, "거절된 견적서로는 계약서·청구서를 만들 수 없습니다.")


@router.get("", response_model=list[QuoteOut])
def list_quotes(user: CurrentUser, db: DB):
    return db.scalars(
        select(Quote)
        .where(Quote.user_id == user.id)
        .options(selectinload(Quote.items), selectinload(Quote.client), selectinload(Quote.invoices))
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
    quote = get_owned(db, Quote, quote_id, user)
    transitions.check(transitions.QUOTE, quote.status, body.status)
    quote.status = body.status
    db.commit()
    return quote


@router.post("/{quote_id}/duplicate", response_model=QuoteOut, status_code=201)
def duplicate_quote(quote_id: int, user: CurrentUser, db: DB):
    src = get_owned(db, Quote, quote_id, user)
    d = today()
    copy = Quote(
        user_id=user.id,
        number=next_number(db, Quote, user.id, "Q", d),
        client_id=src.client_id,
        title=src.title,
        issue_date=d,
        valid_until=d + timedelta(days=14),
        tax_mode=src.tax_mode,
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
    quote = get_owned(db, Quote, quote_id, user)
    if quote.status == "accepted":
        raise HTTPException(status.HTTP_409_CONFLICT, "승인된 견적서는 삭제할 수 없습니다.")
    db.delete(quote)
    db.commit()


def _amount_clause(quote: Quote) -> str:
    if quote.tax_mode == "vat":
        return f"총 {quote.total:,}원 (공급가액 {quote.subtotal:,}원 + 부가세 {quote.vat:,}원)"
    if quote.tax_mode == "withholding":
        return (
            f"총 {quote.subtotal:,}원 (사업소득 원천징수 3.3% {quote.withholding:,}원은 갑이 공제 후 신고·납부하며, "
            f"을에게 실제 지급할 금액은 {quote.total:,}원으로 한다)"
        )
    return f"총 {quote.total:,}원"


def contract_template(user: User, quote: Quote) -> str:
    lines = "\n".join(
        f"  - {i.description}: {i.quantity} × {i.unit_price:,}원" for i in quote.items
    )
    provider = user.business_name or user.name
    client = quote.client.company or quote.client.name
    return f"""제1조 (목적)
본 계약은 의뢰인 {client}(이하 "갑")이 수급인 {provider}(이하 "을")에게 아래 업무를 위탁하고, 을이 이를 수행함에 있어 필요한 사항을 정한다.

제2조 (업무 범위)
{lines}

제3조 (계약 금액)
{_amount_clause(quote)}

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
    _convertible(quote)
    existing = db.scalar(
        select(Contract).where(Contract.quote_id == quote.id, Contract.status != "cancelled")
    )
    if existing:
        raise HTTPException(status.HTTP_409_CONFLICT, "이 견적서로 만든 계약서가 이미 있습니다.")
    contract = Contract(
        user_id=user.id,
        client_id=quote.client_id,
        quote_id=quote.id,
        title=quote.title,
        body=contract_template(user, quote),
        # 계약 금액은 세전 기준: 원천징수는 지급자가 떼는 것이지 계약가가 줄어드는 게 아니다
        amount=quote.subtotal if quote.tax_mode == "withholding" else quote.total,
    )
    if quote.status in ("draft", "sent"):
        quote.status = "accepted"
    db.add(contract)
    db.commit()
    return contract


@router.post("/{quote_id}/invoice", response_model=list[InvoiceOut], status_code=201)
def to_invoice(quote_id: int, user: CurrentUser, db: DB, body: ToInvoiceIn | None = None):
    """견적서 → 청구서. 분할(splits)을 주면 착수금·잔금처럼 여러 장을 만든다.

    이미 청구한 금액을 뺀 '남은 금액'만 청구하므로 이중 청구가 생기지 않는다.
    """
    quote = get_owned(db, Quote, quote_id, user)
    _convertible(quote)
    remaining = quote.total - quote.invoiced_amount
    if remaining <= 0:
        raise HTTPException(status.HTTP_409_CONFLICT, "이 견적서는 이미 전액 청구했습니다.")

    splits = (body.splits if body and body.splits else None) or []
    # 이미 발행한 회차도 센다 (나눠 만든 뒤 일부 삭제·재분할로 한도를 우회하지 못하게)
    installments = len(quote.invoices) + max(len(splits), 1)
    if installments > FREE_SPLIT_LIMIT and user.plan != "pro":
        raise HTTPException(
            status.HTTP_402_PAYMENT_REQUIRED,
            f"무료 플랜은 견적서 하나당 {FREE_SPLIT_LIMIT}회까지 나눠 청구할 수 있습니다. 프로로 업그레이드하세요.",
        )
    d = today()
    plan = (
        [(s.title, s.percent, s.due_in_days) for s in splits]
        if splits
        else [(quote.title, 100, 14)]
    )
    invoices, allocated = [], 0
    for idx, (title, percent, days) in enumerate(plan):
        last = idx == len(plan) - 1
        # 원 단위 절사, 반올림 차액은 마지막 회차에 몰아 합계를 정확히 맞춘다
        amount = remaining - allocated if last else remaining * percent // 100
        allocated += amount
        if amount <= 0:
            raise HTTPException(422, "분할 금액이 0원이 되는 회차가 있습니다.")
        inv = Invoice(
            user_id=user.id,
            client_id=quote.client_id,
            quote_id=quote.id,
            number=next_number(db, Invoice, user.id, "INV", d),
            title=title if splits else quote.title,
            amount=amount,
            issue_date=d,
            due_date=d + timedelta(days=days),
        )
        db.add(inv)
        db.flush()  # 다음 회차 번호 계산에 반영
        invoices.append(inv)
    if quote.status in ("draft", "sent"):
        quote.status = "accepted"
    db.commit()
    return invoices
