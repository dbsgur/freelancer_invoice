import json
from datetime import date, datetime, timedelta, timezone
from urllib.parse import quote as urlquote

from fastapi import APIRouter, BackgroundTasks, HTTPException, Response, status
from sqlalchemy import select, update

from .. import mailer
from ..config import APP_URL, today
from ..contract_template import DEFAULT_TEMPLATE, PLACEHOLDERS, unknown_placeholders
from ..deps import DB, CurrentUser, ProUser
from ..models import (Client, Contract, Invoice, ItemPreset, Payment, PaymentClaim, Quote, QuoteItem,
                      RecurringInvoice, User)
from ..schemas import (ContractTemplateIn, ContractTemplateOut, ForgotIn, LoginIn, PasswordChangeIn, ProfileIn,
                       ResetIn, SignupIn, TokenOut, UserOut)
from ..security import (create_token, hash_password, new_reset_token, reset_token_hash, verify_password)

RESET_VALID_MINUTES = 30
RESET_RESEND_MINUTES = 5  # 이 안에 다시 요청하면 새 메일을 보내지 않는다 (남의 메일함 폭탄 방지)

# 없는 이메일도 같은 시간만큼 해시를 계산해, 응답 시간으로 가입 여부를 알 수 없게 한다.
_DUMMY_HASH = hash_password("timing-equalizer")

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/signup", response_model=TokenOut, status_code=201)
def signup(body: SignupIn, db: DB):
    email = body.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "이미 가입된 이메일입니다.")
    user = User(email=email, password_hash=hash_password(body.password), name=body.name)
    db.add(user)
    db.commit()
    return _token_for(user)


def _aware(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt  # SQLite는 시간대를 저장하지 않음 → UTC


def _token_for(user: User) -> TokenOut:
    return TokenOut(access_token=create_token(user.id, user.token_version or 0))


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, db: DB):
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    ok = verify_password(body.password, user.password_hash if user else _DUMMY_HASH)
    if not user or not ok:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "이메일 또는 비밀번호가 올바르지 않습니다.")
    return _token_for(user)


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser):
    return user


@router.put("/me", response_model=UserOut)
def update_me(body: ProfileIn, user: CurrentUser, db: DB):
    for k, v in body.model_dump(exclude_unset=True).items():
        if v is not None:  # null 은 '그대로'
            setattr(user, k, v)
    db.commit()
    return user


def _set_password(user: User, password: str) -> None:
    user.password_hash = hash_password(password)
    user.token_version = (user.token_version or 0) + 1  # 다른 기기의 로그인은 끊긴다
    user.reset_token_hash = user.reset_expires_at = None


@router.put("/me/password", response_model=TokenOut)
def change_password(body: PasswordChangeIn, user: CurrentUser, db: DB):
    """비밀번호 변경. 이 기기는 새 토큰으로 계속 로그인, 다른 기기는 로그아웃."""
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(422, "현재 비밀번호가 올바르지 않습니다.")
    _set_password(user, body.new_password)
    db.commit()
    return _token_for(user)


@router.post("/password/forgot", status_code=202)
def forgot_password(body: ForgotIn, background: BackgroundTasks, db: DB):
    """재설정 메일 요청. 가입 여부를 알 수 없게 항상 같은 응답."""
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    now = datetime.now(timezone.utc)
    if user is not None and user.reset_expires_at is not None:
        issued = _aware(user.reset_expires_at) - timedelta(minutes=RESET_VALID_MINUTES)
        if now - issued < timedelta(minutes=RESET_RESEND_MINUTES):
            return {"ok": True}  # 방금 보낸 메일을 쓰면 된다
    if user is not None:
        token, digest = new_reset_token()
        user.reset_token_hash = digest  # 새로 요청하면 이전 링크는 무효
        user.reset_expires_at = now + timedelta(minutes=RESET_VALID_MINUTES)
        db.commit()
        background.add_task(
            mailer.send, user.email, "[랜서노트] 비밀번호 재설정 안내",
            f"안녕하세요, {user.name}님.\n\n아래 링크에서 새 비밀번호를 정해 주세요. "
            f"링크는 {RESET_VALID_MINUTES}분 동안 한 번만 쓸 수 있습니다.\n\n"
            f"{APP_URL}/reset-password?token={token}\n\n"
            "직접 요청하지 않으셨다면 이 메일은 무시하셔도 됩니다. 비밀번호는 바뀌지 않습니다.",
        )
    return {"ok": True}


