"""Cấu hình fixture pytest: tạo CSDL tách biệt cho từng bài kiểm thử (SQLite hoặc PostgreSQL)."""

from __future__ import annotations

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.schema import CreateSchema, DropSchema

from tests.helpers.database import (
    SOCKET_PG,
    api,
    khoi_tao_du_lieu_co_ban,
    tao_engine_pg_schema,
    tao_sqlite_thu_nghiem,
    tao_url_pg_schema,
)


@pytest.fixture
def client():
    """Mặc định chạy SQLite trong RAM; khi có biến socket PostgreSQL sẽ dùng schema riêng từng ca."""
    if SOCKET_PG:
        ten_schema = "test_" + uuid4().hex
        engine = create_engine(
            "postgresql+psycopg://tv2@/postgres",
            connect_args={"host": SOCKET_PG, "options": "-csearch_path=" + ten_schema},
        )
        with engine.begin() as ket_noi:
            ket_noi.execute(CreateSchema(ten_schema))
    else:
        engine = tao_sqlite_thu_nghiem()
    try:
        khoi_tao_du_lieu_co_ban(engine)
        with TestClient(api) as test_client:
            yield test_client
    finally:
        if SOCKET_PG:
            with engine.begin() as ket_noi:
                ket_noi.execute(DropSchema(ten_schema, cascade=True))
        engine.dispose()


@pytest.fixture
def pg_schema_factory():
    """Cấp phát schema PostgreSQL tạm độc lập cho kiểm thử migration và tự động dọn sạch trong finally."""
    if not SOCKET_PG:
        pytest.skip("Cần PostgreSQL cục bộ (TV2_TEST_PG_SOCKET) để kiểm thử trên PostgreSQL")

    admin_engine = create_engine(
        "postgresql+psycopg://tv2@/postgres",
        connect_args={"host": SOCKET_PG},
    )
    ds_schema: list[str] = []
    ds_engine = []

    def tao_moi(tien_to: str = "mig"):
        ten = f"{tien_to}_{uuid4().hex[:12]}"
        with admin_engine.begin() as conn:
            conn.execute(CreateSchema(ten))
        ds_schema.append(ten)
        eng = tao_engine_pg_schema(ten)
        ds_engine.append(eng)
        return ten, eng, tao_url_pg_schema(ten)

    try:
        yield tao_moi
    finally:
        for eng in ds_engine:
            eng.dispose()
        with admin_engine.begin() as conn:
            for ten in ds_schema:
                conn.execute(DropSchema(ten, cascade=True))
        admin_engine.dispose()
