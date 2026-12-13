from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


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
    unit_price: int = Field(ge=0, le=10_000_000_000)


class QuoteItemOut(ORM, QuoteItemIn):
    id: int


class QuoteIn(BaseModel):
    client_id: int
    title: str = Field(min_length=1, max_length=200)
    issue_date: date
    valid_until: date | None = None
    apply_vat: bool = True
    notes: str = ""
    items: list[QuoteItemIn] = Field(min_length=1)


class QuoteOut(ORM):
    id: int
    number: str
    client: ClientBrief
    title: str
    issue_date: date
    valid_until: date | None
    apply_vat: bool
    notes: str
    status: str
    items: list[QuoteItemOut]
    subtotal: int
    vat: int
    total: int


class StatusIn(BaseModel):
    status: str


# --- contracts ---
ContractStatus = Literal["draft", "sent", "signed", "cancelled"]


class ContractIn(BaseModel):
    client_id: int
    quote_id: int | None = None
    title: str = Field(min_length=1, max_length=200)
    body: str = ""
    amount: int = Field(ge=0)
    start_date: date | None = None
    end_date: date | None = None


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
    amount: int = Field(gt=0)
    issue_date: date
    due_date: date
    memo: str = ""


class PaymentIn(BaseModel):
    amount: int = Field(gt=0)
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
