"""CLI entry point for cortex-vec."""

import argparse
import sys

from .errors import EXIT_CALLER, CliError


def main():
    try:
        _main()
    except CliError as e:
        print(e.render(), file=sys.stderr)
        sys.exit(e.code)


def _main():
    parser = argparse.ArgumentParser(
        description="cortex-vec — Vector store CLI for cortex vault"
    )
    sub = parser.add_subparsers(dest="command")

    p_status = sub.add_parser("status", help="Show index health")
    p_status.add_argument("--json", action="store_true", help="Emit one JSON document instead of human text")
    p_rebuild = sub.add_parser("rebuild", help="Full rebuild from vault")
    p_rebuild.add_argument(
        "--bm25-only",
        action="store_true",
        help="Rebuild only the BM25 index from the vault (no re-embedding, free)",
    )
    p_rebuild.add_argument("--json", action="store_true", help="Emit one JSON document instead of human text")

    p_upsert = sub.add_parser("upsert", help="Add/update a document")
    p_upsert.add_argument("path", help="Path relative to the vault root (an absolute path inside the vault also works)")
    p_upsert.add_argument("--json", action="store_true", help="Emit one JSON document instead of human text")

    p_delete = sub.add_parser("delete", help="Remove a document")
    p_delete.add_argument("path", help="Path relative to the vault root (an absolute path inside the vault also works)")
    p_delete.add_argument("--json", action="store_true", help="Emit one JSON document instead of human text")

    p_search = sub.add_parser("search", help="Semantic search")
    p_search.add_argument("query", help="Search query text")
    p_search.add_argument("--repo", help="Filter by repo")
    p_search.add_argument("--type", help="Filter by type (note/project)")
    p_search.add_argument("--category", help="Filter by category")
    p_search.add_argument("--n", type=int, default=5, help="Number of results")
    p_search.add_argument("--no-bm25", action="store_true", help="Disable BM25 stream")
    p_search.add_argument("--no-vector", action="store_true", help="Disable vector stream")
    p_search.add_argument("--rerank", action="store_true", help="Rerank the top results (models.rerank picks how)")
    p_search.add_argument("--graph", action="store_true", help="Enable wikilink graph-boost")
    p_search.add_argument("--recency", action="store_true",
                          help="Enable recency stream (newer pages rank higher among the hits)")
    p_search.add_argument("--since", help="Prefer pages alive on/after YYYY-MM-DD")
    p_search.add_argument("--until", help="Prefer pages alive on/before YYYY-MM-DD")
    p_search.add_argument("--no-time", action="store_true", dest="no_time",
                          help="Do not parse time phrases (2026 年 8 月, 上週) in the query")

    p_eval = sub.add_parser("eval", help="Run retrieval eval / propose queries")
    p_eval.add_argument("action", choices=["run", "propose"], help="run scorecard or propose queries")
    p_eval.add_argument("--queries", required=True, help="Path to queries.jsonl")
    p_eval.add_argument("--adapters", default="grep,vector,bm25,hybrid",
                        help="Comma-separated adapters to run (also: hybrid-recency)")
    p_eval.add_argument("--k", type=int, default=5, help="Cutoff K")
    p_eval.add_argument("--out", help="Scorecard output path (markdown)")

    # Trailer-anchored vault-maintenance queries (no vector store needed).
    p_dq = sub.add_parser(
        "distill-queue", help="List Raw files awaiting distillation"
    )
    p_dq.add_argument("--root", help="Raw directory (default: <vault>/Raw)")
    p_dq.add_argument("--stat", action="store_true",
                      help="Show per-level projected sizes instead of paths")
    p_dq.add_argument("--json", action="store_true",
                      help="Emit a JSON array (of paths, or of --stat rows)")
    p_bq = sub.add_parser(
        "broadcast-queue", help="List distilled Raw eligible for broadcast"
    )
    p_bq.add_argument("--root", help="Raw directory (default: <vault>/Raw)")
    p_rc = sub.add_parser(
        "reclaim-superseded",
        help="List (or remove) undistilled Raw snapshots that a longer "
             "recording of the same session already covers",
    )
    p_rc.add_argument("--root", help="Raw directory (default: <vault>/Raw)")
    p_rc.add_argument("--keep", help="Survivor Raw (default: scan queue pairwise)")
    p_rc.add_argument("--apply", action="store_true",
                      help="Remove them (git rm, staged for the vault commit)")
    p_rc.add_argument("--vault", help="Vault git root (default: config vault_path)")
    p_rs = sub.add_parser(
        "raw-state", help="Classify a single Raw file's distilled state"
    )
    p_rs.add_argument("path", help="Path to a Raw .md file")
    p_rv = sub.add_parser(
        "raw-view", help="Projected (budget-bounded) view of a Raw file"
    )
    p_rv.add_argument("path", help="Path to a Raw .md file")
    p_rv.add_argument("--budget", type=int, help="Max output chars (default: config)")
    p_rv.add_argument("--level", choices=["L0", "L1", "L2", "L3"],
                      help="Force a level (default: auto by budget)")
    p_rv.add_argument("--stat", action="store_true",
                      help="Emit per-level size JSON instead of the view")

    p_rm = sub.add_parser(
        "raw-map", help="Bounded navigation cards over a Raw (map-first)"
    )
    p_rm.add_argument("path", help="Path to a Raw .md file")
    p_rm.add_argument("--plan-id", required=True, dest="plan_id")
    p_rm.add_argument("--cursor", help="Continuation cursor from a prior page")
    p_rm.add_argument("--max-chars", type=int, dest="max_chars",
                      help="Page stdout cap (default: config, 12000)")
    p_rm.add_argument("--find",
                      help="Exact literal to locate: reports the matching span "
                           "ids in `find_matches`; does NOT move the page "
                           "(cards still start at 0 / --cursor)")
    p_rm.add_argument("--find-only", action="store_true", dest="find_only",
                      help="With --find: emit only `find_matches` (no cards, "
                           "no map progress); costs one envelope, not a page")
    p_rm.add_argument("--find-after", type=int, dest="find_after",
                      metavar="SPAN_ID",
                      help="With --find: report only hits in spans after this "
                           "id. `find_matches` holds at most 50 ids; when "
                           "`find_truncated` is true, pass the last id here "
                           "for the next 50 (`find_total` counts all hits)")

    p_rsp = sub.add_parser(
        "raw-span", help="Bounded original-source page of one span"
    )
    p_rsp.add_argument("path", help="Path to a Raw .md file")
    p_rsp.add_argument("--plan-id", required=True, dest="plan_id")
    p_rsp.add_argument("--span-id", type=int, dest="span_id")
    p_rsp.add_argument("--cursor")
    p_rsp.add_argument("--max-chars", type=int, dest="max_chars")

    p_dp = sub.add_parser(
        "distill-plan", help="Single-raw distill plan lifecycle"
    )
    p_dp.add_argument("action", choices=["start", "status", "resume",
                                         "evidence-add", "seal", "complete",
                                         "list", "clear"])
    p_dp.add_argument("path", nargs="?", help="Raw path (start only)")
    p_dp.add_argument("--plan-id", dest="plan_id")
    p_dp.add_argument("--page-budget", type=int, dest="page_budget")
    p_dp.add_argument("--session-budget", type=int, dest="session_budget")
    p_dp.add_argument("--char-start", type=int, dest="char_start")
    p_dp.add_argument("--char-end", type=int, dest="char_end")
    p_dp.add_argument("--label", default="")
    p_dp.add_argument("--expected-outcome", dest="expected_outcome",
                      choices=["new", "pending-merge", "skip-routine",
                               "no-insight"])
    p_dp.add_argument("--new-session", action="store_true",
                      dest="new_session")

    args = parser.parse_args()

    if not args.command:
        parser.print_help(sys.stderr)
        sys.exit(EXIT_CALLER)

    # Fast path: trailer-anchored queue scans skip the heavy store import
    # (chromadb ~2.7s). They read only each Raw's last non-empty line.
    if args.command in ("distill-queue", "broadcast-queue", "raw-state",
                        "raw-view", "raw-map", "raw-span", "distill-plan",
                        "reclaim-superseded"):
        from . import distill_queue as dq

        if args.command == "reclaim-superseded":
            from . import reclaim as rcl

            rcl.dispatch(args)
            return
        if args.command == "raw-state":
            dq.dispatch_raw_state(args.path)
            return
        if args.command == "raw-view":
            from . import raw_view as rv

            rv.dispatch_raw_view(args)
            return
        if args.command == "raw-map":
            from . import raw_map as rm

            rm.dispatch(args)
            return
        if args.command == "raw-span":
            from . import raw_span as rsp

            rsp.dispatch(args)
            return
        if args.command == "distill-plan":
            from . import distill_plan as dpl

            dpl.dispatch(args)
            return
        from .config import get_vault_path

        root = args.root or (get_vault_path() / "Raw")
        if args.command == "distill-queue":
            dq.dispatch_distill_queue(root, stat=args.stat, as_json=args.json)
        else:
            dq.dispatch_broadcast_queue(root)
        return

    # Lazy import: chromadb (~2.7s) only loaded when store is needed
    from . import store

    def _dispatch_eval(args):
        from .eval import run
        run.dispatch(args)

    commands = {
        "status": store.cmd_status,
        "rebuild": store.cmd_rebuild,
        "upsert": store.cmd_upsert,
        "delete": store.cmd_delete,
        "search": store.cmd_search,
        "eval": _dispatch_eval,
    }

    # A wrong `models` block stops every model-using command here, before it
    # touches the index. A BM25-only rebuild uses no model, so it stays usable
    # while the block is broken.
    if not (args.command == "rebuild" and args.bm25_only):
        from .config import get_models_config
        get_models_config()

    commands[args.command](args)


if __name__ == "__main__":
    main()
