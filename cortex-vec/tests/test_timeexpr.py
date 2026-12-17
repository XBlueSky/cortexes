import datetime

import pytest

from cortex_vec import bm25, fusion, store
from cortex_vec.timeexpr import parse

D = datetime.date
TODAY = D(2026, 12, 16)   # a Wednesday


@pytest.mark.parametrize("query,clean,window", [
    ("2026 年 8 月 sessions.db", "sessions.db", (D(2026, 8, 1), D(2026, 9, 1))),
    ("2026-08 crash", "crash", (D(2026, 8, 1), D(2026, 9, 1))),
    ("2026/12 nginx", "nginx", (D(2026, 12, 1), D(2027, 1, 1))),
    ("2026 年 nginx", "nginx", (D(2026, 1, 1), D(2027, 1, 1))),
    ("8 月 sessions.db", "sessions.db", (D(2026, 8, 1), D(2026, 9, 1))),
    ("12 月 nginx", "nginx", (D(2026, 12, 1), D(2027, 1, 1))),
    ("上個月 nginx 那個問題", "nginx 那個問題", (D(2026, 11, 1), D(2026, 12, 1))),
    ("這個月 cert", "cert", (D(2026, 12, 1), D(2027, 1, 1))),
    ("上週修的 bug", "修的 bug", (D(2026, 12, 7), D(2026, 12, 14))),
    ("this week review", "review", (D(2026, 12, 14), D(2026, 12, 21))),
    ("去年 postgres", "postgres", (D(2025, 1, 1), D(2026, 1, 1))),
    ("昨天的 crash", "的 crash", (D(2026, 12, 15), D(2026, 12, 16))),
    ("3 天前 session", "session", (D(2026, 12, 13), D(2026, 12, 14))),
    ("3 個月前 gdb", "gdb", (D(2026, 9, 1), D(2026, 10, 1))),
    ("過去 7 天 nginx", "nginx", (D(2026, 12, 9), D(2026, 12, 17))),
    ("last 2 weeks nginx", "nginx", (D(2026, 12, 2), D(2026, 12, 17))),
])
def test_parses_explicit_phrases(query, clean, window):
    assert parse(query, TODAY) == (clean, window)


def test_bare_future_month_means_last_year():
    assert parse("3 月 nginx", D(2026, 2, 10))[1] == (D(2025, 3, 1), D(2025, 4, 1))


@pytest.mark.parametrize("query", [
    "CVE-2026-42945", "PROJ-167678 benchmark", "fastcgi 502 SIGPIPE 根因",
    "NGX_MAX_PROCESSES", "12月底", "最近 nginx 的問題", "2026-13 typo", "3 個月 的工作",
])
def test_leaves_ambiguous_or_non_time_alone(query):
    assert parse(query, TODAY) == (query, None)


def test_query_that_is_only_a_time_phrase_keeps_text():
    assert parse("上週", TODAY)[0] == "上週"


def _hit(doc_id, score):
    return {"id": doc_id, "score": score, "title": doc_id, "type": "note", "repo": "",
            "category": "", "tags": "", "summary": ""}


class _SpansBM25:
    spans = {}

    def __init__(self, *a, **k): pass
    def load(self): pass
    def search(self, *a, **k): return []
    def load_spans(self): return dict(self.spans)
    def load_dates(self): return {k: v[1] for k, v in self.spans.items()}


def _setup(monkeypatch, vec, spans, seen_queries=None):
    monkeypatch.setenv("OPENAI_API_KEY", "x")

    def _vec(q, n, where=None):
        if seen_queries is not None:
            seen_queries.append(q)
        return vec
    monkeypatch.setattr(store, "vector_stream", _vec)
    _SpansBM25.spans = spans
    monkeypatch.setattr(bm25, "BM25Index", _SpansBM25)


SPANS = {"aug.md": ("2026-08-03", "2026-08-20"),
         "long.md": ("2026-07-01", "2026-11-30"),
         "dec.md": ("2026-12-01", "2026-12-08")}


def test_window_ranks_alive_pages_first_and_strips_phrase(monkeypatch):
    seen = []
    vec = [_hit("dec.md", 0.9), _hit("aug.md", 0.8), _hit("long.md", 0.7)]
    _setup(monkeypatch, vec, SPANS, seen)
    notes = []
    out = fusion.search("2026 年 8 月 sessions.db", n=3, notes=notes)
    assert [o["id"] for o in out] == ["aug.md", "long.md", "dec.md"]
    assert seen == ["sessions.db"]
    assert any("time window: 2026-08-01..2026-09-01" in m for m in notes)


def test_explicit_window_and_no_parse(monkeypatch):
    seen = []
    vec = [_hit("dec.md", 0.9), _hit("aug.md", 0.8)]
    _setup(monkeypatch, vec, SPANS, seen)
    out = fusion.search("2026 年 8 月 x", n=2, parse_time=False)
    assert [o["id"] for o in out] == ["dec.md", "aug.md"]
    assert seen == ["2026 年 8 月 x"]
    out = fusion.search("x", n=2, window=(D(2026, 12, 1), D(2027, 1, 1)))
    assert [o["id"] for o in out] == ["dec.md", "aug.md"]


def test_window_turns_recency_off(monkeypatch):
    vec = [_hit("aug.md", 0.9), _hit("dec.md", 0.8)]
    _setup(monkeypatch, vec, SPANS)
    out = fusion.search("8 月 x", n=2, recency=True)
    assert [o["id"] for o in out] == ["aug.md", "dec.md"]


def test_cli_window_flags():
    from types import SimpleNamespace
    assert store._cli_window(SimpleNamespace()) is None
    assert store._cli_window(SimpleNamespace(since="2026-08-01", until="2026-08-31")) == (
        D(2026, 8, 1), D(2026, 9, 1))
    with pytest.raises(store.CliError):
        store._cli_window(SimpleNamespace(since="Aug", until=None))
