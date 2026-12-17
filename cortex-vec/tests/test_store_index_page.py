"""Index-time behaviour: embedding context, summary cache, page dates."""
from pathlib import Path
from types import SimpleNamespace

from cortex_vec import config, providers, store


class _Col:
    def __init__(self):
        self.calls = []

    def upsert(self, **kw):
        self.calls.append(kw)


class _Embed:
    def __init__(self):
        self.texts = []

    def __call__(self, texts):
        self.texts.extend(texts)
        return [[0.1, 0.2] for _ in texts]


def _index(monkeypatch, tmp_path, cfg, summary="S"):
    monkeypatch.setattr(config, "load_config", lambda: {"retrieval": cfg})
    calls = []
    monkeypatch.setattr(store, "_generate_summary",
                        lambda t, tags, b: calls.append(t) or summary)
    emb = _Embed()
    monkeypatch.setattr(providers, "embedding_function", lambda: emb)
    col = _Col()
    fm = {"title": "Reload", "tags": ["nginx", "bug"]}
    store._index_page(col, {}, "Projects/nginx/reload.md",
                      tmp_path / "Projects/nginx/reload.md", fm, "body text", "2026-11-05")
    return col, emb, calls


def test_embed_context_off_by_default(monkeypatch, tmp_path):
    col, emb, _ = _index(monkeypatch, tmp_path, {})
    body = col.calls[0]
    assert "embeddings" not in body
    assert emb.texts == []
    assert body["metadatas"][0]["date"] == "2026-11-05"


def test_embed_context_embeds_context_but_stores_plain_text(monkeypatch, tmp_path):
    col, emb, _ = _index(monkeypatch, tmp_path, {"embed_context": True})
    body = col.calls[0]
    assert body["documents"] == ["Reload\n\nbody text"]
    assert body["embeddings"] == [[0.1, 0.2]]
    assert emb.texts == [
        "Reload\n[project | repo: nginx | tags: nginx, bug | 2026-11]\n\nbody text"
    ]
    summary = col.calls[1]
    assert "embeddings" not in summary
    assert summary["metadatas"][0]["entry_type"] == "summary"


def _index_long(monkeypatch, tmp_path, cfg, body):
    monkeypatch.setattr(config, "load_config", lambda: cfg)
    monkeypatch.setattr(store, "_generate_summary", lambda t, tags, b: "S")
    emb = _Embed()
    monkeypatch.setattr(providers, "embedding_function", lambda: emb)
    col = _Col()
    store._index_page(col, {}, "Notes/X/long.md", tmp_path / "Notes/X/long.md",
                      {"title": "Long"}, body, "")
    return col, emb


def test_overlong_body_is_embedded_truncated(monkeypatch, tmp_path):
    body = "字" * 6000  # ~9000 estimated tokens, past the default input limit
    col, emb = _index_long(monkeypatch, tmp_path, {"retrieval": {}}, body)
    stored = col.calls[0]
    assert stored["documents"] == [f"Long\n\n{body}"]
    assert stored["embeddings"] == [[0.1, 0.2]]
    assert store._estimate_tokens(emb.texts[0]) <= config.EMBED_TOKEN_LIMIT


def test_a_body_within_the_limit_is_left_to_chroma(monkeypatch, tmp_path):
    col, emb = _index_long(monkeypatch, tmp_path, {"retrieval": {}}, "short body")
    assert "embeddings" not in col.calls[0]
    assert emb.texts == []


def test_models_embedding_max_input_tokens_sets_the_limit(monkeypatch, tmp_path):
    # A 512-token model: a page the default limit lets through must be cut.
    body = "word " * 1000   # ~1700 estimated tokens
    cfg = {"retrieval": {}, "models": {"embedding": {"max_input_tokens": 512}}}
    col, emb = _index_long(monkeypatch, tmp_path, cfg, body)
    assert col.calls[0]["documents"] == [f"Long\n\n{body}".strip()]
    assert 0 < store._estimate_tokens(emb.texts[0]) <= 512


