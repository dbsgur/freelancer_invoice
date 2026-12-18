"""견적서 수정 전후 비교: 고객이 수정을 요청할 때 본 내용(스냅숏) → 지금 내용."""
import json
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

    pool: dict[str, deque] = defaultdict(deque)
    for desc, qty, price in snap["items"]:
        pool[desc].append((qty, price))
    items = []
    for i in quote.items:
        after = {"description": i.description, "quantity": i.quantity, "unit_price": i.unit_price}
        if pool[i.description]:
            qty, price = pool[i.description].popleft()
            same = (qty, price) == (i.quantity, i.unit_price)
            items.append({"change": "same" if same else "changed", "description": i.description, "after": after,
                          "before": {"description": i.description, "quantity": qty, "unit_price": price}})
        else:
            items.append({"change": "added", "description": i.description, "after": after})
    for desc, left in pool.items():
        for qty, price in left:
            items.append({"change": "removed", "description": desc,
                          "before": {"description": desc, "quantity": qty, "unit_price": price}})

    fields = []
    for label, before, after in (
        ("제목", snap["title"], quote.title),
        ("유효기간", _date(snap["valid_until"]), _date(quote.valid_until.isoformat() if quote.valid_until else None)),
        ("세금", TAX_LABEL.get(snap["tax_mode"], snap["tax_mode"]), TAX_LABEL.get(quote.tax_mode, quote.tax_mode)),
        ("비고", snap["notes"] or "없음", quote.notes or "없음"),
    ):
        if before != after:
            fields.append({"label": label, "before": before, "after": after})

    return {
        "requested_at": snap.get("requested_at"), "requested_by": snap.get("requested_by"),
        "message": snap.get("message"), "items": items, "fields": fields,
        "total_before": snap["total"], "total_after": quote.total,
    }
