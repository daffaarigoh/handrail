"""Jemput pesan dari Telegram lalu teruskan ke n8n.

Dengan cara ini laptop tidak perlu punya alamat publik atau tunnel. Pesan
diproses satu per satu, dan baru dianggap selesai setelah n8n menerimanya.
"""

import json
import os
import time
import urllib.error
import urllib.request

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
API = os.environ.get("TELEGRAM_API_URL") or "https://api.telegram.org"
WEBHOOK = "http://n8n:5678/webhook/telegram"
HEADERS = {"Content-Type": "application/json"}


def post(url: str, body: dict, timeout: int, headers: dict | None = None) -> dict:
    request = urllib.request.Request(url, json.dumps(body).encode(), {**HEADERS, **(headers or {})})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        content = response.read()
    return json.loads(content) if content else {}


def telegram(method: str, **params) -> object:
    return post(f"{API}/bot{TOKEN}/{method}", params, timeout=40)["result"]


def forward(update: dict) -> None:
    key = {"X-API-Key": os.environ["INTERNAL_API_KEY"]}
    while True:
        try:
            post(WEBHOOK, update, timeout=150, headers=key)
            return
        except urllib.error.HTTPError as error:
            if error.code != 404:  # n8n sudah menerima; kegagalan workflow ditangani workflow error
                print(f"Workflow n8n menjawab {error.code}", flush=True)
                return
        except TimeoutError:
            print("Workflow n8n terlalu lama, lanjut ke pesan berikutnya", flush=True)
            return
        except (urllib.error.URLError, OSError, ValueError):
            pass
        print("Menunggu workflow n8n siap ...", flush=True)
        time.sleep(3)


def main() -> None:
    if not TOKEN:
        print("TELEGRAM_BOT_TOKEN belum diisi di .env. Telegram tidak aktif.", flush=True)
        while True:
            time.sleep(3600)
    offset, ready = 0, False
    while True:
        try:
            if not ready:
                telegram("deleteWebhook")  # getUpdates ditolak selama webhook lama masih terpasang
                print(f"Bot @{telegram('getMe')['username']} siap menerima pesan.", flush=True)
                ready = True
            updates = telegram("getUpdates", offset=offset, timeout=25, allowed_updates=["message", "callback_query"])
        except urllib.error.HTTPError as error:
            hint = " Periksa TELEGRAM_BOT_TOKEN di .env." if error.code in (401, 404) else ""
            print(f"Telegram menolak permintaan ({error.code}).{hint}", flush=True)
            time.sleep(15)
            continue
        except (urllib.error.URLError, OSError, ValueError) as error:
            print(f"Telegram tidak dapat dihubungi: {type(error).__name__}", flush=True)
            time.sleep(5)
            continue
        for update in updates:
            forward(update)
            offset = update["update_id"] + 1


if __name__ == "__main__":
    main()
