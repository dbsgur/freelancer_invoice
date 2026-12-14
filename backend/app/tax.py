"""세금 계산. 모두 정수 연산으로 하고, 프론트엔드 frontend/src/tax.ts 와 규칙을 똑같이 맞춘다.

- 부가세(vat): 공급가액의 10%, 원 단위 미만 절사
- 원천징수(withholding): 사업소득 3% + 지방소득세(소득세의 10%), 각각 10원 미만 절사
- 없음(none): 세금 없이 공급가액 그대로
"""
from typing import Literal

TaxMode = Literal["vat", "withholding", "none"]


def vat(subtotal: int) -> int:
    return subtotal // 10


def withholding(subtotal: int) -> tuple[int, int]:
    income = subtotal * 3 // 100 // 10 * 10
    local = income // 10 // 10 * 10
    return income, local


def compute(subtotal: int, mode: str) -> dict[str, int]:
    """total = 청구할 금액(고객이 보내는 돈), net = 실제로 내 통장에 들어오는 돈."""
    if mode == "vat":
        v = vat(subtotal)
        return {"vat": v, "withholding": 0, "total": subtotal + v, "net": subtotal + v}
    if mode == "withholding":
        income, local = withholding(subtotal)
        w = income + local
        # 원천징수는 고객(지급자)이 떼고 신고·납부한다 → 청구·입금 금액은 세후 금액
        return {"vat": 0, "withholding": w, "total": subtotal - w, "net": subtotal - w}
    return {"vat": 0, "withholding": 0, "total": subtotal, "net": subtotal}
