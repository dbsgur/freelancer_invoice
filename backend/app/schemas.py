from datetime import date, datetime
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


class ProfileIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    business_name: str = ""
    business_number: str = ""
    phone: str = ""
    bank_account: str = ""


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


class QuoteOut(ORM):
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
    version: str = ""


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


class ContractOut(ORM):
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


class PaymentOut(ORM, PaymentIn):
    id: int


class InvoiceOut(ORM):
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
    kind: Literal["quote_accepted", "contract_signed", "change_requested"]
    at: datetime
    by: str
    title: str
    client: ClientBrief
    quote_id: int | None = None
    contract_id: int | None = None
    invoice_id: int | None = None  # 이미 만든 다음 단계 문서가 있으면 "보기"로
    message: str | None = None
