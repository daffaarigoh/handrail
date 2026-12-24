import re
import secrets
from contextlib import asynccontextmanager
from typing import Annotated

import psycopg
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse
from psycopg_pool import PoolTimeout
from pydantic import BaseModel, StringConstraints

from . import db
from .agent import AllModelsFailed, get_models
from .chat import UnknownCustomer, handle_message
from .config import settings
from .orders import get_order
from .telegram import answer_message, decide_refund


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.pool.open()
    yield
    db.pool.close()


app = FastAPI(title="Handrail API", lifespan=lifespan)


@app.exception_handler(psycopg.OperationalError)
@app.exception_handler(PoolTimeout)
def database_unavailable(*_) -> JSONResponse:
    return JSONResponse({"detail": "Database tidak dapat dihubungi"}, 503)


def require_api_key(x_api_key: Annotated[str, Header()] = "") -> None:
    if not secrets.compare_digest(x_api_key.encode(), settings.internal_api_key.encode()):
        raise HTTPException(401, "API key tidak valid")


class ChatRequest(BaseModel):
    customer_id: int
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class TelegramMessage(BaseModel):
    telegram_id: int
    name: str = "Pelanggan"
    text: str = ""


class TelegramDecision(BaseModel):
    telegram_id: int
    data: str


class ChatResponse(BaseModel):
    reply: str
    model: str
    tools_used: list[str]
    sources: list[str]
    refund_id: int | None = None
    ticket_id: int | None = None


@app.get("/health")
def health() -> dict:
    with db.pool.connection() as conn:
        conn.execute("SELECT 1")
    return {"status": "ok", "models": [name for name, _ in get_models()]}


@app.get("/customers/{customer_id}/orders/{order_id}", dependencies=[Depends(require_api_key)])
def read_order(customer_id: int, order_id: str) -> dict:
    with db.pool.connection() as conn:
        order = get_order(conn, customer_id, order_id)
    if order is None:
        # Pesan sama untuk "tidak ada" dan "milik orang lain" agar tidak membocorkan data.
        raise HTTPException(404, "Pesanan tidak ditemukan")
    return order


@app.post("/chat", dependencies=[Depends(require_api_key)])
def chat(body: ChatRequest) -> ChatResponse:
    """refund_id dan ticket_id hanya terisi jika baru dibuat pada giliran ini."""
    try:
        result = handle_message(body.customer_id, body.message)
    except UnknownCustomer:
        raise HTTPException(404, "Pelanggan tidak ditemukan")
    except AllModelsFailed:
        raise HTTPException(503, "Model AI sedang tidak tersedia")
    return ChatResponse(
        reply=result.reply, model=result.model, tools_used=result.tools_used, sources=result.sources, **result.created
    )


@app.post("/telegram/message", dependencies=[Depends(require_api_key)])
def telegram_message(body: TelegramMessage) -> dict:
    return answer_message(body.telegram_id, body.name, body.text)


@app.post("/telegram/decision", dependencies=[Depends(require_api_key)])
def telegram_decision(body: TelegramDecision) -> dict:
    """data berasal dari tombol admin: refund:<id>:approve atau refund:<id>:reject."""
    match = re.fullmatch(r"refund:(\d{1,18}):(approve|reject)", body.data)
    if not match:
        raise HTTPException(422, "Tombol tidak dikenal")
    return decide_refund(body.telegram_id, int(match[1]), match[2] == "approve")
