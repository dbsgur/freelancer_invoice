"""가벼운 시작 시 마이그레이션. 각 단계는 멱등이라 여러 번 돌려도 안전하다.

정식 마이그레이션 도구(Alembic)를 도입하기 전까지, 이미 만들어진 DB가
새 코드에서 깨지지 않도록 필요한 변경만 적용한다.
"""
from sqlalchemy import Engine, MetaData, inspect, text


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


def run(engine: Engine, metadata: MetaData | None = None) -> list[str]:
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

        # 2) 모델에는 있는데 기존 테이블에 없는 컬럼을 nullable로 추가 (새 테이블은 create_all이 만든다)
        if metadata is not None:
            for table in metadata.sorted_tables:
                existing = _columns(insp, table.name)
                if not existing:
                    continue
                for col in table.columns:
                    if col.name not in existing:
                        ddl_type = col.type.compile(dialect=conn.dialect)
                        conn.execute(text(f"ALTER TABLE {table.name} ADD COLUMN {col.name} {ddl_type}"))
                        applied.append(f"{table.name}.{col.name}")

        # 2-1) 세금 방식이 생기기 전 청구서: 견적서에서 만든 것은 견적서의 방식을 따른다 (멱등)
        inv_cols = _columns(inspect(conn), "invoices")
        if "tax_mode" in inv_cols and "quote_id" in inv_cols and _columns(inspect(conn), "quotes"):
            n = conn.execute(text(
                "UPDATE invoices SET tax_mode = (SELECT q.tax_mode FROM quotes q WHERE q.id = invoices.quote_id) "
                "WHERE tax_mode IS NULL AND quote_id IS NOT NULL"
            )).rowcount
            if n:
                applied.append(f"backfill invoices.tax_mode x{n}")

        # 3) 문서 번호 유니크 (기존 DB엔 테이블 제약이 없으므로 인덱스로)
        for table in ("quotes", "invoices"):
            if insp.has_table(table):
                if n := _renumber_duplicates(conn, table):
                    applied.append(f"renumber {table} x{n}")
                conn.execute(text(
                    f"CREATE UNIQUE INDEX IF NOT EXISTS uq_{table}_user_number ON {table} (user_id, number)"
                ))

        # 공유 토큰 유니크 (SQLite는 ADD COLUMN에 UNIQUE를 못 붙이므로 인덱스로)
        for table in ("quotes", "contracts", "invoices"):
            if "share_token" in _columns(inspect(conn), table):
                conn.execute(text(
                    f"CREATE UNIQUE INDEX IF NOT EXISTS uq_{table}_share_token ON {table} (share_token)"
                ))

        # 정기 청구 회차 유일 (NULL 끼리는 겹쳐도 됨)
        if {"recurring_id", "period"} <= _columns(inspect(conn), "invoices"):
            conn.execute(text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_invoices_recurring_period ON invoices (recurring_id, period)"
            ))

        # 발송 시각이 생기기 전 '발송' 견적서: 만든 시각으로 (후속 연락 기준)
        if "sent_at" in _columns(inspect(conn), "quotes"):
            n = conn.execute(text(
                "UPDATE quotes SET sent_at = created_at WHERE sent_at IS NULL AND status = 'sent'"
            )).rowcount
            if n:
                applied.append(f"backfill quotes.sent_at x{n}")

        # 세금계산서 금액이 생기기 전 발행 기록: 그때의 청구 금액으로 발행했다고 본다 (수정세금계산서 판단 기준)
        if "tax_invoice_amount" in _columns(inspect(conn), "invoices"):
            n = conn.execute(text(
                "UPDATE invoices SET tax_invoice_amount = amount "
                "WHERE tax_invoice_issued_on IS NOT NULL AND tax_invoice_amount IS NULL"
            )).rowcount
            if n:
                applied.append(f"backfill invoices.tax_invoice_amount x{n}")
        if "tax_invoice_issued_amount" in _columns(inspect(conn), "invoices"):
            n = conn.execute(text(
                "UPDATE invoices SET tax_invoice_issued_amount = tax_invoice_amount "
                "WHERE tax_invoice_issued_on IS NOT NULL AND tax_invoice_issued_amount IS NULL"
            )).rowcount
            if n:
                applied.append(f"backfill invoices.tax_invoice_issued_amount x{n}")

        # 기존 테이블에 붙인 컬럼의 인덱스 (create_all은 이미 있는 테이블엔 인덱스를 만들지 않는다)
        for table, col in (("users", "reset_token_hash"), ("contracts", "parent_id")):
            if col in _columns(inspect(conn), table):
                conn.execute(text(f"CREATE INDEX IF NOT EXISTS ix_{table}_{col} ON {table} ({col})"))

        # 4) 금액 컬럼 BIGINT — SQLite INTEGER는 이미 64비트라 PostgreSQL에서만 필요
        if dialect == "postgresql":
            for table, col in (("quote_items", "unit_price"), ("contracts", "amount"),
                               ("invoices", "amount"), ("payments", "amount")):
                if insp.has_table(table):
                    conn.execute(text(f"ALTER TABLE {table} ALTER COLUMN {col} TYPE BIGINT"))
    return applied