def test_a_cut_page_is_reported_once_per_run(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(store, "_truncation_noted", False)
    body = "字" * 6000
    _index_long(monkeypatch, tmp_path, {"retrieval": {}}, body)
    _index_long(monkeypatch, tmp_path, {"retrieval": {}}, body)
    err = capsys.readouterr().err
    assert err.count("max_input_tokens") == 1
    assert "Notes/X/long.md" in err and "7000" in err


def test_fit_keeps_short_text():
    assert store._fit("short text", 7000) == "short text"


def test_embed_text_note_keeps_category():
    text = store._embed_text("T", "b", "note", "Nginx", [""], "", "")
    assert text == "T\n[note | Nginx]\n\nb"


def test_summary_cache_hit_skips_llm(monkeypatch):
    calls = []
    monkeypatch.setattr(store, "_generate_summary",
                        lambda t, tags, b: calls.append(t) or "fresh")
    cache = {}
    assert store._cached_summary(cache, "T", "x", "body") == "fresh"
    assert store._cached_summary(cache, "T", "x", "body") == "fresh"
    assert calls == ["T"]
    store._cached_summary(cache, "T", "x", "body changed")
    assert calls == ["T", "T"]


def test_summary_cache_keyed_on_model(monkeypatch):
    calls = []
    monkeypatch.setattr(store, "_generate_summary",
                        lambda t, tags, b: calls.append(t) or "fresh")
    cache = {}
    store._cached_summary(cache, "T", "x", "body")
    monkeypatch.setattr(config, "load_config",
                        lambda: {"models": {"chat": {"model": "other"}}})
    store._cached_summary(cache, "T", "x", "body")
    assert len(calls) == 2


def test_summary_fallback_not_cached(monkeypatch):
    monkeypatch.setattr(store, "_generate_summary", lambda t, tags, b: f"{t}. Tags: {tags}")
    cache = {}
    store._cached_summary(cache, "T", "x", "body")
    assert cache == {}


def test_summary_cache_roundtrip(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "SUMMARY_CACHE", tmp_path / "c" / "summary-cache.json")
    assert store._load_summary_cache() == {}
    store._save_summary_cache({"k": "v"})
    assert store._load_summary_cache() == {"k": "v"}


def test_bm25_only_rebuild_records_git_date(monkeypatch, tmp_path):
    page = tmp_path / "Notes" / "X" / "a.md"
    page.parent.mkdir(parents=True)
    page.write_text("---\ntitle: A\ncreated: 2026-01-02\n---\nnginx\n", encoding="utf-8")
    monkeypatch.setattr(store, "get_vault_path", lambda: tmp_path)
    monkeypatch.setattr(store, "BM25_DIR", tmp_path / "bm25")
    monkeypatch.setattr(store, "git_date_spans",
                        lambda vault: {"Notes/X/a.md": ("2026-03-01", "2026-04-05")})

    store.cmd_rebuild(SimpleNamespace(bm25_only=True))

    idx = store.BM25Index(tmp_path / "bm25")
    assert idx.load_dates() == {"Notes/X/a.md": "2026-04-05"}
    assert idx.load_spans() == {"Notes/X/a.md": ("2026-01-02", "2026-04-05")}
    idx.load()
    assert idx.search("nginx", n=1)[0]["date"] == "2026-04-05"


def test_upsert_stamps_page_date(monkeypatch, tmp_path):
    page = tmp_path / "Notes" / "X" / "a.md"
    page.parent.mkdir(parents=True)
    page.write_text("---\ntitle: A\ncreated: 2026-01-02\n---\nnginx\n", encoding="utf-8")
    monkeypatch.setattr(store, "get_vault_path", lambda: tmp_path)
    monkeypatch.setattr(store, "BM25_DIR", tmp_path / "bm25")
    monkeypatch.setattr(config, "SUMMARY_CACHE", tmp_path / "summary-cache.json")
    monkeypatch.setattr(store, "upsert_git_span", lambda vault, rel: ("2026-12-16", "2026-12-16"))
    monkeypatch.setattr(store, "_generate_summary", lambda t, tags, b: "S")
    col = _Col()
    col.get = lambda include=None: {"ids": []}
    monkeypatch.setattr(store, "get_client", lambda: None)
    monkeypatch.setattr(store, "get_collection", lambda client: col)

    store.cmd_upsert(SimpleNamespace(path="Notes/X/a.md"))

    assert col.calls[0]["metadatas"][0]["date"] == "2026-12-16"
    assert store.BM25Index(tmp_path / "bm25").load_dates() == {"Notes/X/a.md": "2026-12-16"}
    assert Path(config.SUMMARY_CACHE).exists()
