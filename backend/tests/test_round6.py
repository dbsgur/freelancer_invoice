"""6라운드: 변경 계약서 · 청구 취소/환불/감액 · 수정 요청 비교 · 알림 메일 · 공유 링크 보안 · 계정."""
import json
from datetime import timedelta

import pytest

from app import mailer
from app.config import today

from .conftest import signup
from .test_features2 import pay, pro
from .test_flow import make_client
from .test_regressions import quote_with
from .test_round5 import inv_new


@pytest.fixture(autouse=True)
def _outbox():
    mailer.OUTBOX.clear()
    yield
    mailer.OUTBOX.clear()


def _share(c, h, kind, obj_id):
    r = c.post(f"/api/{kind}/{obj_id}/share", headers=h)
    assert r.status_code == 200, r.text
    return r.json()["share_token"]


def _sign(c, token, name="김고객"):
    v = c.get(f"/api/public/contracts/{token}").json()["version"]
    return c.post(f"/api/public/contracts/{token}/sign", json={"name": name, "agree": True, "version": v})


def _signed_contract(c, h, cid):
    q = quote_with(c, h, cid, 1_000_000)
    ct = c.post(f"/api/quotes/{q['id']}/contract", headers=h).json()
    assert c.patch(f"/api/contracts/{ct['id']}/status", headers=h, json={"status": "signed"}).status_code == 200
    return ct


# --- 변경 계약서 ---
def test_amend_requires_signed_and_links_to_root(client):
    h = signup(client); cid = make_client(client, h)
    q = quote_with(client, h, cid, 1000)
    draft = client.post(f"/api/quotes/{q['id']}/contract", headers=h).json()
    assert client.post(f"/api/contracts/{draft['id']}/amend", headers=h).status_code == 409

    ct = _signed_contract(client, h, cid)
    r = client.post(f"/api/contracts/{ct['id']}/amend", headers=h)
    assert r.status_code == 201, r.text
    am = r.json()
    assert am["parent_id"] == ct["id"] and am["status"] == "draft" and am["title"].startswith("[변경]")
    assert am["amount"] == ct["amount"] and "원계약" in am["body"] and am["quote_id"] is None
    # 서명 전 변경 계약서가 있으면 또 못 만든다
    assert client.post(f"/api/contracts/{ct['id']}/amend", headers=h).status_code == 409
    # 변경 계약서는 수정 가능, 원계약은 여전히 잠김
    body = {"client_id": cid, "title": am["title"], "body": am["body"], "amount": 1_500_000}
    assert client.put(f"/api/contracts/{am['id']}", headers=h, json=body).status_code == 200
    assert client.put(f"/api/contracts/{ct['id']}", headers=h, json=body | {"title": "x"}).status_code == 409
    assert client.patch(f"/api/contracts/{am['id']}/status", headers=h, json={"status": "signed"}).status_code == 200

    root = client.get(f"/api/contracts/{ct['id']}", headers=h).json()
    assert [a["id"] for a in root["amendments"]] == [am["id"]]
    # 변경의 변경 → 원계약에 붙고, 금액은 마지막 서명된 변경 기준
    am2 = client.post(f"/api/contracts/{am['id']}/amend", headers=h).json()
    assert am2["parent_id"] == ct["id"] and am2["amount"] == 1_500_000
    assert client.get(f"/api/contracts/{am2['id']}", headers=h).json()["parent"]["id"] == ct["id"]


def test_public_amendment_shows_parent(client):
    h = signup(client); pro(client, h); cid = make_client(client, h)
    ct = _signed_contract(client, h, cid)
    am = client.post(f"/api/contracts/{ct['id']}/amend", headers=h).json()
    tok = _share(client, h, "contracts", am["id"])
    pub = client.get(f"/api/public/contracts/{tok}").json()
    assert pub["parent_title"] == ct["title"] and pub["parent_signed_at"] == today().isoformat()


