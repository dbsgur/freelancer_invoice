"""계약서 본문 템플릿.

사용자(프로)가 기본 조항을 직접 고칠 수 있다. 치환자는 아래 다섯 개만 허용하고
정규식으로 바꾼다 — str.format 계열은 {x.__class__} 같은 속성 접근이 가능해 쓰지 않는다.
"""
import difflib
import re

PLACEHOLDERS = {
    "의뢰인": "고객(갑) 이름 — 회사명이 있으면 회사명",
    "수급인": "내 이름 — 상호가 있으면 상호",
    "업무범위": "견적서 품목 목록",
    "계약금액": "계약 금액 문구 (세금 방식에 맞게)",
    "입금계좌": "설정의 입금 계좌",
    "계약일": "계약서를 만든 날짜",
    "수급인사업자번호": "설정의 사업자등록번호 (없으면 '없음')",
    "의뢰인연락처": "고객 전화번호·이메일",
}

DEFAULT_TEMPLATE = """제1조 (목적)
본 계약은 의뢰인 {의뢰인}(이하 "갑")이 수급인 {수급인}(이하 "을")에게 아래 업무를 위탁하고, 을이 이를 수행함에 있어 필요한 사항을 정한다.

제2조 (업무 범위)
{업무범위}

제3조 (계약 금액)
{계약금액}

제4조 (대금 지급)
갑은 을이 발행한 청구서의 지급 기한 내에 을의 계좌({입금계좌})로 대금을 지급한다.

제5조 (검수 및 수정)
갑은 결과물 수령 후 7일 이내에 검수하며, 범위 내 수정은 2회까지 무상으로 한다.

제6조 (저작권)
결과물의 저작재산권은 대금 완납 시 갑에게 이전된다. 을은 포트폴리오 용도로 결과물을 사용할 수 있다.

제7조 (계약 해지)
일방이 본 계약을 위반하고 시정 요구 후 7일 이내에 시정하지 않으면 상대방은 계약을 해지할 수 있으며, 해지 시점까지 수행한 업무에 대한 대금은 정산한다.

제8조 (기타)
본 계약에 정하지 않은 사항은 상호 협의하여 정한다.
"""

_PATTERN = re.compile(r"\{(" + "|".join(PLACEHOLDERS) + r")\}")
MAX_TEMPLATE_LENGTH = 20_000


_ANY = re.compile(r"\{([^{}\n]{1,30})\}")


def unknown_placeholders(template: str) -> list[str]:
    """{계약 금액}·{의뢰 인}·{게약금액}처럼 치환자를 잘못 쓴 것만 골라낸다.

    "별첨 {첨부 1} 참조" 같은 평범한 중괄호 문구는 그대로 둔다 (화면에서만 안내).
    """
    seen: list[str] = []
    for m in _ANY.finditer(template):
        name = m.group(1)
        if name in PLACEHOLDERS or m.group(0) in seen:
            continue
        squeezed = re.sub(r"\s+", "", name)
        # 비슷한지 보는 건 치환자 최소 길이(3자) 이상일 때만: {계약}·{의뢰} 같은 짧은 낱말은 평범한 문구로 둔다
        similar = len(squeezed) >= 3 and difflib.get_close_matches(squeezed, PLACEHOLDERS, n=1, cutoff=0.75)
        if squeezed in PLACEHOLDERS or similar:
            seen.append(m.group(0))
    return seen


def render(template: str, values: dict[str, str]) -> str:
    return _PATTERN.sub(lambda m: values[m.group(1)], template)
