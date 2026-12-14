from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from ..contract_template import DEFAULT_TEMPLATE, PLACEHOLDERS, unknown_placeholders
from ..deps import DB, CurrentUser, ProUser
from ..models import User
from ..schemas import ContractTemplateIn, ContractTemplateOut, LoginIn, ProfileIn, SignupIn, TokenOut, UserOut
from ..security import create_token, hash_password, verify_password

# 없는 이메일도 같은 시간만큼 해시를 계산해, 응답 시간으로 가입 여부를 알 수 없게 한다.
_DUMMY_HASH = hash_password("timing-equalizer")

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/signup", response_model=TokenOut, status_code=201)
def signup(body: SignupIn, db: DB):
    email = body.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "이미 가입된 이메일입니다.")
    user = User(email=email, password_hash=hash_password(body.password), name=body.name)
    db.add(user)
    db.commit()
    return TokenOut(access_token=create_token(user.id))


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, db: DB):
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    ok = verify_password(body.password, user.password_hash if user else _DUMMY_HASH)
    if not user or not ok:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "이메일 또는 비밀번호가 올바르지 않습니다.")
    return TokenOut(access_token=create_token(user.id))


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser):
    return user


@router.put("/me", response_model=UserOut)
def update_me(body: ProfileIn, user: CurrentUser, db: DB):
    for k, v in body.model_dump().items():
        setattr(user, k, v)
    db.commit()
    return user


def _template_out(user) -> ContractTemplateOut:
    saved = bool(user.contract_template)
    return ContractTemplateOut(
        template=user.contract_template if saved else DEFAULT_TEMPLATE,
        is_custom=saved and user.plan == "pro", has_saved=saved,
        default=DEFAULT_TEMPLATE, placeholders=PLACEHOLDERS,
    )


@router.get("/me/contract-template", response_model=ContractTemplateOut)
def get_contract_template(user: CurrentUser):
    return _template_out(user)


@router.put("/me/contract-template", response_model=ContractTemplateOut)
def put_contract_template(body: ContractTemplateIn, user: ProUser, db: DB):
    if unknown := unknown_placeholders(body.template):
        raise HTTPException(422, "치환자 오타로 보여요: " + ", ".join(unknown) + " — 위 목록의 이름과 똑같이 써 주세요. 그대로 두면 계약서에 글자 그대로 찍힙니다.")
    user.contract_template = None if body.template.strip() == DEFAULT_TEMPLATE.strip() else body.template
    db.commit()
    return _template_out(user)


@router.delete("/me/contract-template", response_model=ContractTemplateOut)
def reset_contract_template(user: CurrentUser, db: DB):
    user.contract_template = None
    db.commit()
    return _template_out(user)
