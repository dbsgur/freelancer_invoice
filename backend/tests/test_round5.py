"""5라운드: 정기 청구 · 청구서 공유와 입금 신고 · 견적 후속 연락 · 세금계산서, 버그 리포트 7건."""
from datetime import date, timedelta

import jwt

from app.config import SECRET_KEY, today
from app.routers import dashboard as dash_mod, recurring as rec_mod
from app.routers.reports import vat_split

from .conftest import signup
from .test_features2 import pay, pro
from .test_flow import make_client
from .test_regressions import quote_with


def inv_new(c, h, cid, amount=1000, issue=None, **kw):
    issue = issue or today()
    r = c.post("/api/invoices", headers=h, json={"client_id": cid, "title": "t", "amount": amount,
               "issue_date": issue.isoformat(), "due_date": (issue + timedelta(days=14)).isoformat(), **kw})
    assert r.status_code == 201, r.text
    return r.json()


# --- 버그 리포트 ---
def test_cannot_detach_invoice_from_quote(client):
    h = signup(client); cid = make_client(client, h)
    q = quote_with(client, h, cid, 1000, "none")
    inv = client.post(f"/api/quotes/{q['id']}/invoice", headers=h).json()[0]
    body = {k: inv[k] for k in ("title", "amount", "issue_date", "due_date", "memo", "tax_mode")} | {"client_id": cid}
    assert client.put(f"/api/invoices/{inv['id']}", headers=h, json=body).status_code == 409
    assert client.put(f"/api/invoices/{inv['id']}", headers=h, json=body | {"quote_id": q["id"]}).status_code == 200
    assert client.post(f"/api/quotes/{q['id']}/invoice", headers=h).status_code == 409


def test_zero_quote_cannot_be_invoiced(client):
    h = signup(client); cid = make_client(client, h)
    q = quote_with(client, h, cid, 0)
    r = client.post(f"/api/quotes/{q['id']}/invoice", headers=h)
    assert r.status_code == 422 and "0원" in r.text


def test_year_change_renumbers(client):
    h = signup(client); cid = make_client(client, h)
    inv = inv_new(client, h, cid)
    y = today().year
    body = {"client_id": cid, "title": "t", "amount": 1000, "issue_date": f"{y - 1}-06-01", "due_date": f"{y - 1}-06-15"}
    assert client.put(f"/api/invoices/{inv['id']}", headers=h, json=body).json()["number"] == f"INV-{y - 1}-0001"


def test_payment_before_issue_rejected(client):
    h = signup(client); cid = make_client(client, h)
    inv = inv_new(client, h, cid)
    r = client.post(f"/api/invoices/{inv['id']}/payments", headers=h, json={"amount": 10, "paid_at": "2020-01-01"})
    assert r.status_code == 422 and "발행일" in r.text


def test_token_without_exp_rejected(client):
    signup(client)
    tok = jwt.encode({"sub": "1"}, SECRET_KEY, algorithm="HS256")
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {tok}"}).status_code == 401


# --- 견적 후속 연락 ---
def test_followups(client, monkeypatch):
    h = signup(client); cid = make_client(client, h)
    q = quote_with(client, h, cid, 1000)
    client.patch(f"/api/quotes/{q['id']}/status", headers=h, json={"status": "sent"})
    assert client.get("/api/dashboard/followups", headers=h).json() == []
    monkeypatch.setattr(dash_mod, "kst_today", lambda: today() + timedelta(days=8))
    f = client.get("/api/dashboard/followups", headers=h).json()
    assert [x["kind"] for x in f] == ["no_reply"] and f[0]["days"] == 8 and "검토" in f[0]["body"]
    client.post(f"/api/quotes/{q['id']}/followed-up", headers=h)
    assert client.get("/api/dashboard/followups", headers=h).json()[0]["quote"]["followed_up_at"]


def test_extend_validity(client):
    h = signup(client); cid = make_client(client, h)
    q = quote_with(client, h, cid, 1000)
    r = client.post(f"/api/quotes/{q['id']}/extend", headers=h, json={"days": 14}).json()
    assert r["valid_until"] == (today() + timedelta(days=14)).isoformat()
    client.patch(f"/api/quotes/{q['id']}/status", headers=h, json={"status": "sent"})
    client.patch(f"/api/quotes/{q['id']}/status", headers=h, json={"status": "accepted"})
    assert client.post(f"/api/quotes/{q['id']}/extend", headers=h, json={}).status_code == 409


# --- 정기 청구 ---
def _rule(c, h, cid, **kw):
    body = {"client_id": cid, "title": "유지보수 {월}", "amount": 500_000, "tax_mode": "none", "day_of_month": 31,
            "due_days": 10, "start_month": "2026-10"} | kw
    return c.post("/api/recurring", headers=h, json=body)


