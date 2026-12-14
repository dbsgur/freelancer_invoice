from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator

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
    memo: str = ""


class ClientOut(ORM, ClientIn):
    id: int


class ClientBrief(ORM):
    id: int
    name: str
    company: str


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
