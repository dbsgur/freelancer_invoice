"""문서 상태 전이 규칙. 표에 없는 전이는 409.

승인된 견적서·서명된 계약서는 되돌릴 수 없다(수정 잠금 우회 방지).
"""
from fastapi import HTTPException, status

QUOTE = {
    "draft": {"sent", "accepted", "rejected"},
    "sent": {"draft", "accepted", "rejected"},
    "rejected": {"draft"},
    "accepted": set(),
}

CONTRACT = {
    "draft": {"sent", "signed", "cancelled"},
    "sent": {"draft", "signed", "cancelled"},
    "signed": {"cancelled"},
    "cancelled": set(),
}

LABELS = {
    "draft": "작성 중", "sent": "발송", "accepted": "승인", "rejected": "거절",
    "signed": "서명 완료", "cancelled": "해지",
}


def check(table: dict[str, set[str]], current: str, new: str) -> None:
    if new not in table:
        raise HTTPException(422, "알 수 없는 상태입니다.")
    if new == current:
        return
    if new not in table[current]:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"'{LABELS[current]}' 상태에서 '{LABELS[new]}'(으)로 바꿀 수 없습니다.",
        )
