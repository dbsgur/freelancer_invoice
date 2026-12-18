"""6라운드 1차 검토 반영: 검토에서 재현한 문제들이 다시 생기지 않는지."""
from datetime import date, datetime, timedelta, timezone

import pytest

from app import mailer
from app.config import today
from app.routers.reports import split_payment, vat_split

from .conftest import signup
from .test_features2 import pay, pro
from .test_flow import make_client
from .test_regressions import quote_with
from .test_round5 import inv_new
from .test_round6 import _share, _sign, _signed_contract


@pytest.fixture(autouse=True)
def _outbox():
    mailer.OUTBOX.clear()
    yield
    mailer.OUTBOX.clear()


def _db():
    from app.db import get_db
    from app.main import app
    return next(app.dependency_overrides[get_db]())


def _vat_csv(c, h, d: date) -> str:
    return c.get(f"/api/reports/vat.csv?year={d.year}&half={1 if d.month <= 6 else 2}", headers=h).text


def _row(csv: str, number: str) -> list[list[str]]:
    return [line.split(",") for line in csv.splitlines() if number in line]


# --- 금액 ---
def test_tax_date_reedit_keeps_amend_flag(client):
    h = signup(client); cid = make_client(client, h)
    inv = inv_new(client, h, cid, amount=1100, tax_mode="vat")
    url = f"/api/invoices/{inv['id']}/tax-invoice"
    client.patch(url, headers=h, json={"issued_on": today().isoformat()})
    body = {"client_id": cid, "title": "t", "amount": 770, "issue_date": inv["issue_date"], "due_date": inv["due_date"], "tax_mode": "vat"}
    assert client.put(f"/api/invoices/{inv['id']}", headers=h, json=body).json()["needs_tax_amend"] is True
    # 발행일만 다시 저장해도 '수정세금계산서 필요'가 사라지면 안 된다 (검토 A1: True 1100 → False 770 이었음)
    r = client.patch(url, headers=h, json={"issued_on": today().isoformat()}).json()
    assert r["needs_tax_amend"] is True and r["tax_invoice_amount"] == 1100 and r["tax_invoice_issued_amount"] == 1100
    # 세금 방식은 세금계산서를 발행한 뒤에는 바꿀 수 없다
    assert client.put(f"/api/invoices/{inv['id']}", headers=h, json=body | {"tax_mode": "none"}).status_code == 409
    # 기록을 지우면 다 같이 지워진다
    r = client.patch(url, headers=h, json={"issued_on": None}).json()
    assert r["tax_invoice_amount"] is None and r["tax_invoice_issued_amount"] is None and r["needs_tax_amend"] is False


def test_vat_csv_keeps_reported_period(client):
    """지난 기간에 발행한 세금계산서를 이번 기간에 감액 수정 → 지난 기간 자료는 그대로, 차액은 이번 기간에 (검토 A6)."""
    h = signup(client); pro(client, h); cid = make_client(client, h)
    t = today()
    prev = date(t.year, 3, 2) if t.month > 6 else date(t.year - 1, 9, 1)
    inv = inv_new(client, h, cid, amount=1100, tax_mode="vat", issue=prev)
    client.patch(f"/api/invoices/{inv['id']}/tax-invoice", headers=h, json={"issued_on": prev.isoformat()})
    before = _row(_vat_csv(client, h, prev), inv["number"])
    body = {"client_id": cid, "title": "t", "amount": 550, "issue_date": inv["issue_date"], "due_date": inv["due_date"], "tax_mode": "vat"}
    client.put(f"/api/invoices/{inv['id']}", headers=h, json=body)
    client.patch(f"/api/invoices/{inv['id']}/tax-invoice/amended", headers=h, json={"issued_on": t.isoformat()})

    old = _row(_vat_csv(client, h, prev), inv["number"])
    assert len(old) == 1 and old[0][6:9] == ["1000", "100", "1100"] == before[0][6:9]
    new = _row(_vat_csv(client, h, t), inv["number"])
    assert len(new) == 1 and new[0][6:9] == ["-500", "-50", "-550"] and new[0][1] == t.isoformat()


def test_negative_splits_mirror_positive():
    for amount in (1000, 999, 1, 12345):
        for mode in ("vat", "withholding", "none", None):
            assert split_payment(-amount, mode) == tuple(-x for x in split_payment(amount, mode))
        assert vat_split(-amount) == tuple(-x for x in vat_split(amount))


