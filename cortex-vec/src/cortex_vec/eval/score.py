"""Retrieval metrics: P@k, R@k, MRR, hit, and aggregation."""
from statistics import median


def currency_win(ranked, gold, stale, k):
    """True when the best gold page outranks every stale (superseded) page.

    A stale page outside the top k counts as beaten; a gold page outside the
    top k is a loss whatever the stale page did.
    """
    top_k = ranked[:k]
    gold_rank = next((i for i, p in enumerate(top_k) if p in gold), None)
    if gold_rank is None:
        return False
    stale_rank = next((i for i, p in enumerate(top_k) if p in stale), k)
    return gold_rank < stale_rank


def score_query(ranked, gold, k, stale=None):
    """Score one query's ranked base-path list against a gold set.

    ranked: list[str] of base paths, best-first.
    gold:   set[str] of relevant base paths.
    stale:  optional set[str] of older pages the gold supersedes.
    Returns dict with precision_at_k, recall_at_k, reciprocal_rank, hit, and
    currency_win (None when the query has no stale pages).
    """
    gold = set(gold)
    top_k = ranked[:k]
    hits = sum(1 for p in top_k if p in gold)
    precision = hits / k if k else 0.0
    recall = hits / len(gold) if gold else 0.0

    reciprocal_rank = 0.0
    for idx, p in enumerate(top_k):
        if p in gold:
            reciprocal_rank = 1.0 / (idx + 1)
            break

    return {
        "precision_at_k": precision,
        "recall_at_k": recall,
        "reciprocal_rank": reciprocal_rank,
        "hit": hits > 0,
        "currency_win": currency_win(ranked, gold, set(stale), k) if stale else None,
    }


def aggregate(rows):
    """Aggregate per-query score rows into by_adapter and by_type summaries.

    Each row must have: adapter, type, precision_at_k, recall_at_k,
    reciprocal_rank, hit, latency_ms.
    """
    by_adapter = {}
    by_type = {}

    def _bucket(d, key):
        return d.setdefault(key, [])

    for row in rows:
        _bucket(by_adapter, row["adapter"]).append(row)
        _bucket(by_type, (row["adapter"], row["type"])).append(row)

    def _summary(group):
        n = len(group)
        wins = [g["currency_win"] for g in group if g.get("currency_win") is not None]
        return {
            "n": n,
            "p": sum(g["precision_at_k"] for g in group) / n,
            "r": sum(g["recall_at_k"] for g in group) / n,
            "mrr": sum(g["reciprocal_rank"] for g in group) / n,
            "hit_rate": sum(1 for g in group if g["hit"]) / n,
            "latency_p50": median(g["latency_ms"] for g in group),
            "currency": sum(wins) / len(wins) if wins else None,
        }

    return {
        "by_adapter": {a: _summary(g) for a, g in by_adapter.items()},
        "by_type": {f"{a}/{t}": _summary(g) for (a, t), g in by_type.items()},
    }
