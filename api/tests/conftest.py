import os
from contextlib import contextmanager

import psycopg
import pytest
from fastapi.testclient import TestClient

from app import db
from app.main import app


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def conn():
    """Koneksi dengan akun API; semua perubahan dibatalkan setelah tes."""
    with psycopg.connect(os.environ["DATABASE_URL"]) as c, c.transaction(force_rollback=True):
        yield c


@pytest.fixture
def rollback_db(conn, monkeypatch):
    """Arahkan aplikasi ke koneksi tes, supaya data demo tidak ikut berubah."""

    class TestPool:
        @contextmanager
        def connection(self):
            with conn.transaction():
                yield conn

    monkeypatch.setattr(db, "pool", TestPool())
    return conn
