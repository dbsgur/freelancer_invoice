<div align="center">

<img src="frontend/public/favicon.svg" width="72" alt="랜서노트 로고" />

# 랜서노트 · freelancer_invoice

**1인 프리랜서를 위한 견적서 · 계약서 · 입금 관리**

견적서를 쓰면 계약서와 청구서가 따라오고, 입금을 기록하면 미수금과 연체가 알아서 정리됩니다.

![FastAPI](https://img.shields.io/badge/FastAPI-0.168-1544b8?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-19-1544b8?logo=react&logoColor=white)
![TypeScript](https://img.shields.io/badge/TypeScript-7-1544b8?logo=typescript&logoColor=white)
![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2.1-1544b8)
![PRO](https://img.shields.io/badge/PRO-월_9,900원-d4a63a)

<img src="docs/screenshots/dashboard.png" alt="대시보드" width="900" />

</div>

---

## 왜 만들었나

프리랜서의 돈 관리는 보통 이렇게 흩어져 있습니다 — 견적은 엑셀, 계약서는 한글 파일, 입금 확인은 은행 앱, "그 건 돈 들어왔나?"는 기억.
랜서노트는 **견적 → 계약 → 청구 → 입금**을 한 흐름으로 묶어, 받을 돈이 얼마고 누가 늦고 있는지를 첫 화면에서 보여줍니다.

```
견적서 작성 ──▶ 계약서 생성 (표준 조항 자동 채움) ──▶ 서명 완료 · 잠금
 (부가세 / 3.3%)
     │
     └──────▶ 청구서 생성 (착수금·잔금 분할) ──▶ 입금 기록 ──▶ 미입금 / 부분 입금 / 연체 / 완료
```

## 주요 기능

| | 기능 | 설명 |
|---|---|---|
| 📊 | **대시보드** | 미수금 · 연체 · 이번 달 입금 · 진행 중 견적, 최근 6개월 입금 그래프 |
| 🧾 | **견적서** | 품목 × 수량 × 단가 → 합계 자동 계산. 세금은 **부가세 10% / 원천징수 3.3% / 없음** 중 선택, `Q-2026-0001` 연도별 번호, 복제, PDF 저장 |
| ✍️ | **계약서** | 견적서에서 한 번에 생성 — 업무 범위·금액(원천징수 문구 포함)·대금 지급·검수·저작권·해지 조항 자동 작성, 서명하면 수정·삭제 잠금 |
| ✂️ | **분할 청구** | 착수금 50 · 잔금 50 같은 프리셋, 원 단위 절사 차액은 마지막 회차로, 이미 청구한 금액은 빼고 남은 금액만 — 이중 청구 없음 |
| 💰 | **청구·입금** | 청구서 PDF, 나눠 받은 입금 기록, 상태 자동 판정(연체 포함, 한국 시간 기준), 초과·미래 입금 방지, 입금 안내 문자 복사 |
| 🔗 | **고객 공유 링크** <sup>PRO</sup> | 로그인 없이 견적 승인 · 계약 서명 · 수정 요청. 공유 뒤 내용이 바뀌면 다시 확인받고(문서 버전), 이름 · 한국 시간 · IP · 버전을 **전자 동의 기록**으로 남김 |
| 🔁 | **정기 청구** <sup>PRO</sup> | 월 유지보수 · 리테이너 — 청구서에서 "매달 반복", 발행일이 지나면 대시보드에서 한 번에 만들기(중복 없음, 말일 처리, 지운 달은 건너뜀) |
| 💸 | **청구서 공유 · "입금했어요"** <sup>PRO</sup> | 고객이 계좌를 복사하고 입금을 알리면, 통장 확인 후 한 번에 입금 기록 — 확인 전엔 미수금 그대로 |
| ⏳ | **답 기다리는 견적** | 보낸 지 7일 넘게 답이 없거나 유효기간이 임박한 견적을 모아 메일 · 문구 복사 · 14일 연장 |
| 🧾 | **세금계산서 체크 · 부가세 CSV** <sup>PRO</sup> | 부가세 청구서마다 발행일 기록, "미발행" 필터, 1기 · 2기 부가세 자료 |
| 🔔 | **고객 응답 · 입금 알림** | 대시보드에 승인 · 서명 · 수정 요청이 모이고 다음 단계 버튼으로 이어짐. 연체 · 기한 임박 청구서는 메일 · 카톡 문구로 안내하고 보낸 시각을 기록 |
| 🧮 | **종합소득세 CSV** <sup>PRO</sup> | 연간 입금 내역 — 공급가액 · 부가세 · 원천징수세액을 견적서 금액 그대로 나누고, 거래처 사업자번호까지 |
| 📝 | **계약서 기본 조항** <sup>PRO</sup> | 내 방식대로 조항 편집, 치환자 클릭 삽입 · 예시 미리 보기 · 오타 검사 |
| 👥 | **거래처** | 담당자 · 회사 · 사업자번호 · 메모, 거래처별 거래 이력(누적 청구 · 평균 입금 소요 · 기한 대비 지연), 자주 쓰는 품목 |
| ⭐ | **요금제** | 무료(거래처 3곳, 2회 분할) / <b>프로</b>(거래처 무제한, 최대 12회 분할, 월 9,900원) |

## 화면

### 견적서 — 작성하면 바로 문서가 됩니다
| 작성 | 출력 (인쇄 · PDF) |
|---|---|
| <img src="docs/screenshots/quote-edit.png" alt="견적서 작성" /> | <img src="docs/screenshots/quote-full.png" alt="견적서 출력" /> |

### 분할 청구 — 착수금·잔금을 한 번에
<img src="docs/screenshots/split-modal.png" alt="분할 청구" width="900" />

### 계약서 — 견적 내용으로 조항이 채워집니다
<img src="docs/screenshots/contract.png" alt="계약서" width="900" />

### 청구·입금 — 받을 돈만 모아 보고, 나눠 받은 돈도 기록
| 청구서 목록 | 입금 기록 · 안내 문자 |
|---|---|
| <img src="docs/screenshots/invoices.png" alt="청구서 목록" /> | <img src="docs/screenshots/invoice-detail.png" alt="청구서 상세" /> |

<details>
<summary>청구서 인쇄 · PDF 출력 화면</summary>

<img src="docs/screenshots/invoice-print.png" alt="청구서 인쇄" width="900" />
</details>

### 고객 공유 링크 — 로그인 없이 승인 · 서명
| 견적 승인 (전자 동의 기록) | 계약 서명 |
|---|---|
| <img src="docs/screenshots/public-quote-full.png" alt="공개 견적서" /> | <img src="docs/screenshots/public-contract-full.png" alt="공개 계약서" /> |

고객이 수정을 요청하면 견적서에 바로 뜨고, 고쳐 저장하면 같은 링크에서 새 내용을 보게 됩니다.

<img src="docs/screenshots/quote-change.png" alt="수정 요청" width="900" />

### 청구서 공유 · 입금 알림 — "입금했어요"를 누르면 확인 한 번으로 기록
| 고객이 보는 청구서 | 확인하고 입금 기록 |
|---|---|
| <img src="docs/screenshots/public-invoice-full.png" alt="공개 청구서" /> | <img src="docs/screenshots/invoice-claim.png" alt="입금 알림 확인" /> |

### 정기 청구 · 목록 검색
| 정기 청구 관리 · 세금계산서 미발행 필터 | 견적서 목록 (유효기간 · 만료) |
|---|---|
| <img src="docs/screenshots/invoices-recurring.png" alt="정기 청구" /> | <img src="docs/screenshots/quotes.png" alt="견적서 목록" /> |

### 거래처 이력 · 계약서 기본 조항
| 거래처 상세 | 계약서 조항 편집 |
|---|---|
| <img src="docs/screenshots/client-detail.png" alt="거래처 상세" /> | <img src="docs/screenshots/settings-template.png" alt="계약서 조항 편집" /> |

### 거래처 · 설정과 요금제
| 거래처 | 설정 · 요금제 |
|---|---|
| <img src="docs/screenshots/clients.png" alt="거래처" /> | <img src="docs/screenshots/settings.png" alt="설정과 요금제" /> |

<details>
<summary>로그인 · 가입 화면</summary>

<img src="docs/screenshots/signup.png" alt="가입 화면" width="900" />
</details>

## 디자인

| 색 | 값 | 쓰는 곳 |
|---|---|---|
| ![](https://img.shields.io/badge/-%20%20%20%20%20-0a1f52) 네이비 | `#0a1f52` | 사이드바, 문서 머리 선 |
| ![](https://img.shields.io/badge/-%20%20%20%20%20-1544b8) 블루 | `#1544b8` | 주요 버튼, 강조 카드, 선택 상태 |
| ![](https://img.shields.io/badge/-%20%20%20%20%20-f6f8fc) 화이트 | `#ffffff` / `#f6f8fc` | 카드 / 바탕 |
| ![](https://img.shields.io/badge/-%20%20%20%20%20-d4a63a) 골드 | `#d4a63a` | PRO 배지·업그레이드 버튼, 문서 합계 강조선 — **아껴서** |

글꼴은 Pretendard, 숫자는 고정폭(tabular)으로 금액 열이 흔들리지 않게 맞췄습니다. 토큰은 [`frontend/src/index.css`](frontend/src/index.css) 맨 위에 있습니다.

## 빠르게 실행하기

**필요:** Python 3.12+, Node 20.19+ (`.nvmrc` = 24)

```bash
# 1) 백엔드 — http://localhost:8000 (API 문서: /docs)
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
APP_ENV=development .venv/bin/uvicorn app.main:app --reload --port 8000

# 2) 프론트엔드 — http://localhost:5173 (/api 는 8000으로 프록시)
cd frontend
nvm use && npm install && npm run dev
```

테스트:

```bash
cd backend && .venv/bin/python -m pytest -q
```

### 환경 변수 (backend)

| 이름 | 기본값 | 설명 |
| --- | --- | --- |
| `APP_ENV` | `production` | 개발할 때만 `development`. 그 외에는 `SECRET_KEY`가 없으면 서버가 시작되지 않음 |
| `DATABASE_URL` | `sqlite:///./lancer.db` | SQLAlchemy URL (운영은 PostgreSQL 권장) |
| `SECRET_KEY` | (개발 모드 전용 값) | JWT 서명 키, 32자 이상 — **운영에서 필수** |
| `CORS_ORIGINS` | `http://localhost:5173` | 쉼표로 구분 |
| `FREE_CLIENT_LIMIT` | `3` | 무료 플랜 거래처 수 |
| `APP_TZ` | `Asia/Seoul` | 연체·이번 달·발행일 기준 시간대 |

## 구조

```
backend/
  app/
    models.py        User · Client · Quote(+Item) · Contract · Invoice(+Payment) · ItemPreset
    routers/         auth · clients · quotes · contracts · invoices · dashboard · billing
                     sharing(공유 링크) · presets(자주 쓰는 품목) · reports(CSV) · recurring(정기 청구)
    contract_template.py  계약서 조항 템플릿 · 치환자
    tax.py           부가세·원천징수 정수 계산 (frontend/src/tax.ts 와 같은 규칙)
    transitions.py   문서 상태 전이 표 (승인·서명은 되돌릴 수 없음)
    migrate.py       시작 시 멱등 마이그레이션 (Alembic 도입 전까지)
    numbering.py     사용자·연도별 문서 번호 (삭제해도 중복 없음)
    security.py      PBKDF2 비밀번호 해시, JWT
  tests/             흐름 · 데이터 격리 · 요금제 · 공유 · 정기 청구 · 버그 회귀 테스트 (72개)
frontend/
  src/
    pages/           화면별 컴포넌트
    components/      레이아웃 · 배지 · 모달 등 공용 UI
    index.css        색 토큰과 전체 스타일 (인쇄용 스타일 포함)
docs/screenshots/    README 이미지
```

### API 한눈에

| 메서드 | 경로 | 설명 |
|---|---|---|
| `POST` | `/api/auth/signup` · `/login` | 가입 · 로그인 (JWT) |
| `GET·PUT` | `/api/auth/me` | 내 사업자 정보 |
| `CRUD` | `/api/clients` | 거래처 |
| `CRUD` | `/api/quotes` | 견적서 (+ `/status`, `/duplicate`) |
| `POST` | `/api/quotes/{id}/contract` | 견적서 → 계약서 |
| `POST` | `/api/quotes/{id}/invoice` | 견적서 → 청구서 (선택: `splits` 분할) |
| `CRUD` | `/api/contracts` | 계약서 (+ `/status`) |
| `CRUD` | `/api/invoices` | 청구서 |
| `POST·DELETE` | `/api/invoices/{id}/payments` | 입금 기록 |
| `POST` | `/api/invoices/{id}/reminded` | 입금 안내 보낸 시각 기록 |
| `PATCH` | `/api/invoices/{id}/tax-invoice` | 세금계산서 발행일 기록 |
| `POST` | `/api/invoices/{id}/claims/{cid}/confirm` · `/dismiss` | 고객 입금 알림 확인 · 닫기 |
| `CRUD` | `/api/recurring` (+ `GET /due`, `POST /generate`) | 정기 청구 (프로) |
| `GET` | `/api/dashboard/followups` | 답 기다리는 견적 |
| `POST` | `/api/quotes/{id}/followed-up` · `/extend` | 후속 연락 기록 · 유효기간 연장 |
| `GET·POST` | `/api/public/invoices/{token}` (+ `/claim`) | 고객용: 청구서 보기 · 입금 알림 |
| `GET` | `/api/dashboard` · `/reminders` · `/activity` | 대시보드 집계 · 입금 안내 대상 · 고객 응답 |
| `GET` | `/api/clients/{id}/summary` | 거래처별 거래 이력 |
| `CRUD` | `/api/presets` | 자주 쓰는 품목 |
| `POST·DELETE` | `/api/quotes/{id}/share` · `/api/contracts/{id}/share` | 공유 링크 만들기 · 끊기 (프로) |
| `GET·POST` | `/api/public/quotes/{token}` (+ `/accept`, `/request-change`) | 고객용: 견적 보기 · 승인 · 수정 요청 (로그인 없음) |
| `GET·POST` | `/api/public/contracts/{token}` (+ `/sign`) | 고객용: 계약서 보기 · 서명 |
| `GET·PUT·DELETE` | `/api/auth/me/contract-template` | 계약서 기본 조항 (편집은 프로) |
| `GET` | `/api/reports/income.csv?year=` · `/vat.csv?year=&half=` | 종합소득세 입금 내역 · 부가세 반기 자료 (프로) |
| `GET·POST` | `/api/billing/plans` · `/plan` | 요금제 |

## 로드맵

- [ ] 결제 연동 (토스페이먼츠 · 포트원 정기결제) — 지금은 데모라 버튼만 누르면 플랜이 바뀝니다
- [x] 고객용 공유 링크 — 로그인 없이 견적 승인 · 계약 서명 · 수정 요청
- [ ] 지급 기한 알림 메일 자동 발송 (지금은 메일 앱 · 문구 복사 + 보낸 기록)
- [ ] 직인 · 로고를 문서에 표시
- [ ] 경비 기록과 연간 손익
- [ ] Alembic 마이그레이션 (현재는 시작 시 `create_all`)
- [x] 세금계산서 발행 여부 체크 · 부가세 반기 자료
