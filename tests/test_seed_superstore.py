"""Kiểm tra giới hạn nạp dữ liệu của CLI trên CSDL cô lập."""

import pytest
from sqlalchemy.engine import make_url

from app.database import SessionLocal
from app.models import NhanVien
from scripts.seed_superstore import kiem_tra_bang_trong, kiem_tra_dich_seed


@pytest.mark.parametrize("url", [
    "postgresql://localhost/sales_management_superstore",
    "postgresql://localhost/sales_management_demo",
    "postgresql://example.org/sales_test",
    "postgresql://localhost/sales_test?host=example.org",
    "sqlite:///sales_test",
])
def test_chan_dich_seed_khong_phai_database_test_local(url):
    with pytest.raises(ValueError, match="_test"):
        kiem_tra_dich_seed(make_url(url))


def test_cho_phep_database_test_local():
    kiem_tra_dich_seed(make_url("postgresql+psycopg://127.0.0.1:5432/sales_test"))


def test_khong_ghi_de_du_lieu_da_co(client):
    with SessionLocal() as db:
        with pytest.raises(ValueError, match="đã có dữ liệu"):
            kiem_tra_bang_trong(db)
        assert db.get(NhanVien, "NVADMIN") is not None
