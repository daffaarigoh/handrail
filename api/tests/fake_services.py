"""Telegram dan Groq tiruan untuk uji menyeluruh (lihat e2e.py)."""

import json
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

updates: list[dict] = []  # pesan yang menunggu dijemput poller
sent: list[dict] = []     # semua yang dikirim n8n ke Telegram
lock = threading.Lock()


def fake_completion(messages: list[dict]) -> dict:
    """Agen tiruan: refund untuk pesan berisi 'refund A-xxxx', tiket untuk 'tiket'."""
    if messages[-1]["role"] == "tool":
        return {"role": "assistant", "content": "Selesai diproses <cek> & catat_ini."}
    text = messages[-1]["content"]
    call = None
    if match := re.search(r"refund (A-\d+)", text):
        call = ("request_refund", {"order_id": match[1], "reason": "layar <retak> & rusak_parah"})
    elif "tiket" in text:
        call = ("create_ticket", {"subject": "Minta bantuan"})
    if call is None:
        return {"role": "assistant", "content": f"Balasan untuk: {text}"}
    return {"role": "assistant", "content": "", "tool_calls": [
        {"id": "c1", "type": "function", "function": {"name": call[0], "arguments": json.dumps(call[1])}}]}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def reply(self, body: object, status: int = 200) -> None:
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.reply(sent)

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or "{}")
        method = self.path.rsplit("/", 1)[-1]
        if self.path == "/push":
            with lock:
                body["update_id"] = len(updates) + 1
                updates.append(body)
            return self.reply({})
        if method == "completions":
            return self.reply({
                "id": "x", "object": "chat.completion", "created": 0, "model": "tiruan",
                "choices": [{"index": 0, "finish_reason": "stop", "message": fake_completion(body["messages"])}],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
            })
        if method == "getUpdates":
            for _ in range(20):
                if new := [u for u in updates if u["update_id"] >= body["offset"]]:
                    return self.reply({"ok": True, "result": new})
                time.sleep(0.1)
            return self.reply({"ok": True, "result": []})
        if method == "getMe":
            return self.reply({"ok": True, "result": {"id": 1, "username": "bot_tiruan"}})
        if method != "deleteWebhook":
            with lock:
                sent.append({"method": method, **body})
        self.reply({"ok": True, "result": {"message_id": len(sent)}})


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