def test_recurring_requires_pro_and_generates_once(client, monkeypatch):
    monkeypatch.setattr(rec_mod, "today", lambda: date(2026, 12, 16))
    h = signup(client); cid = make_client(client, h)
    assert _rule(client, h, cid).status_code == 402
    pro(client, h)
    rule = _rule(client, h, cid).json()
    due = client.get("/api/recurring/due", headers=h).json()
    # 10·11월은 지났고 12월 31일은 아직 → 2회차
    assert [(d["period"], d["issue_date"], d["title"]) for d in due] == [
        ("2026-10", "2026-10-31", "유지보수 10월"), ("2026-11", "2026-11-30", "유지보수 11월")]
    items = [{"recurring_id": rule["id"], "period": d["period"]} for d in due]
    made = client.post("/api/recurring/generate", headers=h, json={"items": items + items}).json()
    assert len(made) == 2 and made[1]["due_date"] == "2026-12-10"
    assert client.post("/api/recurring/generate", headers=h, json={"items": items}).json() == []
    assert client.get("/api/recurring/due", headers=h).json() == []
    # 해지하면 생성만 멈추고, 일시정지는 할 수 있다
    client.post("/api/billing/plan", json={"plan": "free"}, headers=h)
    assert client.get("/api/recurring/due", headers=h).json() == []
    body = {"client_id": cid, "title": "x", "amount": 1, "day_of_month": 1, "due_days": 1, "start_month": "2026-01", "paused": True}
    r = client.put(f"/api/recurring/{rule['id']}", headers=h, json=body).json()
    assert r["paused"] and r["title"] == "유지보수 {월}" and r["invoice_count"] == 2
    assert client.delete(f"/api/recurring/{rule['id']}", headers=h).status_code == 204
    assert len(client.get("/api/invoices", headers=h).json()) == 2


def test_recurring_from_invoice(client, monkeypatch):
    monkeypatch.setattr(rec_mod, "today", lambda: date(2026, 12, 16))
    h = signup(client); cid = make_client(client, h); pro(client, h)
    inv = inv_new(client, h, cid, issue=date(2026, 12, 1))
    rule = _rule(client, h, cid, start_month="2027-01", day_of_month=1, from_invoice_id=inv["id"]).json()
    assert rule["start_month"] == "2027-01" and rule["last_period"] == "2026-12"
    assert client.get("/api/recurring/due", headers=h).json() == []
    assert _rule(client, h, cid, from_invoice_id=inv["id"]).status_code == 409


def test_recurring_validation(client):
    h = signup(client); cid = make_client(client, h); pro(client, h)
    assert _rule(client, h, cid, start_month="2026-13").status_code == 422
    assert _rule(client, h, cid, end_month="2026-01").status_code == 422
    h2 = signup(client, "b@example.com"); pro(client, h2)
    assert _rule(client, h2, cid).status_code == 404


# --- 청구서 공유 · 입금 신고 ---
def test_invoice_share_and_claim(client):
    h = signup(client); cid = make_client(client, h)
    inv = inv_new(client, h, cid, 10_000)
    assert client.post(f"/api/invoices/{inv['id']}/share", headers=h).status_code == 402
    pro(client, h)
    token = client.post(f"/api/invoices/{inv['id']}/share", headers=h).json()["share_token"]
    pub = client.get(f"/api/public/invoices/{token}").json()
    assert pub["balance"] == 10_000 and pub["pending_claim"] is None and pub["provider"]["name"]
    claim = {"payer_name": " 김고객 ", "amount": 6_000, "paid_on": today().isoformat()}
    assert client.post(f"/api/public/invoices/{token}/claim", json=claim | {"amount": 20_000}).status_code == 422
    assert client.post(f"/api/public/invoices/{token}/claim", json=claim | {"payer_name": " "}).status_code == 422
    r = client.post(f"/api/public/invoices/{token}/claim", json=claim).json()
    assert r["pending_claim"]["payer_name"] == "김고객" and r["balance"] == 10_000  # 확인 전엔 그대로
    assert client.post(f"/api/public/invoices/{token}/claim", json=claim).status_code == 409
    acts = client.get("/api/dashboard/activity", headers=h).json()
    assert acts[0]["kind"] == "payment_claimed" and acts[0]["claim_status"] == "pending"
    assert client.get("/api/dashboard/reminders", headers=h).json() == []  # 신고 들어온 건 안내 대상에서 빠짐
    cid_ = acts[0]["claim_id"]
    h2 = signup(client, "b@example.com")
    assert client.post(f"/api/invoices/{inv['id']}/claims/{cid_}/confirm", headers=h2).status_code == 404
    own = client.post(f"/api/invoices/{inv['id']}/claims/{cid_}/confirm", headers=h).json()
    assert own["paid_amount"] == 6_000 and own["pending_claim"] is None and "김고객" in own["payments"][0]["memo"]
    assert client.post(f"/api/invoices/{inv['id']}/claims/{cid_}/confirm", headers=h).status_code == 409
    # 두 번째 신고는 무시(dismiss)
    client.post(f"/api/public/invoices/{token}/claim", json=claim | {"amount": 4_000})
    c2 = client.get(f"/api/invoices/{inv['id']}", headers=h).json()["pending_claim"]["id"]
    assert client.post(f"/api/invoices/{inv['id']}/claims/{c2}/dismiss", headers=h).json()["balance"] == 4_000
    # 링크 끊기 / 다운그레이드
    client.delete(f"/api/invoices/{inv['id']}/share", headers=h)
    assert client.get(f"/api/public/invoices/{token}").status_code == 404


