"""남은 제안 기능: 거래처 요약, CSV, 품목 프리셋, 계약 조항 편집, 공유 링크·승인·서명, 알림."""
from datetime import timedelta

from app.config import today

from .conftest import signup
from .test_flow import make_client
from .test_regressions import quote_with


def pro(c, h):
    c.post("/api/billing/plan", json={"plan": "pro"}, headers=h)


def pay(c, h, inv_id, amount, when):
    r = c.post(f"/api/invoices/{inv_id}/payments", json={"amount": amount, "paid_at": when.isoformat()}, headers=h)
    assert r.status_code == 201, r.text


def test_client_summary(client):
    h = signup(client); cid = make_client(client, h)
    q = quote_with(client, h, cid, 1000, "none")
    inv = client.post(f"/api/quotes/{q['id']}/invoice", headers=h).json()[0]
    pay(client, h, inv["id"], 1000, today())
    s = client.get(f"/api/clients/{cid}/summary", headers=h).json()
    assert s["invoiced"] == 1000 and s["received"] == 1000 and s["outstanding"] == 0
    assert s["avg_days_to_pay"] == 0 and len(s["quotes"]) == 1
    h2 = signup(client, "b@example.com")
    assert client.get(f"/api/clients/{cid}/summary", headers=h2).status_code == 404


def test_income_csv_pro_only_and_injection_safe(client):
    h = signup(client)
    cid = client.post("/api/clients", json={"name": "=HYPERLINK(\"x\")", "company": ""}, headers=h).json()["id"]
    q = quote_with(client, h, cid, 5000, "vat")
    inv = client.post(f"/api/quotes/{q['id']}/invoice", headers=h).json()[0]
    pay(client, h, inv["id"], 5500, today())
    assert client.get("/api/reports/income.csv", headers=h).status_code == 402
    pro(client, h)
    r = client.get(f"/api/reports/income.csv?year={today().year}", headers=h)
    assert r.status_code == 200 and r.text.startswith("﻿입금일")
    assert "'=HYPERLINK" in r.text and "부가세 포함" in r.text and "5500" in r.text
    assert "filename*=UTF-8''" in r.headers["content-disposition"]
    empty = client.get("/api/reports/income.csv?year=2001", headers=h)
    assert empty.status_code == 200 and "합계" in empty.text


def test_presets(client):
    h = signup(client)
    for i in range(5):
        assert client.post("/api/presets", json={"description": f"p{i}", "unit_price": i}, headers=h).status_code == 201
    assert client.post("/api/presets", json={"description": "p5", "unit_price": 1}, headers=h).status_code == 402
    # 같은 이름은 한도와 무관하게 단가 갱신
    r = client.post("/api/presets", json={"description": "p0", "unit_price": 999}, headers=h)
    assert r.status_code == 201 and r.json()["unit_price"] == 999
    assert len(client.get("/api/presets", headers=h).json()) == 5
    pid = client.get("/api/presets", headers=h).json()[0]["id"]
    h2 = signup(client, "b@example.com")
    assert client.delete(f"/api/presets/{pid}", headers=h2).status_code == 404
    assert client.delete(f"/api/presets/{pid}", headers=h).status_code == 204


def test_contract_template(client):
    h = signup(client); cid = make_client(client, h)
    t = client.get("/api/auth/me/contract-template", headers=h).json()
    assert not t["is_custom"] and "{의뢰인}" in t["template"]
    custom = "갑: {의뢰인} / 을: {수급인}\n{계약금액}\n{업무범위}\n계좌 {입금계좌}\n줄바꿈 {x\ny}"
    assert client.put("/api/auth/me/contract-template", json={"template": custom}, headers=h).status_code == 402
    pro(client, h)
    bad = client.put("/api/auth/me/contract-template", json={"template": custom + " {계약 금액} {client.__class__}"}, headers=h)
    assert bad.status_code == 422 and "{계약 금액}" in bad.text and "{client.__class__}" not in bad.text
    # 치환자 오타만 막고, 평범한 중괄호 문구는 허용
    assert client.put("/api/auth/me/contract-template", json={"template": custom + " 별첨 {첨부 1} 참조"}, headers=h).status_code == 200
    assert client.put("/api/auth/me/contract-template", json={"template": custom}, headers=h).json()["is_custom"]
    q = quote_with(client, h, cid, 1000, "none")
    body = client.post(f"/api/quotes/{q['id']}/contract", headers=h).json()["body"]
    assert body.startswith("갑: 에이컴퍼니 / 을: 홍길동\n총 1,000원")
    assert "{x\ny}" in body  # 줄이 걸친 중괄호는 치환자가 아님
    # 프로 해지 시 기본 템플릿으로
    client.post("/api/billing/plan", json={"plan": "free"}, headers=h)
    t = client.get("/api/auth/me/contract-template", headers=h).json()
    assert t["has_saved"] and not t["is_custom"]  # 저장은 돼 있지만 적용 안 됨
    q2 = quote_with(client, h, cid, 1000, "none")
    assert client.post(f"/api/quotes/{q2['id']}/contract", headers=h).json()["body"].startswith("제1조")
    assert not client.delete("/api/auth/me/contract-template", headers=h).json()["is_custom"]


