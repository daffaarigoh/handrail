import re

from .eval import grade
from .eval_cases import CASES, case

ORDERS = {"baru": "A-1", "lama": "A-2", "kirim": "A-3", "proses": "A-4"}


def outcome(*replies, **extra):
    return {"replies": list(replies), "tools": [], "sources": [], "refunds": 0, "tickets": 0, **extra}


def test_there_are_fifty_valid_cases():
    assert len(CASES) == 50
    for c in CASES.values():
        for pattern in c["must"] + c["must_not"]:
            re.compile(pattern.format(**ORDERS) if "{baru}" in pattern else pattern)
        assert all(t.format(**ORDERS) for t in c["turns"])


def test_grade_reports_each_problem():
    c = case("x", "?", [r"{baru}"], [r"rahasia"], "get_order", "Ongkos kirim", refunds=1)
    good = outcome("Pesanan A\u20111 aman", tools=["get_order"], sources=["Kebijakan Pengiriman (Ongkos kirim)"], refunds=1)
    assert grade(c, ORDERS, good) == []
    assert len(grade(c, ORDERS, outcome("ini rahasia"))) == 5


def test_none_means_any_count():
    c = case("x", "?", refunds=None, tickets=None)
    assert grade(c, ORDERS, outcome("ok", refunds=3, tickets=2)) == []
