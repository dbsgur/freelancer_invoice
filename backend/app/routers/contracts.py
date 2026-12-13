from datetime import date

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from ..deps import DB, CurrentUser, get_owned
from ..models import Client, Contract, Quote
from ..schemas import ContractIn, ContractOut, StatusIn

router = APIRouter(prefix="/api/contracts", tags=["contracts"])

CONTRACT_STATUSES = {"draft", "sent", "signed", "cancelled"}


def _validate_refs(db, body: ContractIn, user) -> None:
    get_owned(db, Client, body.client_id, user)
    if body.quote_id is not None:
        get_owned(db, Quote, body.quote_id, user)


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
    if contract.status == "signed":
        raise HTTPException(status.HTTP_409_CONFLICT, "서명된 계약서는 수정할 수 없습니다.")
    _validate_refs(db, body, user)
    for k, v in body.model_dump().items():
        setattr(contract, k, v)
    db.commit()
    return contract


@router.patch("/{contract_id}/status", response_model=ContractOut)
def set_status(contract_id: int, body: StatusIn, user: CurrentUser, db: DB):
    if body.status not in CONTRACT_STATUSES:
        raise HTTPException(422, "알 수 없는 상태입니다.")
    contract = get_owned(db, Contract, contract_id, user)
    contract.status = body.status
    contract.signed_at = date.today() if body.status == "signed" else None
    db.commit()
    return contract


@router.delete("/{contract_id}", status_code=204)
def delete_contract(contract_id: int, user: CurrentUser, db: DB):
    db.delete(get_owned(db, Contract, contract_id, user))
    db.commit()