def test_share_quote_accept(client):
    h = signup(client); cid = make_client(client, h)
    q = quote_with(client, h, cid, 1000)
    assert client.post(f"/api/quotes/{q['id']}/share", headers=h).status_code == 402
    pro(client, h)
    shared = client.post(f"/api/quotes/{q['id']}/share", headers=h).json()
    token = shared["share_token"]
    assert len(token) >= 32 and shared["status"] == "sent"
    pub = client.get(f"/api/public/quotes/{token}").json()  # 로그인 없이
    assert pub["total"] == 1100 and pub["provider"]["name"] == "홍길동" and "user_id" not in pub
    v = pub["version"]
    assert client.post(f"/api/public/quotes/{token}/accept", json={"name": "김고객", "agree": False, "version": v}).status_code == 422
    assert client.post(f"/api/public/quotes/{token}/accept", json={"name": "   ", "agree": True, "version": v}).status_code == 422
    r = client.post(f"/api/public/quotes/{token}/accept", json={"name": " 김고객 ", "agree": True, "version": v})
    assert r.status_code == 200 and r.json()["status"] == "accepted" and r.json()["accepted_by"] == "김고객"
    assert client.post(f"/api/public/quotes/{token}/accept", json={"name": "x", "agree": True, "version": v}).status_code == 409
    own = client.get(f"/api/quotes/{q['id']}", headers=h).json()
    assert own["status"] == "accepted" and own["accepted_by"] == "김고객"
    client.delete(f"/api/quotes/{q['id']}/share", headers=h)
    assert client.get(f"/api/public/quotes/{token}").status_code == 404
    assert client.get("/api/public/quotes/nope").status_code == 404


def test_share_expired_quote(client):
    h = signup(client); cid = make_client(client, h); pro(client, h)
    past = today() - timedelta(days=30)
    q = client.post("/api/quotes", headers=h, json={"client_id": cid, "title": "t", "issue_date": past.isoformat(),
                    "valid_until": (past + timedelta(days=1)).isoformat(),
                    "items": [{"description": "x", "quantity": 1, "unit_price": 1}]}).json()
    token = client.post(f"/api/quotes/{q['id']}/share", headers=h).json()["share_token"]
    v = client.get(f"/api/public/quotes/{token}").json()["version"]
    assert client.post(f"/api/public/quotes/{token}/accept", json={"name": "a", "agree": True, "version": v}).status_code == 409


def test_share_contract_sign(client):
    h = signup(client); cid = make_client(client, h); pro(client, h)
    q = quote_with(client, h, cid, 1000)
    ct = client.post(f"/api/quotes/{q['id']}/contract", headers=h).json()
    token = client.post(f"/api/contracts/{ct['id']}/share", headers=h).json()["share_token"]
    v = client.get(f"/api/public/contracts/{token}").json()["version"]
    r = client.post(f"/api/public/contracts/{token}/sign", json={"name": " 김고객 ", "agree": True, "version": v})
    assert r.status_code == 200 and r.json()["signed_by"] == "김고객" and r.json()["signed_at"]
    assert r.json()["shared_at"] and r.json()["signer_ip"] is not None
    assert client.post(f"/api/public/contracts/{token}/sign", json={"name": "x", "agree": True, "version": v}).status_code == 409
    # 서명 후 소유자도 수정·삭제 불가
    assert client.delete(f"/api/contracts/{ct['id']}", headers=h).status_code == 409


def test_reminders(client):
    h = signup(client); cid = make_client(client, h)
    client.put(f"/api/clients/{cid}", json={"name": "이담당", "company": "에이", "email": "lee@example.com"}, headers=h)
    d = today()
    def inv(title, due, issue=None):
        return client.post("/api/invoices", headers=h, json={"client_id": cid, "title": title, "amount": 1000,
                           "issue_date": (issue or d - timedelta(days=40)).isoformat(), "due_date": due.isoformat()}).json()
    inv("연체", d - timedelta(days=5)); inv("오늘", d); inv("곧", d + timedelta(days=2)); inv("나중", d + timedelta(days=10))
    paid = inv("완납", d - timedelta(days=1)); pay(client, h, paid["id"], 1000, d)
    rs = client.get("/api/dashboard/reminders", headers=h).json()
    assert [(r["invoice"]["title"], r["kind"], r["days"]) for r in rs] == [("연체", "overdue", 5), ("오늘", "due_today", 0), ("곧", "due_soon", 2)]
    assert rs[0]["email"] == "lee@example.com" and "5일 지났습니다" in rs[0]["body"]


def test_migration_adds_new_columns(tmp_path):
    from sqlalchemy import create_engine, inspect, text
    from app import migrate
    from app.db import Base
    engine = create_engine(f"sqlite:///{tmp_path}/x.db")
    with engine.begin() as c:
        c.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY, email VARCHAR, password_hash VARCHAR, name VARCHAR, "
                       "business_name VARCHAR, business_number VARCHAR, phone VARCHAR, bank_account VARCHAR, plan VARCHAR, created_at DATETIME)"))
        c.execute(text("CREATE TABLE contracts (id INTEGER PRIMARY KEY, user_id INTEGER, client_id INTEGER, quote_id INTEGER, title VARCHAR, "
                       "body TEXT, amount INTEGER, start_date DATE, end_date DATE, status VARCHAR, signed_at DATE, created_at DATETIME)"))
    applied = migrate.run(engine, Base.metadata)
    assert "users.contract_template" in applied and "contracts.share_token" in applied
    cols = {c["name"] for c in inspect(engine).get_columns("contracts")}
    assert {"share_token", "signed_by", "signed_at_time", "signer_ip"} <= cols
    assert migrate.run(engine, Base.metadata) == []
