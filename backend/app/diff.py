"""견적서 수정 전후 비교: 고객이 수정을 요청할 때 본 내용(스냅숏) → 지금 내용."""
import json

from .models import _parties
from collections import defaultdict, deque

TAX_LABEL = {"vat": "부가세 10% 별도", "withholding": "원천징수 3.3%", "none": "세금 없음"}


def _date(v: str | None) -> str:
    if not v:
        return "없음"
    y, m, d = v.split("-")
    return f"{int(y)}. {int(m)}. {int(d)}."


def quote_changes(quote) -> dict | None:
    """바뀐 게 없거나(같은 버전) 이미 결론 난 견적서면 None."""
    if not quote.change_snapshot or quote.status not in ("draft", "sent"):
        return None
    snap = json.loads(quote.change_snapshot)
    if snap.get("version") == quote.version:
        return None

    # 1) 똑같은 줄(이름·수량·단가)부터 짝짓고, 2) 남은 것끼리 이름으로 짝짓는다.
    #    같은 이름 줄이 여러 개일 때 순서가 바뀌었다고 '바뀜'으로 잘못 표시하지 않게.
    left = [tuple(x) for x in snap["items"]]
    rows: list[dict | None] = [None] * len(quote.items)
    for n, i in enumerate(quote.items):
        key = (i.description, i.quantity, i.unit_price)
        if key in left:
            left.remove(key)
            rows[n] = {"change": "same", "before": key}
    pool: dict[str, deque] = defaultdict(deque)
    for desc, qty, price in left:
        pool[desc].append((qty, price))
    items = []
    for n, i in enumerate(quote.items):
        after = {"description": i.description, "quantity": i.quantity, "unit_price": i.unit_price}
        row = rows[n]
        if row is None and pool[i.description]:
            qty, price = pool[i.description].popleft()
            row = {"change": "changed", "before": (i.description, qty, price)}
        if row is None:
            items.append({"change": "added", "description": i.description, "after": after})
            continue
        desc, qty, price = row["before"]
        items.append({"change": row["change"], "description": i.description, "after": after,
                      "before": {"description": desc, "quantity": qty, "unit_price": price}})
    for desc, rest in pool.items():
        for qty, price in rest:
            items.append({"change": "removed", "description": desc,
                          "before": {"description": desc, "quantity": qty, "unit_price": price}})

    parties = {k: " · ".join(str(x) for x in v if x) for k, v in _parties(quote).items()}
    extra = []  # 예전 스냅숏에는 없는 항목 — 있을 때만 비교
    if "issue_date" in snap:
        extra.append(("발행일", _date(snap["issue_date"]), _date(quote.issue_date.isoformat())))
    for key, label in (("client", "받는 곳"), ("provider", "공급자")):
        if key in snap.get("parties", {}):
            extra.append((label, snap["parties"][key] or "없음", parties[key] or "없음"))
    fields = []
    for label, before, after in (
        *extra,
        ("제목", snap["title"], quote.title),
        ("유효기간", _date(snap["valid_until"]), _date(quote.valid_until.isoformat() if quote.valid_until else None)),
        ("세금", TAX_LABEL.get(snap["tax_mode"], snap["tax_mode"]), TAX_LABEL.get(quote.tax_mode, quote.tax_mode)),
        ("비고", snap["notes"] or "없음", quote.notes or "없음"),
    ):
        if before != after:
            fields.append({"label": label, "before": before, "after": after})

    if not fields and all(x["change"] == "same" for x in items) and snap["total"] == quote.total:
        return None  # 저장만 다시 했고 고객에게 보이는 내용은 그대로

    return {
        "requested_at": snap.get("requested_at"), "requested_by": snap.get("requested_by"),
        "message": snap.get("message"), "items": items, "fields": fields,
        "total_before": snap["total"], "total_after": quote.total,
    }
