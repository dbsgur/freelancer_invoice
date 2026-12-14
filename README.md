# 랜서노트 (lancer_invoice)

1인 프리랜서를 위한 **견적서 · 계약서 · 입금 관리** 웹앱. FastAPI + React(Vite, TypeScript).

테마: 파랑(브랜드·주요 액션) / 흰색(바탕) / 금색(프로 플랜·강조 포인트).

## 기능

- **거래처** 관리 (무료 플랜 3곳 제한 → 프로 무제한)
- **견적서**: 품목·수량·단가 입력 시 공급가액/부가세(10%)/합계 자동 계산, 연도별 번호(`Q-2026-0001`), 상태(작성 중·발송·승인·거절), 복제, 인쇄·PDF 저장
- **계약서**: 견적서에서 표준 조항(업무 범위·금액·검수·저작권·해지) 자동 생성 후 편집, 서명 완료 시 잠금
- **청구·입금**: 견적서에서 청구서 생성, 분할 입금 기록, 미입금/부분 입금/연체/입금 완료 자동 판정, 입금 안내 문자 복사
- **대시보드**: 미수금, 연체, 이번 달 입금, 진행 중 견적, 최근 6개월 입금 그래프
- **요금제**: 무료 / 프로(월 9,900원) — 현재는 데모로 버튼 클릭 시 플랜 변경

## 실행

```bash
# 백엔드 (Python 3.12+)
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/uvicorn app.main:app --reload --port 8000

# 프론트엔드 (Node 20.19+ / 22+, .nvmrc 참고)
cd frontend
npm install
npm run dev   # http://localhost:5173 — /api 는 8000번으로 프록시
```

테스트: `cd backend && .venv/bin/python -m pytest -q`

### 환경 변수 (backend)

| 이름 | 기본값 | 설명 |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite:///./lancer.db` | SQLAlchemy URL (운영은 PostgreSQL 권장) |
| `SECRET_KEY` | 개발용 값 | JWT 서명 키 — 운영에서 반드시 교체 |
| `CORS_ORIGINS` | `http://localhost:5173` | 쉼표 구분 |
| `FREE_CLIENT_LIMIT` | `3` | 무료 플랜 거래처 수 |

## 구조

```
backend/app
  models.py        User, Client, Quote(+Item), Contract, Invoice(+Payment)
  routers/         auth, clients, quotes, contracts, invoices, dashboard, billing
  numbering.py     사용자·연도별 문서 번호
backend/tests      흐름·권한 격리·요금제 한도 테스트
frontend/src
  pages/           화면별 컴포넌트
  components/      레이아웃, 배지·모달 등 공용 UI
  index.css        색 토큰(파랑/흰색/금색)과 전체 스타일
```

## 다음 할 일

- [ ] 결제 연동(토스페이먼츠·포트원 정기결제) — `routers/billing.py`의 `change_plan`을 웹훅 확인 방식으로 교체
- [ ] 견적서·계약서 공유 링크(고객이 로그인 없이 보고 승인/전자서명)
- [ ] 입금 기한 알림 메일
- [ ] Alembic 마이그레이션 (현재는 시작 시 `create_all`)
- [ ] 세금계산서 발행 여부 체크
