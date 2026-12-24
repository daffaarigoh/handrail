from datetime import date

import pytest
from langchain_core.messages import AIMessage

from app.agent import cite
from app.config import settings
from app.ingest import load_all, parse
from app.policies import search_policies

from .test_agent import FakeModel, call, send, use_models  # noqa: F401


def sections(conn, question, **kwargs):
    return [(r["document"], r["section"]) for r in search_policies(conn, question, **kwargs)]


def test_documents_match_database(conn):
    rows = conn.execute("SELECT document, section, content FROM policy_chunks").fetchall()
    assert set(rows) == {(c["document"], c["section"], c["content"]) for c in load_all()}


def test_refund_window_in_document_matches_code():
    current = next(c for c in load_all() if (c["document"], c["section"]) == (
        "pengembalian-dana", "Batas waktu pengajuan"))
    assert f"paling lambat {settings.refund_window_days} hari" in current["content"]


def test_only_policies_in_force_are_returned(conn):
    question = "garansi elektronik berapa bulan"
    assert ("garansi", "Masa garansi elektronik") in sections(conn, question)
    assert all(not d.endswith("-2025") for d, _ in sections(conn, question, limit=50))
    old = sections(conn, question, on=date(2026, 2, 28))
    assert ("garansi-2025", "Masa garansi elektronik") in old and all(d != "garansi" for d, _ in old)
    assert ("garansi", "Masa garansi elektronik") in sections(conn, question, on=date(2026, 3, 1))


@pytest.mark.parametrize("question", ["???", "' | & ! :* <-> (", "a" * 500])
def test_odd_questions_do_not_break_search(conn, question):
    assert len(sections(conn, question)) == 6


def test_cite_keeps_only_real_sources():
    sources = {"K1": "Garansi (Masa)", "K2": "Pengiriman (Ongkir)"}
    text = "Garansi 6 bulan [K1]. Ongkir gratis【K2, K1】. Batal (K2). Karangan [K99].\nSumber: buatan model"
    reply, used = cite(text, sources)
    assert reply == "Garansi 6 bulan. Ongkir gratis. Batal. Karangan.\n\nSumber: Garansi (Masa); Pengiriman (Ongkir)"
    assert used == ["Garansi (Masa)", "Pengiriman (Ongkir)"]
    assert cite("Halo [penting] (A-1024).", sources) == ("Halo [penting] (A-1024).", [])


def test_chat_returns_sources(client, use_models, conn):  # noqa: F811
    chunk = search_policies(conn, "garansi keyboard")[0]
    use_models(FakeModel(call("search_policy", question="garansi keyboard"), AIMessage(f"6 bulan [K{chunk['id']}].")))
    body = send(client, "Garansi keyboard?").json()
    assert body["sources"] == [f"{chunk['title']} ({chunk['section']})"]
    assert body["reply"].startswith("6 bulan.\n\nSumber: ")


def test_broken_document_is_rejected(tmp_path):
    path = tmp_path / "x.md"
    path.write_text("## Tanpa kepala\nisi", encoding="utf-8")
    with pytest.raises(ValueError, match="x.md"):
        parse(path)
