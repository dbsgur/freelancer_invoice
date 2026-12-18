from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from ..config import TZ, today as kst_today
from ..deps import DB, CurrentUser
from ..models import Contract, Invoice, Quote
from ..schemas import Activity, DashboardOut, FollowupOut, InvoiceOut, MonthlyPoint, QuoteOut, ReminderOut
from ..format import won

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


def _last_months(today: date, n: int) -> list[str]:
    out, y, m = [], today.year, today.month
    for _ in range(n):
        out.append(f"{y:04d}-{m:02d}")
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
    return list(reversed(out))


@router.get("", response_model=DashboardOut)
def dashboard(user: CurrentUser, db: DB):
    today = kst_today()
    invoices = db.scalars(
        select(Invoice)
        .where(Invoice.user_id == user.id)
        .options(selectinload(Invoice.payments), selectinload(Invoice.client))
    ).all()
    quotes = db.scalars(
        select(Quote)
        .where(Quote.user_id == user.id, Quote.status.in_(["draft", "sent"]))
        .options(selectinload(Quote.items))
    ).all()

    months = _last_months(today, 6)
    received = dict.fromkeys(months, 0)
    for inv in invoices:
        for p in inv.payments:
            key = p.paid_at.strftime("%Y-%m")
            if key in received:
                received[key] += p.amount

    unpaid = [i for i in invoices if i.status not in ("paid", "cancelled")]
    overdue = [i for i in unpaid if i.status == "overdue"]
    upcoming = sorted(unpaid, key=lambda i: i.due_date)[:5]

    return DashboardOut(
        outstanding=sum(i.balance for i in unpaid),
        overdue_amount=sum(i.balance for i in overdue),
        overdue_count=len(overdue),
        received_this_month=received[months[-1]],
        open_quotes=len(quotes),
        open_quotes_amount=sum(q.total for q in quotes),
        monthly=[MonthlyPoint(month=m, received=v) for m, v in received.items()],
        upcoming=[InvoiceOut.model_validate(i) for i in upcoming],
    )


REMIND_WITHIN_DAYS = 3


def _d(x: date) -> str:
    return f"{x.year}. {x.month}. {x.day}."


@router.get("/reminders", response_model=list[ReminderOut])
def reminders(user: CurrentUser, db: DB):
    """입금 안내를 보낼 청구서: 연체 + 기한 3일 이내. 메일은 사용자의 메일 앱(mailto)으로 보낸다."""
    d = kst_today()
    invoices = db.scalars(
        select(Invoice).where(Invoice.user_id == user.id)
        .options(selectinload(Invoice.payments), selectinload(Invoice.client), selectinload(Invoice.claims))
        .order_by(Invoice.due_date)
    ).all()
    sender = user.business_name or user.name
    out = []
    for inv in invoices:
        if inv.status in ("paid", "cancelled") or inv.pending_claim is not None:  # 고객이 "입금했어요"를 누른 건 확인이 먼저
            continue
        diff = (inv.due_date - d).days
        if diff > REMIND_WITHIN_DAYS:
            continue
        kind = "overdue" if diff < 0 else "due_today" if diff == 0 else "due_soon"
        when = {
            "overdue": f"지급 기한({_d(inv.due_date)})이 {-diff}일 지났습니다",
            "due_today": "오늘이 지급 기한입니다",
            "due_soon": f"지급 기한({_d(inv.due_date)})이 {diff}일 남았습니다",
        }[kind]
        subject = f"[{sender}] {inv.title} 입금 안내 ({inv.number})"
        body = (
            f"안녕하세요, {inv.client.name}님. {sender}입니다.\n\n"
            f"'{inv.title}' 건 청구 금액 {won(inv.balance)}의 {when}.\n"
            f"입금 계좌: {user.bank_account or '(별도 안내)'}\n\n"
            "이미 입금하셨다면 이 메일은 무시해 주세요. 감사합니다."
        )
        out.append(ReminderOut(invoice=InvoiceOut.model_validate(inv), kind=kind, days=abs(diff),
                               email=inv.client.email, subject=subject, body=body))
    # 오늘 이미 안내한 곳은 뒤로
    def reminded_today(r: ReminderOut) -> bool:
        at = r.invoice.reminded_at
        return bool(at) and _aware(at).astimezone(TZ).date() == d
    return sorted(out, key=reminded_today)


FOLLOWUP_AFTER_DAYS = 7  # 보낸 지 이만큼 답이 없으면
EXPIRING_WITHIN_DAYS = 3  # 유효기간이 이만큼 남았으면


