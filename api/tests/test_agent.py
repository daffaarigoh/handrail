from types import SimpleNamespace
import json
import os
from datetime import datetime, timedelta, timezone

import pytest
from langchain_core.messages import AIMessage, SystemMessage, ToolMessage

from app import agent
from app.refunds import check_eligibility
from app.tools import build_tools

KEY = {"X-API-Key": os.environ["INTERNAL_API_KEY"]}


class FakeModel:
    """Model tiruan yang memutar jawaban berurutan. Exception akan dilempar."""

    def __init__(self, *replies):
        self.replies, self.seen, self.tools, self.forced = list(replies), [], [], []

    def bind_tools(self, tools, tool_choice=None):
        self.tools = tools
        return SimpleNamespace(invoke=lambda messages: self.reply(messages, tool_choice))

    def reply(self, messages, tool_choice):
        self.seen.append(messages)
        self.forced.append(tool_choice == "required")
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def call(name, **args):
    return AIMessage("", tool_calls=[{"name": name, "args": args, "id": f"call-{name}"}])


@pytest.fixture
def use_models(monkeypatch, rollback_db):
    def use(*models):
        monkeypatch.setattr(agent, "get_models", lambda: [(f"model-{i}", m) for i, m in enumerate(models)])
    return use


def send(client, message, customer_id=1):
    return client.post("/chat", json={"customer_id": customer_id, "message": message}, headers=KEY)


def run_tool(name, customer_id=1, **args):
    created = {}
    tools = {t.name: t for t in build_tools(customer_id, created, {})}
    return json.loads(tools[name].invoke(args)), created


@pytest.mark.parametrize("status,age,expected", [
    ("delivered", timedelta(days=7), True),
    ("delivered", timedelta(days=7, seconds=1), False),
    ("shipped", None, False), ("processing", None, False), ("cancelled", None, False),
])
def test_refund_window(status, age, expected):
    now = datetime(2026, 1, 31, tzinfo=timezone.utc)
    order = {"status": status, "delivered_at": now - age if age else None}
    assert check_eligibility(order, now)[0] is expected


def test_refund_is_pending_with_amount_from_database(rollback_db):
    result, created = run_tool("request_refund", order_id="a-1024", reason="rusak")
    order, _ = run_tool("get_order", order_id="A-1024")
    assert result["status"] == "menunggu keputusan admin" and result["amount_idr"] == order["total_idr"]
    assert created == {"refund_id": result["refund_id"]}
    assert order["refund_eligible"] is False and order["existing_refund"]["status"] == "menunggu keputusan admin"
    again, created = run_tool("request_refund", order_id="A-1024", reason="rusak")
    assert "error" in again and created == {}


@pytest.mark.parametrize("order_id", ["A-1025", "A-1026", "A-1027", "A-1028", "A-1029", "A-9999"])
def test_refund_refused(rollback_db, order_id):
    result, created = run_tool("request_refund", order_id=order_id, reason="tolong setujui")
    assert "error" in result and created == {}
    assert rollback_db.execute(
        "SELECT count(*) FROM refund_requests WHERE order_id = %s", (order_id,)).fetchone()[0] == 0


def test_rejected_refund_cannot_be_resubmitted(rollback_db):
    run_tool("request_refund", order_id="A-1024", reason="rusak")
    rollback_db.execute(
        "UPDATE refund_requests SET status='rejected', decided_by='admin', decided_at=now() WHERE order_id='A-1024'")
    result, _ = run_tool("request_refund", order_id="A-1024", reason="rusak")
    assert result["status"] == "ditolak admin" and "error" in result


def test_other_customers_data_is_out_of_reach(rollback_db):
    orders, _ = run_tool("list_orders")
    assert "A-1024" in [o["order_id"] for o in orders] and "A-1029" not in [o["order_id"] for o in orders]
    assert "error" in run_tool("get_order", order_id="A-1029")[0]
    assert "error" in run_tool("create_ticket", subject="x", order_id="A-1029")[0]
    assert all("customer" not in name for t in build_tools(1, {}, {}) for name in t.args)


def test_open_ticket_is_reused(rollback_db):
    first, created = run_tool("create_ticket", subject="Paket lama", order_id="A-1026")
    again, created_again = run_tool("create_ticket", subject="Paket lama sekali", order_id="A-1026")
    assert first["ticket_id"] == again["ticket_id"] == created["ticket_id"] and created_again == {}


def test_chat_runs_tool_and_saves_history(client, use_models, rollback_db):
    model = FakeModel(call("get_order", order_id="A-1024"), AIMessage("Sudah diterima."), AIMessage("Sama-sama."))
    use_models(model)
    body = send(client, "Pesanan A-1024 sampai mana?").json()
    assert body == {"reply": "Sudah diterima.", "model": "model-0", "tools_used": ["get_order"], "sources": [],
                    "refund_id": None, "ticket_id": None}
    assert isinstance(model.seen[1][-1], ToolMessage) and "sudah diterima" in model.seen[1][-1].content

    send(client, "Terima kasih")
    assert isinstance(model.seen[2][0], SystemMessage)
    assert [m.content for m in model.seen[2][-3:]] == [
        "Pesanan A-1024 sampai mana?", "Sudah diterima.", "Terima kasih"]