def test_cancelled_invoice_out_of_installments(client):
    h = signup(client); cid = make_client(client, h)
    q = quote_with(client, h, cid, 1000, "none")
    first = client.post(f"/api/quotes/{q['id']}/invoice", headers=h).json()[0]
    assert first["is_installment"] is False
    client.post(f"/api/invoices/{first['id']}/cancel", headers=h, json={})
    again = client.post(f"/api/quotes/{q['id']}/invoice", headers=h).json()[0]
    assert again["is_installment"] is False  # 취소한 것까지 세어 '분할'로 보이면 안 된다


def test_client_avg_days_ignores_refunds(client):
    h = signup(client); cid = make_client(client, h)
    issue = today() - timedelta(days=30)
    inv = inv_new(client, h, cid, amount=1000, issue=issue)
    pay(client, h, inv["id"], 1000, issue + timedelta(days=10))
    r = client.post(f"/api/invoices/{inv['id']}/refunds", headers=h, json={"amount": 100, "refunded_on": today().isoformat()})
    assert r.status_code == 201, r.text
    s = client.get(f"/api/clients/{cid}/summary", headers=h).json()
    assert s["avg_days_to_pay"] == 10  # 검토 A5: 환불일(오늘)이 완납일로 잡혀 30 이었음


# --- 공유 링크 ---
def test_pin_lock_expires_and_resets_counter(client):
    h = signup(client); pro(client, h); cid = make_client(client, h)
    inv = inv_new(client, h, cid, amount=1000)
    tok = _share(client, h, "invoices", inv["id"])
    client.put(f"/api/invoices/{inv['id']}/share/settings", headers=h, json={"pin": "4821"})
    pub = f"/api/public/invoices/{tok}"
    for _ in range(5):
        assert client.get(pub, headers={"X-Share-Pin": "0000"}).status_code == 403
    assert client.get(pub, headers={"X-Share-Pin": "4821"}).status_code == 429
    # 비밀번호 없이 열어 본 것은 시도로 세지 않는다
    from app.models import Invoice
    db = _db()
    db.get(Invoice, inv["id"]).share_locked_until = datetime.now(timezone.utc) - timedelta(seconds=1)
    db.commit()
    assert client.get(pub).status_code == 403
    assert client.get(pub, headers={"X-Share-Pin": "4821"}).status_code == 200
    db.expire_all()
    assert db.get(Invoice, inv["id"]).share_pin_fails == 0
    # 풀린 뒤에는 다시 5번의 기회
    for _ in range(4):
        assert client.get(pub, headers={"X-Share-Pin": "0000"}).status_code == 403
    assert client.get(pub, headers={"X-Share-Pin": "4821"}).status_code == 200


def test_expired_link_can_still_change_settings_and_reshare_clears_expiry(client):
    h = signup(client); pro(client, h); cid = make_client(client, h)
    q = quote_with(client, h, cid, 1000)
    tok = _share(client, h, "quotes", q["id"])
    url = f"/api/quotes/{q['id']}/share/settings"
    from app.models import Quote
    db = _db()
    past = today() - timedelta(days=3)
    db.get(Quote, q["id"]).share_expires_on = past
    db.commit()
    # 지난 만료일을 그대로 둔 채 비밀번호만 바꾸기 (검토 B3: 422 였음)
    r = client.put(url, headers=h, json={"expires_on": past.isoformat(), "pin": "1234"})
    assert r.status_code == 200 and r.json()["share_has_pin"] is True
    # 새 과거 날짜로 바꾸는 건 여전히 막는다
    assert client.put(url, headers=h, json={"expires_on": (past - timedelta(days=1)).isoformat()}).status_code == 422
    assert client.get(f"/api/public/quotes/{tok}").status_code == 410
    # 링크를 끊었다 다시 만들면 지난 만료일은 지워진다
    client.delete(f"/api/quotes/{q['id']}/share", headers=h)
    tok2 = _share(client, h, "quotes", q["id"])
    assert client.get(f"/api/quotes/{q['id']}", headers=h).json()["share_expires_on"] is None
    assert client.get(f"/api/public/quotes/{tok2}", headers={"X-Share-Pin": "1234"}).status_code == 200


