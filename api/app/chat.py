import time

from langchain_core.messages import AIMessage, HumanMessage

from . import db
from .agent import AgentResult, run_agent

HISTORY_LIMIT = 10


class UnknownCustomer(Exception):
    pass


def handle_message(customer_id: int, text: str) -> AgentResult:
    with db.pool.connection() as conn:
        if conn.execute("SELECT 1 FROM customers WHERE id = %s", (customer_id,)).fetchone() is None:
            raise UnknownCustomer
        rows = conn.execute(
            "SELECT role, content FROM messages WHERE customer_id = %s ORDER BY id DESC LIMIT %s",
            (customer_id, HISTORY_LIMIT),
        ).fetchall()
    history = [HumanMessage(c) if role == "customer" else AIMessage(c) for role, c in reversed(rows)]

    # Koneksi database tidak ditahan selama menunggu model.
    started = time.perf_counter()
    result = run_agent(customer_id, [*history, HumanMessage(text)])
    latency_ms = round((time.perf_counter() - started) * 1000)

    with db.pool.connection() as conn:
        conn.execute(
            "INSERT INTO messages (customer_id, role, content) VALUES (%s, 'customer', %s)", (customer_id, text)
        )
        conn.execute(
            """
            INSERT INTO messages (customer_id, role, content, model, input_tokens, output_tokens, latency_ms)
            VALUES (%s, 'agent', %s, %s, %s, %s, %s)
            """,
            (customer_id, result.reply, result.model, result.input_tokens, result.output_tokens, latency_ms),
        )
    return result
