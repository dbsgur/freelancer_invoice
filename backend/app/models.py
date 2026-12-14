import hashlib
import json
from datetime import date, datetime, timezone

from sqlalchemy import BigInteger, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from . import tax
from .config import today
from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _parties(doc) -> dict:
    """문서에 찍히는 당사자 정보: 바뀌면 고객이 본 문서와 다른 문서다."""
    c, u = doc.client, doc.owner
    return {
        "client": (c.name, c.company, c.business_number, c.phone, c.email),
        "provider": (u.business_name or u.name, u.business_number, u.phone, u.email, u.bank_account),
    }


def _version(payload: dict) -> str:
    """문서 내용 해시. 고객이 본 내용과 승인·서명 시점의 내용이 같은지 확인하는 데 쓴다."""
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    name: Mapped[str] = mapped_column(String(100))
    business_name: Mapped[str] = mapped_column(String(200), default="")
    business_number: Mapped[str] = mapped_column(String(50), default="")
    phone: Mapped[str] = mapped_column(String(50), default="")
    bank_account: Mapped[str] = mapped_column(String(200), default="")
    plan: Mapped[str] = mapped_column(String(20), default="free")  # free | pro
    # 프로: 계약서 기본 조항을 직접 편집. 비어 있으면 기본 템플릿 사용
    contract_template: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Client(Base):
    __tablename__ = "clients"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    company: Mapped[str] = mapped_column(String(200), default="")
    email: Mapped[str] = mapped_column(String(255), default="")
    phone: Mapped[str] = mapped_column(String(50), default="")
    business_number: Mapped[str | None] = mapped_column(String(50), nullable=True, default="")
    memo: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Quote(Base):
    __tablename__ = "quotes"
    __table_args__ = (UniqueConstraint("user_id", "number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="RESTRICT"))
    number: Mapped[str] = mapped_column(String(30))
    title: Mapped[str] = mapped_column(String(200))
    issue_date: Mapped[date] = mapped_column(Date)
    valid_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    tax_mode: Mapped[str] = mapped_column(String(20), default="vat")  # vat | withholding | none
    notes: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="draft")  # draft|sent|accepted|rejected
    # 고객 공유 링크 (로그인 없이 보기·승인)
    share_token: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    accepted_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    accepted_ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    accepted_version: Mapped[str | None] = mapped_column(String(64), nullable=True)  # 고객이 승인한 문서 버전
    # 고객의 수정 요청 (공유 페이지에서)
    change_request: Mapped[str | None] = mapped_column(Text, nullable=True)
    change_requested_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    change_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    client: Mapped[Client] = relationship()
    owner: Mapped["User"] = relationship(viewonly=True)
    items: Mapped[list["QuoteItem"]] = relationship(
        back_populates="quote", cascade="all, delete-orphan", order_by="QuoteItem.position"
    )
    invoices: Mapped[list["Invoice"]] = relationship(viewonly=True)

    @property
    def version(self) -> str:
        return _version({
            **_parties(self), "title": self.title, "issue": self.issue_date, "valid": self.valid_until,
            "tax": self.tax_mode, "notes": self.notes,
            "items": [(i.description, i.quantity, i.unit_price) for i in self.items],
        })

    @property
    def invoice_count(self) -> int:
        return len(self.invoices)

    @property
    def invoiced_amount(self) -> int:
        """이 견적서로 이미 발행한 청구서 금액 합계."""
        return sum(i.amount for i in self.invoices)

    @property
    def subtotal(self) -> int:
        return sum(i.quantity * i.unit_price for i in self.items)

    @property
    def _tax(self) -> dict[str, int]:
        return tax.compute(self.subtotal, self.tax_mode)

    @property
    def vat(self) -> int:
        return self._tax["vat"]

    @property
    def withholding(self) -> int:
        return self._tax["withholding"]

    @property
    def total(self) -> int:
        """청구할 금액. 원천징수면 세후 금액."""
        return self._tax["total"]


class QuoteItem(Base):
    __tablename__ = "quote_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    quote_id: Mapped[int] = mapped_column(ForeignKey("quotes.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer, default=0)
    description: Mapped[str] = mapped_column(String(300))
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    unit_price: Mapped[int] = mapped_column(BigInteger, default=0)

    quote: Mapped[Quote] = relationship(back_populates="items")