def test_request_change_mail_throttled(client):
    h = signup(client); pro(client, h); cid = make_client(client, h)
    q = quote_with(client, h, cid, 1000)
    tok = _share(client, h, "quotes", q["id"])
    for n in range(5):
        r = client.post(f"/api/public/quotes/{tok}/request-change", json={"name": "김", "message": f"수정 {n}"})
        assert r.status_code == 200
    assert len(mailer.OUTBOX) == 1  # 검토 B2: 요청마다 메일이 나갔음
    assert client.get(f"/api/quotes/{q['id']}", headers=h).json()["change_request"] == "수정 4"  # 내용은 최신으로 저장
    from app.models import Quote
    db = _db()
    qq = db.get(Quote, q["id"])
    qq.change_mailed_at = datetime.now(timezone.utc) - timedelta(minutes=11)
    db.commit()
    client.post(f"/api/public/quotes/{tok}/request-change", json={"name": "김", "message": "다시"})
    assert len(mailer.OUTBOX) == 2


def test_diff_ignores_reorder_and_resave(client):
    h = signup(client); pro(client, h); cid = make_client(client, h)
    items = [{"description": "작업", "quantity": 1, "unit_price": 100},
             {"description": "작업", "quantity": 2, "unit_price": 300}]
    base = {"client_id": cid, "title": "견적", "issue_date": today().isoformat(), "tax_mode": "none"}
    q = client.post("/api/quotes", headers=h, json=base | {"items": items}).json()
    tok = _share(client, h, "quotes", q["id"])
    client.post(f"/api/public/quotes/{tok}/request-change", json={"name": "김", "message": "검토"})
    # 같은 이름 줄의 순서만 바꿔 저장 → 고객에게 보이는 변화 없음
    client.put(f"/api/quotes/{q['id']}", headers=h, json=base | {"items": items[::-1]})
    assert client.get(f"/api/public/quotes/{tok}").json()["changes"] is None
    # 둘 중 하나만 바꾸면 그 줄만 '바뀜'
    client.put(f"/api/quotes/{q['id']}", headers=h, json=base | {"items": [items[1], items[0] | {"unit_price": 150}]})
    ch = client.get(f"/api/public/quotes/{tok}").json()["changes"]
    assert sorted(i["change"] for i in ch["items"]) == ["changed", "same"]
    changed = next(i for i in ch["items"] if i["change"] == "changed")
    assert changed["before"]["unit_price"] == 100 and changed["after"]["unit_price"] == 150


# --- 변경 계약서 ---
def test_amendment_client_locked_and_blocked_after_root_cancelled(client):
    h = signup(client); pro(client, h); cid = make_client(client, h)
    other = make_client(client, h, "다른 거래처")
    ct = _signed_contract(client, h, cid)
    am = client.post(f"/api/contracts/{ct['id']}/amend", headers=h).json()
    body = {"client_id": other, "title": am["title"], "body": am["body"], "amount": am["amount"]}
    assert client.put(f"/api/contracts/{am['id']}", headers=h, json=body).status_code == 422
    tok = _share(client, h, "contracts", am["id"])
    # 원계약 해지 → 변경 계약서는 서명·공유·상태 변경 모두 막힌다
    assert client.patch(f"/api/contracts/{ct['id']}/status", headers=h, json={"status": "cancelled"}).status_code == 200
    r = _sign(client, tok)
    assert r.status_code == 409 and "원계약" in r.text
    assert client.patch(f"/api/contracts/{am['id']}/status", headers=h, json={"status": "signed"}).status_code == 409
    client.delete(f"/api/contracts/{am['id']}/share", headers=h)
    assert client.post(f"/api/contracts/{am['id']}/share", headers=h).status_code == 409


def test_contract_list_includes_amendment_links(client):
    h = signup(client); cid = make_client(client, h)
    ct = _signed_contract(client, h, cid)
    am = client.post(f"/api/contracts/{ct['id']}/amend", headers=h).json()
    rows = {c["id"]: c for c in client.get("/api/contracts", headers=h).json()}
    assert rows[am["id"]]["parent_id"] == ct["id"]
    assert [a["id"] for a in rows[ct["id"]]["amendments"]] == [am["id"]]