@router.post("/password/reset", response_model=TokenOut)
def reset_password(body: ResetIn, db: DB):
    digest = reset_token_hash(body.token)
    user = db.scalar(select(User).where(User.reset_token_hash == digest))
    expires = _aware(user.reset_expires_at) if user and user.reset_expires_at else None
    # 링크는 한 번만: 토큰을 먼저 원자적으로 지운다 — 동시에 두 번 눌러도 한 요청만 통과
    used = expires is not None and expires >= datetime.now(timezone.utc) and db.execute(
        update(User).where(User.id == user.id, User.reset_token_hash == digest)
        .values(reset_token_hash=None, reset_expires_at=None)).rowcount == 1
    if not used:
        db.rollback()
        raise HTTPException(400, "링크가 만료되었거나 이미 사용되었습니다. 비밀번호 재설정을 다시 요청해 주세요.")
    _set_password(user, body.password)
    db.commit()
    return _token_for(user)


_SECRET_COLUMNS = {"password_hash", "reset_token_hash", "reset_expires_at", "token_version", "share_pin_hash",
                   "share_pin_fails", "share_locked_until"}


def _row(obj) -> dict:
    return {c.name: getattr(obj, c.name) for c in obj.__table__.columns if c.name not in _SECRET_COLUMNS}


@router.get("/me/export")
def export_data(user: CurrentUser, db: DB):
    """내 데이터 전체 (JSON). 요금제와 무관하게 언제든 내려받을 수 있다."""
    def rows(model, *where):
        return [_row(o) for o in db.scalars(select(model).where(*where).order_by(model.id))]

    quote_ids = select(Quote.id).where(Quote.user_id == user.id)
    invoice_ids = select(Invoice.id).where(Invoice.user_id == user.id)
    data = {
        "exported_at": datetime.now(timezone.utc),
        "format": "lancernote-export-v1",
        "profile": _row(user),
        "clients": rows(Client, Client.user_id == user.id),
        "quotes": rows(Quote, Quote.user_id == user.id),
        "quote_items": rows(QuoteItem, QuoteItem.quote_id.in_(quote_ids)),
        "contracts": rows(Contract, Contract.user_id == user.id),
        "invoices": rows(Invoice, Invoice.user_id == user.id),
        "payments": rows(Payment, Payment.invoice_id.in_(invoice_ids)),
        "payment_claims": rows(PaymentClaim, PaymentClaim.invoice_id.in_(invoice_ids)),
        "recurring_invoices": rows(RecurringInvoice, RecurringInvoice.user_id == user.id),
        "item_presets": rows(ItemPreset, ItemPreset.user_id == user.id),
    }
    content = json.dumps(data, ensure_ascii=False, indent=2, default=lambda v: v.isoformat()
                         if isinstance(v, (date, datetime)) else str(v))
    filename = f"랜서노트_내보내기_{today():%Y%m%d}.json"
    return Response(content=content, media_type="application/json; charset=utf-8",
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{urlquote(filename)}"})


def _template_out(user) -> ContractTemplateOut:
    saved = bool(user.contract_template)
    return ContractTemplateOut(
        template=user.contract_template if saved else DEFAULT_TEMPLATE,
        is_custom=saved and user.plan == "pro", has_saved=saved,
        default=DEFAULT_TEMPLATE, placeholders=PLACEHOLDERS,
    )


@router.get("/me/contract-template", response_model=ContractTemplateOut)
def get_contract_template(user: CurrentUser):
    return _template_out(user)


@router.put("/me/contract-template", response_model=ContractTemplateOut)
def put_contract_template(body: ContractTemplateIn, user: ProUser, db: DB):
    if unknown := unknown_placeholders(body.template):
        raise HTTPException(422, "치환자 오타로 보여요: " + ", ".join(unknown) + " — 위 목록의 이름과 똑같이 써 주세요. 그대로 두면 계약서에 글자 그대로 찍힙니다.")
    user.contract_template = None if body.template.strip() == DEFAULT_TEMPLATE.strip() else body.template
    db.commit()
    return _template_out(user)


@router.delete("/me/contract-template", response_model=ContractTemplateOut)
def reset_contract_template(user: CurrentUser, db: DB):
    user.contract_template = None
    db.commit()
    return _template_out(user)