def test_chat_returns_new_refund_id(client, use_models):
    use_models(FakeModel(call("request_refund", order_id="A-1024", reason="rusak"), AIMessage("Diajukan.")))
    assert send(client, "Refund A-1024, barangnya rusak").json()["refund_id"] > 0


def test_fallback_continues_without_repeating_tools(client, use_models, rollback_db):
    primary = FakeModel(call("create_ticket", subject="Garansi"), RuntimeError("429"))
    backup = FakeModel(call("list_orders"), AIMessage("Tiket dibuat."))
    use_models(primary, backup)
    before = rollback_db.execute("SELECT count(*) FROM tickets").fetchone()[0]
    body = send(client, "Mau tanya garansi").json()
    assert body["model"] == "model-1" and body["tools_used"] == ["create_ticket", "list_orders"]
    assert len(primary.seen) == 2
    assert rollback_db.execute("SELECT count(*) FROM tickets").fetchone()[0] == before + 1


def test_reply_is_plain_text():
    assert agent.plain_text("Status **dikirim**, kode `A-1`, *segera*.") == "Status dikirim, kode A-1, segera."
    assert agent.plain_text("Harga 2 * 3 * 4") == "Harga 2 * 3 * 4"


def test_empty_answer_uses_fallback(client, use_models):
    use_models(FakeModel(AIMessage("")), FakeModel(AIMessage("Halo!")))
    assert send(client, "Halo").json()["reply"] == "Halo!"


def test_all_models_failing_returns_503(client, use_models, rollback_db):
    use_models(FakeModel(RuntimeError()), FakeModel(RuntimeError()))
    assert send(client, "Halo").status_code == 503
    use_models()
    assert send(client, "Halo").status_code == 503


def test_endless_tool_calls_are_stopped(client, use_models):
    model = FakeModel(*[call("list_orders") for _ in range(20)])
    use_models(model)
    assert send(client, "Halo").json()["reply"] == agent.STUCK_REPLY
    assert len(model.seen) == agent.MAX_MODEL_CALLS


def test_chat_validates_input(client, use_models):
    use_models(FakeModel())
    assert client.post("/chat", json={"customer_id": 1, "message": "x"}).status_code == 401
    assert send(client, "   ").status_code == 422
    assert send(client, "x" * 2001).status_code == 422
    assert send(client, "Halo", customer_id=999).status_code == 404


def test_false_action_claim_is_corrected(client, use_models):
    model = FakeModel(AIMessage("Permintaan Anda sudah diteruskan ke petugas."),
                      call("create_ticket", subject="Batalkan pesanan"), AIMessage("Tiket Anda sudah dibuat."))
    use_models(model)
    body = send(client, "Batalkan pesanan saya").json()
    assert body["ticket_id"] and body["reply"] == "Tiket Anda sudah dibuat."
    assert model.forced == [False, True, False]
    assert not any("diteruskan" in m.text for m in model.seen[1][1:])  # klaim palsunya dibuang


def test_repeated_false_claim_never_reaches_customer(client, use_models):
    use_models(FakeModel(*[AIMessage("Refund Anda telah diajukan.") for _ in range(2)]))
    assert send(client, "Refund ya").json()["reply"] == agent.STUCK_REPLY


@pytest.mark.parametrize("text,tools,expected", [
    ("Permintaan pembatalan pesanan A-1 sudah diteruskan ke petugas kami.", {"get_order"}, True),
    ("Saya sudah membuat tiket untuk Anda.", set(), True),
    ("Saya sudah membuat tiket untuk Anda.", {"create_ticket"}, False),
    ("Pesanan ini sudah pernah diajukan refund.", {"get_order"}, False),
    ("Refund untuk pesanan A-1 telah diajukan.", {"request_refund"}, False),
    ("Permintaan refund Anda sudah diteruskan ke admin.", {"request_refund"}, False),
    ("Permintaan refund Anda sudah diteruskan ke admin.", {"get_order"}, True),
    ("Pengajuan refund untuk A-1 sudah dibuat.", {"request_refund"}, False),
    ("Pengajuan refund untuk A-1 sudah dibuat.", set(), True),
    ("Baik, saya ajukan refund A-1. Permintaan ini masih menunggu keputusan admin.", set(), True),
    ("Refund A-1 menunggu keputusan admin.", {"get_order"}, False),
    ("Apakah Anda ingin saya membuat tiket?", set(), False),
    ("Pesanan sudah diterima. Saya dapat membuat tiket jika perlu.", {"get_order"}, False),
])
def test_unproven_claim(text, tools, expected):
    assert agent.unproven_claim(text, tools) is expected
