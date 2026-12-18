"""종합소득세 신고용 자료 (프로)."""
import csv
import io
from datetime import date
from urllib.parse import quote as urlquote

from fastapi import APIRouter, Query, Response
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import selectinload

from ..config import today
from ..deps import DB, ProUser
from ..models import Invoice, Payment, Quote

router = APIRouter(prefix="/api/reports", tags=["reports"])

TAX_LABEL = {"vat": "부가세 포함", "withholding": "원천징수 3.3%", "none": "세금 없음", None: "미지정"}


def _cell(value) -> str:
    """CSV 수식 주입 방지: =,+,-,@ 로 시작하는 텍스트는 엑셀이 수식으로 실행하므로 앞에 ' 를 붙인다."""
    if isinstance(value, int):  # 숫자(환불 음수 포함)는 숫자로 남겨야 엑셀에서 합계가 된다
        return str(value)
    s = "" if value is None else str(value)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s


def split_payment(amount: int, mode: str | None) -> tuple[int, int, int]:
    """입금액(통장에 들어온 돈) → (공급가액 세전, 부가세, 원천징수세액) 환산.

    분할·부분 입금도 입금액 기준으로 나누므로 청구서별 합계와 원 단위로 다를 수 있다.
    """
    if amount < 0:  # 환불: 같은 금액의 입금과 정확히 상쇄되게 부호만 뒤집는다
        return tuple(-x for x in split_payment(-amount, mode))
    if mode == "vat":
        supply = amount * 10 // 11
        return supply, amount - supply, 0
    if mode == "withholding":
        pretax = round(amount * 1000 / 967)  # 실수령 = 세전 × (1 − 0.033)
        return pretax, 0, pretax - amount
    return amount, 0, 0


def _exact_splits(db, user_id: int, quote_ids: set[int]) -> dict[int, tuple[int, int, int]]:
    """견적서에서 만든 청구서의 입금 → 견적서의 실제 공급가액·부가세·원천징수를 입금 비율로 나눈다.

    견적서 단위 누적 입금으로 배분해서, 견적 금액을 다 받으면 합계가 견적서 값과 원 단위까지 같다.
    """
    out: dict[int, tuple[int, int, int]] = {}
    if not quote_ids:
        return out
    quotes = {q.id: q for q in db.scalars(select(Quote).where(Quote.user_id == user_id, Quote.id.in_(quote_ids))
                                          .options(selectinload(Quote.items)))}
    pays = db.execute(
        select(Payment, Invoice).join(Invoice, Payment.invoice_id == Invoice.id)
        # 취소한 청구서(입금 + 취소 환불)는 견적 누적에서 빼고 입금액으로 환산한다 — 다시 낸 청구서와 섞이지 않게
        .where(Invoice.user_id == user_id, Invoice.quote_id.in_(quote_ids), Invoice.cancelled_at.is_(None))
        .order_by(Payment.paid_at, Payment.id)
    ).all()
    cum: dict[int, list[int]] = {}  # quote_id → [누적 입금, 누적 공급가액, 누적 부가세, 누적 원천징수]
    for p, inv in pays:
        q = quotes.get(inv.quote_id)
        if q is None or q.total <= 0 or inv.tax_mode != q.tax_mode:
            continue
        c = cum.setdefault(q.id, [0, 0, 0, 0])
        c[0] += p.amount
        paid = min(c[0], q.total)
        supply = q.subtotal * paid // q.total
        # 나머지는 입금액에서 맞춰, 행마다 공급가액 + 부가세 − 원천징수 = 실입금액이 되게 한다
        parts = [supply, paid - supply if q.tax_mode == "vat" else 0, supply - paid if q.tax_mode == "withholding" else 0]
        out[p.id] = (parts[0] - c[1], parts[1] - c[2], parts[2] - c[3])
        c[1:] = parts
    return out


@router.get("/income.csv")
def income_csv(user: ProUser, db: DB, year: int = Query(default_factory=lambda: today().year, ge=2000, le=2100)):
    rows = db.execute(
        select(Payment, Invoice)
        .join(Invoice, Payment.invoice_id == Invoice.id)
        .where(Invoice.user_id == user.id,
               Payment.paid_at >= date(year, 1, 1), Payment.paid_at <= date(year, 12, 31))
        .options(selectinload(Invoice.client))
        .order_by(Payment.paid_at, Payment.id)
    ).all()

    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["입금일", "거래처(상호)", "거래처 사업자번호", "담당자", "청구서 번호", "청구 제목", "세금 방식",
                "공급가액(세전·환산)", "부가세(환산)", "원천징수세액(환산)", "실입금액", "입금 방법", "메모"])
    exact = _exact_splits(db, user.id, {inv.quote_id for _, inv in rows if inv.quote_id})
    tot = [0, 0, 0, 0]
    for p, inv in rows:
        supply, vat, wh = exact.get(p.id) or split_payment(p.amount, inv.tax_mode)
        for i, v in enumerate((supply, vat, wh, p.amount)):
            tot[i] += v
        w.writerow([_cell(x) for x in (
            p.paid_at.isoformat(), inv.client.company or inv.client.name, inv.client.business_number or "",
            inv.client.name, inv.number, inv.title, TAX_LABEL.get(inv.tax_mode, "미지정"),
            supply, vat, wh, p.amount, p.method, p.memo,
        )])
    w.writerow([])
    w.writerow(["합계", "", "", "", "", "", "", *tot, "", ""])
    w.writerow(["※ 견적서에서 만든 청구서는 견적서 금액을 입금 비율로 나눈 값, 직접 만든 청구서는 입금액에서 거꾸로 계산한 값입니다. 신고 전 원천징수영수증과 대조하세요."])

    filename = f"랜서노트_{year}_입금내역.csv"
    return Response(
        content="﻿" + buf.getvalue(),  # 엑셀 한글 깨짐 방지 BOM
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{urlquote(filename)}"},
    )


