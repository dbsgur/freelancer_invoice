from datetime import date, datetime, timezone
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from .config import MAX_AMOUNT

Amount = Annotated[int, Field(ge=0, le=MAX_AMOUNT)]
PositiveAmount = Annotated[int, Field(gt=0, le=MAX_AMOUNT)]


def _check_order(start: date | None, end: date | None, msg: str) -> None:
    if start and end and end < start:
        raise ValueError(msg)


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- auth / user ---
class SignupIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    name: str = Field(min_length=1, max_length=100)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(ORM):
    id: int
    email: str
    name: str
    business_name: str
    business_number: str
    phone: str
    bank_account: str
    plan: str
    notify_email: bool = True

    @field_validator("notify_email", mode="before")
    @classmethod
    def _default_on(cls, v):
        return v is not False  # NULL(예전 계정) = 켜짐


class ProfileIn(BaseModel):
    """보낸 항목만 바꾼다 (알림 켜기/끄기처럼 한 항목만 보내도 나머지는 그대로)."""
    name: str | None = Field(None, min_length=1, max_length=100)
    business_name: str | None = None
    business_number: str | None = None
    phone: str | None = None
    bank_account: str | None = None
    notify_email: bool | None = None


Password = Annotated[str, Field(min_length=8, max_length=128)]


class PasswordChangeIn(BaseModel):
    current_password: str = Field(max_length=128)
    new_password: Password


class ForgotIn(BaseModel):
    email: EmailStr


class ResetIn(BaseModel):
    token: str = Field(min_length=16, max_length=200)
    password: Password


# --- clients ---
class ClientIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    company: str = ""
    email: str = ""
    phone: str = ""
    business_number: str | None = ""
    memo: str = ""


class ClientOut(ORM, ClientIn):
    id: int


class ShareOut(BaseModel):
    """공유 링크 보안 설정 (소유자에게만)."""
    share_expires_on: date | None = None
    share_has_pin: bool = False
    share_locked_until: datetime | None = None  # 지금 잠겨 있을 때만

    @field_validator("share_locked_until", mode="before")
    @classmethod
    def _active_only(cls, v):
        if v is None:
            return None
        aware = v if v.tzinfo else v.replace(tzinfo=timezone.utc)  # SQLite는 시간대를 저장하지 않음
        return v if aware > datetime.now(timezone.utc) else None


class ShareSettingsIn(BaseModel):
    expires_on: date | None = None  # 이 날까지 열림 (없으면 무기한)
    pin: str | None = Field(default=None, pattern=r"^[0-9A-Za-z]{4,12}$")  # 새 비밀번호
    clear_pin: bool = False


class ClientBrief(ORM):
    id: int
    name: str
    company: str
    business_number: str | None = None


# --- quotes ---
QuoteStatus = Literal["draft", "sent", "accepted", "rejected"]


class QuoteItemIn(BaseModel):
    description: str = Field(min_length=1, max_length=300)
    quantity: int = Field(ge=1, le=100_000)
    unit_price: int = Field(ge=0, le=MAX_AMOUNT)


class QuoteItemOut(ORM, QuoteItemIn):
    id: int


class QuoteIn(BaseModel):
    client_id: int
    title: str = Field(min_length=1, max_length=200)
    issue_date: date
    valid_until: date | None = None
    tax_mode: Literal["vat", "withholding", "none"] = "vat"
    notes: str = ""
    items: list[QuoteItemIn] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def _dates(self):
        _check_order(self.issue_date, self.valid_until, "유효기간은 발행일 이후여야 합니다.")
        from .tax import compute

        subtotal = sum(i.quantity * i.unit_price for i in self.items)
        if max(subtotal, compute(subtotal, self.tax_mode)["total"]) > MAX_AMOUNT:
            raise ValueError("견적 합계가 너무 큽니다 (최대 1조 원).")
        return self


class ItemChange(BaseModel):
    change: Literal["added", "removed", "changed", "same"]
    description: str
    before: QuoteItemIn | None = None
    after: QuoteItemIn | None = None


class FieldChange(BaseModel):
    label: str
    before: str
    after: str