# --- 청구 취소 · 환불 · 감액 ---
def test_cancel_unpaid_invoice_frees_quote(client):
    h = signup(client); cid = make_client(client, h)
    q = quote_with(client, h, cid, 1000, "none")
    inv = client.post(f"/api/quotes/{q['id']}/invoice", headers=h).json()[0]
    assert client.post(f"/api/quotes/{q['id']}/invoice", headers=h).status_code == 409
    r = client.post(f"/api/invoices/{inv['id']}/cancel", headers=h, json={"reason": "프로젝트 취소"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "cancelled" and r.json()["balance"] == 0 and r.json()["cancel_reason"] == "프로젝트 취소"
    # 미수금·입금 안내에서 빠지고, 견적서는 다시 청구할 수 있다
    assert client.get("/api/dashboard", headers=h).json()["outstanding"] == 0
    assert client.get("/api/dashboard/reminders", headers=h).json() == []
    assert client.get(f"/api/quotes/{q['id']}", headers=h).json()["invoiced_amount"] == 0
    # 취소된 청구서는 수정·입금 불가
    assert client.post(f"/api/invoices/{inv['id']}/payments", headers=h,
                       json={"amount": 10, "paid_at": today().isoformat()}).status_code == 409
    again = client.post(f"/api/quotes/{q['id']}/invoice", headers=h)
    assert again.status_code == 201
    # 다시 청구했으면 취소를 되돌리면 견적 금액을 넘는다
    assert client.post(f"/api/invoices/{inv['id']}/restore", headers=h).status_code == 409
    client.delete(f"/api/invoices/{again.json()[0]['id']}", headers=h)
    assert client.post(f"/api/invoices/{inv['id']}/restore", headers=h).json()["status"] == "unpaid"


def test_cancel_paid_invoice_requires_refund_date(client):
    h = signup(client); cid = make_client(client, h)
    inv = inv_new(client, h, cid, amount=1000, tax_mode="none")
    pay(client, h, inv["id"], 400, today())
    r = client.post(f"/api/invoices/{inv['id']}/cancel", headers=h, json={})
    assert r.status_code == 409 and "400" in r.text
    r = client.post(f"/api/invoices/{inv['id']}/cancel", headers=h, json={"refunded_on": today().isoformat()})
    body = r.json()
    assert body["status"] == "cancelled" and body["paid_amount"] == 0 and body["refunded_amount"] == 400
    assert [p["kind"] for p in body["payments"]] == ["payment", "void_refund"]
    # 이번 달 입금은 순액
    assert client.get("/api/dashboard", headers=h).json()["received_this_month"] == 0
    # 취소 상태에서는 입금·환불 기록을 못 지운다
    pid = body["payments"][1]["id"]
    assert client.delete(f"/api/invoices/{inv['id']}/payments/{pid}", headers=h).status_code == 409
    # 되돌리면 다시 받을 돈 (환불은 남음)
    restored = client.post(f"/api/invoices/{inv['id']}/restore", headers=h).json()
    assert restored["balance"] == 1000 and restored["status"] == "unpaid"


def test_partial_refund_reduces_amount_and_undo(client):
    h = signup(client); cid = make_client(client, h)
    inv = inv_new(client, h, cid, amount=1000, tax_mode="none")
    pay(client, h, inv["id"], 1000, today())
    url = f"/api/invoices/{inv['id']}/refunds"
    assert client.post(url, headers=h, json={"amount": 1001, "refunded_on": today().isoformat()}).status_code == 409
    assert client.post(url, headers=h, json={"amount": 1000, "refunded_on": today().isoformat()}).status_code == 409
    assert client.post(url, headers=h, json={"amount": 100, "refunded_on": (today() + timedelta(days=1)).isoformat()}).status_code == 422
    r = client.post(url, headers=h, json={"amount": 300, "refunded_on": today().isoformat(), "memo": "범위 축소"})
    assert r.status_code == 201, r.text
    inv2 = r.json()
    assert (inv2["amount"], inv2["paid_amount"], inv2["status"], inv2["refunded_amount"]) == (700, 700, "paid", 300)
    refund = next(p for p in inv2["payments"] if p["kind"] == "refund")
    assert refund["amount"] == -300 and refund["memo"] == "범위 축소"
    # 원래 입금을 먼저 지우면 받은 돈이 음수 → 막는다
    first = next(p for p in inv2["payments"] if p["kind"] == "payment")
    assert client.delete(f"/api/invoices/{inv['id']}/payments/{first['id']}", headers=h).status_code == 409
    # 환불을 지우면 청구 금액도 돌아온다
    back = client.delete(f"/api/invoices/{inv['id']}/payments/{refund['id']}", headers=h).json()
    assert (back["amount"], back["paid_amount"], back["status"]) == (1000, 1000, "paid")


def test_income_csv_has_negative_refund_row(client):
    h = signup(client); pro(client, h); cid = make_client(client, h)
    inv = inv_new(client, h, cid, amount=1100, tax_mode="vat")
    pay(client, h, inv["id"], 1100, today())
    client.post(f"/api/invoices/{inv['id']}/refunds", headers=h, json={"amount": 110, "refunded_on": today().isoformat()})
    text = client.get(f"/api/reports/income.csv?year={today().year}", headers=h).text
    assert ",-110," in text and "환불" in text


def test_tax_invoice_amend_flag_and_vat_csv(client):
    h = signup(client); pro(client, h); cid = make_client(client, h)
    inv = inv_new(client, h, cid, amount=1100, tax_mode="vat")
    t = today().isoformat()
    r = client.patch(f"/api/invoices/{inv['id']}/tax-invoice", headers=h, json={"issued_on": t}).json()
    assert r["tax_invoice_amount"] == 1100 and r["needs_tax_amend"] is False
    # 감액하면 수정세금계산서 필요
    body = {"client_id": cid, "title": "t", "amount": 550, "issue_date": inv["issue_date"], "due_date": inv["due_date"], "tax_mode": "vat"}
    assert client.put(f"/api/invoices/{inv['id']}", headers=h, json=body).json()["needs_tax_amend"] is True
    r = client.patch(f"/api/invoices/{inv['id']}/tax-invoice/amended", headers=h, json={"issued_on": t}).json()
    assert r["needs_tax_amend"] is False and r["tax_invoice_amount"] == 550
    # 취소하면 다시 필요 → 0원으로 수정 발행
    assert client.post(f"/api/invoices/{inv['id']}/cancel", headers=h, json={}).json()["needs_tax_amend"] is True
    half = 1 if today().month <= 6 else 2
    csv = client.get(f"/api/reports/vat.csv?year={today().year}&half={half}", headers=h).text
    assert "청구 취소" in csv and "수정세금계산서 필요" in csv
    r = client.patch(f"/api/invoices/{inv['id']}/tax-invoice/amended", headers=h, json={"issued_on": t}).json()
    assert r["needs_tax_amend"] is False and r["tax_invoice_amount"] == 0
    # 세금계산서 없이 취소한 청구서는 부가세 자료에서 빠진다
    other = inv_new(client, h, cid, amount=2200, tax_mode="vat")
    client.post(f"/api/invoices/{other['id']}/cancel", headers=h, json={})
    csv = client.get(f"/api/reports/vat.csv?year={today().year}&half={half}", headers=h).text
    assert other["number"] not in csv


def test_cancelled_invoice_public_link(client):
    h = signup(client); pro(client, h); cid = make_client(client, h)
    inv = inv_new(client, h, cid, amount=1000)
    tok = _share(client, h, "invoices", inv["id"])
    client.post(f"/api/public/invoices/{tok}/claim", json={"payer_name": "김", "amount": 1000, "paid_on": today().isoformat()})
    client.post(f"/api/invoices/{inv['id']}/cancel", headers=h, json={"reason": "중복 발행"})
    pub = client.get(f"/api/public/invoices/{tok}").json()
    assert pub["status"] == "cancelled" and pub["cancel_reason"] == "중복 발행" and pub["pending_claim"] is None
    r = client.post(f"/api/public/invoices/{tok}/claim", json={"payer_name": "김", "amount": 10, "paid_on": today().isoformat()})
    assert r.status_code == 409 and "취소" in r.text


# --- 수정 요청 뒤 바뀐 내용 ---
def test_change_request_diff(client):
    h = signup(client); pro(client, h); cid = make_client(client, h)
    r = client.post("/api/quotes", headers=h, json={
        "client_id": cid, "title": "웹사이트", "issue_date": today().isoformat(), "tax_mode": "none",
        "items": [{"description": "디자인", "quantity": 1, "unit_price": 1000},
                  {"description": "개발", "quantity": 2, "unit_price": 500},
                  {"description": "유지보수", "quantity": 1, "unit_price": 300}],
    })
    q = r.json()
    tok = _share(client, h, "quotes", q["id"])
    assert client.get(f"/api/public/quotes/{tok}").json()["changes"] is None
    client.post(f"/api/public/quotes/{tok}/request-change", json={"name": "김고객", "message": "유지보수 빼 주세요"})
    # 아직 안 고쳤으면 비교할 게 없다
    assert client.get(f"/api/public/quotes/{tok}").json()["changes"] is None
    client.put(f"/api/quotes/{q['id']}", headers=h, json={
        "client_id": cid, "title": "웹사이트 리뉴얼", "issue_date": today().isoformat(), "tax_mode": "none",
        "items": [{"description": "디자인", "quantity": 1, "unit_price": 1000},
                  {"description": "개발", "quantity": 2, "unit_price": 450},
                  {"description": "QA", "quantity": 1, "unit_price": 100}],
    })
    ch = client.get(f"/api/public/quotes/{tok}").json()["changes"]
    kinds = {i["description"]: i["change"] for i in ch["items"]}
    assert kinds == {"디자인": "same", "개발": "changed", "QA": "added", "유지보수": "removed"}
    dev = next(i for i in ch["items"] if i["description"] == "개발")
    assert dev["before"]["unit_price"] == 500 and dev["after"]["unit_price"] == 450
    assert ch["fields"] == [{"label": "제목", "before": "웹사이트", "after": "웹사이트 리뉴얼"}]
    assert (ch["total_before"], ch["total_after"]) == (2300, 2000)
    assert ch["message"] == "유지보수 빼 주세요" and ch["requested_by"] == "김고객"
    # 소유자 화면에도
    assert client.get(f"/api/quotes/{q['id']}", headers=h).json()["changes"]["total_after"] == 2000
    # 승인하면 더 이상 표시하지 않는다
    v = client.get(f"/api/public/quotes/{tok}").json()["version"]
    acc = client.post(f"/api/public/quotes/{tok}/accept", json={"name": "김고객", "agree": True, "version": v})
    assert acc.json()["changes"] is None


# --- 알림 메일 ---
def test_owner_notified_by_mail(client):
    h = signup(client); pro(client, h); cid = make_client(client, h)
    q = quote_with(client, h, cid, 1000)
    tok = _share(client, h, "quotes", q["id"])
    client.post(f"/api/public/quotes/{tok}/request-change", json={"name": "김고객", "message": "단가 조정 부탁"})
    v = client.get(f"/api/public/quotes/{tok}").json()["version"]
    client.post(f"/api/public/quotes/{tok}/accept", json={"name": "김고객", "agree": True, "version": v})
    ct = client.post(f"/api/quotes/{q['id']}/contract", headers=h).json()
    _sign(client, _share(client, h, "contracts", ct["id"]))
    inv = inv_new(client, h, cid, amount=1000)
    itok = _share(client, h, "invoices", inv["id"])
    client.post(f"/api/public/invoices/{itok}/claim", json={"payer_name": "김", "amount": 1000, "paid_on": today().isoformat()})
    subjects = [m["subject"] for m in mailer.OUTBOX]
    assert len(subjects) == 4 and all(m["to"] == "a@example.com" for m in mailer.OUTBOX)
    assert "수정을 요청" in subjects[0] and "단가 조정 부탁" in mailer.OUTBOX[0]["body"]
    assert "승인" in subjects[1] and "서명" in subjects[2] and "입금" in subjects[3]
    assert f"/quotes/{q['id']}" in mailer.OUTBOX[1]["body"]


def test_notify_can_be_turned_off(client):
    h = signup(client); pro(client, h); cid = make_client(client, h)
    me = client.get("/api/auth/me", headers=h).json()
    assert me["notify_email"] is True
    prof = {k: me[k] for k in ("name", "business_name", "business_number", "phone", "bank_account")}
    assert client.put("/api/auth/me", headers=h, json=prof | {"notify_email": False}).json()["notify_email"] is False
    # 다른 항목만 저장해도 알림 설정은 그대로
    assert client.put("/api/auth/me", headers=h, json=prof | {"phone": "010"}).json()["notify_email"] is False
    tok = _share(client, h, "quotes", quote_with(client, h, cid, 1000)["id"])
    client.post(f"/api/public/quotes/{tok}/request-change", json={"name": "김", "message": "수정"})
    assert mailer.OUTBOX == []


# --- 공유 링크 보안 ---
def test_share_expiry(client):
    h = signup(client); pro(client, h); cid = make_client(client, h)
    q = quote_with(client, h, cid, 1000)
    tok = _share(client, h, "quotes", q["id"])
    url = f"/api/quotes/{q['id']}/share/settings"
    assert client.put(url, headers=h, json={"expires_on": (today() - timedelta(days=1)).isoformat()}).status_code == 422
    r = client.put(url, headers=h, json={"expires_on": today().isoformat()})
    assert r.json()["share_expires_on"] == today().isoformat()
    assert client.get(f"/api/public/quotes/{tok}").status_code == 200  # 오늘까지는 열림
    # 날짜가 지나면 410 (DB를 직접 과거로)
    from app.db import get_db
    from app.main import app
    from app.models import Quote
    db = next(app.dependency_overrides[get_db]())
    db.get(Quote, q["id"]).share_expires_on = today() - timedelta(days=1)
    db.commit()
    r = client.get(f"/api/public/quotes/{tok}")
    assert r.status_code == 410 and "기간" in r.text
    # 만료일을 지우면 다시 열림
    client.put(url, headers=h, json={"expires_on": None})
    assert client.get(f"/api/public/quotes/{tok}").status_code == 200


def test_share_pin_and_lockout(client):
    h = signup(client); pro(client, h); cid = make_client(client, h)
    inv = inv_new(client, h, cid, amount=1000)
    tok = _share(client, h, "invoices", inv["id"])
    url = f"/api/invoices/{inv['id']}/share/settings"
    assert client.put(url, headers=h, json={"pin": "12"}).status_code == 422
    r = client.put(url, headers=h, json={"pin": "4821"}).json()
    assert r["share_has_pin"] is True and "4821" not in json.dumps(r)
    pub = f"/api/public/invoices/{tok}"
    assert client.get(pub).status_code == 403
    assert client.get(pub, headers={"X-Share-Pin": "4821"}).status_code == 200
    # POST도 비밀번호 필요
    claim = {"payer_name": "김", "amount": 10, "paid_on": today().isoformat()}
    assert client.post(f"{pub}/claim", json=claim).status_code == 403
    for _ in range(4):
        assert client.get(pub, headers={"X-Share-Pin": "0000"}).status_code == 403
    r = client.get(pub, headers={"X-Share-Pin": "0000"})  # 5번째 → 잠김
    assert r.status_code == 403
    r = client.get(pub, headers={"X-Share-Pin": "4821"})
    assert r.status_code == 429 and "분 뒤" in r.text
    assert client.get(f"/api/invoices/{inv['id']}", headers=h).json()["share_locked_until"] is not None
    # 새 비밀번호를 정하면 잠금이 풀린다
    assert client.put(url, headers=h, json={"pin": "9999"}).json()["share_locked_until"] is None
    assert client.get(pub, headers={"X-Share-Pin": "9999"}).status_code == 200
    # 비밀번호 해제 (만료일은 같이 보내는 값으로)
    assert client.put(url, headers=h, json={"clear_pin": True}).json()["share_has_pin"] is False
    assert client.get(pub).status_code == 200


def test_share_settings_pro_and_owner_only(client):
    h = signup(client); cid = make_client(client, h)
    q = quote_with(client, h, cid, 1000)
    assert client.put(f"/api/quotes/{q['id']}/share/settings", headers=h, json={"pin": "1234"}).status_code == 402
    h2 = signup(client, "b@example.com"); pro(client, h2)
    assert client.put(f"/api/quotes/{q['id']}/share/settings", headers=h2, json={"pin": "1234"}).status_code == 404


# --- 계정: 비밀번호 변경 · 재설정 · 내보내기 ---
def test_change_password_logs_out_other_tokens(client):
    h = signup(client)
    other = {"Authorization": "Bearer " + client.post("/api/auth/login", json={"email": "a@example.com", "password": "password123"}).json()["access_token"]}
    bad = client.put("/api/auth/me/password", headers=h, json={"current_password": "nope", "new_password": "newpassword1"})
    assert bad.status_code == 422
    r = client.put("/api/auth/me/password", headers=h, json={"current_password": "password123", "new_password": "newpassword1"})
    assert r.status_code == 200
    fresh = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.get("/api/auth/me", headers=fresh).status_code == 200
    assert client.get("/api/auth/me", headers=other).status_code == 401
    assert client.get("/api/auth/me", headers=h).status_code == 401
    assert client.post("/api/auth/login", json={"email": "a@example.com", "password": "newpassword1"}).status_code == 200


def _reset_token_from_mail() -> str:
    body = mailer.OUTBOX[-1]["body"]
    return body.split("reset-password?token=")[1].split()[0]


def _age_reset(minutes: int) -> None:
    """재설정 링크를 minutes 분 전에 발급한 것으로 돌린다."""
    from app.db import get_db
    from app.main import app
    from app.models import User
    db = next(app.dependency_overrides[get_db]())
    u = db.get(User, 1)
    u.reset_expires_at = u.reset_expires_at - timedelta(minutes=minutes)
    db.commit()


def test_password_reset_flow(client):
    signup(client)
    # 없는 이메일도 같은 응답, 메일은 안 감
    assert client.post("/api/auth/password/forgot", json={"email": "nobody@example.com"}).status_code == 202
    assert mailer.OUTBOX == []
    assert client.post("/api/auth/password/forgot", json={"email": "A@example.com"}).status_code == 202
    assert mailer.OUTBOX[-1]["to"] == "a@example.com"
    first = _reset_token_from_mail()
    # 5분 안에 다시 요청하면 메일을 또 보내지 않는다 (메일함 폭탄 방지) — 처음 링크가 그대로 유효
    client.post("/api/auth/password/forgot", json={"email": "a@example.com"})
    assert len(mailer.OUTBOX) == 1
    _age_reset(minutes=6)
    client.post("/api/auth/password/forgot", json={"email": "a@example.com"})
    assert len(mailer.OUTBOX) == 2
    token = _reset_token_from_mail()
    # 새로 요청하면 이전 링크는 무효
    assert client.post("/api/auth/password/reset", json={"token": first, "password": "brandnew123"}).status_code == 400
    r = client.post("/api/auth/password/reset", json={"token": token, "password": "brandnew123"})
    assert r.status_code == 200
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"}).status_code == 200
    # 한 번만 쓸 수 있다
    assert client.post("/api/auth/password/reset", json={"token": token, "password": "another123"}).status_code == 400
    assert client.post("/api/auth/login", json={"email": "a@example.com", "password": "brandnew123"}).status_code == 200


def test_password_reset_expires(client):
    signup(client)
    client.post("/api/auth/password/forgot", json={"email": "a@example.com"})
    token = _reset_token_from_mail()
    _age_reset(minutes=60)
    assert client.post("/api/auth/password/reset", json={"token": token, "password": "brandnew123"}).status_code == 400


def test_export_contains_own_data_without_secrets(client):
    h = signup(client); pro(client, h); cid = make_client(client, h)
    q = quote_with(client, h, cid, 1000)
    client.put(f"/api/quotes/{q['id']}/share/settings", headers=h, json={"pin": "1234"})
    inv = inv_new(client, h, cid, amount=500)
    pay(client, h, inv["id"], 500, today())
    h2 = signup(client, "b@example.com"); make_client(client, h2, "남의거래처")
    r = client.get("/api/auth/me/export", headers=h)
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    data = r.json()
    assert data["profile"]["email"] == "a@example.com"
    assert [c["name"] for c in data["clients"]] == ["에이컴퍼니"]
    assert len(data["quotes"]) == 1 and len(data["quote_items"]) == 1 and len(data["payments"]) == 1
    raw = r.text
    for secret in ("password_hash", "share_pin_hash", "reset_token_hash", "pbkdf2"):
        assert secret not in raw
