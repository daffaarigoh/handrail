"""Uji menyeluruh: Telegram tiruan -> poller -> n8n -> API -> database -> n8n -> Telegram.

Jalankan dari laptop setelah stack uji menyala. Lihat README.
"""

import json
import re
import subprocess
import time
import urllib.request

URL = "http://127.0.0.1:18080"
USER, ADMIN = 555, 999
COMPOSE = ["docker", "compose", "-f", "compose.yaml", "-f", "compose.e2e.yaml"]


def sent() -> list[dict]:
    return json.load(urllib.request.urlopen(URL + "/sent", timeout=5))


def push(update: dict) -> int:
    before = len(sent())
    urllib.request.urlopen(urllib.request.Request(URL + "/push", json.dumps(update).encode()), timeout=5).read()
    return before


def message(text: str | None, chat_type: str = "private") -> int:
    body = {"from": {"id": USER, "first_name": "Daffa_<b>"}, "chat": {"id": USER, "type": chat_type}, "message_id": 1}
    return push({"message": body | ({"text": text} if text else {"photo": []})})


def button(data: str, user: int = ADMIN) -> int:
    return push({"callback_query": {"id": "q1", "from": {"id": user}, "data": data,
                                    "message": {"message_id": 77, "chat": {"id": user}}}})


def wait(before: int, what: str, check, timeout: int = 40) -> dict:
    end = time.time() + timeout
    while time.time() < end:
        if hit := next((m for m in sent()[before:] if check(m)), None):
            print(f"LULUS  {what}")
            return hit
        time.sleep(0.4)
    raise SystemExit(f"GAGAL  {what}\nTerkirim: {json.dumps(sent()[before:], ensure_ascii=False, indent=1)}")


def to(chat: int, text: str, method: str = "sendMessage"):
    return lambda m: m["method"] == method and str(m.get("chat_id")) == str(chat) and text in m.get("text", "")


def main() -> None:
    welcome = wait(message("/start"), "/start menampilkan pesanan pribadi", to(USER, "pesanan contoh"))
    assert welcome["parse_mode"] == "HTML" and "Daffa_&lt;b&gt;" in welcome["text"] and "n8n" not in welcome["text"]
    order = re.search(r"A-\d+", welcome["text"])[0]

    start = message("halo")
    wait(start, "status sedang mengetik muncul", lambda m: m["method"] == "sendChatAction")
    wait(start, "pesan biasa dijawab", to(USER, "Balasan untuk: halo"))
    wait(message(None), "foto dijawab dengan sopan", to(USER, "pesan teks"))

    start = message(f"refund {order}")
    wait(start, "jawaban dengan karakter khusus terkirim", to(USER, "&lt;cek&gt; &amp; catat_ini"))
    ask = wait(start, "admin menerima permintaan refund", to(ADMIN, "menunggu keputusan"))
    markup = ask["reply_markup"]
    buttons = (json.loads(markup) if isinstance(markup, str) else markup)["inline_keyboard"][0]
    approve, reject = (b["callback_data"] for b in buttons)

    start = button(approve, USER)
    wait(start, "bukan admin ditolak", lambda m: m["method"] == "answerCallbackQuery" and "Hanya admin" in m["text"])
    start = button(approve)
    wait(start, "pesan admin diperbarui", to(ADMIN, "Disetujui", "editMessageText"))
    wait(start, "pelanggan dikabari", to(USER, "sudah disetujui"))
    start = button(reject)
    wait(start, "keputusan kedua diabaikan", lambda m: "sudah diputuskan" in m.get("text", ""))

    wait(message("buat tiket"), "admin menerima tiket", to(ADMIN, "Tiket #"))

    start = message("halo dari grup", "group")
    wait(message("halo lagi"), "pesan setelah grup dijawab", to(USER, "halo lagi"))
    assert not any("dari grup" in m.get("text", "") for m in sent()[start:]), "pesan grup seharusnya diabaikan"
    print("LULUS  pesan grup diabaikan")

    subprocess.run([*COMPOSE, "stop", "api"], check=True, capture_output=True)
    start = message("api mati")
    wait(start, "pelanggan dapat permintaan maaf saat API mati", to(USER, "gangguan"))
    wait(start, "admin dikabari lewat workflow error", to(ADMIN, "Workflow gagal"))
    subprocess.run([*COMPOSE, "start", "api"], check=True, capture_output=True)
    time.sleep(8)
    wait(message("sudah pulih"), "layanan pulih setelah API hidup lagi", to(USER, "sudah pulih"), 60)
    print("\nSemua langkah lulus")


if __name__ == "__main__":
    main()
