"""버그 리포트(서브에이전트) 재현 케이스와 신규 기능 테스트."""
from datetime import date, timedelta

import pytest

from app import tax
from app.config import today

from .conftest import signup
from .test_flow import make_client, make_quote


def quote_with(c, h, cid, subtotal, mode="vat"):
    r = c.post("/api/quotes", headers=h, json={
        "client_id": cid, "title": "t", "issue_date": today().isoformat(), "tax_mode": mode,
        "items": [{"description": "x", "quantity": 1, "unit_price": subtotal}],
    })
    assert r.status_code == 201, r.text
    return r.json()


# --- 상태 잠금 우회 (높음 #2) ---
def test_accepted_quote_cannot_go_back(client):
    h = signup(client); cid = make_client(client, h); q = make_quote(client, h, cid)
    assert client.patch(f"/api/quotes/{q['id']}/status", json={"status": "accepted"}, headers=h).status_code == 200
    r = client.patch(f"/api/quotes/{q['id']}/status", json={"status": "draft"}, headers=h)
    assert r.status_code == 409
    assert client.delete(f"/api/quotes/{q['id']}", headers=h).status_code == 409


def test_signed_contract_locked(client):
    h = signup(client); cid = make_client(client, h); q = make_quote(client, h, cid)
    ct = client.post(f"/api/quotes/{q['id']}/contract", headers=h).json()
    signed = client.patch(f"/api/contracts/{ct['id']}/status", json={"status": "signed"}, headers=h).json()
    assert client.patch(f"/api/contracts/{ct['id']}/status", json={"status": "draft"}, headers=h).status_code == 409
    assert client.delete(f"/api/contracts/{ct['id']}", headers=h).status_code == 409
    cancelled = client.patch(f"/api/contracts/{ct['id']}/status", json={"status": "cancelled"}, headers=h).json()
    assert cancelled["signed_at"] == signed["signed_at"]  # 서명일 보존
    body = {"client_id": cid, "title": "x", "amount": 1}
    assert client.put(f"/api/contracts/{ct['id']}", json=body, headers=h).status_code == 409
    assert client.delete(f"/api/contracts/{ct['id']}", headers=h).status_code == 409


def test_unknown_status_422(client):
    h = signup(client); cid = make_client(client, h); q = make_quote(client, h, cid)
    assert client.patch(f"/api/quotes/{q['id']}/status", json={"status": "paid"}, headers=h).status_code == 422


# --- 부가세 정수 계산 (높음 #3) ---
@pytest.mark.parametrize("subtotal,vat", [(25, 2), (12345, 1234), (1005, 100), (99_999_999_999, 9_999_999_999)])
def test_vat_floor_integer(client, subtotal, vat):
    h = signup(client); cid = make_client(client, h)
    q = quote_with(client, h, cid, subtotal)
    assert q["vat"] == vat and q["total"] == subtotal + vat


# --- 원천징수 3.3% (기능 #1) ---
def test_withholding(client):
    h = signup(client); cid = make_client(client, h)
    q = quote_with(client, h, cid, 1_234_567, "withholding")
    # 소득세 3% = 37,037 → 37,030 (10원 미만 절사), 지방세 = 3,703 → 3,700
    assert q["withholding"] == 37_030 + 3_700
    assert q["total"] == 1_234_567 - 40_730 and q["vat"] == 0
    ct = client.post(f"/api/quotes/{q['id']}/contract", headers=h).json()
    assert "원천징수 3.3%" in ct["body"] and ct["amount"] == 1_234_567  # 계약가는 세전
    assert tax.compute(1000, "none") == {"vat": 0, "withholding": 0, "total": 1000, "net": 1000}


# --- 이중 청구·거절 견적 (중간 #4) + 분할 청구 (기능 #2) ---
def test_no_double_invoice_and_rejected(client):
    h = signup(client); cid = make_client(client, h); q = make_quote(client, h, cid)
    assert client.post(f"/api/quotes/{q['id']}/invoice", headers=h).status_code == 201
    assert client.post(f"/api/quotes/{q['id']}/invoice", headers=h).status_code == 409
    assert client.post(f"/api/quotes/{q['id']}/contract", headers=h).status_code == 201
    assert client.post(f"/api/quotes/{q['id']}/contract", headers=h).status_code == 409
    q2 = make_quote(client, h, cid)
    client.patch(f"/api/quotes/{q2['id']}/status", json={"status": "rejected"}, headers=h)
    assert client.post(f"/api/quotes/{q2['id']}/invoice", headers=h).status_code == 409
    assert client.post(f"/api/quotes/{q2['id']}/contract", headers=h).status_code == 409


