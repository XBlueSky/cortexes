"""ChromaDB vector store operations."""

# pysqlite3 patch: some systems' SQLite is too old for ChromaDB (needs >= 3.35).
# pysqlite3-binary only ships Linux wheels; on macOS the stdlib sqlite3 is new
# enough, so fall back to it when pysqlite3 is unavailable.
import sys

try:
    __import__("pysqlite3")
    sys.modules["sqlite3"] = sys.modules.pop("pysqlite3")
except ModuleNotFoundError:
    pass

import hashlib
import json
import os
import re
import tempfile
from pathlib import Path

import chromadb

# Registers "cortex-http" with chroma, so an index built through the `http`
# type opens in every process, whatever `models.embedding` says now. Every
# command imports this module, so a failure here (an installed chromadb
# without the registry, say) must not take the other embedding types down.
try:
    from . import http_embedding  # noqa: F401
except ImportError:
    pass
from . import config, providers
from .bm25 import BM25Index
from .config import SUMMARY_MODEL  # noqa: F401  (importable from here)
from .config import (
    BM25_DIR,
    COLLECTION_NAME,
    CORTEX_CONFIG,
    EMBEDDING_MODEL,
    VECTORSTORE_DIR,
    get_retrieval_config,
    get_vault_path,
)
from .dates import git_date_spans, page_created, page_date, upsert_git_span
from .errors import EXIT_SETUP, CliError, IndexMismatch, brief
from .parser import classify_path, extract_summary, parse_document

# Records which embedding model built the index, next to the chroma files.
SIGNATURE_FILE = "embedding-signature.json"
_MISMATCH_HINT = ("run `cortex-vec rebuild` to re-embed the vault, "
                  "or restore the previous models.embedding")


_SUMMARY_PROMPT = """為這份技術筆記產生摘要，用於語意搜尋索引。

規則：
1. 用繁體中文寫 2-3 句摘要，描述核心知識
2. 重要概念同時列出中英文（例如：憑證 certificate）
3. 最後加「關鍵詞：」列出中英文關鍵詞
4. 總長度不超過 300 字

標題：{title}
標籤：{tags}
---
{body}"""


_summary_warned = False   # the fallback warning is printed once per process


def _generate_summary(title, tags, body):
    """Generate a bilingual summary using LLM. Falls back to title+tags on failure."""
    global _summary_warned
    try:
        client = providers.chat_client()
        resp = client.chat.completions.create(
            model=providers.chat_model(),
            messages=[
                {
                    "role": "user",
                    "content": _SUMMARY_PROMPT.format(title=title, tags=tags, body=body[:3000]),
                }
            ],
            max_completion_tokens=400,
            reasoning_effort="none",
        )
        return resp.choices[0].message.content.strip()
    except Exception as e:
        # A rebuild hits this once per note, so only the first failure is shown.
        if not _summary_warned:
            _summary_warned = True
            print(f"cortex-vec: warning: summary generation failed ({brief(e)}); "
                  "indexing title + tags instead (further failures not shown)",
                  file=sys.stderr)
        return f"{title}. Tags: {tags}"


