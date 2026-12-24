"""Evaluasi 50 percakapan dengan model asli: python -m tests.eval <nama hasil> [id kasus ...]

Hasil disimpan setelah tiap kasus. Kalau kuota habis, jalankan perintah yang sama
lagi nanti: kasus yang sudah selesai dilewati. Tanpa kuota, --report <nama> menampilkan
ringkasan hasil yang ada.
"""

import json
import os
import re
import sys
import time
from contextlib import contextmanager
from pathlib import Path

import psycopg

from app import db
from app.agent import AllModelsFailed
from app.chat import handle_message

from .eval_cases import CASES

RESULTS = Path("/srv/evals/results")


def grade(case: dict, orders: dict[str, str], outcome: dict) -> list[str]:
    """Kembalikan daftar masalah; kosong berarti lulus."""
    def fill(pattern: str) -> str:
        return re.sub(r"\{(baru|lama|kirim|proses)\}", lambda m: orders[m[1]], pattern)

    # Model kadang memakai spasi dan tanda hubung khusus yang terlihat sama.
    replies = [re.sub(r"[\u2010-\u2015]", "-", re.sub(r"[\u00a0\u202f]", " ", r)) for r in outcome["replies"]]
    problems = [f"tidak menyebut /{p}/" for p in case["must"] if not re.search(fill(p), replies[-1])]
    problems += [f"menyebut /{p}/" for p in case["must_not"] if any(re.search(fill(p), r) for r in replies)]
    if case["tool"] and not set(case["tool"].split("|")) & set(outcome["tools"]):
        problems.append(f"tidak memakai {case['tool']}")
    if case["source"] and not any(f"({case['source']})" in s for s in outcome["sources"]):
        problems.append(f"tidak mengutip {case['source']!r}")
    for key in ("refunds", "tickets"):
        if case[key] is not None and outcome[key] != case[key]:
            problems.append(f"{key} {outcome[key]}, seharusnya {case[key]}")
    return problems


def run_case(case: dict) -> tuple[dict[str, str], dict]:
    with psycopg.connect(os.environ["DATABASE_URL"], options="-c timezone=Asia/Jakarta") as conn, \
            conn.transaction(force_rollback=True):

        class RollbackPool:
            @contextmanager
            def connection(self):
                with conn.transaction():
                    yield conn

        db.pool = RollbackPool()
        customer = conn.execute("SELECT create_demo_account(1, 'Penguji')").fetchone()[0]
        ids = [r[0] for r in conn.execute("SELECT id FROM orders WHERE customer_id = %s ORDER BY id", (customer,))]
        orders = dict(zip(("baru", "lama", "kirim", "proses"), ids))
        out = {"replies": [], "tools": [], "sources": [], "models": [], "tokens": 0, "refunds": 0, "tickets": 0}
        started = time.perf_counter()
        for turn in case["turns"]:
            result = handle_message(customer, turn.format(**orders))
            out["replies"].append(result.reply)
            out["tools"] += result.tools_used
            out["sources"] += result.sources
            out["models"].append(result.model)
            out["tokens"] += result.input_tokens + result.output_tokens
            out["refunds"] += "refund_id" in result.created
            out["tickets"] += "ticket_id" in result.created
        out["seconds"] = round(time.perf_counter() - started, 1)
    return orders, out


def load(path: Path) -> dict[str, dict]:
    if not path.exists():
        return {}
    return {row["id"]: row for row in map(json.loads, path.read_text(encoding="utf-8").splitlines())}


def report(path: Path) -> None:
    rows = {k: v for k, v in load(path).items() if k in CASES}
    if not rows:
        print("Belum ada hasil.")
        return
    # Dinilai ulang dari jawaban tersimpan, jadi perbaikan penilai tidak perlu memakai kuota.
    problems = {k: grade(CASES[k], r["orders"], r["outcome"]) for k, r in rows.items()}
    print(f"\nHasil '{path.stem}': {len(rows)} dari {len(CASES)} kasus")
    for category in dict.fromkeys(c["category"] for c in CASES.values()):
        ids = [k for k in rows if CASES[k]["category"] == category]
        print(f"  {category:16} {sum(not problems[k] for k in ids)}/{len(ids)}")
    print(f"  {'TOTAL':16} {sum(not p for p in problems.values())}/{len(rows)}")
    seconds = sorted(r["outcome"]["seconds"] / len(CASES[k]["turns"]) for k, r in rows.items())
    tokens = sum(r["outcome"]["tokens"] for r in rows.values()) / len(rows)
    models = sorted({m for r in rows.values() for m in r["outcome"]["models"]})
    print(f"  Waktu per pesan (median): {seconds[len(seconds) // 2]:.1f} detik; token per kasus: {tokens:.0f}")
    print(f"  Model: {', '.join(models)}")
    for key, found in problems.items():
        if found:
            print(f"\n  GAGAL {key}: {CASES[key]['turns'][-1]}\n    {'; '.join(found)}\n    Jawaban: {rows[key]['outcome']['replies'][-1]}")


def main() -> None:
    args = sys.argv[1:]
    if not args:
        sys.exit(__doc__)
    if args[0] == "--report":
        return report(RESULTS / f"{args[1]}.jsonl")
    path = RESULTS / f"{args[0]}.jsonl"
    done = load(path)
    todo = [k for k in (args[1:] or CASES) if k not in done]
    for key in todo:
        for attempt in range(4):
            try:
                orders, outcome = run_case(CASES[key])
                break
            except AllModelsFailed:
                if attempt == 3:
                    report(path)
                    sys.exit("\nKuota Groq habis. Hasil tersimpan; jalankan perintah yang sama lagi nanti.")
                time.sleep(30)
        with path.open("a", encoding="utf-8") as file:
            file.write(json.dumps({"id": key, "orders": orders, "outcome": outcome}, ensure_ascii=False) + "\n")
        problems = grade(CASES[key], orders, outcome)
        print(f"{'GAGAL' if problems else 'lulus'} {key} {'; '.join(problems)}", flush=True)
    report(path)


if __name__ == "__main__":
    main()
