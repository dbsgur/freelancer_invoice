"""고객 공유 링크 (프로) — 로그인 없이 견적서를 보고 승인하거나, 계약서에 이름으로 서명한다.

주의: 여기서의 '서명'은 이름·시각·IP를 남기는 동의 기록이다. 전자서명법상 공인 수준의
전자서명이 필요하면 외부 전자계약 서비스(모두싸인 등)를 연동해야 한다.
"""
import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request, status
from sqlalchemy import select

from .. import transitions
from ..config import today
from ..deps import DB, ProUser, get_owned, CurrentUser
from ..models import Contract, Invoice, PaymentClaim, Quote, User
from ..schemas import ChangeRequestIn, ClaimIn, InvoiceOut, PublicInvoiceOut, ContractOut, Provider, PublicContractOut, PublicQuoteOut, QuoteOut, SignIn

router = APIRouter(tags=["sharing"])


def _token() -> str:
    return secrets.token_urlsafe(24)


def _ip(request: Request) -> str:
    # 프록시 뒤에 배포하면 X-Forwarded-For 를 신뢰하도록 uvicorn --proxy-headers 설정 필요
    return request.client.host if request.client else ""


def _provider(user: User) -> Provider:
    return Provider(
        name=user.business_name or user.name, business_number=user.business_number,
        phone=user.phone, email=user.email, bank_account=user.bank_account,
    )


# ---- 소유자: 링크 만들기·끊기 ----
@router.post("/api/quotes/{quote_id}/share", response_model=QuoteOut)
def share_quote(quote_id: int, user: ProUser, db: DB):
    quote = get_owned(db, Quote, quote_id, user)
    if quote.status == "rejected":
        raise HTTPException(status.HTTP_409_CONFLICT, "거절된 견적서는 공유할 수 없습니다.")
    quote.share_token = quote.share_token or _token()
    if quote.status == "draft":
        quote.status = "sent"
    quote.sent_at = quote.sent_at or datetime.now(timezone.utc)
    db.commit()
    return quote


@router.delete("/api/quotes/{quote_id}/share", response_model=QuoteOut)
def unshare_quote(quote_id: int, user: CurrentUser, db: DB):
    quote = get_owned(db, Quote, quote_id, user)
    quote.share_token = None
    db.commit()
    return quote


@router.post("/api/contracts/{contract_id}/share", response_model=ContractOut)
def share_contract(contract_id: int, user: ProUser, db: DB):
    contract = get_owned(db, Contract, contract_id, user)
    if contract.status == "cancelled":
        raise HTTPException(status.HTTP_409_CONFLICT, "해지된 계약서는 공유할 수 없습니다.")
    contract.share_token = contract.share_token or _token()
    contract.shared_at = contract.shared_at or datetime.now(timezone.utc)  # 을의 동의 시각
    if contract.status == "draft":
        contract.status = "sent"
    db.commit()
    return contract


@router.delete("/api/contracts/{contract_id}/share", response_model=ContractOut)
def unshare_contract(contract_id: int, user: CurrentUser, db: DB):
    contract = get_owned(db, Contract, contract_id, user)
    contract.share_token = None
    db.commit()
    return contract


# ---- 공개: 토큰만으로 접근 ----
def _by_token(db, model, token: str):
    obj = db.scalar(select(model).where(model.share_token == token)) if token else None
    # 공유 링크는 프로 기능: 소유자가 무료로 바뀌면 링크도 멈춘다 (다시 업그레이드하면 같은 링크가 살아남)
    if obj is None or db.get(User, obj.user_id).plan != "pro":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "링크가 만료되었거나 존재하지 않습니다.")
    return obj


def _same_version(obj, version: str) -> None:
    if obj.version != version:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "보고 계신 뒤로 문서 내용이 바뀌었습니다. 새로고침해서 바뀐 내용을 확인한 뒤 다시 진행해 주세요.",
        )


def _mask_ip(ip: str | None) -> str | None:
    """링크만 있으면 누구나 보는 화면이라 고객 IP는 일부만: 1.2.3.x / 2001:db8:1:…"""
    if not ip:
        return ip
    if "." in ip and ":" not in ip:
        return ".".join(ip.split(".")[:3]) + ".x"
    return ":".join(ip.split(":")[:3]) + ":…"


def _public_quote(q: Quote, db) -> PublicQuoteOut:
    return PublicQuoteOut(
        number=q.number, client=q.client, title=q.title, issue_date=q.issue_date, valid_until=q.valid_until,
        tax_mode=q.tax_mode, notes=q.notes, status=q.status,
        items=[{"description": i.description, "quantity": i.quantity, "unit_price": i.unit_price} for i in q.items],
        subtotal=q.subtotal, vat=q.vat, withholding=q.withholding, total=q.total,
        accepted_by=q.accepted_by, accepted_at=q.accepted_at, accepted_ip=_mask_ip(q.accepted_ip), accepted_version=q.accepted_version,
        change_requested_at=q.change_requested_at, version=q.version, provider=_provider(db.get(User, q.user_id)),
    )


def _public_contract(c: Contract, db) -> PublicContractOut:
    return PublicContractOut(
        client=c.client, title=c.title, body=c.body, amount=c.amount, start_date=c.start_date,
        end_date=c.end_date, status=c.status, signed_at=c.signed_at, signed_by=c.signed_by,
        signed_at_time=c.signed_at_time, signer_ip=_mask_ip(c.signer_ip), signed_version=c.signed_version,
        shared_at=c.shared_at, version=c.version,
        provider=_provider(db.get(User, c.user_id)),
    )


