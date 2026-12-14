from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from .. import transitions
from ..config import today
from ..deps import DB, CurrentUser, get_owned
from ..models import Client, Contract, Quote
from ..schemas import ContractIn, ContractOut, StatusIn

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
        .options(selectinload(Contract.client))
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
    _validate_refs(db, body, user, self_id=contract.id)
    for k, v in body.model_dump().items():
        setattr(contract, k, v)
    db.commit()
    return contract


@router.patch("/{contract_id}/status", response_model=ContractOut)
def set_status(contract_id: int, body: StatusIn, user: CurrentUser, db: DB):
    contract = get_owned(db, Contract, contract_id, user)
    transitions.check(transitions.CONTRACT, contract.status, body.status)
    contract.status = body.status
    if body.status == "signed" and contract.signed_at is None:
        contract.signed_at = today()  # 최초 서명일만 기록, 해지돼도 남긴다
    db.commit()
    return contract


@router.delete("/{contract_id}", status_code=204)
def delete_contract(contract_id: int, user: CurrentUser, db: DB):
    contract = get_owned(db, Contract, contract_id, user)
    if _locked(contract):
        raise HTTPException(status.HTTP_409_CONFLICT, "서명된 계약서는 삭제할 수 없습니다.")
    db.delete(contract)
    db.commit()
