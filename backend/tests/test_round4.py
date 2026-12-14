"""기능 4~8 검증 라운드: 버그 리포트 + 제품 리뷰 반영분."""
from datetime import timedelta

from app.config import today
from app.routers.reports import split_payment

from .conftest import signup
from .test_features2 import pay, pro
from .test_flow import make_client
from .test_regressions import quote_with


def _share(c, h, kind, obj_id):
    return c.post(f"/api/{kind}/{obj_id}/share", headers=h).json()["share_token"]


def test_edit_after_share_requires_reconfirm(client):
    """높음 #1: 공유 뒤 공급자가 바꾼 내용에 고객이 모르고 승인하면 안 된다."""
    h = signup(client); cid = make_client(client, h); pro(client, h)
    q = quote_with(client, h, cid, 100_000)
    token = _share(client, h, "quotes", q["id"])
    seen = client.get(f"/api/public/quotes/{token}").json()["version"]
    client.put(f"/api/quotes/{q['id']}", headers=h, json={"client_id": cid, "title": "t", "issue_date": today().isoformat(),
               "items": [{"description": "x", "quantity": 1, "unit_price": 900_000}]})
    r = client.post(f"/api/public/quotes/{token}/accept", json={"name": "고객", "agree": True, "version": seen})
    assert r.status_code == 409 and "바뀌었습니다" in r.text
    fresh = client.get(f"/api/public/quotes/{token}").json()["version"]
    assert fresh != seen
    assert client.post(f"/api/public/quotes/{token}/accept", json={"name": "고객", "agree": True, "version": fresh}).status_code == 200


def test_contract_edit_after_share_requires_reconfirm(client):
    h = signup(client); cid = make_client(client, h); pro(client, h)
    ct = client.post("/api/contracts", json={"client_id": cid, "title": "c", "amount": 1_000_000, "body": "조항"}, headers=h).json()
    token = _share(client, h, "contracts", ct["id"])
    seen = client.get(f"/api/public/contracts/{token}").json()["version"]
    client.put(f"/api/contracts/{ct['id']}", json={"client_id": cid, "title": "c", "amount": 9_000_000, "body": "위약금 500%"}, headers=h)
    assert client.post(f"/api/public/contracts/{token}/sign", json={"name": "고객", "agree": True, "version": seen}).status_code == 409


def test_links_stop_after_downgrade(client):
    h = signup(client); cid = make_client(client, h); pro(client, h)
    token = _share(client, h, "quotes", quote_with(client, h, cid, 1000)["id"])
    client.post("/api/billing/plan", json={"plan": "free"}, headers=h)
    assert client.get(f"/api/public/quotes/{token}").status_code == 404
    pro(client, h)
    assert client.get(f"/api/public/quotes/{token}").status_code == 200  # 다시 업그레이드하면 같은 링크


def test_change_request_flow(client):
    h = signup(client); cid = make_client(client, h); pro(client, h)
    q = quote_with(client, h, cid, 1000)
    token = _share(client, h, "quotes", q["id"])
    r = client.post(f"/api/public/quotes/{token}/request-change", json={"name": "고객", "message": " 단가 조정 부탁드려요 "})
    assert r.status_code == 200 and r.json()["status"] == "sent"
    acts = client.get("/api/dashboard/activity", headers=h).json()
    assert acts[0]["kind"] == "change_requested" and acts[0]["message"] == "단가 조정 부탁드려요"
    own = client.get(f"/api/quotes/{q['id']}", headers=h).json()
    assert own["change_requested_by"] == "고객"
    # 견적서를 고치면 요청은 처리된 것으로
    client.put(f"/api/quotes/{q['id']}", headers=h, json={"client_id": cid, "title": "t", "issue_date": today().isoformat(),
               "items": [{"description": "x", "quantity": 1, "unit_price": 900}]})
    assert client.get(f"/api/quotes/{q['id']}", headers=h).json()["change_request"] is None
    v = client.get(f"/api/public/quotes/{token}").json()["version"]
    client.post(f"/api/public/quotes/{token}/accept", json={"name": "고객", "agree": True, "version": v})
    assert [a["kind"] for a in client.get("/api/dashboard/activity", headers=h).json()] == ["quote_accepted"]
    assert client.post(f"/api/public/quotes/{token}/request-change", json={"name": "a", "message": "b"}).status_code == 409


def test_split_payment_math():
    assert split_payment(1100, "vat") == (1000, 100, 0)
    assert split_payment(967_000, "withholding") == (1_000_000, 0, 33_000)
    assert split_payment(500, None) == (500, 0, 0)


def test_csv_tax_columns(client):
    h = signup(client); cid = make_client(client, h); pro(client, h)
    q = quote_with(client, h, cid, 1_000_000, "withholding")
    inv = client.post(f"/api/quotes/{q['id']}/invoice", headers=h).json()[0]
    assert inv["tax_mode"] == "withholding"
    pay(client, h, inv["id"], 967_000, today())
    text = client.get(f"/api/reports/income.csv?year={today().year}", headers=h).text
    assert "원천징수세액(환산)" in text and "원천징수 3.3%,1000000,0,33000,967000" in text


def test_reminded_sorting_and_late_avg(client):
    h = signup(client); cid = make_client(client, h)
    d = today()
    ids = [client.post("/api/invoices", headers=h, json={"client_id": cid, "title": t, "amount": 1000,
           "issue_date": (d - timedelta(days=30)).isoformat(), "due_date": (d - timedelta(days=days)).isoformat()}).json()["id"]
           for t, days in (("a", 5), ("b", 3))]
    assert [r["invoice"]["title"] for r in client.get("/api/dashboard/reminders", headers=h).json()] == ["a", "b"]
    assert client.post(f"/api/invoices/{ids[0]}/reminded", headers=h).json()["reminded_at"]
    assert [r["invoice"]["title"] for r in client.get("/api/dashboard/reminders", headers=h).json()] == ["b", "a"]
    pay(client, h, ids[0], 1000, d)  # 기한 5일 지나 완납
    assert client.get(f"/api/clients/{cid}/summary", headers=h).json()["avg_days_late"] == 5