# --- 계정 ---
def test_profile_partial_update_keeps_other_fields(client):
    h = signup(client)
    full = {"name": "윤", "business_name": "윤스튜디오", "business_number": "123-45-67890", "phone": "010-1", "bank_account": "국민 1"}
    client.put("/api/auth/me", headers=h, json=full)
    me = client.put("/api/auth/me", headers=h, json={"notify_email": False}).json()
    assert me["notify_email"] is False and all(me[k] == v for k, v in full.items())  # 검토 C3: 상호 등이 '' 로 지워졌음
    me = client.put("/api/auth/me", headers=h, json={"phone": "010-2", "name": None}).json()
    assert me["phone"] == "010-2" and me["name"] == "윤"
    assert client.put("/api/auth/me", headers=h, json={"name": ""}).status_code == 422


def test_reset_token_single_use_even_if_reused(client):
    signup(client)
    client.post("/api/auth/password/forgot", json={"email": "a@example.com"})
    token = mailer.OUTBOX[-1]["body"].split("reset-password?token=")[1].split()[0]
    assert client.post("/api/auth/password/reset", json={"token": token, "password": "brandnew123"}).status_code == 200
    assert client.post("/api/auth/password/reset", json={"token": token, "password": "another1234"}).status_code == 400
    assert client.post("/api/auth/login", json={"email": "a@example.com", "password": "brandnew123"}).status_code == 200


def test_mail_subject_newlines_flattened():
    mailer.send("x@example.com", "견적\r\nBcc: evil@example.com", "본문")
    assert mailer.OUTBOX[-1]["subject"] == "견적 Bcc: evil@example.com"


# --- 2차 검토 ---
def test_vat_csv_two_amendments_keep_each_period(client):
    """감액(1기) → 취소(2기): 1기 자료는 다시 받아도 그대로, 2기에는 두 번째 차액만 (2차 검토 #2)."""
    h = signup(client); pro(client, h); cid = make_client(client, h)
    t = today()
    if t.month <= 6:
        pytest.skip("두 기간이 모두 지나야 하는 시나리오 (하반기에 실행)")
    issue, cut = date(t.year, 3, 1), date(t.year, 5, 1)
    inv = inv_new(client, h, cid, amount=1_100_000, tax_mode="vat", issue=issue)
    client.patch(f"/api/invoices/{inv['id']}/tax-invoice", headers=h, json={"issued_on": issue.isoformat()})
    body = {"client_id": cid, "title": "t", "amount": 550_000, "issue_date": inv["issue_date"], "due_date": inv["due_date"], "tax_mode": "vat"}
    client.put(f"/api/invoices/{inv['id']}", headers=h, json=body)
    client.patch(f"/api/invoices/{inv['id']}/tax-invoice/amended", headers=h, json={"issued_on": cut.isoformat()})
    h1 = [r[6:9] for r in _row(_vat_csv(client, h, issue), inv["number"])]
    assert h1 == [["1000000", "100000", "1100000"], ["-500000", "-50000", "-550000"]]
    # 발행일은 첫 수정세금계산서보다 늦출 수 없다
    r = client.patch(f"/api/invoices/{inv['id']}/tax-invoice", headers=h, json={"issued_on": date(t.year, 6, 1).isoformat()})
    assert r.status_code == 422
    client.post(f"/api/invoices/{inv['id']}/cancel", headers=h, json={})
    # 앞선 수정보다 이른 날짜는 거절
    r = client.patch(f"/api/invoices/{inv['id']}/tax-invoice/amended", headers=h, json={"issued_on": date(t.year, 4, 1).isoformat()})
    assert r.status_code == 422
    client.patch(f"/api/invoices/{inv['id']}/tax-invoice/amended", headers=h, json={"issued_on": t.isoformat()})
    assert [r[6:9] for r in _row(_vat_csv(client, h, issue), inv["number"])] == h1
    assert [r[6:9] for r in _row(_vat_csv(client, h, t), inv["number"])] == [["-500000", "-50000", "-550000"]]


