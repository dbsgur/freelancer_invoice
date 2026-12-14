"""가벼운 시작 시 마이그레이션. 각 단계는 멱등이라 여러 번 돌려도 안전하다.

정식 마이그레이션 도구(Alembic)를 도입하기 전까지, 이미 만들어진 DB가
새 코드에서 깨지지 않도록 필요한 변경만 적용한다.
"""
from sqlalchemy import Engine, inspect, text


def _columns(insp, table: str) -> set[str]:
    return {c["name"] for c in insp.get_columns(table)} if insp.has_table(table) else set()


def _renumber_duplicates(conn, table: str) -> int:
    """이전 버전이 만든 중복 번호(예: INV-2026-10000 두 건)를 뒤쪽 건부터 새 번호로 바꾼다."""
    dups = conn.execute(text(
        f"SELECT user_id, number FROM {table} GROUP BY user_id, number HAVING COUNT(*) > 1"
    )).all()
    fixed = 0
    for user_id, number in dups:
        prefix = number.rsplit("-", 1)[0] + "-"
        rows = conn.execute(text(f"SELECT number FROM {table} WHERE user_id = :u AND number LIKE :p"),
                            {"u": user_id, "p": prefix + "%"}).scalars().all()
        seq = max(int(n.rsplit("-", 1)[1]) for n in rows)
        ids = conn.execute(text(f"SELECT id FROM {table} WHERE user_id = :u AND number = :n ORDER BY id"),
                           {"u": user_id, "n": number}).scalars().all()
        for row_id in ids[1:]:  # 가장 먼저 만든 건은 번호 유지
            seq += 1
            conn.execute(text(f"UPDATE {table} SET number = :n WHERE id = :i"),
                         {"n": f"{prefix}{seq:04d}", "i": row_id})
            fixed += 1
    return fixed


def run(engine: Engine) -> list[str]:
    applied: list[str] = []
    with engine.begin() as conn:
        insp = inspect(conn)
        dialect = conn.dialect.name

        # 1) quotes.apply_vat(bool) → quotes.tax_mode('vat' | 'none' | 'withholding')
        cols = _columns(insp, "quotes")
        if cols and "tax_mode" not in cols:
            conn.execute(text("ALTER TABLE quotes ADD COLUMN tax_mode VARCHAR(20) NOT NULL DEFAULT 'vat'"))
            if "apply_vat" in cols:
                conn.execute(text("UPDATE quotes SET tax_mode = CASE WHEN apply_vat THEN 'vat' ELSE 'none' END"))
            applied.append("quotes.tax_mode")
        if "apply_vat" in cols:
            conn.execute(text("ALTER TABLE quotes DROP COLUMN apply_vat"))  # SQLite 3.35+
            applied.append("drop quotes.apply_vat")

        # 2) 문서 번호 유니크 (기존 DB엔 테이블 제약이 없으므로 인덱스로)
        for table in ("quotes", "invoices"):
            if insp.has_table(table):
                if n := _renumber_duplicates(conn, table):
                    applied.append(f"renumber {table} x{n}")
                conn.execute(text(
                    f"CREATE UNIQUE INDEX IF NOT EXISTS uq_{table}_user_number ON {table} (user_id, number)"
                ))

        # 3) 금액 컬럼 BIGINT — SQLite INTEGER는 이미 64비트라 PostgreSQL에서만 필요
        if dialect == "postgresql":
            for table, col in (("quote_items", "unit_price"), ("contracts", "amount"),
                               ("invoices", "amount"), ("payments", "amount")):
                if insp.has_table(table):
                    conn.execute(text(f"ALTER TABLE {table} ALTER COLUMN {col} TYPE BIGINT"))
    return applied
