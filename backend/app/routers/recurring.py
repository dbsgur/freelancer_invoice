"""정기 청구 (프로) — 월 유지보수·리테이너.

스케줄러를 두지 않는다: 이번 달 발행일이 지났는데 아직 안 만든 회차를 '만들 차례'로 보여주고,
사용자가 대시보드에서 눌러 한 번에 만든다. (recurring_id, period) 유니크라 두 번 눌러도 한 장.
"""
import calendar
from datetime import date, timedelta

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from ..config import today
from ..deps import DB, CurrentUser, ProUser, get_owned
from ..models import Client, Invoice, RecurringInvoice
from ..numbering import next_number
from ..schemas import GenerateIn, InvoiceOut, RecurringDue, RecurringIn, RecurringOut, UnskipIn

router = APIRouter(prefix="/api/recurring", tags=["recurring"])

MAX_BACKFILL_MONTHS = 12  # 몇 달 건너뛰었어도 최근 1년치까지만 '만들 차례'로


def month_of(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def _shift(period: str, n: int) -> str:
    y, m = map(int, period.split("-"))
    k = y * 12 + (m - 1) + n
    return f"{k // 12:04d}-{k % 12 + 1:02d}"


def issue_date_for(period: str, day: int) -> date:
    """매월 N일 — 그 달에 없는 날(31일 등)은 말일."""
    y, m = map(int, period.split("-"))
    return date(y, m, min(day, calendar.monthrange(y, m)[1]))


def title_for(rule: RecurringInvoice, period: str) -> str:
    y, m = period.split("-")
    return rule.title.replace("{년}", y).replace("{월}", f"{int(m)}월")


def _out(rule: RecurringInvoice) -> RecurringOut:
    periods = sorted(i.period for i in rule.invoices if i.period)
    return RecurringOut.model_validate(rule).model_copy(update={
        "invoice_count": len(rule.invoices), "last_period": periods[-1] if periods else None,
        "skipped_periods": _skipped(rule),
    })


def _skipped(rule: RecurringInvoice) -> list[str]:
    return sorted(filter(None, (rule.skipped or "").split(",")))


def _due(rule: RecurringInvoice) -> list[RecurringDue]:
    if rule.paused:
        return []
    t = today()
    cur = month_of(t)
    first = max(rule.start_month, _shift(cur, -(MAX_BACKFILL_MONTHS - 1)))
    last = min(rule.end_month or cur, cur)
    done = {i.period for i in rule.invoices} | set(_skipped(rule))
    out, p = [], first
    while p <= last:
        issue = issue_date_for(p, rule.day_of_month)
        if p not in done and issue <= t:
            out.append(RecurringDue(
                recurring_id=rule.id, client=rule.client, period=p, title=title_for(rule, p),
                amount=rule.amount, issue_date=issue, due_date=issue + timedelta(days=rule.due_days),
            ))
        p = _shift(p, 1)
    return out


def _rules(db, user_id: int) -> list[RecurringInvoice]:
    return db.scalars(
        select(RecurringInvoice).where(RecurringInvoice.user_id == user_id)
        .options(selectinload(RecurringInvoice.client), selectinload(RecurringInvoice.invoices))
        .order_by(RecurringInvoice.id)
    ).all()


@router.get("", response_model=list[RecurringOut])
def list_recurring(user: CurrentUser, db: DB):
    return [_out(r) for r in _rules(db, user.id)]


@router.get("/due", response_model=list[RecurringDue])
def due(user: CurrentUser, db: DB):
    if user.plan != "pro":  # 해지하면 생성만 멈춘다 (기존 청구서는 그대로)
        return []
    return [d for r in _rules(db, user.id) for d in _due(r)]


def _apply(db, rule: RecurringInvoice, body: RecurringIn, user) -> None:
    get_owned(db, Client, body.client_id, user)
    for k, v in body.model_dump(exclude={"from_invoice_id"}).items():
        setattr(rule, k, v)


@router.post("", response_model=RecurringOut, status_code=201)
def create_recurring(body: RecurringIn, user: ProUser, db: DB):
    rule = RecurringInvoice(user_id=user.id)
    _apply(db, rule, body, user)
    db.add(rule)
    db.flush()
    if body.from_invoice_id is not None:
        inv = get_owned(db, Invoice, body.from_invoice_id, user)
        if inv.client_id != body.client_id:
            raise HTTPException(422, "첫 회차로 묶을 청구서의 거래처가 다릅니다.")
        if inv.recurring_id is not None:
            raise HTTPException(status.HTTP_409_CONFLICT, "이미 정기 청구에 묶인 청구서입니다.")
        # 첫 회차로 묶기만 한다: 시작 월은 사용자가 고른 그대로 (옛 청구서로 시작해도 지난 달들을 몰아서 만들지 않게)
        inv.recurring_id, inv.period = rule.id, month_of(inv.issue_date)
    db.commit()
    db.refresh(rule)
    return _out(rule)


@router.put("/{rule_id}", response_model=RecurringOut)
def update_recurring(rule_id: int, body: RecurringIn, user: CurrentUser, db: DB):
    """금액·제목을 바꾸면 앞으로 만들 회차에만. 일시정지·재개는 무료로 돌아가도 할 수 있다."""
    rule = get_owned(db, RecurringInvoice, rule_id, user)
    if user.plan != "pro":
        # 무료: 일시정지 상태만 바꿀 수 있다
        rule.paused = body.paused
    else:
        _apply(db, rule, body, user)
    db.commit()
    db.refresh(rule)
    return _out(rule)


@router.post("/{rule_id}/unskip", response_model=RecurringOut)
def unskip(rule_id: int, body: UnskipIn, user: CurrentUser, db: DB):
    """건너뛴 달을 되돌린다 — 다시 '만들 차례'에 뜬다 (만드는 건 프로)."""
    rule = get_owned(db, RecurringInvoice, rule_id, user)
    rule.skipped = ",".join(p for p in _skipped(rule) if p != body.period) or None
    db.commit()
    db.refresh(rule)
    return _out(rule)


@router.delete("/{rule_id}", status_code=204)
def delete_recurring(rule_id: int, user: CurrentUser, db: DB):
    """정기 청구를 끝낸다. 이미 만든 청구서는 남는다."""
    rule = get_owned(db, RecurringInvoice, rule_id, user)
    for inv in db.scalars(select(Invoice).where(Invoice.recurring_id == rule.id)):
        inv.recurring_id = None
    db.delete(rule)
    db.commit()


@router.post("/generate", response_model=list[InvoiceOut], status_code=201)
def generate(body: GenerateIn, user: ProUser, db: DB):
    """만들 차례인 회차를 한 번에 청구서로. 이미 있거나 아직 때가 안 된 회차는 건너뛴다."""
    created: list[Invoice] = []
    rules = {r.id: r for r in _rules(db, user.id)}
    for item in body.items:
        rule = rules.get(item.recurring_id)
        if rule is None:
            raise HTTPException(404, "정기 청구를 찾을 수 없습니다.")
        d = next((x for x in _due(rule) if x.period == item.period), None)
        if d is None:
            continue
        inv = Invoice(
            user_id=user.id, client_id=rule.client_id, number=next_number(db, Invoice, user.id, "INV", d.issue_date),
            title=d.title, amount=rule.amount, issue_date=d.issue_date, due_date=d.due_date, memo=rule.memo,
            tax_mode=rule.tax_mode, recurring_id=rule.id, period=d.period,
        )
        try:
            with db.begin_nested():
                db.add(inv)
        except IntegrityError:  # 동시에 두 번 눌린 경우
            continue
        db.expire(rule, ["invoices"])  # 같은 요청에서 같은 회차를 두 번 받으면 건너뛰게
        created.append(inv)
    db.commit()
    for inv in created:
        db.refresh(inv)
    return created
