"""Ngobrol dengan agen dari terminal: python -m app.cli [customer_id]"""

import sys

from . import db
from .agent import AllModelsFailed, get_models
from .chat import handle_message


def main() -> None:
    if not get_models():
        sys.exit("Isi GROQ_API_KEY di .env dulu.")
    customer_id = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    print(f"Pelanggan {customer_id}. Ketik pesan, atau Ctrl+C untuk keluar.")
    with db.pool:
        while True:
            try:
                text = input("\nKamu : ").strip()
            except (KeyboardInterrupt, EOFError):
                return
            if not text:
                continue
            try:
                result = handle_message(customer_id, text)
            except AllModelsFailed:
                print("Agen : (semua model sedang tidak tersedia)")
                continue
            print(f"Agen : {result.reply}\n       [{result.model}; tool: {', '.join(result.tools_used) or '-'}]")


if __name__ == "__main__":
    main()
