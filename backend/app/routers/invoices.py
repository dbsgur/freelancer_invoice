from datetime import date, datetime, timezone

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from ..config import today
from ..deps import DB, CurrentUser, get_owned
from ..models import Client, Contract, Invoice, Payment, Quote, RecurringInvoice
from ..numbering import next_number
from ..schemas import DismissIn, InvoiceIn, InvoiceOut, PaymentIn, TaxInvoiceIn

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


def close_stale_claims(invoice: Invoice) -> None:
    """남은 금액보다 큰 '입금했어요'는 더 이상 확인할 수 없다 → 자동 정리 (입금 안내·새 알림을 막지 않게)."""
    for c in invoice.claims:
        if c.status == "pending" and c.amount > invoice.balance:
            c.status, c.resolved_at = "closed", datetime.now(timezone.utc)
            c.note = "직접 기록한 입금·금액 변경과 겹쳐 정리됨"


def record_payment(invoice: Invoice, amount: int, paid_at: date, method: str = "계좌이체", memo: str = "",
                   manual: bool = True) -> None:
    """입금 기록 공통 검증 — 직접 입력과 고객 입금 신고 확인이 같이 쓴다."""
    if paid_at > today():
        raise HTTPException(422, "아직 오지 않은 날짜로 입금을 기록할 수 없습니다.")
    if paid_at < invoice.issue_date:
        raise HTTPException(422, f"청구서 발행일({invoice.issue_date:%Y. %m. %d.}) 이전 날짜로 입금을 기록할 수 없습니다.")
    if amount > invoice.balance:
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"남은 금액({invoice.balance:,}원)보다 많이 입력할 수 없습니다."
        )
    if manual:
        # 같은 금액의 고객 신고가 기다리고 있으면 같은 입금으로 본다 — 확인을 또 눌러 두 번 잡히지 않게
        same = next((c for c in invoice.claims if c.status == "pending" and c.amount == amount), None)
        if same is not None:
            same.status, same.resolved_at, same.note = "confirmed", datetime.now(timezone.utc), "직접 기록한 입금과 연결됨"
            memo = memo or f"고객 신고 · 입금자 {same.payer_name}"
    invoice.payments.append(Payment(amount=amount, paid_at=paid_at, method=method, memo=memo))
    close_stale_claims(invoice)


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
    # 견적서에서 만든 청구서의 연결을 끊으면 견적서를 다시 청구할 수 있게 되므로 막는다 (이중 청구)
    if invoice.quote_id is not None and body.quote_id != invoice.quote_id:
        raise HTTPException(status.HTTP_409_CONFLICT, "견적서에서 만든 청구서는 연결된 견적서를 바꿀 수 없습니다.")
    _validate(db, body, user, self_id=invoice.id)
    if body.amount < invoice.paid_amount:
        raise HTTPException(status.HTTP_409_CONFLICT, "청구 금액이 이미 받은 금액보다 작을 수 없습니다.")
    if invoice.payments and body.issue_date > min(p.paid_at for p in invoice.payments):
        raise HTTPException(422, "발행일을 첫 입금일보다 뒤로 옮길 수 없습니다.")
    if body.tax_mode != "vat":
        invoice.tax_invoice_issued_on = None  # 세금계산서는 부가세 청구서에만
    year_changed = body.issue_date.year != invoice.issue_date.year
    for k, v in body.model_dump().items():
        setattr(invoice, k, v)
    if year_changed:  # 번호의 연도와 발행일 연도를 맞춘다
        invoice.number = next_number(db, Invoice, user.id, "INV", body.issue_date)
    close_stale_claims(invoice)  # 금액을 줄였으면 더 큰 신고는 확인할 수 없다
    db.commit()
    return invoice


@router.delete("/{invoice_id}", status_code=204)
def delete_invoice(invoice_id: int, user: CurrentUser, db: DB):
    invoice = get_owned(db, Invoice, invoice_id, user)
    if invoice.recurring_id and invoice.period:
        # 정기 청구 회차를 지우면 그 달은 건너뛴 것으로 — 대시보드에 다시 '만들 차례'로 뜨지 않게
        rule = db.get(RecurringInvoice, invoice.recurring_id)
        if rule is not None:
            rule.skipped = ",".join(sorted(set(filter(None, (rule.skipped or "").split(","))) | {invoice.period}))
    db.delete(invoice)
    db.commit()


@router.post("/{invoice_id}/payments", response_model=InvoiceOut, status_code=201)
def add_payment(invoice_id: int, body: PaymentIn, user: CurrentUser, db: DB):
    invoice = get_owned(db, Invoice, invoice_id, user)
    record_payment(invoice, body.amount, body.paid_at, body.method, body.memo)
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
    invoice = get_owned(db, Invoice, invoice_id, user)
    invoice.reminded_at = datetime.now(timezone.utc)
    db.commit()
    return invoice


@router.patch("/{invoice_id}/tax-invoice", response_model=InvoiceOut)
def set_tax_invoice(invoice_id: int, body: TaxInvoiceIn, user: CurrentUser, db: DB):
    """세금계산서 발행 체크 (홈택스에서 발행한 뒤 기록용)."""
    invoice = get_owned(db, Invoice, invoice_id, user)
    if body.issued_on is not None:
        if invoice.tax_mode != "vat":
            raise HTTPException(422, "세금계산서는 부가세 청구서에만 기록할 수 있습니다.")
        if body.issued_on > today():
            raise HTTPException(422, "아직 오지 않은 날짜로 기록할 수 없습니다.")
        if body.issued_on < invoice.issue_date:
            raise HTTPException(422, "세금계산서 발행일은 청구서 발행일 이후여야 합니다.")
    invoice.tax_invoice_issued_on = body.issued_on
    db.commit()
    return invoice


@router.post("/{invoice_id}/claims/{claim_id}/confirm", response_model=InvoiceOut)
def confirm_claim(invoice_id: int, claim_id: int, user: CurrentUser, db: DB):
    """고객이 보낸 "입금했어요"를 통장에서 확인했으면 그대로 입금 기록으로."""
    invoice = get_owned(db, Invoice, invoice_id, user)
    claim = _claim(invoice, claim_id)
    record_payment(invoice, claim.amount, claim.paid_on, "계좌이체", f"고객 신고 · 입금자 {claim.payer_name}", manual=False)
    claim.status, claim.resolved_at, claim.note = "confirmed", datetime.now(timezone.utc), None
    db.commit()
    db.refresh(invoice)
    return invoice


@router.post("/{invoice_id}/claims/{claim_id}/dismiss", response_model=InvoiceOut)
def dismiss_claim(invoice_id: int, claim_id: int, user: CurrentUser, db: DB, body: DismissIn | None = None):
    invoice = get_owned(db, Invoice, invoice_id, user)
    claim = _claim(invoice, claim_id)
    claim.status, claim.resolved_at = "dismissed", datetime.now(timezone.utc)
    claim.note = (body.reason.strip() if body else "") or None
    db.commit()
    db.refresh(invoice)
    return invoice


def _claim(invoice: Invoice, claim_id: int):
    claim = next((c for c in invoice.claims if c.id == claim_id), None)
    if claim is None:
        raise HTTPException(404, "입금 신고를 찾을 수 없습니다.")
    if claim.status != "pending":
        raise HTTPException(status.HTTP_409_CONFLICT, "이미 처리한 입금 신고입니다.")
    return claim