def test_migration_backfills_invoice_tax_mode(tmp_path):
    """청구서 세금 방식이 생기기 전 DB: 견적서에서 만든 청구서는 견적서 방식으로 채운다."""
    from sqlalchemy import create_engine, text
    from app import migrate
    from app.db import Base
    engine = create_engine(f"sqlite:///{tmp_path}/x.db")
    with engine.begin() as c:
        c.execute(text("CREATE TABLE quotes (id INTEGER PRIMARY KEY, user_id INTEGER, number VARCHAR, tax_mode VARCHAR NOT NULL DEFAULT 'vat')"))
        c.execute(text("CREATE TABLE invoices (id INTEGER PRIMARY KEY, user_id INTEGER, number VARCHAR, quote_id INTEGER)"))
        c.execute(text("INSERT INTO quotes VALUES (1,1,'Q-1','withholding')"))
        c.execute(text("INSERT INTO invoices VALUES (1,1,'I-1',1),(2,1,'I-2',NULL)"))
    applied = migrate.run(engine, Base.metadata)
    assert "invoices.tax_mode" in applied and "backfill invoices.tax_mode x1" in applied
    with engine.connect() as c:
        assert c.execute(text("SELECT tax_mode FROM invoices ORDER BY id")).scalars().all() == ["withholding", None]
    assert migrate.run(engine, Base.metadata) == []


def test_activity_points_to_existing_next_docs(client):
    h = signup(client); cid = make_client(client, h); pro(client, h)
    q = quote_with(client, h, cid, 1000)
    token = _share(client, h, "quotes", q["id"])
    v = client.get(f"/api/public/quotes/{token}").json()["version"]
    client.post(f"/api/public/quotes/{token}/accept", json={"name": "고객", "agree": True, "version": v})
    a = client.get("/api/dashboard/activity", headers=h).json()[0]
    assert a["contract_id"] is None and a["invoice_id"] is None
    ct = client.post(f"/api/quotes/{q['id']}/contract", headers=h).json()
    inv = client.post(f"/api/quotes/{q['id']}/invoice", headers=h).json()[0]
    a = client.get("/api/dashboard/activity", headers=h).json()[0]
    assert a["contract_id"] == ct["id"] and a["invoice_id"] == inv["id"]


def test_csv_uses_exact_quote_amounts(client):
    """5차 검증: 역산 대신 견적서의 실제 세액을 입금 비율로."""
    h = signup(client); cid = make_client(client, h); pro(client, h)
    q = quote_with(client, h, cid, 1_234_567, "withholding")
    assert q["withholding"] == 40_730
    invs = client.post(f"/api/quotes/{q['id']}/invoice", headers=h, json={"splits": [
        {"title": "착수금", "percent": 30, "due_in_days": 3}, {"title": "잔금", "percent": 70, "due_in_days": 30}]}).json()
    for inv in invs:
        pay(client, h, inv["id"], inv["amount"], today())
    lines = client.get(f"/api/reports/income.csv?year={today().year}", headers=h).text.splitlines()
    total = next(l for l in lines if l.startswith("합계")).split(",")
    assert total[7:11] == ["1234567", "0", "40730", str(q["total"])]
    for line in lines[1:3]:
        c = line.split(",")
        assert int(c[7]) + int(c[8]) - int(c[9]) == int(c[10])


def test_version_covers_parties_and_is_stored(client):
    h = signup(client); cid = make_client(client, h); pro(client, h)
    q = quote_with(client, h, cid, 1000)
    token = _share(client, h, "quotes", q["id"])
    v = client.get(f"/api/public/quotes/{token}").json()["version"]
    client.put(f"/api/clients/{cid}", headers=h, json={"name": "홍길동", "company": "다른회사(주)"})
    assert client.get(f"/api/public/quotes/{token}").json()["version"] != v
    v = client.get(f"/api/public/quotes/{token}").json()["version"]
    client.put("/api/auth/me", headers=h, json={"name": "a", "business_name": "b", "business_number": "", "phone": "", "bank_account": "다른계좌 999"})
    assert client.post(f"/api/public/quotes/{token}/accept", json={"name": "고객", "agree": True, "version": v}).status_code == 409
    v = client.get(f"/api/public/quotes/{token}").json()["version"]
    pub = client.post(f"/api/public/quotes/{token}/accept", json={"name": "고객", "agree": True, "version": v}).json()
    assert pub["accepted_version"] == v and pub["accepted_ip"].endswith((".x", ":…"))
    # 승인 뒤 설정을 바꿔도 동의 기록의 버전은 그대로
    client.put("/api/auth/me", headers=h, json={"name": "a", "business_name": "c", "business_number": "", "phone": "", "bank_account": ""})
    own = client.get(f"/api/quotes/{q['id']}", headers=h).json()
    assert own["accepted_version"] == v and own["version"] != v


def test_template_typo_check_scope():
    from app.contract_template import unknown_placeholders
    assert unknown_placeholders("{계약 금액} {게약금액} {의뢰인연락쳐} {수급인 사업자번호}") == [
        "{계약 금액}", "{게약금액}", "{의뢰인연락쳐}", "{수급인 사업자번호}"]
    assert unknown_placeholders("{계약} 조건, {의뢰} 사항, 별첨 {첨부 1}, {금액}") == []