class QuoteChanges(BaseModel):
    """고객이 수정을 요청할 때 본 내용 → 지금 내용."""
    requested_at: datetime | None = None
    requested_by: str | None = None
    message: str | None = None
    items: list[ItemChange]
    fields: list[FieldChange]
    total_before: int
    total_after: int


class QuoteOut(ShareOut, ORM):
    id: int
    number: str
    client: ClientBrief
    title: str
    issue_date: date
    valid_until: date | None
    tax_mode: str
    notes: str
    status: str
    items: list[QuoteItemOut]
    subtotal: int
    vat: int
    withholding: int
    total: int
    invoiced_amount: int = 0
    invoice_count: int = 0
    share_token: str | None = None
    accepted_by: str | None = None
    accepted_at: datetime | None = None
    accepted_ip: str | None = None
    accepted_version: str | None = None
    change_request: str | None = None
    change_requested_by: str | None = None
    change_requested_at: datetime | None = None
    sent_at: datetime | None = None
    followed_up_at: datetime | None = None
    version: str = ""
    changes: QuoteChanges | None = None


class StatusIn(BaseModel):
    status: str


# --- contracts ---
ContractStatus = Literal["draft", "sent", "signed", "cancelled"]


class ContractIn(BaseModel):
    client_id: int
    quote_id: int | None = None
    title: str = Field(min_length=1, max_length=200)
    body: str = ""
    amount: Amount
    start_date: date | None = None
    end_date: date | None = None

    @model_validator(mode="after")
    def _dates(self):
        _check_order(self.start_date, self.end_date, "종료일은 시작일 이후여야 합니다.")
        return self


class ContractBrief(ORM):
    id: int
    title: str
    status: str
    amount: int
    signed_at: date | None


class ContractOut(ShareOut, ORM):
    id: int
    client: ClientBrief
    quote_id: int | None
    title: str
    body: str
    amount: int
    start_date: date | None
    end_date: date | None
    status: str
    signed_at: date | None
    share_token: str | None = None
    signed_by: str | None = None
    signed_at_time: datetime | None = None
    signer_ip: str | None = None
    signed_version: str | None = None
    shared_at: datetime | None = None
    version: str = ""
    parent_id: int | None = None
    parent: ContractBrief | None = None
    amendments: list[ContractBrief] = []


# --- invoices / payments ---
class InvoiceIn(BaseModel):
    client_id: int
    quote_id: int | None = None
    contract_id: int | None = None
    title: str = Field(min_length=1, max_length=200)
    amount: PositiveAmount
    issue_date: date
    due_date: date
    memo: str = ""
    tax_mode: Literal["vat", "withholding", "none"] | None = "vat"

    @model_validator(mode="after")
    def _dates(self):
        _check_order(self.issue_date, self.due_date, "지급 기한은 발행일 이후여야 합니다.")
        return self


class PaymentIn(BaseModel):
    amount: PositiveAmount
    paid_at: date
    method: str = "계좌이체"
    memo: str = ""


class PaymentOut(ORM):
    id: int
    amount: int  # 환불은 음수
    paid_at: date
    method: str
    memo: str
    kind: str = "payment"

    @field_validator("kind", mode="before")
    @classmethod
    def _kind(cls, v):
        return v or "payment"


class RefundIn(BaseModel):
    """부분 환불: 돌려준 만큼 청구 금액도 줄인다 (감액). 전액은 '청구 취소'로."""
    amount: PositiveAmount
    refunded_on: date
    memo: str = Field(default="", max_length=300)


class CancelIn(BaseModel):
    reason: str = Field(default="", max_length=200)
    # 이미 받은 돈이 있으면 돌려준 날짜 — 받은 금액 전부를 환불로 기록하고 취소한다
    refunded_on: date | None = None


class PaymentClaimOut(ORM):
    id: int
    payer_name: str
    amount: int
    paid_on: date
    status: str
    note: str | None = None
    created_at: datetime
    resolved_at: datetime | None = None


