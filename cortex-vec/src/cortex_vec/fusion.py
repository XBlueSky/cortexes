"""Hybrid retrieval: RRF fusion of vector + BM25 streams."""
from . import providers, store
from .errors import IndexMismatch, brief
from .config import BM25_DIR, get_retrieval_config, get_vault_path


def rrf_fuse(ranked, weights, k=60):
    """Reciprocal Rank Fusion over named streams.

    ranked:  {stream_name: [(doc_id, rank), ...]}  (rank is 0-based, best=0)
    weights: {stream_name: weight}
    Returns [(doc_id, score)] sorted by score desc. Streams that are empty
    have their weight redistributed across the present streams.
    """
    present = [name for name, items in ranked.items() if items]
    if not present:
        return []
    total = sum(weights.get(name, 0.0) for name in present) or 1.0
    norm = {name: weights.get(name, 0.0) / total for name in present}

    scores = {}
    for name in present:
        for doc_id, rank in ranked[name]:
            scores[doc_id] = scores.get(doc_id, 0.0) + norm[name] * (1.0 / (k + rank + 1))
    return sorted(scores.items(), key=lambda kv: kv[1], reverse=True)


def _note(notes, message):
    """Record a degradation for the caller to surface (None = nobody asked)."""
    if notes is not None:
        notes.append(message)


def _bm25_stream(query, n, where, synonym_weight=0.0, notes=None):
    """Load the persisted BM25 index and search; return [] on any failure."""
    from . import bm25
    try:
        idx = bm25.BM25Index(BM25_DIR)
        idx.load()
        return idx.search(query, n, where, synonym_weight=synonym_weight)
    except Exception as e:
        _note(notes, f"bm25 stream failed ({type(e).__name__}: {e}); "
                     "results are vector-only")
        return []


def _vector_stream(query, n, where, notes=None):
    # No API key -> embeddings unavailable; skip vector so the query degrades to
    # BM25-only without building the embedding fn (which raises CliError).
    # Asked outside the try below: a broken `models` block must stay an error,
    # not turn into a note.
    if not providers.embedding_available():
        _note(notes, f"vector stream skipped ({providers.embedding_key_env()} not set); "
                     "results are BM25-only")
        return []
    try:
        return store.vector_stream(query, n, where)
    except IndexMismatch as e:
        # Raised before the query is embedded; BM25 can still answer.
        _note(notes, f"vector stream skipped ({e.message}; {e.hint}); "
                     "results are BM25-only")
        return []
    except Exception as e:
        # brief(): an endpoint can answer with a whole error page.
        _note(notes, f"vector stream failed ({brief(e)}); results are BM25-only")
        return []


# Order matters: vector first so its display fields (e.g. summary) win on merge.
_STREAM_ORDER = ("vector", "bm25")


def _graph_ranked(ranked, weights, rc, n, where=None):
    """Build the graph RRF stream: wikilink-neighbors of the top vector/bm25 hits.

    Returns (ranked_list, display_map) where ranked_list is [(doc_id, rank)] for
    rrf_fuse and display_map carries display dicts for any graph-introduced docs.
    ([], {}) on failure (e.g. vault unconfigured) or when graph yields nothing.
    Rank-based (not additive), so it composes with the other streams via RRF
    without the score-scale conflict that the old additive boost had.

    `where` is evaluated with the same `bm25._matches` the keyword stream uses:
    three streams, one filter language. This stream used to receive no `where`
    at all, so wikilink neighbours entered the fused set past `--repo`/`--type`/
    `--category`. A doc with no metadata is rejected rather than admitted — we
    cannot show it passed the filter.
    """
    from . import bm25 as bm25_mod
    from . import graph as graph_mod
    try:
        pre = rrf_fuse(ranked, weights, k=rc["rrf_k"])
        seeds = [doc_id for doc_id, _ in pre[:rc["graph_top_k"]]]
        if not seeds:
            return [], {}
        adjacency, meta = graph_mod.build_graph(get_vault_path())
        keep = None
        if where:
            def keep(doc_id):
                rec = meta.get(doc_id)
                return rec is not None and bm25_mod._matches(rec, where)
        stream = graph_mod.graph_stream(
            adjacency, seeds, hops=rc["graph_hops"], max_n=max(n * 2, 10), keep=keep
        )
        # `repos` is a filter field, not a display field: the other streams do
        # not emit it, so it must not reach the result dicts from this one.
        gdisplay = {
            doc_id: {k: v for k, v in meta[doc_id].items() if k != "repos"}
            for doc_id, _ in stream if doc_id in meta
        }
        return stream, gdisplay
    except (Exception, SystemExit):
        return [], {}


