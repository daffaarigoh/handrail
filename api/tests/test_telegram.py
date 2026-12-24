import pytest
from langchain_core.messages import AIMessage

from app.config import settings
from app.telegram import answer_message

from .test_agent import KEY, FakeModel, call, use_models  # noqa: F401

USER, ADMIN = 555, 999


@pytest.fixture(autouse=True)
def admin(monkeypatch):
    monkeypatch.setattr(settings, "admin_telegram_id", str(ADMIN))


def orders(conn, telegram_id=USER):
    return conn.execute(
        """SELECT o.id, o.status FROM orders o JOIN telegram_links l USING (customer_id)
           WHERE l.telegram_id = %s ORDER BY o.id""", (telegram_id,)).fetchall()


def decide(client, data, telegram_id=ADMIN):
    return client.post("/telegram/decision", json={"telegram_id": telegram_id, "data": data}, headers=KEY)


@pytest.fixture
def refund(client, use_models, rollback_db):  # noqa: F811
    answer_message(USER, "Daffa <b>", "/start")
    order_id = orders(rollback_db)[0][0]
    use_models(FakeModel(call("request_refund", order_id=order_id, reason="rusak & <pecah>"), AIMessage("Diajukan.")))
    return answer_message(USER, "Daffa <b>", f"refund {order_id}, rusak")


def test_start_creates_private_demo_account(rollback_db):
    body = answer_message(USER, "Daffa", "/start")
    mine = orders(rollback_db)
    assert [s for _, s in mine] == ["delivered", "delivered", "shipped", "processing"]
    assert all(order_id in body["reply"] for order_id, _ in mine)
    answer_message(USER, "Daffa", "/start")
    assert orders(rollback_db) == mine
    answer_message(556, "Lain", "/start")
    assert not set(mine) & set(orders(rollback_db, 556))


def test_first_message_without_start_is_answered(use_models, rollback_db):  # noqa: F811
    use_models(FakeModel(AIMessage("Halo!")))
    assert answer_message(USER, "Daffa", "halo")["reply"] == "Halo!"


def test_reset_is_limited(rollback_db):
    replies = [answer_message(USER, "Daffa", "/reset")["reply"] for _ in range(6)]
    assert "Batas" in replies[5] and "Batas" not in replies[4]
    assert len(orders(rollback_db)) == 20


def test_daily_message_limit(use_models, rollback_db, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "daily_message_limit", 2)
    use_models(FakeModel(AIMessage("1"), AIMessage("2")))
    assert [answer_message(USER, "D", "hai")["reply"] for _ in range(2)] == ["1", "2"]
    assert "Batas 2 pesan" in answer_message(USER, "D", "hai")["reply"]


@pytest.mark.parametrize("text,expected", [("/id", "555"), ("", "pesan teks"), ("x" * 2001, "terlalu panjang")])
def test_simple_replies(rollback_db, text, expected):
    answer_message(USER, "Daffa", "/start")
    assert expected in answer_message(USER, "Daffa", text)["reply"]


def test_refund_goes_to_admin_with_escaped_text(refund):
    assert refund["refund_id"] and refund["admin_chat_id"] == str(ADMIN)
    assert "Daffa &lt;b&gt;" in refund["admin_text"] and "rusak &amp; &lt;pecah&gt;" in refund["admin_text"]
    assert "Rp549.000" in refund["admin_text"]


def test_only_first_admin_decision_counts(client, refund, rollback_db):
    stranger = decide(client, f"refund:{refund['refund_id']}:approve", USER).json()
    assert "Hanya admin" in stranger["notice"] and stranger["customer_text"] is None
    approved = decide(client, f"refund:{refund['refund_id']}:approve").json()
    assert approved["customer_chat_id"] == USER and "disetujui" in approved["customer_text"]
    again = decide(client, f"refund:{refund['refund_id']}:reject").json()
    assert "sudah diputuskan" in again["notice"] and again["admin_text"] is None
    assert rollback_db.execute(
        "SELECT status FROM refund_requests WHERE id = %s", (refund["refund_id"],)).fetchone()[0] == "approved"


@pytest.mark.parametrize("data", ["", "refund:x:approve", "refund:1:approve:1", "hapus:1:approve"])
def test_unknown_button_is_rejected(client, data):
    assert decide(client, data).status_code == 422


def test_busy_models_get_friendly_reply_and_admin_alert(use_models, rollback_db):  # noqa: F811
    use_models(FakeModel(RuntimeError()))
    body = answer_message(USER, "Daffa", "halo")
    assert "sibuk" in body["reply"] and "Semua model" in body["admin_text"]


def test_endpoints_require_key(client):
    assert client.post("/telegram/message", json={"telegram_id": 1}).status_code == 401
    assert client.post("/telegram/decision", json={"telegram_id": 1, "data": "x"}).status_code == 401