# --- 세금계산서 · 부가세 CSV ---
def test_tax_invoice_and_vat_csv(client):
    h = signup(client); cid = make_client(client, h)
    vat_inv = inv_new(client, h, cid, 1_100)
    none_inv = inv_new(client, h, cid, 500, tax_mode="none")
    d = today().isoformat()
    assert client.patch(f"/api/invoices/{none_inv['id']}/tax-invoice", headers=h, json={"issued_on": d}).status_code == 422
    assert client.patch(f"/api/invoices/{vat_inv['id']}/tax-invoice", headers=h, json={"issued_on": d}).json()["tax_invoice_issued_on"] == d
    y, half = today().year, 1 if today().month <= 6 else 2
    assert client.get(f"/api/reports/vat.csv?year={y}&half={half}", headers=h).status_code == 402
    pro(client, h)
    text = client.get(f"/api/reports/vat.csv?year={y}&half={half}", headers=h).text
    assert f"{d},{d}," in text and ",1000,100,1100" in text and none_inv["number"] not in text
    assert client.patch(f"/api/invoices/{vat_inv['id']}/tax-invoice", headers=h, json={"issued_on": None}).json()["tax_invoice_issued_on"] is None


def test_vat_split_matches_quote_math():
    from app import tax
    for sub in (0, 1, 9, 10, 1005, 33, 1_234_567, 999_999):
        total = tax.compute(sub, "vat")["total"]
        assert vat_split(total) == (sub, total - sub)


def test_dismissed_claim_is_shown_to_customer(client):
    h = signup(client); cid = make_client(client, h); pro(client, h)
    inv = inv_new(client, h, cid, 10_000)
    token = client.post(f"/api/invoices/{inv['id']}/share", headers=h).json()["share_token"]
    client.post(f"/api/public/invoices/{token}/claim", json={"payer_name": "김", "amount": 10_000, "paid_on": today().isoformat()})
    c = client.get(f"/api/invoices/{inv['id']}", headers=h).json()["pending_claim"]["id"]
    client.post(f"/api/invoices/{inv['id']}/claims/{c}/dismiss", headers=h, json={"reason": " 입금자명이 안 보여요 "})
    pub = client.get(f"/api/public/invoices/{token}").json()
    assert pub["pending_claim"] is None and pub["last_dismissed"]["note"] == "입금자명이 안 보여요"
    client.post(f"/api/public/invoices/{token}/claim", json={"payer_name": "김", "amount": 10_000, "paid_on": today().isoformat()})
    assert client.get(f"/api/public/invoices/{token}").json()["last_dismissed"] is None


# --- 6차 검증 ---
def test_client_with_recurring_rule_cannot_be_deleted(client):
    h = signup(client); cid = make_client(client, h); pro(client, h)
    _rule(client, h, cid)
    r = client.delete(f"/api/clients/{cid}", headers=h)
    assert r.status_code == 409 and "정기 청구" in r.text


def test_old_invoice_does_not_backfill(client, monkeypatch):
    monkeypatch.setattr(rec_mod, "today", lambda: date(2026, 12, 16))
    h = signup(client); cid = make_client(client, h); pro(client, h)
    inv = inv_new(client, h, cid, issue=date(2026, 1, 15))
    _rule(client, h, cid, start_month="2027-01", day_of_month=15, from_invoice_id=inv["id"])
    assert client.get("/api/recurring/due", headers=h).json() == []


def test_deleted_recurring_invoice_is_skipped(client, monkeypatch):
    monkeypatch.setattr(rec_mod, "today", lambda: date(2026, 12, 16))
    h = signup(client); cid = make_client(client, h); pro(client, h)
    rule = _rule(client, h, cid, start_month="2026-11", day_of_month=1).json()
    items = [{"recurring_id": rule["id"], "period": p} for p in ("2026-11", "2026-12")]
    made = client.post("/api/recurring/generate", headers=h, json={"items": items}).json()
    client.delete(f"/api/invoices/{made[0]['id']}", headers=h)
    assert client.get("/api/recurring/due", headers=h).json() == []