class InvoiceOut(ShareOut, ORM):
    id: int
    number: str
    client: ClientBrief
    quote_id: int | None
    contract_id: int | None
    title: str
    amount: int
    issue_date: date
    due_date: date
    memo: str
    status: str
    paid_amount: int
    balance: int
    payments: list[PaymentOut]
    tax_mode: str | None = None
    reminded_at: datetime | None = None
    recurring_id: int | None = None
    period: str | None = None
    share_token: str | None = None
    shared_at: datetime | None = None
    tax_invoice_issued_on: date | None = None
    pending_claim: PaymentClaimOut | None = None
    is_installment: bool = False
    cancelled_at: datetime | None = None
    cancel_reason: str | None = None
    refunded_amount: int = 0
    tax_invoice_amount: int | None = None
    tax_invoice_issued_amount: int | None = None
    tax_invoice_amended_on: date | None = None
    needs_tax_amend: bool = False


class InvoiceSplit(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    percent: int = Field(gt=0, le=100)
    due_in_days: int = Field(ge=0, le=365)


class ToInvoiceIn(BaseModel):
    """견적서 → 청구서. splits가 없으면 남은 금액 전액 1건."""
    splits: list[InvoiceSplit] | None = Field(default=None, min_length=1, max_length=12)

    @model_validator(mode="after")
    def _sum(self):
        if self.splits and sum(s.percent for s in self.splits) != 100:
            raise ValueError("분할 비율의 합은 100%여야 합니다.")
        return self


# --- dashboard ---
class MonthlyPoint(BaseModel):
    month: str  # YYYY-MM
    received: int


class DashboardOut(BaseModel):
    outstanding: int
    overdue_amount: int
    overdue_count: int
    received_this_month: int
    open_quotes: int
    open_quotes_amount: int
    monthly: list[MonthlyPoint]
    upcoming: list[InvoiceOut]


# --- presets (자주 쓰는 품목) ---
class PresetIn(BaseModel):
    description: str = Field(min_length=1, max_length=300)
    unit_price: Amount = 0


class PresetOut(ORM, PresetIn):
    id: int


# --- client summary ---
class ClientSummaryOut(BaseModel):
    client: ClientOut
    quotes: list[QuoteOut]
    contracts: list[ContractOut]
    invoices: list[InvoiceOut]
    invoiced: int
    received: int
    outstanding: int
    avg_days_to_pay: float | None  # 청구서 발행일 → 완납일 평균
    avg_days_late: float | None  # 지급 기한 → 완납일 평균 (음수면 일찍 냄)


# --- reminders ---
class ReminderOut(BaseModel):
    invoice: InvoiceOut
    kind: Literal["overdue", "due_today", "due_soon"]
    days: int  # overdue: 지난 일수, due_soon: 남은 일수
    email: str
    subject: str
    body: str


# --- contract template ---
class ContractTemplateIn(BaseModel):
    template: str = Field(min_length=1, max_length=20_000)


class ContractTemplateOut(BaseModel):
    template: str
    is_custom: bool  # 실제로 적용 중인지 (프로 + 저장된 조항)
    has_saved: bool  # 저장된 조항이 있는지 (프로 해지로 적용 안 될 수 있음)
    default: str
    placeholders: dict[str, str]


# --- public share ---
class Provider(BaseModel):
    name: str
    business_number: str
    phone: str
    email: str
    bank_account: str


class PublicQuoteOut(BaseModel):
    number: str
    client: ClientBrief
    title: str
    issue_date: date
    valid_until: date | None
    tax_mode: str
    notes: str
    status: str
    items: list[QuoteItemIn]
    subtotal: int
    vat: int
    withholding: int
    total: int
    accepted_by: str | None
    accepted_at: datetime | None
    accepted_ip: str | None  # 공개 응답에서는 일부를 가린다
    accepted_version: str | None
    change_requested_at: datetime | None
    version: str
    provider: Provider
    changes: QuoteChanges | None = None


class PublicContractOut(BaseModel):
    client: ClientBrief
    title: str
    body: str
    amount: int
    start_date: date | None
    end_date: date | None
    status: str
    signed_at: date | None
    signed_by: str | None
    signed_at_time: datetime | None
    signer_ip: str | None
    signed_version: str | None
    shared_at: datetime | None
    version: str
    provider: Provider
    parent_title: str | None = None  # 변경 계약서면 원계약
    parent_signed_at: date | None = None


class SignIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    agree: Literal[True]  # 동의 체크 필수
    version: str = Field(min_length=1, max_length=64)  # 고객이 본 문서 버전

    @field_validator("name")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("이름을 입력해 주세요.")
        return v


class ChangeRequestIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    message: str = Field(min_length=1, max_length=2000)

    @field_validator("name", "message")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("내용을 입력해 주세요.")
        return v


class Activity(BaseModel):
    kind: Literal["quote_accepted", "contract_signed", "change_requested", "payment_claimed"]
    at: datetime
    by: str
    title: str
    client: ClientBrief
    quote_id: int | None = None
    contract_id: int | None = None
    invoice_id: int | None = None  # 이미 만든 다음 단계 문서가 있으면 "보기"로
    message: str | None = None
    claim_id: int | None = None
    claim_status: str | None = None


# --- 견적 후속 연락 ---
class FollowupOut(BaseModel):
    quote: QuoteOut
    kind: Literal["no_reply", "expiring", "expired"]
    days: int  # no_reply: 보낸 지 며칠, expiring: 남은 일수, expired: 지난 일수
    email: str
    subject: str
    body: str


class ExtendIn(BaseModel):
    days: int = Field(default=14, ge=1, le=90)


# --- 정기 청구 ---
_MONTH = r"^\d{4}-(0[1-9]|1[0-2])$"


class RecurringIn(BaseModel):
    client_id: int
    title: str = Field(min_length=1, max_length=200)
    amount: PositiveAmount
    tax_mode: Literal["vat", "withholding", "none"] = "vat"
    memo: str = Field(default="", max_length=2000)
    day_of_month: int = Field(ge=1, le=31)
    due_days: int = Field(ge=0, le=365)
    start_month: str = Field(pattern=_MONTH)
    end_month: str | None = Field(default=None, pattern=_MONTH)
    paused: bool = False
    from_invoice_id: int | None = None  # 이 청구서를 첫 회차로 묶는다

    @model_validator(mode="after")
    def _months(self):
        if self.end_month and self.end_month < self.start_month:
            raise ValueError("종료 월은 시작 월 이후여야 합니다.")
        return self


class RecurringOut(ORM):
    id: int
    client: ClientBrief
    title: str
    amount: int
    tax_mode: str
    memo: str
    day_of_month: int
    due_days: int
    start_month: str
    end_month: str | None
    paused: bool
    invoice_count: int = 0
    last_period: str | None = None
    skipped_periods: list[str] = []


class UnskipIn(BaseModel):
    period: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")


class RecurringDue(BaseModel):
    recurring_id: int
    client: ClientBrief
    period: str
    title: str
    amount: int
    issue_date: date
    due_date: date


class GenerateItem(BaseModel):
    recurring_id: int
    period: str = Field(pattern=_MONTH)


class GenerateIn(BaseModel):
    items: list[GenerateItem] = Field(min_length=1, max_length=100)


# --- 청구서 공유 · 입금 신고 ---
class PublicInvoiceOut(BaseModel):
    number: str
    client: ClientBrief
    title: str
    amount: int
    paid_amount: int
    balance: int
    issue_date: date
    due_date: date
    status: str
    tax_mode: str | None
    memo: str
    provider: Provider
    pending_claim: PaymentClaimOut | None
    last_dismissed: PaymentClaimOut | None = None
    cancel_reason: str | None = None


class ClaimIn(BaseModel):
    payer_name: str = Field(min_length=1, max_length=100)
    amount: PositiveAmount
    paid_on: date

    @field_validator("payer_name")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("입금자명을 입력해 주세요.")
        return v


class DismissIn(BaseModel):
    reason: str = Field(default="", max_length=200)


class TaxInvoiceIn(BaseModel):
    issued_on: date | None  # None 이면 발행 취소