@router.post("/api/invoices/{invoice_id}/share", response_model=InvoiceOut)
def share_invoice(invoice_id: int, user: ProUser, db: DB):
    invoice = get_owned(db, Invoice, invoice_id, user)
    invoice.share_token = invoice.share_token or _token()
    invoice.shared_at = invoice.shared_at or datetime.now(timezone.utc)
    db.commit()
    return invoice


@router.delete("/api/invoices/{invoice_id}/share", response_model=InvoiceOut)
def unshare_invoice(invoice_id: int, user: CurrentUser, db: DB):
    invoice = get_owned(db, Invoice, invoice_id, user)
    invoice.share_token = None  # 이미 들어온 입금 신고는 남긴다
    db.commit()
    return invoice


def _public_invoice(i: Invoice, db) -> PublicInvoiceOut:
    return PublicInvoiceOut(
        number=i.number, client=i.client, title=i.title, amount=i.amount, paid_amount=i.paid_amount,
        balance=i.balance, issue_date=i.issue_date, due_date=i.due_date, status=i.status, tax_mode=i.tax_mode,
        memo=i.memo, provider=_provider(db.get(User, i.user_id)), pending_claim=i.pending_claim,
        last_dismissed=i.last_dismissed_claim,
    )


@router.get("/api/public/invoices/{token}", response_model=PublicInvoiceOut)
def public_invoice(token: str, db: DB):
    return _public_invoice(_by_token(db, Invoice, token), db)


@router.post("/api/public/invoices/{token}/claim", response_model=PublicInvoiceOut)
def public_claim(token: str, body: ClaimIn, request: Request, db: DB):
    """고객의 "입금했어요". 공급자가 통장에서 확인하기 전까지 미수금은 그대로다."""
    i = _by_token(db, Invoice, token)
    if i.balance <= 0:
        raise HTTPException(status.HTTP_409_CONFLICT, "이미 입금이 완료된 청구서입니다.")
    if i.pending_claim is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "확인을 기다리는 입금 알림이 이미 있어요. 공급자가 확인하면 반영됩니다.")
    if body.amount > i.balance:
        raise HTTPException(422, f"남은 금액({i.balance:,}원)보다 많이 입력할 수 없습니다.")
    if body.paid_on > today() or body.paid_on < i.issue_date:
        raise HTTPException(422, "입금한 날짜를 확인해 주세요.")
    i.claims.append(PaymentClaim(payer_name=body.payer_name, amount=body.amount, paid_on=body.paid_on, ip=_ip(request)))
    db.commit()
    db.refresh(i)
    return _public_invoice(i, db)


@router.get("/api/public/quotes/{token}", response_model=PublicQuoteOut)
def public_quote(token: str, db: DB):
    return _public_quote(_by_token(db, Quote, token), db)


@router.post("/api/public/quotes/{token}/accept", response_model=PublicQuoteOut)
def public_accept(token: str, body: SignIn, request: Request, db: DB):
    q = _by_token(db, Quote, token)
    if q.status == "accepted":
        raise HTTPException(status.HTTP_409_CONFLICT, "이미 승인된 견적서입니다.")
    if q.valid_until and q.valid_until < today():
        raise HTTPException(status.HTTP_409_CONFLICT, "유효기간이 지난 견적서입니다. 공급자에게 다시 요청하세요.")
    _same_version(q, body.version)
    transitions.check(transitions.QUOTE, q.status, "accepted")
    q.status = "accepted"
    q.accepted_by = body.name
    q.accepted_at = datetime.now(timezone.utc)
    q.accepted_ip = _ip(request)
    q.accepted_version = q.version
    db.commit()
    return _public_quote(q, db)


@router.post("/api/public/quotes/{token}/request-change", response_model=PublicQuoteOut)
def public_request_change(token: str, body: ChangeRequestIn, db: DB):
    """고객이 승인 대신 수정을 요청한다. 상태는 그대로 두고 대시보드에 알린다."""
    q = _by_token(db, Quote, token)
    if q.status not in ("draft", "sent"):
        raise HTTPException(status.HTTP_409_CONFLICT, "이미 처리된 견적서입니다.")
    q.change_request = body.message
    q.change_requested_by = body.name
    q.change_requested_at = datetime.now(timezone.utc)
    db.commit()
    return _public_quote(q, db)


@router.get("/api/public/contracts/{token}", response_model=PublicContractOut)
def public_contract(token: str, db: DB):
    return _public_contract(_by_token(db, Contract, token), db)


@router.post("/api/public/contracts/{token}/sign", response_model=PublicContractOut)
def public_sign(token: str, body: SignIn, request: Request, db: DB):
    c = _by_token(db, Contract, token)
    if c.status == "signed":
        raise HTTPException(status.HTTP_409_CONFLICT, "이미 서명된 계약서입니다.")
    _same_version(c, body.version)
    transitions.check(transitions.CONTRACT, c.status, "signed")
    c.status = "signed"
    c.signed_at = c.signed_at or today()
    c.signed_by = body.name
    c.signed_at_time = datetime.now(timezone.utc)
    c.signer_ip = _ip(request)
    c.signed_version = c.version
    db.commit()
    return _public_contract(c, db)