def _page_dates(notes=None):
    """{doc_id: 'YYYY-MM-DD'} from the BM25 records; {} (recency off) on failure."""
    from . import bm25
    try:
        return bm25.BM25Index(BM25_DIR).load_dates()
    except Exception as e:
        _note(notes, f"recency stream skipped ({type(e).__name__}: {e})")
        return {}


def _recency_ranked(candidates, dates):
    """Rank `candidates` (the fused top n), newest first.

    Only the head the other streams already put in the top n is ranked, so
    recency reorders the results without changing which pages make the cut:
    the eval showed that ranking the whole candidate pool pulled recent tail
    pages over relevant older ones. Undated pages are left out rather than
    guessed. Rank-based like the graph stream, because RRF scores at k=60 are
    too flat for a multiplicative boost.
    """
    dated = sorted(
        (doc_id for doc_id in candidates if dates.get(doc_id)),
        key=lambda doc_id: (dates[doc_id], doc_id),
        reverse=True,
    )
    return [(doc_id, rank) for rank, doc_id in enumerate(dated)]


def _page_spans(notes=None):
    """{doc_id: (created, date)} from the BM25 records; {} on failure."""
    from . import bm25
    try:
        return bm25.BM25Index(BM25_DIR).load_spans()
    except Exception as e:
        _note(notes, f"time window ignored ({type(e).__name__}: {e})")
        return {}


def _prefer_window(fused, spans, window):
    """Stable partition: pages alive in [start, end) first, the rest after.

    A page is in the window when it was created before the end and last
    touched on or after the start. A preference, not a filter, so a wrong
    parse reorders results instead of emptying them.
    """
    start, end = (d.isoformat() for d in window)

    def alive(doc_id):
        created, last = spans.get(doc_id, ("", ""))
        return bool(created and last) and created < end and last >= start

    inside = [item for item in fused if alive(item[0])]
    return inside + [item for item in fused if not alive(item[0])]


def _diversify(fused, display, max_per_repo):
    """Cap results per repo: keep best-`max_per_repo` per repo first, then append
    the rest in original order (nothing dropped, only reordered). 0 = no-op.
    Docs with an empty repo are never capped.
    """
    if not max_per_repo:
        return fused
    counts = {}
    primary, overflow = [], []
    for doc_id, score in fused:
        repo = (display.get(doc_id) or {}).get("repo", "")
        if not repo:
            primary.append((doc_id, score))
            continue
        if counts.get(repo, 0) < max_per_repo:
            counts[repo] = counts.get(repo, 0) + 1
            primary.append((doc_id, score))
        else:
            overflow.append((doc_id, score))
    return primary + overflow


