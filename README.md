<div align="center">

<img src="frontend/public/logo.webp" width="128" alt="Lancer Note 로고 — 엽전을 문 금두꺼비 금화" />

# Lancer Note · 랜서노트

**1인 프리랜서를 위한 견적서 · 계약서 · 입금 관리**

견적서를 쓰면 계약서와 청구서가 따라오고, 입금을 기록하면 미수금과 연체가 알아서 정리됩니다.

![FastAPI](https://img.shields.io/badge/FastAPI-0.168-1544b8?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-19-1544b8?logo=react&logoColor=white)
![TypeScript](https://img.shields.io/badge/TypeScript-7-1544b8?logo=typescript&logoColor=white)
![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2.1-1544b8)
![PRO](https://img.shields.io/badge/PRO-월_9,900원-d4a63a)

<img src="docs/screenshots/dashboard.webp" alt="대시보드" width="900" />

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
| 📎 | **변경 계약서** | 서명 뒤 금액·범위·기간이 바뀌면 원계약은 잠근 채로 변경 계약서를 따로 만들어 서명받음 — 직전 조건(마지막으로 서명한 변경)으로 채워지고 원계약에 이력으로 남음 |
| ✂️ | **분할 청구** | 착수금 50 · 잔금 50 같은 프리셋, 원 단위 절사 차액은 마지막 회차로, 이미 청구한 금액은 빼고 남은 금액만 — 이중 청구 없음 |
| 💰 | **청구·입금** | 청구서 PDF, 나눠 받은 입금 기록, 상태 자동 판정(연체 포함, 한국 시간 기준), 초과·미래 입금 방지, 입금 안내 문자 복사 |
| ↩️ | **청구 취소 · 환불 · 감액** | 지우지 않고 '취소'로 남김(받은 돈은 환불로 기록, 되돌리기 가능), 부분 환불은 청구 금액도 같이 줄임 — 환불은 그 달 입금·세금 CSV에서 음수로 빠짐. 세금계산서 발행 뒤 금액이 바뀌면 **수정세금계산서 필요** 표시 |
| 🔗 | **고객 공유 링크** <sup>PRO</sup> | 로그인 없이 견적 승인 · 계약 서명 · 수정 요청. 공유 뒤 내용이 바뀌면 다시 확인받고(문서 버전), 이름 · 한국 시간 · IP · 버전을 **전자 동의 기록**으로 남김. 수정 요청 뒤 고친 견적은 **바뀐 품목·합계를 비교**해서 보여줌. 링크마다 **만료일 · 비밀번호**(5번 틀리면 15분 잠금) |
| 🔁 | **정기 청구** <sup>PRO</sup> | 월 유지보수 · 리테이너 — 청구서에서 "매달 반복", 발행일이 지나면 대시보드에서 한 번에 만들기(중복 없음, 말일 처리, 지운 달은 건너뜀) |
| 💸 | **청구서 공유 · "입금했어요"** <sup>PRO</sup> | 고객이 계좌를 복사하고 입금을 알리면, 통장 확인 후 한 번에 입금 기록 — 확인 전엔 미수금 그대로 |
| ⏳ | **답 기다리는 견적** | 보낸 지 7일 넘게 답이 없거나 유효기간이 임박한 견적을 모아 메일 · 문구 복사 · 14일 연장 |
| 🧾 | **세금계산서 체크 · 부가세 CSV** <sup>PRO</sup> | 부가세 청구서마다 발행일 기록, "미발행" 필터, 1기 · 2기 부가세 자료 |
| 🔔 | **고객 응답 · 입금 알림** | 대시보드에 승인 · 서명 · 수정 요청이 모이고 다음 단계 버튼으로 이어짐 — **메일로도 알림**(설정에서 끄기). 연체 · 기한 임박 청구서는 메일 · 카톡 문구로 안내하고 보낸 시각을 기록 |
| 🔑 | **계정** | 비밀번호 변경(다른 기기 로그아웃) · 메일로 재설정(30분 · 1회용 링크) · 내 데이터 전체 JSON 내보내기 |
| 🧮 | **종합소득세 CSV** <sup>PRO</sup> | 연간 입금 내역 — 공급가액 · 부가세 · 원천징수세액을 견적서 금액 그대로 나누고, 거래처 사업자번호까지 |
| 📝 | **계약서 기본 조항** <sup>PRO</sup> | 내 방식대로 조항 편집, 치환자 클릭 삽입 · 예시 미리 보기 · 오타 검사 |
| 👥 | **거래처** | 담당자 · 회사 · 사업자번호 · 메모, 거래처별 거래 이력(누적 청구 · 평균 입금 소요 · 기한 대비 지연), 자주 쓰는 품목 |
| ⭐ | **요금제** | 무료(거래처 3곳, 2회 분할) / <b>프로</b>(거래처 무제한, 최대 12회 분할, 월 9,900원) |

## 화면

### 견적서 — 작성하면 바로 문서가 됩니다
| 작성 | 출력 (인쇄 · PDF) |
|---|---|
| <img src="docs/screenshots/quote-edit.webp" alt="견적서 작성" /> | <img src="docs/screenshots/quote-full.webp" alt="견적서 출력" /> |

### 분할 청구 — 착수금·잔금을 한 번에
<img src="docs/screenshots/split-modal.webp" alt="분할 청구" width="900" />

### 계약서 — 견적 내용으로 조항이 채워집니다
<img src="docs/screenshots/contract.webp" alt="계약서" width="900" />

### 청구·입금 — 받을 돈만 모아 보고, 나눠 받은 돈도 기록
| 청구서 목록 | 입금 기록 · 안내 문자 |
|---|---|
| <img src="docs/screenshots/invoices.webp" alt="청구서 목록" /> | <img src="docs/screenshots/invoice-detail.webp" alt="청구서 상세" /> |

<details>
<summary>청구서 인쇄 · PDF 출력 화면</summary>

<img src="docs/screenshots/invoice-print.webp" alt="청구서 인쇄" width="900" />
</details>

### 고객 공유 링크 — 로그인 없이 승인 · 서명
| 견적 승인 (전자 동의 기록) | 계약 서명 |
|---|---|
| <img src="docs/screenshots/public-quote-full.webp" alt="공개 견적서" /> | <img src="docs/screenshots/public-contract-full.webp" alt="공개 계약서" /> |

고객이 수정을 요청하면 견적서에 바로 뜨고, 고쳐 저장하면 같은 링크에서 **바뀐 품목 · 합계를 비교**해서 보게 됩니다.

<img src="docs/screenshots/quote-change.webp" alt="수정 요청" width="900" />

### 청구서 공유 · 입금 알림 — "입금했어요"를 누르면 확인 한 번으로 기록
| 고객이 보는 청구서 | 확인하고 입금 기록 |
|---|---|
| <img src="docs/screenshots/public-invoice-full.webp" alt="공개 청구서" /> | <img src="docs/screenshots/invoice-claim.webp" alt="입금 알림 확인" /> |

### 청구 취소 · 부분 환불 · 링크 비밀번호
| 부분 환불 (받은 돈과 청구 금액이 함께 줄어듦) | 비밀번호가 걸린 공유 링크 |
|---|---|
| <img src="docs/screenshots/invoice-refund.webp" alt="부분 환불" /> | <img src="docs/screenshots/public-pin.webp" alt="공유 링크 비밀번호" /> |

### 정기 청구 · 목록 검색
| 정기 청구 관리 · 세금계산서 미발행 필터 | 견적서 목록 (유효기간 · 만료) |
|---|---|
| <img src="docs/screenshots/invoices-recurring.webp" alt="정기 청구" /> | <img src="docs/screenshots/quotes.webp" alt="견적서 목록" /> |

### 거래처 이력 · 계약서 기본 조항
| 거래처 상세 | 계약서 조항 편집 |
|---|---|
| <img src="docs/screenshots/client-detail.webp" alt="거래처 상세" /> | <img src="docs/screenshots/settings-template.webp" alt="계약서 조항 편집" /> |

### 거래처 · 설정과 요금제
| 거래처 | 설정 · 요금제 |
|---|---|
| <img src="docs/screenshots/clients.webp" alt="거래처" /> | <img src="docs/screenshots/settings.webp" alt="설정과 요금제" /> |

<details>
<summary>로그인 · 가입 화면</summary>

<img src="docs/screenshots/signup.webp" alt="가입 화면" width="900" />
</details>

## 디자인

**글래스모피즘** — 은은한 색 번짐 바탕 위에 반투명 유리 패널을 올려, 숫자가 많은 업무 화면도 가볍게 보이게 했습니다.

| 요소 | 처리 |
|---|---|
| 바탕 | 화면에 고정된 블루 · 바이올렛 · 시안 · 피치 색 번짐 — 유리 뒤로 비쳐 보이는 색 |
| 유리 패널 | 흰색 50~78% 투명도 + `backdrop-filter: blur(22px) saturate(170%)`, 밝은 테두리와 위쪽 빛 반사(inset) |
| 사이드바 · 로그인 왼쪽 | 짙은 남색 유리 — 내비게이션과 콘텐츠를 또렷하게 나눔 |
| 강조 | 블루 → 바이올렛 그라디언트(주요 버튼 · 받을 금액 카드 · 선택된 메뉴), 은은한 빛 번짐 그림자 |
| 문서 | 견적서 · 계약서 · 청구서는 86% 불투명 유리로 읽기 쉽게, **인쇄 · PDF는 흰 바탕 그대로** |
| 로고 | 엽전을 문 금두꺼비 금화 — 사이드바 · 로그인 · 공유 페이지 · 파비콘. 원본(1024px, 투명 배경)은 [`docs/brand/`](docs/brand/) |

| 색 | 값 | 쓰는 곳 |
|---|---|---|
| ![](https://img.shields.io/badge/-%20%20%20%20%20-0b1640) 네이비 | `#0b1640` | 사이드바 유리, 문서 머리 선 |
| ![](https://img.shields.io/badge/-%20%20%20%20%20-3b6ff0) 블루 → ![](https://img.shields.io/badge/-%20%20%20%20%20-6a5cff) 바이올렛 | `#3b6ff0 → #6a5cff` | 주요 버튼, 강조 카드, 선택 상태 |
| ![](https://img.shields.io/badge/-%20%20%20%20%20-eef1fa) 유리 | `rgba(255,255,255,.5)` / `#eef1fa` | 카드 / 바탕 |
| ![](https://img.shields.io/badge/-%20%20%20%20%20-d4a63a) 골드 | `#d4a63a` | PRO 배지 · 업그레이드 · 서명 칸 · 문서 합계 강조선 — **아껴서** |

- **접근성 · 호환**: OS의 *투명도 줄이기*를 켜거나 `backdrop-filter`를 지원하지 않는 브라우저에서는 불투명 패널로, *동작 줄이기*를 켜면 등장 애니메이션 없이 표시됩니다.
- 모달은 `body` 바로 아래에 띄워(포털) 유리 카드 안에서 열어도 화면 전체를 덮습니다.
- 글꼴은 Pretendard, 숫자는 고정폭(tabular)으로 금액 열이 흔들리지 않게 맞췄습니다. 토큰은 [`frontend/src/index.css`](frontend/src/index.css) 맨 위에 있습니다.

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
| `SMTP_HOST` · `SMTP_PORT` · `SMTP_USER` · `SMTP_PASSWORD` | (없음) · `587` | 알림·비밀번호 재설정 메일. **없으면 보내지 않고 서버 로그에만 남김** (개발용) |
| `SMTP_TLS` | `starttls` | `starttls` · `ssl` · `none` |
| `MAIL_FROM` | `랜서노트 <no-reply@lancernote.local>` | 보내는 사람 |
| `APP_URL` | `http://localhost:5173` | 메일 속 링크(재설정·문서 바로 가기)가 가리킬 프론트엔드 주소 |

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
    security.py      PBKDF2 비밀번호 해시, JWT(비밀번호 바꾸면 무효), 공유 링크 PIN
    mailer.py        SMTP 발송 (미설정 시 로그) · diff.py 견적 수정 전후 비교
  tests/             흐름 · 데이터 격리 · 요금제 · 공유 · 정기 청구 · 취소/환불 · 계정 · 버그 회귀 테스트 (114개)
frontend/
  src/
    pages/           화면별 컴포넌트
    components/      레이아웃 · 배지 · 모달 등 공용 UI
    index.css        색 · 유리 토큰과 전체 스타일 (글래스모피즘, 인쇄용 흰 바탕 포함)
docs/screenshots/    README 이미지
```

### API 한눈에

| 메서드 | 경로 | 설명 |
|---|---|---|
| `POST` | `/api/auth/signup` · `/login` | 가입 · 로그인 (JWT) |
| `GET·PUT` | `/api/auth/me` | 내 사업자 정보 (+ `notify_email` 알림 메일) |
| `PUT` | `/api/auth/me/password` | 비밀번호 변경 → 새 토큰 |
| `POST` | `/api/auth/password/forgot` · `/reset` | 재설정 메일 요청 · 새 비밀번호 |
| `GET` | `/api/auth/me/export` | 내 데이터 전체 (JSON) |
| `CRUD` | `/api/clients` | 거래처 |
| `CRUD` | `/api/quotes` | 견적서 (+ `/status`, `/duplicate`) |
| `POST` | `/api/quotes/{id}/contract` | 견적서 → 계약서 |
| `POST` | `/api/quotes/{id}/invoice` | 견적서 → 청구서 (선택: `splits` 분할) |
| `CRUD` | `/api/contracts` | 계약서 (+ `/status`, `/amend` 변경 계약서) |
| `CRUD` | `/api/invoices` | 청구서 |
| `POST·DELETE` | `/api/invoices/{id}/payments` | 입금 기록 |
| `POST` | `/api/invoices/{id}/reminded` | 입금 안내 보낸 시각 기록 |
| `PATCH` | `/api/invoices/{id}/tax-invoice` (+ `/amended`) | 세금계산서 · 수정세금계산서 발행일 기록 |
| `POST` | `/api/invoices/{id}/cancel` · `/restore` · `/refunds` | 청구 취소(받은 돈은 환불 기록) · 되돌리기 · 부분 환불(감액) |
| `POST` | `/api/invoices/{id}/claims/{cid}/confirm` · `/dismiss` | 고객 입금 알림 확인 · 닫기 |
| `CRUD` | `/api/recurring` (+ `GET /due`, `POST /generate`) | 정기 청구 (프로) |
| `GET` | `/api/dashboard/followups` | 답 기다리는 견적 |
| `POST` | `/api/quotes/{id}/followed-up` · `/extend` | 후속 연락 기록 · 유효기간 연장 |
| `GET·POST` | `/api/public/invoices/{token}` (+ `/claim`) | 고객용: 청구서 보기 · 입금 알림 |
| `GET` | `/api/dashboard` · `/reminders` · `/activity` | 대시보드 집계 · 입금 안내 대상 · 고객 응답 |
| `GET` | `/api/clients/{id}/summary` | 거래처별 거래 이력 |
| `CRUD` | `/api/presets` | 자주 쓰는 품목 |
| `POST·DELETE` | `/api/quotes/{id}/share` · `/api/contracts/{id}/share` | 공유 링크 만들기 · 끊기 (프로) |
| `PUT` | `/api/{quotes,contracts,invoices}/{id}/share/settings` | 링크 만료일 · 비밀번호 (프로, 공개 API는 `X-Share-Pin` 헤더) |
| `GET·POST` | `/api/public/quotes/{token}` (+ `/accept`, `/request-change`) | 고객용: 견적 보기 · 승인 · 수정 요청 (로그인 없음) |
| `GET·POST` | `/api/public/contracts/{token}` (+ `/sign`) | 고객용: 계약서 보기 · 서명 |
| `GET·PUT·DELETE` | `/api/auth/me/contract-template` | 계약서 기본 조항 (편집은 프로) |
| `GET` | `/api/reports/income.csv?year=` · `/vat.csv?year=&half=` | 종합소득세 입금 내역 · 부가세 반기 자료 (프로) |
| `GET·POST` | `/api/billing/plans` · `/plan` | 요금제 |

## 로드맵

- [ ] 결제 연동 (토스페이먼츠 · 포트원 정기결제) — 지금은 데모라 버튼만 누르면 플랜이 바뀝니다
- [x] 고객용 공유 링크 — 로그인 없이 견적 승인 · 계약 서명 · 수정 요청
- [ ] 지급 기한 알림 메일 자동 발송 (지금은 메일 앱 · 문구 복사 + 보낸 기록. 고객 응답 알림 메일은 완료)
- [ ] 전자세금계산서 발행 연동 (팝빌 · 바로빌 — 지금은 발행일 · 수정 발행 기록만)
- [ ] 직인 · 로고를 문서에 표시
- [ ] 경비 기록과 연간 손익
- [ ] Alembic 마이그레이션 (현재는 시작 시 `create_all`)
- [x] 세금계산서 발행 여부 체크 · 부가세 반기 자료