class Contract(Base):
    __tablename__ = "contracts"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="RESTRICT"))
    quote_id: Mapped[int | None] = mapped_column(ForeignKey("quotes.id", ondelete="SET NULL"), nullable=True)
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text, default="")
    amount: Mapped[int] = mapped_column(BigInteger, default=0)
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="draft")  # draft|sent|signed|cancelled
    signed_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    share_token: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    signed_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    signed_at_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    signer_ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    signed_version: Mapped[str | None] = mapped_column(String(64), nullable=True)  # 고객이 서명한 문서 버전
    # 을(공급자)의 동의 시각: 처음 공유 링크를 만든 때
    shared_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    client: Mapped[Client] = relationship()
    owner: Mapped["User"] = relationship(viewonly=True)

    @property
    def version(self) -> str:
        return _version({
            **_parties(self), "title": self.title, "body": self.body, "amount": self.amount,
            "start": self.start_date, "end": self.end_date,
        })


class Invoice(Base):
    """청구서. 입금(Payment)을 여러 번 나눠 받을 수 있다."""

    __tablename__ = "invoices"
    __table_args__ = (UniqueConstraint("user_id", "number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="RESTRICT"))
    quote_id: Mapped[int | None] = mapped_column(ForeignKey("quotes.id", ondelete="SET NULL"), nullable=True)
    contract_id: Mapped[int | None] = mapped_column(
        ForeignKey("contracts.id", ondelete="SET NULL"), nullable=True
    )
    number: Mapped[str] = mapped_column(String(30))
    title: Mapped[str] = mapped_column(String(200))
    amount: Mapped[int] = mapped_column(BigInteger)
    issue_date: Mapped[date] = mapped_column(Date)
    due_date: Mapped[date] = mapped_column(Date)
    memo: Mapped[str] = mapped_column(Text, default="")
    # 세금 방식: 견적서에서 만들면 복사, 직접 만들면 선택. 예전 데이터는 NULL(미지정)
    tax_mode: Mapped[str | None] = mapped_column(String(20), nullable=True, default="vat")
    reminded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    client: Mapped[Client] = relationship()
    quote_ref: Mapped["Quote | None"] = relationship(viewonly=True)
    payments: Mapped[list["Payment"]] = relationship(
        back_populates="invoice", cascade="all, delete-orphan", order_by="Payment.paid_at"
    )

    @property
    def paid_amount(self) -> int:
        return sum(p.amount for p in self.payments)

    @property
    def balance(self) -> int:
        return max(self.amount - self.paid_amount, 0)

    @property
    def status(self) -> str:
        if self.paid_amount >= self.amount:
            return "paid"
        if self.due_date < today():
            return "overdue"
        if self.paid_amount > 0:
            return "partial"
        return "unpaid"


class Payment(Base):
    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id", ondelete="CASCADE"), index=True)
    amount: Mapped[int] = mapped_column(BigInteger)
    paid_at: Mapped[date] = mapped_column(Date)
    method: Mapped[str] = mapped_column(String(30), default="계좌이체")
    memo: Mapped[str] = mapped_column(String(300), default="")

    invoice: Mapped[Invoice] = relationship(back_populates="payments")


class ItemPreset(Base):
    """자주 쓰는 품목. 견적서 작성 때 불러온다."""

    __tablename__ = "item_presets"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    description: Mapped[str] = mapped_column(String(300))
    unit_price: Mapped[int] = mapped_column(BigInteger, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
