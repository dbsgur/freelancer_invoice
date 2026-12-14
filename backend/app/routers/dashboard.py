from datetime import date

from fastapi import APIRouter
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from ..config import today as kst_today
from ..deps import DB, CurrentUser
from ..models import Invoice, Quote
from ..schemas import DashboardOut, InvoiceOut, MonthlyPoint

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

    unpaid = [i for i in invoices if i.status != "paid"]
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