def search(query, n=5, where=None, use_bm25=True, use_vector=True, graph=None, rerank=None,
           notes=None, recency=None, window=None, parse_time=True):
    """Hybrid search entry point. Returns up to n display dicts (best-first).

    Gracefully degrades: if a stream errors or is disabled, the other carries
    the query (RRF weight is redistributed in rrf_fuse). Pass a list as
    `notes` to receive one message per enabled stream that degraded.

    `window` is a (start, end) date pair; without one, an explicit time phrase
    in the query ("2026 年 8 月", "上週") supplies it and is stripped from the
    text the streams see. Pages from the window rank first, and recency is
    skipped: a query that names a time is not asking for the newest page.
    """
    if window is None and parse_time:
        from . import timeexpr
        query, window = timeexpr.parse(query)
    if window is not None:
        recency = False
        _note(notes, f"time window: {window[0]}..{window[1]} (pages from it rank first)")
    rc = get_retrieval_config()
    weights = {"vector": rc["w_vec"], "bm25": rc["w_bm25"], "graph": rc["w_graph"],
               "recency": rc["w_recency"]}

    # A window reorders by date, so let it choose among more than n pages.
    depth = max(n, 20) if window is not None else n
    streams = {}
    if use_vector:
        streams["vector"] = _vector_stream(query, depth, where, notes=notes)
    if use_bm25:
        streams["bm25"] = _bm25_stream(query, depth, where,
                                       synonym_weight=rc["synonym_weight"], notes=notes)

    ranked = {}
    display = {}
    vec_score = {}  # doc_id -> vector cosine similarity (interpretable, 0-1)
    for name in _STREAM_ORDER:
        items = streams.get(name) or []
        for rank, item in enumerate(items):
            ranked.setdefault(name, []).append((item["id"], rank))
            if name == "vector":
                vec_score[item["id"]] = item.get("score", 0.0)
            disp = display.setdefault(item["id"], {})
            for key, val in item.items():
                if key == "score":
                    continue
                if key not in disp or not disp.get(key):
                    disp[key] = val

    use_graph = rc["graph"] if graph is None else graph
    if use_graph:
        g_ranked, g_display = _graph_ranked(ranked, weights, rc, n, where)
        if g_ranked:
            ranked["graph"] = g_ranked
            for doc_id, disp in g_display.items():
                d = display.setdefault(doc_id, {})
                for key, val in disp.items():
                    if key == "score":
                        continue
                    if key not in d or not d.get(key):
                        d[key] = val

    use_recency = rc["recency"] if recency is None else recency
    if use_recency and ranked:
        dates = _page_dates(notes)
        head = [doc_id for doc_id, _ in rrf_fuse(ranked, weights, k=rc["rrf_k"])[:n]]
        r_ranked = _recency_ranked(head, dates)
        if r_ranked:
            ranked["recency"] = r_ranked
            for doc_id, _ in r_ranked:
                d = display.setdefault(doc_id, {})
                if not d.get("date"):
                    d["date"] = dates[doc_id]

    fused = rrf_fuse(ranked, weights, k=rc["rrf_k"])
    fused = _diversify(fused, display, rc["max_per_repo"])
    spans = _page_spans(notes) if window is not None else {}
    if window is not None:
        fused = _prefer_window(fused, spans, window)

    use_rerank = rc["rerank"] if rerank is None else rerank
    take = max(n, rc["rerank_window"]) if use_rerank else n

    head = fused[:take]
    # Hits that arrived via bm25 or graph never passed through the vector
    # top-n window, so they carry no cosine. Ask the collection for theirs
    # rather than reporting 0.0, which reads as "no overlap" downstream.
    missing = [doc_id for doc_id, _ in head if doc_id not in vec_score]
    if missing and use_vector and providers.embedding_available():
        try:
            vec_score.update(store.cosine_for(query, missing))
        except (Exception, SystemExit):
            pass  # same degradation contract as the streams: score falls to 0.0

    out = []
    for doc_id, _rrf in head:
        entry = dict(display.get(doc_id, {}))
        entry["id"] = doc_id
        # `score` reports the vector cosine similarity (0-1, interpretable) so
        # absolute-threshold consumers (distill/broadcast dedup) keep working.
        # RRF only determines ORDER (already baked into `fused`).
        entry["score"] = round(vec_score.get(doc_id, 0.0), 4)
        out.append(entry)

    if use_rerank:
        from . import rerank as rerank_mod
        out = rerank_mod.rerank(query, out,
                                model=rc["rerank_model"] or providers.chat_model(),
                                window=rc["rerank_window"], notes=notes,
                                with_dates=bool(use_recency))
        if window is not None:
            order = [doc_id for doc_id, _ in _prefer_window(
                [(o["id"], 0) for o in out], spans, window)]
            out = sorted(out, key=lambda o: order.index(o["id"]))

    return out[:n]
