"""고객 공유 링크 (프로) — 로그인 없이 견적서를 보고 승인하거나, 계약서에 이름으로 서명한다.

주의: 여기서의 '서명'은 이름·시각·IP를 남기는 동의 기록이다. 전자서명법상 공인 수준의
전자서명이 필요하면 외부 전자계약 서비스(모두싸인 등)를 연동해야 한다.
"""
import json
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, status
from sqlalchemy import func, or_, select, update

from .. import mailer, transitions
from ..config import APP_URL, today
from ..deps import DB, ProUser, get_owned, CurrentUser
from ..format import won
from ..models import Contract, Invoice, PaymentClaim, Quote, User
from ..schemas import (ChangeRequestIn, ClaimIn, ContractOut, InvoiceOut, Provider, PublicContractOut,
                       PublicInvoiceOut, PublicQuoteOut, QuoteOut, ShareSettingsIn, SignIn)
from ..security import hash_pin, verify_pin

PIN_MAX_FAILS = 5  # 연속으로 이만큼 틀리면
PIN_LOCK_MINUTES = 15  # 이만큼 잠근다
CHANGE_MAIL_EVERY_MINUTES = 10  # 수정 요청 알림 메일은 이 간격보다 자주 보내지 않는다 (링크만 있으면 누구나 보낼 수 있으므로)

router = APIRouter(tags=["sharing"])


def _token() -> str:
    return secrets.token_urlsafe(24)


def _ip(request: Request) -> str:
    # 프록시 뒤에 배포하면 X-Forwarded-For 를 신뢰하도록 uvicorn --proxy-headers 설정 필요
    return request.client.host if request.client else ""


def _new_link(obj) -> None:
    """링크를 새로 만들 때: 이미 지난 만료일은 지운다 (끊었다 다시 만든 링크가 바로 막히지 않게)."""
    if obj.share_token is None:
        obj.share_token = _token()
        if obj.share_expired:
            obj.share_expires_on = None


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
    _new_link(quote)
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
    _amendment_signable(contract)
    _new_link(contract)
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


# ---- 소유자: 만료일 · 비밀번호 ----
_MODELS = {"quotes": Quote, "contracts": Contract, "invoices": Invoice}
_OUTS = {"quotes": QuoteOut, "contracts": ContractOut, "invoices": InvoiceOut}


def _share_settings(kind: str):
    def endpoint(doc_id: int, body: ShareSettingsIn, user: ProUser, db: DB):
        obj = get_owned(db, _MODELS[kind], doc_id, user)
        # 바꿀 때만 검사 — 이미 지난 만료일을 그대로 둔 채 비밀번호만 바꾸는 건 된다
        if body.expires_on != obj.share_expires_on and body.expires_on is not None and body.expires_on < today():
            raise HTTPException(422, "만료일은 오늘 이후로 정해 주세요.")
        obj.share_expires_on = body.expires_on
        if body.pin:
            obj.share_pin_hash = hash_pin(body.pin)
        elif body.clear_pin:
            obj.share_pin_hash = None
        if body.pin or body.clear_pin:  # 비밀번호를 새로 정하면 잠금도 풀린다
            obj.share_pin_fails, obj.share_locked_until = 0, None
        db.commit()
        return obj
    return endpoint


for _kind in _MODELS:
    router.add_api_route(f"/api/{_kind}/{{doc_id}}/share/settings", _share_settings(_kind), methods=["PUT"],
                         response_model=_OUTS[_kind], name=f"share_settings_{_kind}")


# ---- 공개: 토큰만으로 접근 ----
def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)  # SQLite는 시간대를 저장하지 않음


def _by_token(db, model, token: str, request: Request):
    obj = db.scalar(select(model).where(model.share_token == token)) if token else None
    # 공유 링크는 프로 기능: 소유자가 무료로 바뀌면 링크도 멈춘다 (다시 업그레이드하면 같은 링크가 살아남)
    if obj is None or db.get(User, obj.user_id).plan != "pro":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "링크가 만료되었거나 존재하지 않습니다.")
    if obj.share_expired:
        raise HTTPException(status.HTTP_410_GONE, "링크 사용 기간이 지났습니다. 보내신 분께 새 링크를 요청해 주세요.")
    if obj.share_pin_hash:
        _check_pin(db, obj, request.headers.get("X-Share-Pin", ""))
    return obj


