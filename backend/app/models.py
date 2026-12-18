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


def shown_parties(doc) -> dict[str, str]:
    """고객 화면에 실제로 보이는 당사자 정보 (바뀐 내용 비교용). 거래처 연락처는 공개 문서에 없으므로 뺀다."""
    c, u = doc.client, doc.owner
    return {
        "client": " · ".join(x for x in (c.name, c.company, c.business_number) if x),
        "provider": " · ".join(x for x in (u.business_name or u.name, u.business_number, u.phone, u.email, u.bank_account) if x),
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
    # 고객이 승인·서명·수정 요청·입금 알림을 하면 메일로도 알린다 (NULL = 켜짐, 예전 계정)
    notify_email: Mapped[bool | None] = mapped_column(nullable=True, default=True)
    # 비밀번호를 바꾸면 올려서 이전에 발급한 로그인 토큰을 모두 무효로 만든다
    token_version: Mapped[int | None] = mapped_column(Integer, nullable=True, default=0)
    reset_token_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)  # 비밀번호 재설정 (sha256)
    reset_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    @property
    def wants_mail(self) -> bool:
        return self.notify_email is not False and bool(self.email)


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


class ShareSettings:
    """공유 링크 보안: 만료일 · 비밀번호(PIN). 견적서·계약서·청구서 공통."""

    share_expires_on: Mapped[date | None] = mapped_column(Date, nullable=True)  # 이 날(한국 시간)까지 열림
    share_pin_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)
    share_pin_fails: Mapped[int | None] = mapped_column(Integer, nullable=True, default=0)
    share_locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    @property
    def share_has_pin(self) -> bool:
        return bool(self.share_pin_hash)

    @property
    def share_expired(self) -> bool:
        return self.share_expires_on is not None and self.share_expires_on < today()


class Quote(ShareSettings, Base):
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
    change_mailed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)  # 수정 요청 알림을 마지막으로 보낸 때
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)  # 발송(공유) 시각
    followed_up_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)  # 후속 연락
    # 고객이 수정을 요청할 때 보고 있던 내용 (JSON) — 고친 뒤 "무엇이 바뀌었는지" 보여주는 기준
    change_snapshot: Mapped[str | None] = mapped_column(Text, nullable=True)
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
    def live_invoices(self) -> list["Invoice"]:
        """취소하지 않은 청구서."""
        return [i for i in self.invoices if i.cancelled_at is None]

    @property
    def invoice_count(self) -> int:
        return len(self.live_invoices)

    @property
    def invoiced_amount(self) -> int:
        """이 견적서로 이미 발행한 청구서 금액 합계 (취소한 청구서 제외)."""
        return sum(i.amount for i in self.live_invoices)

    @property
    def changes(self) -> dict | None:
        from .diff import quote_changes
        return quote_changes(self)

    def snapshot(self) -> dict:
        """고객이 본 내용 그대로 (수정 요청 시점 저장 → 바뀐 내용 비교)."""
        return {
            "version": self.version, "title": self.title,
            "issue_date": self.issue_date.isoformat(),
            "valid_until": self.valid_until.isoformat() if self.valid_until else None,
            "shown_parties": shown_parties(self),  # 키 이름이 다르면(예전 형식) 비교하지 않는다
            "tax_mode": self.tax_mode, "notes": self.notes,
            "items": [[i.description, i.quantity, i.unit_price] for i in self.items],
            "total": self.total,
        }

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


