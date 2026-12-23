"""Tạo CSDL tách biệt cho mỗi bài kiểm thử API của cả hai thành viên."""

import os
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.schema import CreateSchema, DropSchema

from demo_21 import api, khoi_tao, sqlite_thu_nghiem

SOCKET_PG = os.getenv("TV2_TEST_PG_SOCKET")


@pytest.fixture
def client():
    """Mặc định chạy SQLite. PostgreSQL thử nghiệm dùng schema riêng cho từng ca."""
    if SOCKET_PG:
        ten_schema = "tv2_" + uuid4().hex
        engine = create_engine(
            "postgresql+psycopg://tv2@/postgres",
            connect_args={"host": SOCKET_PG, "options": "-csearch_path=" + ten_schema},
        )
        with engine.begin() as ket_noi:
            ket_noi.execute(CreateSchema(ten_schema))
    else:
        engine = sqlite_thu_nghiem()
    try:
        khoi_tao(engine)
        with TestClient(api) as client:
            yield client
    finally:
        if SOCKET_PG:
            with engine.begin() as ket_noi:
                ket_noi.execute(DropSchema(ten_schema, cascade=True))
        engine.dispose()
