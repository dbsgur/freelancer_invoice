from datetime import date, timedelta

from .conftest import signup


def make_client(c, h, name="에이컴퍼니"):
    r = c.post("/api/clients", json={"name": name, "company": name}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def make_quote(c, h, client_id):
    r = c.post(
        "/api/quotes",
        json={
            "client_id": client_id,
            "title": "랜딩페이지 제작",
            "issue_date": date.today().isoformat(),
            "tax_mode": "vat",
            "items": [
                {"description": "디자인", "quantity": 1, "unit_price": 1_000_000},
                {"description": "퍼블리싱", "quantity": 2, "unit_price": 500_000},
            ],
        },
        headers=h,
    )
    assert r.status_code == 201, r.text
    return r.json()


def test_auth_required(client):
    assert client.get("/api/clients").status_code == 401


def test_login(client):
    signup(client)
    r = client.post("/api/auth/login", json={"email": "A@example.com", "password": "password123"})
    assert r.status_code == 200
    r = client.post("/api/auth/login", json={"email": "a@example.com", "password": "wrong-pass"})
    assert r.status_code == 401


def test_quote_totals_and_numbering(client):
    h = signup(client)
    cid = make_client(client, h)
    q = make_quote(client, h, cid)
    assert q["subtotal"] == 2_000_000
    assert q["vat"] == 200_000
    assert q["total"] == 2_200_000
    assert q["number"] == f"Q-{date.today().year}-0001"
    q2 = make_quote(client, h, cid)
    assert q2["number"].endswith("-0002")
    client.delete(f"/api/quotes/{q['id']}", headers=h)
    q3 = make_quote(client, h, cid)
    assert q3["number"].endswith("-0003")  # 삭제 후에도 번호 중복 없음


def test_quote_to_contract_and_invoice_and_payments(client):
    h = signup(client)
    cid = make_client(client, h)
    q = make_quote(client, h, cid)

    ct = client.post(f"/api/quotes/{q['id']}/contract", headers=h).json()
    assert ct["amount"] == 2_200_000
    assert "2,200,000원" in ct["body"]
    assert client.get(f"/api/quotes/{q['id']}", headers=h).json()["status"] == "accepted"

    signed = client.patch(f"/api/contracts/{ct['id']}/status", json={"status": "signed"}, headers=h).json()
    assert signed["signed_at"] == date.today().isoformat()

    inv = client.post(f"/api/quotes/{q['id']}/invoice", headers=h).json()[0]
    assert inv["status"] == "unpaid" and inv["balance"] == 2_200_000

    r = client.post(
        f"/api/invoices/{inv['id']}/payments",
        json={"amount": 1_000_000, "paid_at": date.today().isoformat()},
        headers=h,
    )
    inv = r.json()
    assert inv["status"] == "partial" and inv["balance"] == 1_200_000

    r = client.post(
        f"/api/invoices/{inv['id']}/payments",
        json={"amount": 9_999_999, "paid_at": date.today().isoformat()},
        headers=h,
    )
    assert r.status_code == 409  # 초과 입금 차단

    inv = client.post(
        f"/api/invoices/{inv['id']}/payments",
        json={"amount": 1_200_000, "paid_at": date.today().isoformat()},
        headers=h,
    ).json()
    assert inv["status"] == "paid"

    pid = inv["payments"][0]["id"]
    inv = client.delete(f"/api/invoices/{inv['id']}/payments/{pid}", headers=h).json()
    assert inv["status"] == "partial"

    d = client.get("/api/dashboard", headers=h).json()
    assert d["received_this_month"] == 1_200_000
    assert d["outstanding"] == 1_000_000


def test_overdue(client):
    h = signup(client)
    cid = make_client(client, h)
    past = date.today() - timedelta(days=30)
    r = client.post(
        "/api/invoices",
        json={
            "client_id": cid, "title": "유지보수", "amount": 300_000,
            "issue_date": past.isoformat(), "due_date": (past + timedelta(days=7)).isoformat(),
        },
        headers=h,
    )
    assert r.json()["status"] == "overdue"
    d = client.get("/api/dashboard", headers=h).json()
    assert d["overdue_count"] == 1 and d["overdue_amount"] == 300_000


def test_isolation_between_users(client):
    h1 = signup(client, "a@example.com")
    h2 = signup(client, "b@example.com")
    cid = make_client(client, h1)
    q = make_quote(client, h1, cid)
    assert client.get(f"/api/quotes/{q['id']}", headers=h2).status_code == 404
    assert client.get(f"/api/clients/{cid}", headers=h2).status_code == 404
    # 남의 거래처로 견적서 생성 불가
    r = client.post(
        "/api/quotes",
        json={"client_id": cid, "title": "x", "issue_date": date.today().isoformat(),
              "items": [{"description": "x", "quantity": 1, "unit_price": 1}]},
        headers=h2,
    )
    assert r.status_code == 404


def test_free_plan_limit_and_upgrade(client):
    h = signup(client)
    for i in range(3):
        make_client(client, h, f"거래처{i}")
    r = client.post("/api/clients", json={"name": "넷째"}, headers=h)
    assert r.status_code == 402
    client.post("/api/billing/plan", json={"plan": "pro"}, headers=h)
    assert client.post("/api/clients", json={"name": "넷째"}, headers=h).status_code == 201


def test_client_in_use_cannot_be_deleted(client):
    h = signup(client)
    cid = make_client(client, h)
    make_quote(client, h, cid)
    assert client.delete(f"/api/clients/{cid}", headers=h).status_code == 409