def test_diff_shows_issue_date_and_party_changes(client):
    h = signup(client); pro(client, h); cid = make_client(client, h)
    q = quote_with(client, h, cid, 1000)
    tok = _share(client, h, "quotes", q["id"])
    client.post(f"/api/public/quotes/{tok}/request-change", json={"name": "김", "message": "발행일 바꿔 주세요"})
    full = client.get(f"/api/quotes/{q['id']}", headers=h).json()
    body = {"client_id": cid, "title": full["title"], "issue_date": (today() - timedelta(days=3)).isoformat(),
            "tax_mode": full["tax_mode"], "items": [{k: i[k] for k in ("description", "quantity", "unit_price")} for i in full["items"]]}
    assert client.put(f"/api/quotes/{q['id']}", headers=h, json=body).status_code == 200
    ch = client.get(f"/api/public/quotes/{tok}").json()["changes"]
    assert ch is not None and [f["label"] for f in ch["fields"]] == ["발행일"]  # 2차 검토 #3: None 이었음
    client.put("/api/auth/me", headers=h, json={"phone": "010-9999-0000"})
    ch = client.get(f"/api/public/quotes/{tok}").json()["changes"]
    assert "공급자" in [f["label"] for f in ch["fields"]]


def test_change_mail_not_starved_by_steady_requests(client):
    h = signup(client); pro(client, h); cid = make_client(client, h)
    q = quote_with(client, h, cid, 1000)
    tok = _share(client, h, "quotes", q["id"])
    from app.models import Quote
    db = _db()
    client.post(f"/api/public/quotes/{tok}/request-change", json={"name": "김", "message": "1"})
    for n in range(3):  # 9분 간격으로 계속 와도, 처음 메일에서 10분이 지나면 다시 보낸다
        qq = db.get(Quote, q["id"]); db.refresh(qq)
        qq.change_requested_at = datetime.now(timezone.utc) - timedelta(minutes=9)
        qq.change_mailed_at = qq.change_mailed_at - timedelta(minutes=5) if qq.change_mailed_at else None
        db.commit()
        client.post(f"/api/public/quotes/{tok}/request-change", json={"name": "김", "message": str(n)})
    assert len(mailer.OUTBOX) == 2


# --- 3차 검토 ---
def test_change_mail_after_owner_fix(client):
    """고친 뒤 고객이 다시 요청하면 10분 안이어도 메일 (3차 검토 #1)."""
    h = signup(client); pro(client, h); cid = make_client(client, h)
    q = quote_with(client, h, cid, 1000)
    tok = _share(client, h, "quotes", q["id"])
    client.post(f"/api/public/quotes/{tok}/request-change", json={"name": "김", "message": "1"})
    full = client.get(f"/api/quotes/{q['id']}", headers=h).json()
    body = {"client_id": cid, "title": "고침", "issue_date": full["issue_date"], "tax_mode": full["tax_mode"],
            "items": [{k: i[k] for k in ("description", "quantity", "unit_price")} for i in full["items"]]}
    assert client.put(f"/api/quotes/{q['id']}", headers=h, json=body).status_code == 200
    client.post(f"/api/public/quotes/{tok}/request-change", json={"name": "김", "message": "2"})
    assert len(mailer.OUTBOX) == 2


def test_diff_does_not_leak_client_contacts(client):
    h = signup(client); pro(client, h); cid = make_client(client, h, "A사")
    other = client.post("/api/clients", headers=h, json={"name": "B사", "company": "B사", "phone": "010-2222-3333", "email": "secret@b.com"}).json()["id"]
    q = quote_with(client, h, cid, 1000)
    tok = _share(client, h, "quotes", q["id"])
    client.post(f"/api/public/quotes/{tok}/request-change", json={"name": "김", "message": "x"})
    full = client.get(f"/api/quotes/{q['id']}", headers=h).json()
    body = {"client_id": other, "title": full["title"], "issue_date": full["issue_date"], "tax_mode": full["tax_mode"],
            "items": [{k: i[k] for k in ("description", "quantity", "unit_price")} for i in full["items"]]}
    client.put(f"/api/quotes/{q['id']}", headers=h, json=body)
    r = client.get(f"/api/public/quotes/{tok}").text
    assert "B사" in r and "secret@b.com" not in r and "010-2222-3333" not in r


def test_amend_without_amount_change_rejected(client):
    h = signup(client); cid = make_client(client, h)
    inv = inv_new(client, h, cid, amount=1100, tax_mode="vat")
    client.patch(f"/api/invoices/{inv['id']}/tax-invoice", headers=h, json={"issued_on": today().isoformat()})
    r = client.patch(f"/api/invoices/{inv['id']}/tax-invoice/amended", headers=h, json={"issued_on": today().isoformat()})
    assert r.status_code == 422  # 3차 검토 #3: 차액 없는 기록이 앞선 수정의 날짜를 옮겼음
