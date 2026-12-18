from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from .. import transitions
from ..config import today
from ..deps import DB, CurrentUser, get_owned
from ..models import Client, Contract, Quote
from ..schemas import ContractIn, ContractOut, StatusIn
from .sharing import _amendment_signable

router = APIRouter(prefix="/api/contracts", tags=["contracts"])


def _validate_refs(db, body: ContractIn, user, self_id: int | None = None) -> None:
    get_owned(db, Client, body.client_id, user)
    if body.quote_id is not None:
        quote = get_owned(db, Quote, body.quote_id, user)
        if quote.client_id != body.client_id:
            raise HTTPException(422, "견적서의 거래처와 계약서의 거래처가 다릅니다.")
        # 견적서 하나에 유효한 계약서는 하나 (to_contract 와 같은 규칙)
        dup = db.scalar(select(Contract.id).where(
            Contract.quote_id == quote.id, Contract.status != "cancelled", Contract.id != (self_id or 0)
        ))
        if dup:
            raise HTTPException(status.HTTP_409_CONFLICT, "이 견적서로 만든 계약서가 이미 있습니다.")


def _locked(contract: Contract) -> bool:
    """한 번이라도 서명된 계약서는 (해지 후에도) 내용·삭제가 잠긴다."""
    return contract.signed_at is not None or contract.status == "signed"


@router.get("", response_model=list[ContractOut])
def list_contracts(user: CurrentUser, db: DB):
    return db.scalars(
        select(Contract)
        .where(Contract.user_id == user.id)
        .options(selectinload(Contract.client), selectinload(Contract.parent), selectinload(Contract.amendments))
        .order_by(Contract.id.desc())
    ).all()


@router.post("", response_model=ContractOut, status_code=201)
def create_contract(body: ContractIn, user: CurrentUser, db: DB):
    _validate_refs(db, body, user)
    contract = Contract(user_id=user.id, **body.model_dump())
    db.add(contract)
    db.commit()
    return contract


@router.get("/{contract_id}", response_model=ContractOut)
def get_contract(contract_id: int, user: CurrentUser, db: DB):
    return get_owned(db, Contract, contract_id, user)


@router.put("/{contract_id}", response_model=ContractOut)
def update_contract(contract_id: int, body: ContractIn, user: CurrentUser, db: DB):
    contract = get_owned(db, Contract, contract_id, user)
    if _locked(contract) or contract.status == "cancelled":
        raise HTTPException(status.HTTP_409_CONFLICT, "서명되었거나 해지된 계약서는 수정할 수 없습니다.")
    if contract.parent_id is not None and body.client_id != contract.client_id:
        raise HTTPException(422, "변경 계약서의 거래처는 원계약과 같아야 합니다.")
    _validate_refs(db, body, user, self_id=contract.id)
    for k, v in body.model_dump().items():
        setattr(contract, k, v)
    db.commit()
    return contract


@router.patch("/{contract_id}/status", response_model=ContractOut)
def set_status(contract_id: int, body: StatusIn, user: CurrentUser, db: DB):
    contract = get_owned(db, Contract, contract_id, user)
    transitions.check(transitions.CONTRACT, contract.status, body.status)
    if body.status in ("sent", "signed"):
        _amendment_signable(contract)
    contract.status = body.status
    if body.status == "signed" and contract.signed_at is None:
        contract.signed_at = today()  # 최초 서명일만 기록, 해지돼도 남긴다
    db.commit()
    return contract


AMEND_TEMPLATE = """변경 계약서

본 계약은 {client}(이하 "갑")과 {provider}(이하 "을")이 {signed} 체결한 「{title}」(이하 "원계약")의 내용 일부를 아래와 같이 변경하기 위하여 체결한다.

제1조 (변경 내용)
  - 변경 전:
  - 변경 후:

제2조 (계약 금액)
  변경 전 {amount}원 → 변경 후 {amount}원
  (금액이 바뀌면 위 숫자와 계약 금액 칸을 함께 고쳐 주세요. 바뀌지 않으면 "변경 없음"으로 적어 주세요)

제3조 (효력)
  이 변경 계약서에 정하지 않은 사항은 원계약에 따른다. 원계약과 이 계약서의 내용이 다르면 이 계약서를 따른다.

{today}
"""


@router.post("/{contract_id}/amend", response_model=ContractOut, status_code=201)
def amend_contract(contract_id: int, user: CurrentUser, db: DB):
    """서명된 계약서의 변경 계약서. 원계약은 잠긴 채로 두고, 바뀐 내용만 새로 서명받는다."""
    contract = get_owned(db, Contract, contract_id, user)
    root = contract.parent if contract.parent is not None else contract  # 변경의 변경도 원계약에 붙인다
    if root.status != "signed":
        raise HTTPException(status.HTTP_409_CONFLICT, "서명된 계약서만 변경 계약서를 만들 수 있습니다.")
    if any(a.status in ("draft", "sent") for a in root.amendments):
        raise HTTPException(status.HTTP_409_CONFLICT, "아직 서명받지 않은 변경 계약서가 있습니다. 그걸 먼저 마무리하세요.")
    # 지금 유효한 조건: 마지막으로 서명된 변경 계약서, 없으면 원계약
    current = next((a for a in reversed(root.amendments) if a.status == "signed"), root)
    d = today()
    amendment = Contract(
        user_id=user.id, client_id=root.client_id, parent_id=root.id,
        title=f"[변경] {root.title}"[:200], amount=current.amount,
        start_date=current.start_date, end_date=current.end_date,
        body=AMEND_TEMPLATE.format(
            client=root.client.company or root.client.name, provider=user.business_name or user.name,
            signed=f"{root.signed_at.year}년 {root.signed_at.month}월 {root.signed_at.day}일" if root.signed_at else "",
            title=root.title, amount=f"{current.amount:,}", today=f"{d.year}년 {d.month}월 {d.day}일",
        ),
    )
    db.add(amendment)
    db.commit()
    db.refresh(amendment)
    return amendment


@router.delete("/{contract_id}", status_code=204)
def delete_contract(contract_id: int, user: CurrentUser, db: DB):
    contract = get_owned(db, Contract, contract_id, user)
    if _locked(contract):
        raise HTTPException(status.HTTP_409_CONFLICT, "서명된 계약서는 삭제할 수 없습니다.")
    db.delete(contract)
    db.commit()