class Contract(ShareSettings, Base):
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
    # 변경 계약서면 원계약 (서명 뒤 금액·범위가 바뀔 때 원계약은 그대로 두고 따로 남긴다)
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("contracts.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    client: Mapped[Client] = relationship()
    owner: Mapped["User"] = relationship(viewonly=True)
    parent: Mapped["Contract | None"] = relationship(remote_side=[id], viewonly=True)
    amendments: Mapped[list["Contract"]] = relationship(viewonly=True, order_by="Contract.id")

    @property
    def version(self) -> str:
        return _version({
            **_parties(self), "title": self.title, "body": self.body, "amount": self.amount,
            "start": self.start_date, "end": self.end_date,
        })


class Invoice(ShareSettings, Base):
    """청구서. 입금(Payment)을 여러 번 나눠 받을 수 있다."""

    __tablename__ = "invoices"
    __table_args__ = (UniqueConstraint("user_id", "number"), UniqueConstraint("recurring_id", "period"))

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
    # 정기 청구로 만든 회차: (recurring_id, period) 는 유일 — 두 번 눌러도 한 번만 생긴다
    recurring_id: Mapped[int | None] = mapped_column(
        ForeignKey("recurring_invoices.id", ondelete="SET NULL"), nullable=True, index=True
    )
    period: Mapped[str | None] = mapped_column(String(7), nullable=True)  # "2026-12"
    # 고객 공유 링크 (청구서 보기 · "입금했어요")
    share_token: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    shared_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    tax_invoice_issued_on: Mapped[date | None] = mapped_column(Date, nullable=True)  # 세금계산서 발행일
    # 세금계산서로 신고된 합계(수정 반영) — 청구 금액이 바뀌거나 취소되면 달라지므로 수정세금계산서가 필요하다
    tax_invoice_amount: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # 처음 발행한 세금계산서의 합계 — 부가세 자료에서 원래 기간엔 이 금액, 차액은 수정 발행일 기간에
    tax_invoice_issued_amount: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    tax_invoice_amended_on: Mapped[date | None] = mapped_column(Date, nullable=True)  # 마지막 수정세금계산서
    # 수정세금계산서 이력 JSON [[발행일, 수정 후 합계], ...] — 기간마다 그때의 차액을 내기 위해
    tax_amend_log: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 청구 취소: 지우지 않고 남긴다 (번호·세금계산서·고객에게 보낸 링크의 기록)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancel_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    client: Mapped[Client] = relationship()
    owner: Mapped["User"] = relationship(viewonly=True)
    quote_ref: Mapped["Quote | None"] = relationship(viewonly=True)
    claims: Mapped[list["PaymentClaim"]] = relationship(
        back_populates="invoice", cascade="all, delete-orphan", order_by="PaymentClaim.id"
    )

    @property
    def is_installment(self) -> bool:
        """견적서를 나눠 청구한 회차(착수금·잔금)인지 — 이런 청구서는 '매달 반복' 대상이 아니다."""
        q = self.quote_ref
        return q is not None and (self.amount < q.total or len(q.live_invoices) > 1)

    @property
    def is_cancelled(self) -> bool:
        return self.cancelled_at is not None

    @property
    def refunded_amount(self) -> int:
        return -sum(p.amount for p in self.payments if p.amount < 0)

    @property
    def tax_amendments(self) -> list[tuple[date, int, int]]:
        """수정세금계산서마다 (발행일, 수정 전 합계, 수정 후 합계)."""
        if self.tax_invoice_issued_on is None:
            return []
        log = json.loads(self.tax_amend_log) if self.tax_amend_log else []
        if not log and self.tax_invoice_amended_on:  # 이력이 생기기 전 기록: 마지막 수정만 안다
            log = [[self.tax_invoice_amended_on.isoformat(), self.tax_invoice_amount or 0]]
        before = self.tax_invoice_issued_amount if self.tax_invoice_issued_amount is not None else (self.tax_invoice_amount or 0)
        out = []
        for on, after in log:
            out.append((date.fromisoformat(on), before, after))
            before = after
        return out

    @property
    def needs_tax_amend(self) -> bool:
        """세금계산서를 발행한 뒤 금액이 바뀌었거나 취소됐는데 수정세금계산서를 아직 기록하지 않음."""
        if self.tax_invoice_issued_on is None or self.tax_invoice_amount is None:
            return False
        return self.tax_invoice_amount != (0 if self.is_cancelled else self.amount)

    @property
    def pending_claim(self) -> "PaymentClaim | None":
        return next((c for c in self.claims if c.status == "pending"), None)

    @property
    def last_dismissed_claim(self) -> "PaymentClaim | None":
        """가장 최근 신고가 '확인 안 됨'이면 — 고객이 조용히 다시 폼만 보지 않게 알려준다."""
        return self.claims[-1] if self.claims and self.claims[-1].status == "dismissed" else None
    payments: Mapped[list["Payment"]] = relationship(
        back_populates="invoice", cascade="all, delete-orphan", order_by="Payment.paid_at"
    )

    @property
    def paid_amount(self) -> int:
        return sum(p.amount for p in self.payments)

    @property
    def balance(self) -> int:
        if self.is_cancelled:
            return 0
        return max(self.amount - self.paid_amount, 0)

    @property
    def status(self) -> str:
        if self.is_cancelled:
            return "cancelled"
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
    # payment(입금) | refund(부분 환불 — 청구 금액도 그만큼 줄인다) | void_refund(청구 취소에 따른 전액 환불)
    # 환불은 음수 금액으로 저장해 입금 합계·월별 입금이 저절로 순액이 된다. NULL = 예전 입금
    kind: Mapped[str | None] = mapped_column(String(20), nullable=True, default="payment")

    invoice: Mapped[Invoice] = relationship(back_populates="payments")


class ItemPreset(Base):
    """자주 쓰는 품목. 견적서 작성 때 불러온다."""

    __tablename__ = "item_presets"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    description: Mapped[str] = mapped_column(String(300))
    unit_price: Mapped[int] = mapped_column(BigInteger, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PaymentClaim(Base):
    """고객이 공유 링크에서 누른 "입금했어요". 공급자가 확인해야 입금(Payment)이 된다."""

    __tablename__ = "payment_claims"

    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id", ondelete="CASCADE"), index=True)
    payer_name: Mapped[str] = mapped_column(String(100))
    amount: Mapped[int] = mapped_column(BigInteger)
    paid_on: Mapped[date] = mapped_column(Date)
    ip: Mapped[str] = mapped_column(String(64), default="")
    # pending | confirmed | dismissed(공급자가 '확인 안 됨') | closed(직접 기록한 입금과 겹쳐 자동 정리)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    note: Mapped[str | None] = mapped_column(String(200), nullable=True)  # '확인 안 됨' 사유 (고객에게 보임)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    invoice: Mapped[Invoice] = relationship(back_populates="claims")


class RecurringInvoice(Base):
    """정기 청구 (월 유지보수·리테이너). 스케줄러 없이, 만들 차례인 회차를 대시보드에서 한 번에 만든다."""

    __tablename__ = "recurring_invoices"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="RESTRICT"))
    title: Mapped[str] = mapped_column(String(200))  # {월}·{년} 치환
    amount: Mapped[int] = mapped_column(BigInteger)
    tax_mode: Mapped[str] = mapped_column(String(20), default="vat")
    memo: Mapped[str] = mapped_column(Text, default="")
    day_of_month: Mapped[int] = mapped_column(default=1)  # 1~31, 없는 날은 말일
    due_days: Mapped[int] = mapped_column(default=14)
    start_month: Mapped[str] = mapped_column(String(7))  # "2026-12"
    end_month: Mapped[str | None] = mapped_column(String(7), nullable=True)
    paused: Mapped[bool] = mapped_column(default=False)
    skipped: Mapped[str | None] = mapped_column(Text, nullable=True)  # 건너뛴 회차 "2026-11,2027-02" (만든 청구서를 지운 달)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    client: Mapped[Client] = relationship()
    invoices: Mapped[list[Invoice]] = relationship(viewonly=True)