def _locked(until: datetime, now: datetime) -> HTTPException:
    left = max(1, int((_aware(until) - now).total_seconds() // 60) + 1)
    return HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                         f"비밀번호를 여러 번 틀려 잠겼습니다. {left}분 뒤에 다시 시도해 주세요.")


# 조건부 UPDATE는 메모리 객체와 맞추지 않고(SQLite가 돌려주는 시간대 없는 값과 비교하다 TypeError) 대신 다시 읽게 한다
_NO_SYNC = {"synchronize_session": False}
_PIN_STATE = ["share_pin_fails", "share_locked_until"]


def _check_pin(db, obj, pin: str) -> None:
    """비밀번호가 걸린 링크. 401은 로그인 만료로 처리되므로 403으로 알린다.

    시도 횟수는 비밀번호를 확인하기 *전에* DB에서 원자적으로 올린다 — 요청이 동시에 몰려와도
    잠기기 전까지 확인되는 비밀번호는 최대 PIN_MAX_FAILS개다.
    """
    model, now = type(obj), datetime.now(timezone.utc)
    row = model.id == obj.id
    if obj.share_locked_until:
        if _aware(obj.share_locked_until) > now:
            raise _locked(obj.share_locked_until, now)
        # 잠금이 풀린 뒤 첫 요청: 횟수를 처음부터. '지금도 지난 잠금'일 때만 지운다 —
        # 늦게 도착한 요청이 그사이 새로 걸린 잠금과 쌓인 횟수를 지우지 않게
        db.execute(update(model).where(row, model.share_locked_until <= now)
                   .values(share_pin_fails=0, share_locked_until=None), execution_options=_NO_SYNC)
        db.commit()
        db.expire(obj, _PIN_STATE)
    if not pin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "비밀번호가 걸린 문서입니다. 받으신 비밀번호를 입력해 주세요.")
    tries = db.execute(update(model).where(row)
                       .values(share_pin_fails=func.coalesce(model.share_pin_fails, 0) + 1)
                       .returning(model.share_pin_fails)).scalar_one()
    db.commit()
    until = now + timedelta(minutes=PIN_LOCK_MINUTES)
    if tries > PIN_MAX_FAILS:  # 다른 요청이 마지막 기회를 썼다
        db.execute(update(model).where(row, or_(model.share_locked_until.is_(None), model.share_locked_until <= now))
                   .values(share_locked_until=until), execution_options=_NO_SYNC)
        db.commit()
        db.expire(obj, _PIN_STATE)
        raise _locked(until, now)
    if verify_pin(pin, obj.share_pin_hash):
        db.execute(update(model).where(row).values(share_pin_fails=0))
        db.commit()
        return
    if tries == PIN_MAX_FAILS:
        db.execute(update(model).where(row).values(share_locked_until=until))
        db.commit()
    raise HTTPException(status.HTTP_403_FORBIDDEN,
                        f"비밀번호가 맞지 않습니다. ({PIN_MAX_FAILS}번 틀리면 {PIN_LOCK_MINUTES}분 동안 잠겨요)")


def _amendment_signable(c: Contract) -> None:
    """변경 계약서는 원계약이 서명된 상태일 때만 서명받는다 (해지된 계약의 변경은 의미가 없다)."""
    if c.parent_id is not None and (c.parent is None or c.parent.status != "signed"):
        raise HTTPException(status.HTTP_409_CONFLICT, "원계약이 해지되었거나 없어서 이 변경 계약서는 진행할 수 없습니다.")


def _notify(background: BackgroundTasks, db, doc, subject: str, lines: list[str], path: str) -> None:
    """고객 반응을 공급자에게 메일로 (설정에서 끌 수 있음)."""
    owner = db.get(User, doc.user_id)
    if owner is None or not owner.wants_mail:
        return
    body = "\n".join([f"안녕하세요, {owner.name}님.", "", *lines, "", f"바로 가기: {APP_URL}{path}", "",
                      "— 랜서노트 (알림 메일은 설정 > 알림에서 끌 수 있어요)"])
    background.add_task(mailer.send, owner.email, f"[랜서노트] {subject}", body)


def _who(doc) -> str:
    return doc.client.company or doc.client.name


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
        changes=q.changes,
    )


def _public_contract(c: Contract, db) -> PublicContractOut:
    return PublicContractOut(
        client=c.client, title=c.title, body=c.body, amount=c.amount, start_date=c.start_date,
        end_date=c.end_date, status=c.status, signed_at=c.signed_at, signed_by=c.signed_by,
        signed_at_time=c.signed_at_time, signer_ip=_mask_ip(c.signer_ip), signed_version=c.signed_version,
        shared_at=c.shared_at, version=c.version,
        provider=_provider(db.get(User, c.user_id)),
        parent_title=c.parent.title if c.parent else None,
        parent_signed_at=c.parent.signed_at if c.parent else None,
    )


@router.post("/api/invoices/{invoice_id}/share", response_model=InvoiceOut)
def share_invoice(invoice_id: int, user: ProUser, db: DB):
    invoice = get_owned(db, Invoice, invoice_id, user)
    if invoice.is_cancelled:
        raise HTTPException(status.HTTP_409_CONFLICT, "취소된 청구서는 공유할 수 없습니다.")
    _new_link(invoice)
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
        last_dismissed=i.last_dismissed_claim, cancel_reason=i.cancel_reason if i.is_cancelled else None,
    )


@router.get("/api/public/invoices/{token}", response_model=PublicInvoiceOut)
def public_invoice(token: str, request: Request, db: DB):
    return _public_invoice(_by_token(db, Invoice, token, request), db)


