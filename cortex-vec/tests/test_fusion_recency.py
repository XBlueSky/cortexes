from cortex_vec import bm25, config, fusion, store


def _hit(doc_id, score):
    return {"id": doc_id, "score": score, "title": doc_id, "type": "note", "repo": "",
            "category": "", "tags": "", "summary": ""}


class _DatedBM25:
    """Canned keyword hits; dates come from the records like the real index."""
    dates = {}
    hits = []

    def __init__(self, *a, **k): pass
    def load(self): pass
    def search(self, *a, **k): return list(self.hits)
    def load_dates(self): return dict(self.dates)


def _setup(monkeypatch, vec, dates, cfg=None, kw=()):
    monkeypatch.setenv("OPENAI_API_KEY", "x")
    monkeypatch.setattr(store, "vector_stream", lambda q, n, where=None: vec)
    _DatedBM25.dates = dates
    _DatedBM25.hits = list(kw)
    monkeypatch.setattr(bm25, "BM25Index", _DatedBM25)
    if cfg is not None:
        monkeypatch.setattr(config, "load_config", lambda: {"retrieval": cfg})


def test_recency_lifts_newer_when_streams_disagree(monkeypatch):
    # vector prefers old, bm25 prefers new: the default w_recency (> w_vec - w_bm25)
    # is meant to settle exactly this case.
    vec = [_hit("old.md", 0.80), _hit("new.md", 0.79)]
    _setup(monkeypatch, vec, {"old.md": "2025-01-01", "new.md": "2026-11-01"},
           kw=[_hit("new.md", 5.0), _hit("old.md", 4.0)])

    assert [o["id"] for o in fusion.search("q", n=2)] == ["old.md", "new.md"]
    out = fusion.search("q", n=2, recency=True)
    assert [o["id"] for o in out] == ["new.md", "old.md"]
    assert {o["id"]: o["date"] for o in out} == {"new.md": "2026-11-01",
                                                 "old.md": "2025-01-01"}


def test_recency_never_introduces_pages(monkeypatch):
    vec = [_hit("a.md", 0.9)]
    _setup(monkeypatch, vec, {"a.md": "2024-01-01", "fresh.md": "2026-12-01"})
    out = fusion.search("q", n=5, recency=True)
    assert [o["id"] for o in out] == ["a.md"]


def test_recency_does_not_override_agreeing_streams(monkeypatch):
    vec = [_hit("old.md", 0.80), _hit("new.md", 0.79)]
    _setup(monkeypatch, vec, {"old.md": "2025-01-01", "new.md": "2026-11-01"},
           kw=[_hit("old.md", 5.0), _hit("new.md", 4.0)])
    out = fusion.search("q", n=2, recency=True)
    assert [o["id"] for o in out] == ["old.md", "new.md"]


def test_recency_keeps_cosine_score(monkeypatch):
    vec = [_hit("old.md", 0.80), _hit("new.md", 0.79)]
    _setup(monkeypatch, vec, {"old.md": "2025-01-01", "new.md": "2026-11-01"},
           kw=[_hit("new.md", 5.0), _hit("old.md", 4.0)])
    out = fusion.search("q", n=2, recency=True)
    assert {o["id"]: o["score"] for o in out} == {"old.md": 0.80, "new.md": 0.79}


def test_recency_off_by_default_and_on_from_config(monkeypatch):
    vec = [_hit("old.md", 0.80), _hit("new.md", 0.79)]
    _setup(monkeypatch, vec, {"old.md": "2025-01-01", "new.md": "2026-11-01"},
           cfg={"recency": True}, kw=[_hit("new.md", 5.0), _hit("old.md", 4.0)])
    assert [o["id"] for o in fusion.search("q", n=2)] == ["new.md", "old.md"]
    assert [o["id"] for o in fusion.search("q", n=2, recency=False)] == ["old.md", "new.md"]


def test_recency_ranked_skips_undated_and_breaks_ties_by_id():
    dates = {"a.md": "2026-01-01", "b.md": "2026-01-01"}
    assert fusion._recency_ranked(["a.md", "u.md", "b.md"], dates) == [("b.md", 0), ("a.md", 1)]


def test_recency_reorders_within_top_n_only(monkeypatch):
    # fresh.md is a weak tail hit: recency must not pull it into the top 2.
    vec = [_hit("a.md", 0.9), _hit("b.md", 0.8), _hit("fresh.md", 0.3)]
    _setup(monkeypatch, vec, {"a.md": "2024-01-01", "b.md": "2024-02-01",
                              "fresh.md": "2026-12-01"},
           cfg={"w_recency": 5.0})
    out = fusion.search("q", n=2, recency=True)
    assert [o["id"] for o in out] == ["b.md", "a.md"]


def test_recency_degrades_when_dates_unavailable(monkeypatch):
    class _NoDates(_DatedBM25):
        def load_dates(self):
            raise FileNotFoundError("no index")

    monkeypatch.setenv("OPENAI_API_KEY", "x")
    monkeypatch.setattr(store, "vector_stream",
                        lambda q, n, where=None: [_hit("a.md", 0.9), _hit("b.md", 0.8)])
    monkeypatch.setattr(bm25, "BM25Index", _NoDates)
    notes = []
    out = fusion.search("q", n=2, recency=True, notes=notes)
    assert [o["id"] for o in out] == ["a.md", "b.md"]
    assert any("recency stream skipped" in m for m in notes)


def test_rerank_gets_dates_only_with_recency(monkeypatch):
    from cortex_vec import rerank
    seen = []
    monkeypatch.setattr(rerank, "rerank",
                        lambda query, results, model, window, notes=None, with_dates=False:
                        seen.append(with_dates) or results)
    _setup(monkeypatch, [_hit("a.md", 0.9)], {"a.md": "2026-01-01"})
    fusion.search("q", n=1, rerank=True)
    fusion.search("q", n=1, rerank=True, recency=True)
    assert seen == [False, True]
