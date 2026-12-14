"""2차 검증(서브에이전트)에서 나온 문제의 회귀 테스트."""
import subprocess
import sys

from sqlalchemy import create_engine, text

from app import migrate
from app.config import today
from app.db import Base

from .conftest import signup
from .test_flow import make_client
from .test_regressions import quote_with


def test_migrates_old_schema(tmp_path):
    """apply_vat 시절 DB가 새 코드에서 그대로 열려야 한다."""
    engine = create_engine(f"sqlite:///{tmp_path}/old.db")
    with engine.begin() as c:
        c.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY)"))
        c.execute(text("""CREATE TABLE quotes (id INTEGER PRIMARY KEY, user_id INTEGER, client_id INTEGER,
            number VARCHAR(30), title VARCHAR(200), issue_date DATE, valid_until DATE,
            apply_vat BOOLEAN NOT NULL, notes TEXT, status VARCHAR(20), created_at DATETIME)"""))
        c.execute(text("INSERT INTO quotes (id,user_id,client_id,number,title,issue_date,apply_vat,notes,status) "
                       "VALUES (1,1,1,'Q-2026-0001','a','2026-12-01',1,'','draft'),(2,1,1,'Q-2026-0002','b','2026-12-01',0,'','draft')"))
    assert migrate.run(engine) == ["quotes.tax_mode", "drop quotes.apply_vat"]
    assert migrate.run(engine) == []  # 멱등
    Base.metadata.create_all(engine)
    with engine.connect() as c:
        assert c.execute(text("SELECT tax_mode FROM quotes ORDER BY id")).scalars().all() == ["vat", "none"]


def test_quote_total_cap(client):
    h = signup(client); cid = make_client(client, h)
    r = client.post("/api/quotes", headers=h, json={
        "client_id": cid, "title": "t", "issue_date": today().isoformat(),
        "items": [{"description": "x", "quantity": 100_000, "unit_price": 1_000_000_000_000}] * 3,
    })
    assert r.status_code == 422 and "1조" in r.text


def test_withholding_contract_amount_is_pretax(client):
    h = signup(client); cid = make_client(client, h)
    q = quote_with(client, h, cid, 1_000_000, "withholding")
    ct = client.post(f"/api/quotes/{q['id']}/contract", headers=h).json()
    assert q["total"] == 967_000 and ct["amount"] == 1_000_000


def test_manual_invoice_cannot_exceed_quote(client):
    h = signup(client); cid = make_client(client, h)
    q = quote_with(client, h, cid, 1000, "none")
    body = {"client_id": cid, "quote_id": q["id"], "title": "x", "amount": 600,
            "issue_date": "2026-12-01", "due_date": "2026-12-02"}
    inv = client.post("/api/invoices", json=body, headers=h)
    assert inv.status_code == 201
    assert client.post("/api/invoices", json=body, headers=h).status_code == 409  # 600+600 > 1000
    # 자기 자신은 빼고 계산: 같은 청구서를 1000으로 올리는 건 허용
    assert client.put(f"/api/invoices/{inv.json()['id']}", json={**body, "amount": 1000}, headers=h).status_code == 200


def test_one_live_contract_per_quote_via_put(client):
    h = signup(client); cid = make_client(client, h)
    q = quote_with(client, h, cid, 1000)
    client.post(f"/api/quotes/{q['id']}/contract", headers=h)
    other = client.post("/api/contracts", json={"client_id": cid, "title": "o", "amount": 1}, headers=h).json()
    r = client.put(f"/api/contracts/{other['id']}", json={"client_id": cid, "quote_id": q["id"], "title": "o", "amount": 1}, headers=h)
    assert r.status_code == 409


def test_free_split_limit_counts_existing(client):
    h = signup(client); cid = make_client(client, h)
    q = quote_with(client, h, cid, 1000, "none")
    two = [{"title": "a", "percent": 50, "due_in_days": 1}, {"title": "b", "percent": 50, "due_in_days": 2}]
    invs = client.post(f"/api/quotes/{q['id']}/invoice", json={"splits": two}, headers=h).json()
    client.delete(f"/api/invoices/{invs[1]['id']}", headers=h)
    r = client.post(f"/api/quotes/{q['id']}/invoice", json={"splits": two}, headers=h)
    assert r.status_code == 402


def test_secret_required_unless_dev():
    code = "import app.config"
    env = {"PATH": "/usr/bin:/bin"}
    r = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, cwd=".")
    assert r.returncode != 0 and "SECRET_KEY" in r.stderr
    r = subprocess.run([sys.executable, "-c", code], env={**env, "APP_ENV": "development"}, capture_output=True, cwd=".")
    assert r.returncode == 0


def test_migration_renumbers_duplicate_numbers(tmp_path):
    """3차 검증: 이전 버전이 만든 중복 번호가 있어도 서버가 떠야 한다."""
    engine = create_engine(f"sqlite:///{tmp_path}/dup.db")
    with engine.begin() as c:
        c.execute(text("CREATE TABLE invoices (id INTEGER PRIMARY KEY, user_id INTEGER, number VARCHAR(30))"))
        c.execute(text("INSERT INTO invoices (user_id, number) VALUES "
                       "(1,'INV-2026-9999'),(1,'INV-2026-10000'),(1,'INV-2026-10000'),(2,'INV-2026-0001')"))
    assert migrate.run(engine) == ["renumber invoices x1"]
    with engine.connect() as c:
        nums = c.execute(text("SELECT number FROM invoices WHERE user_id=1 ORDER BY id")).scalars().all()
    assert nums == ["INV-2026-9999", "INV-2026-10000", "INV-2026-10001"]
    assert migrate.run(engine) == []