@router.post("/api/public/invoices/{token}/claim", response_model=PublicInvoiceOut)
def public_claim(token: str, body: ClaimIn, request: Request, background: BackgroundTasks, db: DB):
    """고객의 "입금했어요". 공급자가 통장에서 확인하기 전까지 미수금은 그대로다."""
    i = _by_token(db, Invoice, token, request)
    if i.is_cancelled:
        raise HTTPException(status.HTTP_409_CONFLICT, "취소된 청구서입니다. 보내신 분께 확인해 주세요.")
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
    _notify(background, db, i, f"{_who(i)}에서 입금했다고 알려왔어요 — {i.title}",
            [f"'{i.title}' ({i.number}) 청구서에 고객이 \"입금했어요\"를 눌렀습니다.",
             f"입금자 {body.payer_name} · {won(body.amount)} · {body.paid_on:%Y. %m. %d.} 입금",
             "통장에서 확인한 뒤 청구서 화면에서 '확인하고 기록'을 눌러 주세요."], f"/invoices/{i.id}")
    return _public_invoice(i, db)


@router.get("/api/public/quotes/{token}", response_model=PublicQuoteOut)
def public_quote(token: str, request: Request, db: DB):
    return _public_quote(_by_token(db, Quote, token, request), db)


@router.post("/api/public/quotes/{token}/accept", response_model=PublicQuoteOut)
def public_accept(token: str, body: SignIn, request: Request, background: BackgroundTasks, db: DB):
    q = _by_token(db, Quote, token, request)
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
    _notify(background, db, q, f"{_who(q)}에서 견적서를 승인했어요 — {q.title}",
            [f"{body.name}님이 '{q.title}' ({q.number}, {won(q.total)}) 견적서를 승인했습니다.",
             "계약서나 청구서를 만들어 다음 단계로 넘어가세요."], f"/quotes/{q.id}")
    return _public_quote(q, db)


@router.post("/api/public/quotes/{token}/request-change", response_model=PublicQuoteOut)
def public_request_change(token: str, body: ChangeRequestIn, request: Request, background: BackgroundTasks, db: DB):
    """고객이 승인 대신 수정을 요청한다. 상태는 그대로 두고 대시보드에 알린다."""
    q = _by_token(db, Quote, token, request)
    if q.status not in ("draft", "sent"):
        raise HTTPException(status.HTTP_409_CONFLICT, "이미 처리된 견적서입니다.")
    now = datetime.now(timezone.utc)
    # 마지막으로 '메일을 보낸' 때 기준 — 요청 시각 기준이면 계속 이어지는 요청에 메일이 영영 안 간다
    prev = q.change_mailed_at
    mail = prev is None or now - _aware(prev) >= timedelta(minutes=CHANGE_MAIL_EVERY_MINUTES)
    if mail:
        q.change_mailed_at = now
    q.change_request = body.message
    q.change_requested_by = body.name
    q.change_requested_at = now
    # 고객이 지금 보고 있는 내용 — 고쳐 저장한 뒤 "무엇이 바뀌었는지"의 기준
    q.change_snapshot = json.dumps({**q.snapshot(), "requested_at": now.isoformat(), "requested_by": body.name,
                                    "message": body.message}, ensure_ascii=False)
    db.commit()
    if mail:  # 같은 견적에 연달아 오면 저장만 하고 메일은 한 번 (대시보드·견적서 화면에는 최신 요청이 보인다)
        _notify(background, db, q, f"{_who(q)}에서 견적 수정을 요청했어요 — {q.title}",
                [f"{body.name}님이 '{q.title}' ({q.number}) 견적서에 수정을 요청했습니다.", "", body.message, "",
                 "견적서를 고쳐 저장하면 같은 링크에서 바뀐 부분이 표시됩니다."], f"/quotes/{q.id}")
    return _public_quote(q, db)


@router.get("/api/public/contracts/{token}", response_model=PublicContractOut)
def public_contract(token: str, request: Request, db: DB):
    return _public_contract(_by_token(db, Contract, token, request), db)


@router.post("/api/public/contracts/{token}/sign", response_model=PublicContractOut)
def public_sign(token: str, body: SignIn, request: Request, background: BackgroundTasks, db: DB):
    c = _by_token(db, Contract, token, request)
    if c.status == "signed":
        raise HTTPException(status.HTTP_409_CONFLICT, "이미 서명된 계약서입니다.")
    _same_version(c, body.version)
    _amendment_signable(c)
    transitions.check(transitions.CONTRACT, c.status, "signed")
    c.status = "signed"
    c.signed_at = c.signed_at or today()
    c.signed_by = body.name
    c.signed_at_time = datetime.now(timezone.utc)
    c.signer_ip = _ip(request)
    c.signed_version = c.version
    db.commit()
    _notify(background, db, c, f"{_who(c)}에서 계약서에 서명했어요 — {c.title}",
            [f"{body.name}님이 '{c.title}' 계약서({won(c.amount)})에 서명했습니다.",
             "서명된 계약서는 수정·삭제가 잠깁니다. 착수금 청구서를 보내 보세요."], f"/contracts/{c.id}")
    return _public_contract(c, db)