def test_manual_payment_closes_stale_claim(client):
    h = signup(client); cid = make_client(client, h); pro(client, h)
    inv = inv_new(client, h, cid, 1_000)
    token = client.post(f"/api/invoices/{inv['id']}/share", headers=h).json()["share_token"]
    client.post(f"/api/public/invoices/{token}/claim", json={"payer_name": "김", "amount": 1_000, "paid_on": today().isoformat()})
    pay(client, h, inv["id"], 600, today())
    own = client.get(f"/api/invoices/{inv['id']}", headers=h).json()
    assert own["pending_claim"] is None
    pub = client.get(f"/api/public/invoices/{token}").json()
    assert pub["last_dismissed"] is None  # 자동 정리는 고객에게 '못 찾음'으로 보이지 않는다
    r = client.post(f"/api/public/invoices/{token}/claim", json={"payer_name": "김", "amount": 400, "paid_on": today().isoformat()})
    assert r.status_code == 200
    acts = client.get("/api/dashboard/activity", headers=h).json()
    assert sorted(a["claim_status"] for a in acts) == ["closed", "pending"]


def test_tax_invoice_before_issue_rejected(client):
    h = signup(client); cid = make_client(client, h)
    inv = inv_new(client, h, cid, 1_100)
    assert client.patch(f"/api/invoices/{inv['id']}/tax-invoice", headers=h, json={"issued_on": "2000-01-01"}).status_code == 422


def test_is_installment(client):
    h = signup(client); cid = make_client(client, h); pro(client, h)
    q = quote_with(client, h, cid, 1000, "none")
    whole = client.post(f"/api/quotes/{q['id']}/invoice", headers=h).json()[0]
    assert whole["is_installment"] is False  # 견적 승인 → 1장 → 매달 반복 경로
    q2 = quote_with(client, h, cid, 1000, "none")
    parts = client.post(f"/api/quotes/{q2['id']}/invoice", headers=h, json={"splits": [
        {"title": "착수금", "percent": 50, "due_in_days": 3}, {"title": "잔금", "percent": 50, "due_in_days": 30}]}).json()
    assert all(p["is_installment"] for p in parts)


# --- 7차 검증 ---
def test_lowering_amount_closes_stale_claim(client):
    h = signup(client); cid = make_client(client, h); pro(client, h)
    inv = inv_new(client, h, cid, 1_000)
    token = client.post(f"/api/invoices/{inv['id']}/share", headers=h).json()["share_token"]
    client.post(f"/api/public/invoices/{token}/claim", json={"payer_name": "김", "amount": 1_000, "paid_on": today().isoformat()})
    body = {"client_id": cid, "title": "t", "amount": 500, "issue_date": inv["issue_date"], "due_date": inv["due_date"]}
    assert client.put(f"/api/invoices/{inv['id']}", headers=h, json=body).json()["pending_claim"] is None


def test_manual_payment_matching_claim_is_linked(client):
    h = signup(client); cid = make_client(client, h); pro(client, h)
    inv = inv_new(client, h, cid, 1_000)
    token = client.post(f"/api/invoices/{inv['id']}/share", headers=h).json()["share_token"]
    client.post(f"/api/public/invoices/{token}/claim", json={"payer_name": "김", "amount": 300, "paid_on": today().isoformat()})
    claim_id = client.get(f"/api/invoices/{inv['id']}", headers=h).json()["pending_claim"]["id"]
    pay(client, h, inv["id"], 300, today())
    own = client.get(f"/api/invoices/{inv['id']}", headers=h).json()
    assert own["pending_claim"] is None and own["paid_amount"] == 300
    assert client.post(f"/api/invoices/{inv['id']}/claims/{claim_id}/confirm", headers=h).status_code == 409


def test_unskip_period(client, monkeypatch):
    monkeypatch.setattr(rec_mod, "today", lambda: date(2026, 12, 16))
    h = signup(client); cid = make_client(client, h); pro(client, h)
    rule = _rule(client, h, cid, start_month="2026-12", day_of_month=1).json()
    made = client.post("/api/recurring/generate", headers=h, json={"items": [{"recurring_id": rule["id"], "period": "2026-12"}]}).json()
    client.delete(f"/api/invoices/{made[0]['id']}", headers=h)
    r = client.get("/api/recurring", headers=h).json()[0]
    assert r["skipped_periods"] == ["2026-12"]
    assert client.post(f"/api/recurring/{rule['id']}/unskip", headers=h, json={"period": "2026-12"}).json()["skipped_periods"] == []
    assert [d["period"] for d in client.get("/api/recurring/due", headers=h).json()] == ["2026-12"]