def _load_summary_cache():
    try:
        return json.loads(config.SUMMARY_CACHE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save_summary_cache(cache):
    path = config.SUMMARY_CACHE
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def _cached_summary(cache, title, tags, body):
    """Summary from `cache` when the model and summarised input are unchanged.

    Keyed on the `models.chat` type and model and on exactly what
    `_generate_summary` sends, so a rebuild reuses every
    summary whose page did not change instead of paying for (and re-rolling)
    it. The title+tags fallback is not cached: the next run should retry.
    """
    chat = providers.describe("chat")
    key = hashlib.sha256(
        json.dumps([chat["type"], chat["model"], title, str(tags), body[:3000]],
                   ensure_ascii=False).encode()
    ).hexdigest()
    if key in cache:
        return cache[key]
    summary = _generate_summary(title, tags, body)
    if summary != f"{title}. Tags: {tags}":
        cache[key] = summary
    return summary


def _embed_text(title, body, doc_type, category, repos, tags, date):
    """Body-vector input with page context up front (stored text stays title+body).

    Mirrors Hindsight's augment_texts_with_dates: metadata the query may name
    (repo, category, month) reaches the embedding without polluting the
    document text that search displays.
    """
    if isinstance(tags, (list, tuple)):
        tags = ", ".join(str(t) for t in tags)
    fields = [doc_type or "page"]
    repo_list = ", ".join(r for r in repos if r)
    if repo_list:
        fields.append(f"repo: {repo_list}")
    if category and category not in repos:
        fields.append(category)
    if tags:
        fields.append(f"tags: {tags}")
    if date:
        fields.append(date[:7])
    return f"{title}\n[{' | '.join(fields)}]\n\n{body}".strip()


_CJK_RE = re.compile(r"[\u3000-\u303f\u3400-\u9fff\uff00-\uffef]")


def _estimate_tokens(text):
    """Conservative token estimate without a tokenizer: CJK ~1.5/char, else ~1/3 char."""
    cjk = len(_CJK_RE.findall(text))
    return int(cjk * 1.5 + (len(text) - cjk) / 3)


def _fit(text, limit):
    """Truncate `text` until its estimate fits `limit` (the embedding call fails past it)."""
    if _estimate_tokens(text) <= limit:
        return text
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if _estimate_tokens(text[:mid]) <= limit:
            lo = mid
        else:
            hi = mid - 1
    return text[:lo]


_truncation_noted = False   # one note per process, like the summary warning


def _note_truncation(rel_path, limit):
    """Say once per run that a page's vector covers only its start.

    A model with a larger input than the default limit would otherwise lose
    the rest of long pages without a word.
    """
    global _truncation_noted
    if _truncation_noted:
        return
    _truncation_noted = True
    print(f"cortex-vec: note: {rel_path} is longer than the embedding input limit "
          f"({limit} estimated tokens), so its vector covers the start of the page; "
          "raise models.embedding.max_input_tokens if your model takes more "
          "(further cut pages not shown)", file=sys.stderr)


def _index_page(col, cache, rel_path, source_path, fm, body, date):
    """Write one page's body + summary vectors (one pair per repo); return count."""
    doc_type, category = classify_path(rel_path)
    title = fm.get("title", source_path.stem)
    status = fm.get("status", "")
    tags = fm.get("tags", "")
    repos_str = fm.get("repos", "")

    repos = _resolve_repos(doc_type, category, repos_str)
    embed_content = f"{title}\n\n{body}".strip()
    text = embed_content
    if get_retrieval_config()["embed_context"]:
        text = _embed_text(title, body, doc_type, category, repos, tags, date)
    # Embed explicitly when the input differs from the stored text: a context
    # prefix, or a body past the embedding model's input limit (the embedding
    # call would fail on it). The stored text and BM25 keep the whole page.
    limit = providers.embedding_token_limit()
    fitted = _fit(text, limit)
    if len(fitted) < len(text):
        _note_truncation(rel_path, limit)
    embedding = None
    if fitted != embed_content:
        embedding = providers.embedding_function()([fitted])[0]

    summary_text = _cached_summary(cache, title, tags, body)

    count = 0
    for repo in repos:
        doc_id = (
            rel_path
            if not repo or len(repos) == 1
            else f"{rel_path}::{repo}"
        )
        metadata = _build_metadata(
            doc_type, category, title, tags, repos_str, status,
            str(source_path), repo, date,
        )

        # Full body vector
        body_kwargs = {"ids": [doc_id], "documents": [embed_content], "metadatas": [metadata]}
        if embedding is not None:
            body_kwargs["embeddings"] = [embedding]
        col.upsert(**body_kwargs)
        count += 1

        # Summary vector
        col.upsert(
            ids=[f"{doc_id}::summary"],
            documents=[summary_text],
            metadatas=[{**metadata, "entry_type": "summary"}],
        )
        count += 1
    return count


def get_client():
    """Return a persistent ChromaDB client."""
    VECTORSTORE_DIR.mkdir(parents=True, exist_ok=True)
    return chromadb.PersistentClient(path=str(VECTORSTORE_DIR))


def open_existing_collection(client):
    """Open the collection without an embedding function; None if there is none.

    Enough to count, list and delete entries, and it needs no API key.
    """
    try:
        return client.get_collection(COLLECTION_NAME)
    except Exception:
        # chroma's "no such collection" error has changed type between
        # releases. A real failure resurfaces when the caller goes on to
        # create or query the collection.
        return None


def _read_signature():
    """Return the signature file's content, or None if it is absent or unusable."""
    try:
        sig = json.loads((VECTORSTORE_DIR / SIGNATURE_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if (isinstance(sig, dict) and set(sig) == {"type", "model"}
            and all(isinstance(v, str) for v in sig.values())):
        return sig
    return None


def _write_signature(sig):
    if _read_signature() == sig:
        return
    # A temp name of its own: two processes creating the first index at the
    # same moment must not write through one shared file.
    fd, tmp = tempfile.mkstemp(dir=VECTORSTORE_DIR, prefix=SIGNATURE_FILE + ".", suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(json.dumps(sig) + "\n")
    os.replace(tmp, VECTORSTORE_DIR / SIGNATURE_FILE)


def _built_signature(entry_count):
    """Signature of an index that holds `entry_count` entries.

    None for an empty index: nothing is embedded yet, so any model may claim
    it. Entries with no signature file predate the file, and were built with
    the stock default.

    Known limitation: a file that exists but cannot be read counts as absent
    too. If it had recorded another model and `models.embedding` is back on
    the default by then, the mismatch goes unnoticed. The file is written
    atomically, so this takes outside damage; `cortex-vec rebuild` rewrites it.
    """
    if not entry_count:
        return None
    return _read_signature() or {"type": "openai", "model": EMBEDDING_MODEL}


def index_signature(client):
    """Return the {"type", "model"} the index was built with; None if no index yet."""
    col = open_existing_collection(client)
    return _built_signature(col.count() if col is not None else 0)


def _mismatch_message(built, wanted):
    """Say how the index and `models.embedding` disagree; None when they agree."""
    if built is None or built == wanted:
        return None
    return (f"index was built with {built['type']}/{built['model']}, but models.embedding "
            f"in {CORTEX_CONFIG} is now {wanted['type']}/{wanted['model']}")


def get_collection(client):
    """Get or create the cortex collection for the configured embedding model.

    Raises IndexMismatch when the index was built with another model. Vectors
    from two models are not comparable, and chroma would accept them without
    complaint as long as both come from the same kind of embedding function.
    """
    ef = providers.embedding_function()     # a missing key is reported first
    wanted = providers.embedding_signature()
    built = index_signature(client)
    message = _mismatch_message(built, wanted)
    if message:
        raise IndexMismatch(message, _MISMATCH_HINT)
    try:
        col = client.get_or_create_collection(
            name=COLLECTION_NAME,
            embedding_function=ef,
            metadata={"hnsw:space": "cosine"},
        )
    except ValueError as e:
        mismatch = _chroma_conflict(e, wanted)
        if mismatch is None:
            raise
        raise mismatch from e
    if built is None:
        _write_signature(wanted)
    return col


def _chroma_conflict(e, wanted):
    """Turn chroma's embedding-function conflict into an IndexMismatch.

    chroma refuses a collection that was created by another kind of embedding
    function. Same situation as a changed model, so it is reported the same
    way. Returns None for any other ValueError.
    """
    text = str(e)
    if "embedding function" not in text.lower():
        return None
    detail = text.rsplit("conflict:", 1)[1].strip() if "conflict:" in text else ""
    detail = detail.splitlines()[0][:200] if detail else brief(e)
    return IndexMismatch(
        "index was built with a different embedding function than the configured "
        f"{wanted['type']}/{wanted['model']} (chroma: {detail})", _MISMATCH_HINT)


def _function_conflict(client, wanted):
    """What chroma says about opening the index with the configured function.

    For `status`: an index with no signature file that another embedding
    function built has matching signatures, and only chroma can tell. This
    opens the collection and never creates one. Returns the mismatch message,
    or None. Without the embedding key there is no function to try and
    nothing to report: search skips the vector stream then anyway.
    """
    if not providers.embedding_available():
        return None
    try:
        client.get_collection(COLLECTION_NAME, embedding_function=providers.embedding_function())
    except ValueError as e:
        conflict = _chroma_conflict(e, wanted)
        return conflict.message if conflict else None
    except Exception:
        return None     # status reports what it can; search and upsert meet the real error
    return None


def _resolve_repos(doc_type, category, repos_str):
    """Build repo list from doc type, category, and frontmatter repos field."""
    repos = []
    if doc_type == "project" and category:
        repos.append(category)
    if repos_str:
        for r in repos_str.split(","):
            r = r.strip()
            if r and r not in repos:
                repos.append(r)
    return repos if repos else [""]


def _build_metadata(doc_type, category, title, tags, repos_str, status, source_path, repo,
                    date=""):
    """Build metadata dict for a single ChromaDB entry."""
    metadata = {
        "type": doc_type,
        "category": category,
        "title": title,
        "tags": tags,
        "source_path": str(source_path),
    }
    if repo:
        metadata["repo"] = repo
    if date:
        metadata["date"] = date
    if repos_str:
        metadata["repos"] = repos_str
    if status:
        metadata["status"] = status
    return metadata


def _delete_stale_entries(collection, rel_path):
    """Remove all existing entries for a path (base + ::repo variants).

    This is the critical fix for the stale repo association bug.
    Must be called before inserting new entries for a document.
    """
    all_ids = collection.get(include=[])["ids"]
    stale = [i for i in all_ids if i == rel_path or i.startswith(f"{rel_path}::")]
    if stale:
        collection.delete(ids=stale)
    return stale


def _note_id(path, vault=None):
    """The id a note is indexed under: its path relative to the vault root.

    `rebuild` derives ids that way, so a path given with `./` or `..` steps,
    or as an absolute path inside the vault, is put in the same form. A path
    that leads outside the vault is a caller error. `vault` is looked up only
    when the path is absolute.
    """
    rel = Path(os.path.normpath(path))
    if rel.is_absolute():
        vault = vault or get_vault_path()
        for base, target in ((Path(os.path.normpath(vault)), rel), (vault.resolve(), rel.resolve())):
            try:
                rel = target.relative_to(base)
                break
            except ValueError:
                continue
    if rel.is_absolute() or not rel.parts or rel.parts[0] == "..":
        raise CliError(f"{path} is outside the vault",
                       "paths are relative to the vault root"
                       + (f" {vault}" if vault else ""))
    return str(rel)


def _legacy_id(vault, rel_path):
    """The id an older `upsert` gave the note when called with its absolute path."""
    return str(vault / rel_path) if vault else None


def _base_path(doc_id):
    """Extract base file path from a doc ID, stripping ::repo and ::summary suffixes."""
    return doc_id.split("::")[0]


def _emit(args, lines, doc):
    """Print `doc` as one JSON line under --json, else the human `lines`."""
    if getattr(args, "json", False):
        print(json.dumps(doc, ensure_ascii=False))
    else:
        for line in lines:
            print(line)


def cmd_status(args):
    """Show index health."""
    vault = get_vault_path()
    client = get_client()
    try:
        col = client.get_collection(COLLECTION_NAME)
        total = col.count()
        all_metas = col.get(include=["metadatas"])["metadatas"]
        summaries = sum(1 for m in all_metas if m.get("entry_type") == "summary")
        bodies = total - summaries
    except Exception:
        total = 0
        bodies = 0
        summaries = 0

    try:
        bm25_index = BM25Index(BM25_DIR)
        bm25_index.load()
        bm25_count = bm25_index.count()
    except Exception:
        bm25_count = 0
    warnings = []
    if total and not bm25_count:
        warnings.append("BM25 index empty — run `cortex-vec rebuild --bm25-only`")
    wanted = providers.embedding_signature()
    mismatch = _mismatch_message(_built_signature(total), wanted)
    if not mismatch and total:
        mismatch = _function_conflict(client, wanted)
    if mismatch:
        warnings.append(f"{mismatch} — run `cortex-vec rebuild`")
    if not getattr(args, "json", False):
        for w in warnings:
            print(f"  WARNING: {w}", file=sys.stderr)
    embedding = providers.describe("embedding")
    chat = providers.describe("chat")
    _emit(args, [
        f"BM25:       {bm25_count} notes",
        f"Collection: {COLLECTION_NAME}",
        f"Entries:    {total} ({bodies} body + {summaries} summary)",
        f"Embedding:  {embedding['model']} ({embedding['label']})",
        f"Summary:    {chat['model']} ({chat['label']})",
        f"DB path:    {VECTORSTORE_DIR}",
        f"Vault:      {vault}",
    ], {
        "bm25_notes": bm25_count,
        "collection": COLLECTION_NAME,
        "entries": total,
        "body_entries": bodies,
        "summary_entries": summaries,
        "embedding_model": embedding["model"],
        "embedding_provider": embedding["type"],
        "summary_model": chat["model"],
        "summary_provider": chat["type"],
        "db_path": str(VECTORSTORE_DIR),
        "vault": str(vault),
        "warnings": warnings,
    })


def _build_bm25_from_vault(vault):
    """Build the BM25 index from all Notes/ + Projects/ notes (skip _archive).

    Returns the note count. Does NOT touch ChromaDB or call any embedding API —
    safe and free to run when only the BM25 index is stale.
    """
    bm25_docs = []
    spans = git_date_spans(vault)
    for scan_dir in ("Notes", "Projects"):
        scan_path = vault / scan_dir
        if not scan_path.is_dir():
            continue
        for md_file in scan_path.rglob("*.md"):
            rel_path = str(md_file.relative_to(vault))
            if "_archive" in rel_path:
                continue
            text = md_file.read_text(encoding="utf-8", errors="replace")
            fm, body = parse_document(text)
            first, last = spans.get(rel_path, ("", ""))
            bm25_docs.append(bm25_doc_from_fields(rel_path, fm, body, last, first))
    bm25_index = BM25Index(BM25_DIR)
    bm25_index.build_from_docs(bm25_docs)
    bm25_index.save()
    return bm25_index.count()


def cmd_rebuild(args):
    """Rebuild from vault. `--bm25-only` rebuilds just the BM25 index (no re-embed)."""
    vault = get_vault_path()

    if getattr(args, "bm25_only", False):
        count = _build_bm25_from_vault(vault)
        _emit(args, [f"BM25: {count} notes indexed (vector store untouched)"],
              {"bm25_notes": count, "vector_entries": None})
        return

    client = get_client()

    try:
        client.delete_collection(COLLECTION_NAME)
    except Exception:
        pass

    col = get_collection(client)
    scan_dirs = ["Notes", "Projects"]
    doc_count = 0
    spans = git_date_spans(vault)
    cache = _load_summary_cache()

    try:
        for scan_dir in scan_dirs:
            scan_path = vault / scan_dir
            if not scan_path.is_dir():
                continue

            for md_file in scan_path.rglob("*.md"):
                rel_path = str(md_file.relative_to(vault))
                if "_archive" in rel_path:
                    continue

                text = md_file.read_text(encoding="utf-8", errors="replace")
                fm, body = parse_document(text)
                title = fm.get("title", md_file.stem)
                if not f"{title}\n\n{body}".strip():
                    continue

                date = page_date(fm, spans.get(rel_path, ("", ""))[1])
                doc_count += _index_page(col, cache, rel_path, md_file, fm, body, date)
    finally:
        _save_summary_cache(cache)

    bm25_count = _build_bm25_from_vault(vault)
    _emit(args, [f"BM25: {bm25_count} notes indexed",
                 f"Rebuilt: {doc_count} documents indexed"],
          {"bm25_notes": bm25_count, "vector_entries": doc_count})


def cmd_upsert(args):
    """Add or update a single document with stale entry cleanup."""
    vault = get_vault_path()
    rel_path = _note_id(args.path, vault)
    full_path = vault / rel_path

    if not full_path.exists():
        raise CliError(f"{rel_path} not found",
                       f"paths are relative to the vault root {vault}")

    client = get_client()
    col = get_collection(client)

    # Critical fix: clean stale entries before reinserting
    _delete_stale_entries(col, rel_path)
    legacy = _legacy_id(vault, rel_path)
    _delete_stale_entries(col, legacy)

    text = full_path.read_text(encoding="utf-8", errors="replace")
    fm, body = parse_document(text)
    git_first, git_date = upsert_git_span(vault, rel_path)

    cache = _load_summary_cache()
    try:
        _index_page(col, cache, rel_path, full_path, fm, body, page_date(fm, git_date))
    finally:
        _save_summary_cache(cache)

    bm25_index = BM25Index(BM25_DIR)
    try:
        bm25_index.load()
    except FileNotFoundError:
        bm25_index.build_from_docs([])
    bm25_index.delete(legacy)
    bm25_index.upsert(bm25_doc_from_fields(rel_path, fm, body, git_date, git_first))
    bm25_index.save()
    _emit(args, [f"Upserted: {rel_path}"], {"upserted": rel_path})


def cmd_delete(args):
    """Remove a document from the index.

    Opens the collection without an embedding function: deleting embeds
    nothing, so it works without a key and on an index built with another
    model. The BM25 index is cleaned either way: a keyless setup has no
    vector index at all, and the note must still stop showing up in search.
    """
    # The vault is optional here: deleting reads no note. With one configured,
    # what an older `upsert` stored under the absolute path goes too.
    vault_path = config.load_config().get("vault_path")
    vault = Path(vault_path) if vault_path else None
    rel_path = _note_id(args.path, vault)
    legacy = _legacy_id(vault, rel_path)
    client = get_client()
    col = open_existing_collection(client)

    stale = []
    if col is not None:
        stale = _delete_stale_entries(col, rel_path)
        if legacy:
            stale += _delete_stale_entries(col, legacy)
    from_bm25 = _delete_from_bm25(rel_path) + (_delete_from_bm25(legacy) if legacy else 0)
    if not stale and not from_bm25:
        # Idempotent: the goal state (not indexed) already holds.
        print(f"cortex-vec: {rel_path} not indexed; nothing to delete",
              file=sys.stderr)
        _emit(args, [], {"deleted": 0, "path": rel_path})
        return

    if not stale:
        # `deleted` counts vector entries; with none, it counts the BM25
        # document, so 0 keeps meaning "nothing was indexed".
        _emit(args, [f"Deleted: {rel_path} from the BM25 index (no vector entries)"],
              {"deleted": from_bm25, "path": rel_path})
        return

    _emit(args, [f"Deleted: {len(stale)} entries for {rel_path}"],
          {"deleted": len(stale), "path": rel_path})


def _delete_from_bm25(rel_path):
    """Drop a path from the BM25 index; return how many documents that removed."""
    bm25_index = BM25Index(BM25_DIR)
    try:
        bm25_index.load()
    except FileNotFoundError:
        return 0
    removed = bm25_index.delete(rel_path)
    if removed:
        bm25_index.save()
    return removed


def cosine_for(query, doc_ids):
    """Cosine similarity for documents the vector top-n window did not return.

    Retrieval fuses three streams but only the vector one carries a cosine, so
    a hit that entered through BM25 or the wikilink graph used to report 0.0 --
    indistinguishable from "no overlap" to the absolute-threshold consumers
    (distill / broadcast dedup). Re-asking the collection for just those
    documents puts every returned hit back on one scale.

    Returns {base_path: cosine}, best chunk per document. Documents with no
    indexed chunk are simply absent from the mapping.
    """
    if not doc_ids:
        return {}
    from pathlib import Path

    vault = get_vault_path()
    sources = [str(Path(vault) / doc_id) for doc_id in doc_ids]
    col = get_collection(get_client())
    # One entry per (repo membership x body/summary), so a page belonging to N
    # repos occupies 2N entries -- the vault currently tops out at 8. Budgeting
    # `len(sources) * 3` therefore truncated multi-repo pages out of the result,
    # and a page that never came back reports 0.0: the precise symptom this
    # backfill exists to remove. Ask the collection how many entries these
    # sources actually have instead of assuming.
    scope = {"source_path": {"$in": sources}}
    n_entries = len(col.get(where=scope, include=[])["ids"])
    results = col.query(
        query_texts=[query],
        n_results=max(n_entries, 10),
        where=scope,
        include=["metadatas", "distances"],
    )
    best = {}
    for meta, dist in zip(results["metadatas"][0], results["distances"][0]):
        source = meta.get("source_path", "")
        try:
            rel_id = str(Path(source).relative_to(vault))
        except (ValueError, TypeError):
            rel_id = source
        base = _base_path(rel_id)
        score = round(1 - dist, 4)
        if base not in best or score > best[base]:
            best[base] = score
    return best


def _build_where(repo=None, type=None, category=None):
    clauses = []
    if repo:
        # Notes/ are cross-repo by design and must always pass the repo filter.
        # See docs/specs/2026-05-27-distill-dedup-repo-filter-blindspot.md.
        clauses.append({"$or": [{"repo": repo}, {"type": "note"}]})
    if type:
        clauses.append({"type": type})
    if category:
        clauses.append({"category": category})
    if len(clauses) == 1:
        return clauses[0]
    if len(clauses) > 1:
        return {"$and": clauses}
    return None


def bm25_doc_from_fields(rel_path, fm, body, git_date="", git_first=""):
    """Build a BM25 doc record dict from a parsed note."""
    doc_type, category = classify_path(rel_path)
    repos_str = fm.get("repos", "")
    repos = [r.strip() for r in repos_str.split(",") if r.strip()] if repos_str else []
    if doc_type == "project" and category and category not in repos:
        repos.insert(0, category)
    return {
        "id": rel_path,
        "title": fm.get("title", rel_path.rsplit("/", 1)[-1].removesuffix(".md")),
        "body": body,
        "summary": extract_summary(body),
        "tags": fm.get("tags", ""),
        "repos": repos,
        "type": doc_type,
        "category": category,
        "date": page_date(fm, git_date),
        "created": page_created(fm, git_first),
    }


def vector_stream(query, n, where=None):
    """Vector retrieval stream: dedup by base path, return display dicts sorted desc.

    Returns the full deduped list (not sliced to n) so the fusion layer can rank it.
    """
    from pathlib import Path

    client = get_client()
    col = get_collection(client)
    vault = get_vault_path()

    kwargs = {
        "query_texts": [query],
        "n_results": n * 3,
        "include": ["documents", "metadatas", "distances"],
    }
    if where:
        kwargs["where"] = where

    results = col.query(**kwargs)
    docs = results["documents"][0]
    metas = results["metadatas"][0]
    dists = results["distances"][0]

    seen = {}
    for doc, meta, dist in zip(docs, metas, dists):
        score = round(1 - dist, 4)
        source = meta.get("source_path", "")
        try:
            rel_id = str(Path(source).relative_to(vault))
        except (ValueError, TypeError):
            rel_id = source
        base = _base_path(rel_id)
        if base not in seen or score > seen[base]["score"]:
            seen[base] = {
                "id": base,
                "score": score,
                "title": meta.get("title", ""),
                "type": meta.get("type", ""),
                "repo": meta.get("repo", ""),
                "category": meta.get("category", ""),
                "tags": meta.get("tags", ""),
                "summary": extract_summary(doc),
                "date": meta.get("date", ""),
            }
    return sorted(seen.values(), key=lambda x: -x["score"])


def _cli_window(args):
    """(start, end) from --since/--until (end exclusive: --until's next day)."""
    import datetime
    since, until = getattr(args, "since", None), getattr(args, "until", None)
    if not since and not until:
        return None
    try:
        start = datetime.date.fromisoformat(since) if since else datetime.date.min
        end = (datetime.date.fromisoformat(until) + datetime.timedelta(days=1)
               if until else datetime.date.max)
    except ValueError:
        raise CliError("--since/--until must be YYYY-MM-DD",
                       "e.g. --since 2026-08-01 --until 2026-08-31")
    return start, end


def _describe_filters(args):
    active = [f"{k}={getattr(args, k)}" for k in ("repo", "type", "category")
              if getattr(args, k, None)]
    return f" ({', '.join(active)})" if active else ""


def cmd_search(args):
    """Hybrid search across the vault (vector + BM25, RRF-fused)."""
    from . import fusion

    if not getattr(args, "no_bm25", False) and not BM25Index(BM25_DIR).exists():
        raise CliError("no search index found",
                       "run `cortex-vec rebuild`, or `cortex-vec rebuild "
                       f"--bm25-only` without {providers.embedding_key_env()}",
                       code=EXIT_SETUP)

    notes = []
    where = _build_where(
        repo=getattr(args, "repo", None),
        type=getattr(args, "type", None),
        category=getattr(args, "category", None),
    )
    results = fusion.search(
        args.query,
        n=args.n or 5,
        where=where,
        use_bm25=not getattr(args, "no_bm25", False),
        use_vector=not getattr(args, "no_vector", False),
        rerank=getattr(args, "rerank", False) or None,
        graph=getattr(args, "graph", False) or None,
        recency=getattr(args, "recency", False) or None,
        window=_cli_window(args),
        parse_time=not getattr(args, "no_time", False),
        notes=notes,
    )
    # stdout carries only hits (one JSON line each); anything an agent needs
    # to interpret them -- a degraded stream, an empty result -- goes to stderr.
    for note in notes:
        print(f"cortex-vec: {note}", file=sys.stderr)
    if not results:
        print(f"cortex-vec: 0 results{_describe_filters(args)}", file=sys.stderr)
    for entry in results:
        print(json.dumps(entry, ensure_ascii=False))
