"""Masukkan dokumen di folder policies/ ke database: python -m app.ingest

Setiap bagian "## Judul" menjadi satu potongan. Isi lama diganti seluruhnya
dalam satu transaksi, jadi agen tidak pernah melihat isi yang setengah jadi.
"""

import os
import re
from datetime import date
from pathlib import Path

import psycopg

from .policies import embed

POLICY_DIR = Path(__file__).parent.parent / "policies"


def parse(path: Path) -> list[dict]:
    match = re.fullmatch(r"---\n(.*?)\n---\n(.*)", path.read_text(encoding="utf-8"), re.S)
    if not match:
        raise ValueError(f"{path.name}: bagian --- di awal file tidak ada")
    meta = dict(line.split(": ", 1) for line in match[1].splitlines())
    sections = re.findall(r"^## ([^\n]+)\n(.+?)(?=^## |\Z)", match[2], re.M | re.S)
    if not sections:
        raise ValueError(f"{path.name}: tidak ada bagian '## '")
    return [
        {
            "document": path.stem,
            "title": meta["title"],
            "section": section.strip(),
            "content": content.strip(),
            "effective_from": date.fromisoformat(meta["effective_from"]),
            "effective_to": date.fromisoformat(meta["effective_to"]) if "effective_to" in meta else None,
        }
        for section, content in sections
    ]


def load_all() -> list[dict]:
    return [chunk for path in sorted(POLICY_DIR.glob("*.md")) for chunk in parse(path)]


def main() -> None:
    chunks = load_all()
    vectors = embed([f"{c['title']}. {c['section']}. {c['content']}" for c in chunks])
    for chunk, vector in zip(chunks, vectors):
        chunk["embedding"] = vector
    with psycopg.connect(os.environ["ADMIN_DATABASE_URL"]) as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM policy_chunks")
        cur.executemany(
            """
            INSERT INTO policy_chunks (document, title, section, content, effective_from, effective_to, embedding)
            VALUES (%(document)s, %(title)s, %(section)s, %(content)s, %(effective_from)s, %(effective_to)s,
                    %(embedding)s::vector)
            """,
            chunks,
        )
    print(f"Kebijakan: {len(chunks)} bagian dari {len({c['document'] for c in chunks})} dokumen")


if __name__ == "__main__":
    main()
