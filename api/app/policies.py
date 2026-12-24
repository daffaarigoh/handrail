"""Pencarian kebijakan toko: gabungan kemiripan makna dan kecocokan kata."""

import re
from datetime import date
from functools import lru_cache
from typing import Literal

from psycopg import Connection
from psycopg.rows import dict_row

from .config import settings

Mode = Literal["hybrid", "vector", "text"]


@lru_cache
def _embedder():
    from fastembed import TextEmbedding

    return TextEmbedding(
        settings.embedding_model, cache_dir=settings.embedding_cache, local_files_only=True, threads=2,
    )


def embed(texts: list[str]) -> list[str]:
    """Kembalikan vektor dalam format teks yang diterima pgvector."""
    return ["[" + ",".join(f"{x:.6f}" for x in vector) + "]" for vector in _embedder().embed(texts)]


def search_policies(
    conn: Connection, question: str, limit: int = 6, on: date | None = None, mode: Mode = "hybrid",
) -> list[dict]:
    """Cari bagian kebijakan yang berlaku pada tanggal `on` (bawaan: hari ini).

    Dua daftar peringkat digabung dengan Reciprocal Rank Fusion: bagian yang tinggi
    di salah satu daftar, atau muncul di keduanya, naik ke atas.
    """
    words = " | ".join(re.findall(r"\w+", question.lower()))
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(
            """
            WITH active AS (
                SELECT * FROM policy_chunks
                WHERE effective_from <= COALESCE(%(on)s, CURRENT_DATE)
                  AND (effective_to IS NULL OR effective_to > COALESCE(%(on)s, CURRENT_DATE))
            ), by_vector AS (
                SELECT id, row_number() OVER (ORDER BY embedding <=> %(vector)s::vector) AS rank
                FROM active WHERE %(mode)s <> 'text'
                ORDER BY rank LIMIT 10
            ), by_text AS (
                SELECT id, row_number() OVER (ORDER BY ts_rank(search_text, query) DESC, id) AS rank
                FROM active, to_tsquery('indonesian', %(words)s) AS query
                WHERE %(mode)s <> 'vector' AND search_text @@ query
                ORDER BY rank LIMIT 10
            ), ranked AS (
                SELECT id, sum(1.0 / (60 + rank)) AS score
                FROM (SELECT * FROM by_vector UNION ALL SELECT * FROM by_text) AS both_lists
                GROUP BY id
            )
            SELECT id, document, title, section, content, effective_from
            FROM ranked JOIN active USING (id)
            ORDER BY score DESC, id LIMIT %(limit)s
            """,
            {"on": on, "vector": embed([question])[0], "words": words, "mode": mode, "limit": limit},
        ).fetchall()