@router.get("/followups", response_model=list[FollowupOut])
def followups(user: CurrentUser, db: DB):
    """답 기다리는 견적: 보낸 뒤 7일 넘게 응답 없음 · 유효기간 임박 · 만료."""
    d = kst_today()
    quotes = db.scalars(
        select(Quote).where(Quote.user_id == user.id, Quote.status == "sent")
        .options(selectinload(Quote.client), selectinload(Quote.items), selectinload(Quote.invoices))
    ).all()
    sender = user.business_name or user.name
    out = []
    for q in quotes:
        if q.change_request:  # 수정 요청은 '고객 응답'에 이미 나온다
            continue
        sent = _aware(q.sent_at or q.created_at).astimezone(TZ).date()
        since = (d - sent).days
        if q.valid_until and q.valid_until < d:
            kind, days = "expired", (d - q.valid_until).days
        elif q.valid_until and (q.valid_until - d).days <= EXPIRING_WITHIN_DAYS:
            kind, days = "expiring", (q.valid_until - d).days
        elif since >= FOLLOWUP_AFTER_DAYS:
            kind, days = "no_reply", since
        else:
            continue
        valid = f"(유효기간 {_d(q.valid_until)})" if q.valid_until else ""
        subject = f"[{sender}] {q.title} 견적 관련 문의드립니다 ({q.number})"
        body = (
            f"안녕하세요, {q.client.name}님. {sender}입니다.\n\n"
            f"{_d(sent)}에 보내드린 '{q.title}' 견적({won(q.total)}) 검토는 어떻게 되고 계신지 여쭤봅니다.{valid}\n"
            "범위나 금액 조정이 필요하시면 편하게 말씀해 주세요. 감사합니다."
        )
        out.append(FollowupOut(quote=QuoteOut.model_validate(q), kind=kind, days=days,
                               email=q.client.email, subject=subject, body=body))
    order = {"expiring": 0, "no_reply": 1, "expired": 2}

    def key(f: FollowupOut):
        at = f.quote.followed_up_at
        recent = bool(at) and (d - _aware(at).astimezone(TZ).date()).days < FOLLOWUP_AFTER_DAYS
        return (recent, order[f.kind], -f.days)
    return sorted(out, key=key)


ACTIVITY_DAYS = 14


@router.get("/activity", response_model=list[Activity])
def activity(user: CurrentUser, db: DB):
    """최근 고객 반응: 공유 링크로 승인·서명·수정 요청한 것."""
    since = datetime.now(timezone.utc) - timedelta(days=ACTIVITY_DAYS)
    out: list[Activity] = []
    contracts = db.scalars(select(Contract).where(Contract.user_id == user.id).options(selectinload(Contract.client))).all()
    invoices = db.scalars(select(Invoice).where(Invoice.user_id == user.id).order_by(Invoice.id)).all()
    live_contract = {c.quote_id: c.id for c in contracts if c.quote_id and c.status != "cancelled"}
    first_invoice_by_quote: dict[int, int] = {}
    first_invoice_by_contract: dict[int, int] = {}
    for i in invoices:
        if i.quote_id:
            first_invoice_by_quote.setdefault(i.quote_id, i.id)
        if i.contract_id:
            first_invoice_by_contract.setdefault(i.contract_id, i.id)
    quotes = db.scalars(select(Quote).where(Quote.user_id == user.id).options(selectinload(Quote.client))).all()
    for q in quotes:
        if q.accepted_by and q.accepted_at and _aware(q.accepted_at) >= since:
            out.append(Activity(kind="quote_accepted", at=q.accepted_at, by=q.accepted_by, title=q.title,
                                client=q.client, quote_id=q.id, contract_id=live_contract.get(q.id),
                                invoice_id=first_invoice_by_quote.get(q.id)))
        if q.change_requested_at and _aware(q.change_requested_at) >= since:
            out.append(Activity(kind="change_requested", at=q.change_requested_at, by=q.change_requested_by or "",
                                title=q.title, client=q.client, quote_id=q.id, message=q.change_request))
    for c in contracts:
        if c.signed_by and c.signed_at_time and _aware(c.signed_at_time) >= since:
            inv = first_invoice_by_contract.get(c.id) or (first_invoice_by_quote.get(c.quote_id) if c.quote_id else None)
            out.append(Activity(kind="contract_signed", at=c.signed_at_time, by=c.signed_by, title=c.title,
                                client=c.client, contract_id=c.id, quote_id=c.quote_id, invoice_id=inv))
    claimed = db.scalars(
        select(Invoice).where(Invoice.user_id == user.id)
        .options(selectinload(Invoice.client), selectinload(Invoice.claims))
    ).all()
    for inv in claimed:
        for c in inv.claims:
            if _aware(c.created_at) >= since:
                out.append(Activity(kind="payment_claimed", at=c.created_at, by=c.payer_name, title=inv.title,
                                    client=inv.client, invoice_id=inv.id, claim_id=c.id, claim_status=c.status,
                                    message=f"{won(c.amount)} · {_d(c.paid_on)} 입금"))
    return sorted(out, key=lambda a: _aware(a.at), reverse=True)


def _aware(dt: datetime) -> datetime:
    # SQLite는 시간대를 저장하지 않아 naive로 돌아온다 → UTC로 간주
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