def vat_split(total: int) -> tuple[int, int]:
    """부가세 포함 금액 → (공급가액, 세액). 견적서 계산(세액 = 공급가액 // 10)을 거꾸로 맞춘다."""
    if total < 0:  # 수정세금계산서 감액분
        supply, vat = vat_split(-total)
        return -supply, -vat
    supply = total * 10 // 11
    while supply + supply // 10 < total:
        supply += 1
    return supply, total - supply


@router.get("/vat.csv")
def vat_csv(user: ProUser, db: DB, year: int = Query(ge=2000, le=2100), half: int = Query(ge=1, le=2)):
    """부가세 반기 자료: 발행일 기준 부가세 청구서 + 세금계산서 발행 여부.

    세금계산서를 발행한 건은 처음 발행한 금액을 발행 기간에 두고, 감액·취소로 생긴 차액은
    수정세금계산서 발행일이 속한 기간에 따로 둔다 (이미 신고한 기간의 자료가 바뀌지 않게).
    """
    start, end = (date(year, 1, 1), date(year, 6, 30)) if half == 1 else (date(year, 7, 1), date(year, 12, 31))
    invoices = db.scalars(
        select(Invoice).where(
            Invoice.user_id == user.id, Invoice.tax_mode == "vat",
            # 수정 이력은 JSON 이라 조건으로 못 거른다 → 수정세금계산서가 있는 건은 기간 이후 것까지 읽어 아래에서 고른다
            or_(Invoice.issue_date.between(start, end),
                and_(Invoice.tax_invoice_amended_on.is_not(None), Invoice.tax_invoice_amended_on >= start,
                     Invoice.tax_invoice_issued_on <= end)),
        ).options(selectinload(Invoice.client)).order_by(Invoice.issue_date, Invoice.id)
    ).all()
    rows: list[tuple] = []  # (정렬 날짜, 청구서 발행일, 세금계산서 칸, 청구서, 금액, 비고)
    for inv in invoices:
        issued = inv.tax_invoice_issued_on is not None
        original = inv.tax_invoice_issued_amount if inv.tax_invoice_issued_amount is not None else inv.tax_invoice_amount
        if start <= inv.issue_date <= end:
            if issued:
                note = []
                if inv.is_cancelled:
                    note.append("청구 취소")
                if inv.tax_amendments:
                    dates = ", ".join(on.isoformat() for on, _, _ in inv.tax_amendments)
                    note.append(f"수정세금계산서 {dates} (차액은 그 기간 자료에)")
                if inv.needs_tax_amend:
                    note.append(f"수정세금계산서 필요 (지금 청구 금액 {0 if inv.is_cancelled else inv.amount:,}원)")
                rows.append((inv.issue_date, inv.issue_date, inv.tax_invoice_issued_on.isoformat(), inv, original or 0, note))
            elif not inv.is_cancelled:  # 세금계산서 없이 취소한 건은 신고 대상이 아니다
                rows.append((inv.issue_date, inv.issue_date, "미발행", inv, inv.amount, []))
        for on, before, after in inv.tax_amendments:  # 수정세금계산서마다 그 발행일 기간에 그때의 차액
            if start <= on <= end and after != before:
                note = [f"수정세금계산서 (처음 발행 {inv.tax_invoice_issued_on.isoformat()} · {original:,}원, "
                        f"{before:,}원 → {after:,}원)"]
                if inv.is_cancelled and after == 0:
                    note.append("청구 취소")
                rows.append((on, inv.issue_date, on.isoformat(), inv, after - before, note))

    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["청구서 발행일", "세금계산서 발행일", "거래처(상호)", "거래처 사업자번호", "청구서 번호", "청구 제목",
                "공급가액", "세액", "합계", "비고"])
    tot = [0, 0, 0]
    for _, issue, tax_col, inv, amount, note in sorted(rows, key=lambda r: (r[0], r[3].id)):
        supply, vat = vat_split(amount)
        for k, v in enumerate((supply, vat, amount)):
            tot[k] += v
        w.writerow([_cell(x) for x in (
            issue.isoformat(), tax_col,
            inv.client.company or inv.client.name, inv.client.business_number or "사업자번호 없음",
            inv.number, inv.title, supply, vat, amount, " · ".join(note),
        )])
    w.writerow([])
    w.writerow(["합계", "", "", "", "", "", *tot, ""])
    w.writerow([f"※ {year}년 {'1기(1~6월)' if half == 1 else '2기(7~12월)'} · 부가세 포함 청구서만 · 발행일 기준. "
                "세금계산서 '미발행' 건은 홈택스에서 발행 여부를 확인하세요. 발행한 건은 처음 발행 금액, "
                "감액·취소 차액은 수정세금계산서 발행일이 속한 기간에 들어갑니다."])
    filename = f"랜서노트_{year}_{half}기_부가세.csv"
    return Response(
        content="\ufeff" + buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{urlquote(filename)}"},
    )