def test_split_invoice(client):
    h = signup(client); cid = make_client(client, h)
    q = quote_with(client, h, cid, 1_000_001)  # total 1,100,001 (홀수)
    splits = [{"title": "착수금", "percent": 50, "due_in_days": 3}, {"title": "잔금", "percent": 50, "due_in_days": 30}]
    r = client.post(f"/api/quotes/{q['id']}/invoice", json={"splits": splits}, headers=h)
    assert r.status_code == 201, r.text
    invs = r.json()
    assert [i["title"] for i in invs] == ["착수금", "잔금"]
    assert sum(i["amount"] for i in invs) == q["total"]  # 절사 차액은 마지막 회차에
    assert invs[0]["number"] != invs[1]["number"]
    assert client.get(f"/api/quotes/{q['id']}", headers=h).json()["invoiced_amount"] == q["total"]
    bad = client.post(f"/api/quotes/{q['id']}/invoice", json={"splits": [{"title": "a", "percent": 60, "due_in_days": 1}]}, headers=h)
    assert bad.status_code == 422


def test_split_limit_free_plan(client):
    h = signup(client); cid = make_client(client, h); q = make_quote(client, h, cid)
    three = [{"title": f"{i}차", "percent": p, "due_in_days": i * 10} for i, p in enumerate([30, 30, 40], 1)]
    assert client.post(f"/api/quotes/{q['id']}/invoice", json={"splits": three}, headers=h).status_code == 402
    client.post("/api/billing/plan", json={"plan": "pro"}, headers=h)
    assert client.post(f"/api/quotes/{q['id']}/invoice", json={"splits": three}, headers=h).status_code == 201


# --- 금액 상한 (중간 #5) ---
def test_huge_amount_is_422(client):
    h = signup(client); cid = make_client(client, h)
    r = client.post("/api/contracts", json={"client_id": cid, "title": "x", "amount": 2**63}, headers=h)
    assert r.status_code == 422
    r = client.post("/api/invoices", headers=h, json={"client_id": cid, "title": "x", "amount": 2**63,
                    "issue_date": "2026-12-01", "due_date": "2026-12-02"})
    assert r.status_code == 422


# --- 다른 거래처 참조, 날짜 순서 (중간 #7) ---
def test_cross_client_refs_and_date_order(client):
    h = signup(client); a = make_client(client, h, "A"); b = make_client(client, h, "B")
    q = make_quote(client, h, b)
    r = client.post("/api/invoices", headers=h, json={"client_id": a, "quote_id": q["id"], "title": "x",
                    "amount": 1, "issue_date": "2026-12-01", "due_date": "2026-12-02"})
    assert r.status_code == 422
    r = client.post("/api/contracts", headers=h, json={"client_id": a, "title": "x", "amount": 1,
                    "start_date": "2026-12-10", "end_date": "2026-12-01"})
    assert r.status_code == 422 and "종료일" in r.text


# --- 번호 9999 이후 (낮음 #8) ---
def test_numbering_past_9999(client):
    from app.models import Invoice
    from app.numbering import next_number

    class FakeDB:
        def scalars(self, _):
            class R:
                def all(self):
                    return ["INV-2026-9999", "INV-2026-10000"]
            return R()
    assert next_number(FakeDB(), Invoice, 1, "INV", date(2026, 1, 1)) == "INV-2026-10001"


# --- 미래 입금일 (낮음 #12) ---
def test_future_payment_rejected(client):
    h = signup(client); cid = make_client(client, h); q = make_quote(client, h, cid)
    inv = client.post(f"/api/quotes/{q['id']}/invoice", headers=h).json()[0]
    future = (today() + timedelta(days=1)).isoformat()
    r = client.post(f"/api/invoices/{inv['id']}/payments", json={"amount": 1, "paid_at": future}, headers=h)
    assert r.status_code == 422


def test_plans_expose_client_limit(client):
    plans = client.get("/api/billing/plans").json()
    assert plans[0]["client_limit"] == 3 and plans[1]["client_limit"] is None
