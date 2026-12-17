![Cortexes](docs/images/logo.png)

<h1 align="center">Cortexes</h1>

<p align="center">
  A personal knowledge vault plugin for Claude Code — session recording, memory distillation, semantic retrieval.
</p>

<p align="center">
  <a href="LICENSE"><img alt="License: Apache 2.0" src="https://img.shields.io/badge/License-Apache_2.0-blue.svg"></a>
  <a href="https://cortexes.pages.dev"><img alt="Website" src="https://img.shields.io/badge/website-cortexes.pages.dev-000"></a>
  <img alt="Claude Code plugin" src="https://img.shields.io/badge/Claude_Code-plugin-d97757">
  <a href="CONTRIBUTING.md"><img alt="PRs Welcome" src="https://img.shields.io/badge/PRs-welcome-brightgreen.svg"></a>
</p>

<p align="center">
  <sub><a href="README.md">English</a> · <a href="README.zh-TW.md">繁體中文</a></sub>
</p>

## What It Does

Cortexes turns your working memory into a searchable knowledge base. Every
Claude Code session gets automatically recorded when it ends, then can be
distilled and retrieved later.

![The Cortexes loop: recall at session start, search while working, record at the end, then distill and broadcast into the vault](docs/images/lifecycle.svg)

- **Automatic capture** — a full report (commits, findings, decisions) is
  generated when a session ends and saved to the vault
- **Semantic search** — OpenAI embeddings + ChromaDB, with mixed Chinese/English
  query support
- **Knowledge distillation** — extracts hard-won lessons, internal
  conventions, and key decisions from raw session dumps
- **Memory injection** — detects the current repo at session start and offers
  to load related memory

**Design philosophy:** the vault is the source of truth (plain markdown +
git); the vector store is just a rebuildable derived index.

## What Runs on Your Machine and What Leaves It

Cortexes is more than skills and commands: two hooks and a hooks module run
code on your machine in every session, and the `cortex-vec` CLI calls a model
API when you give it a key.

| When | What runs | What it reads and writes locally | What leaves your machine |
|------|-----------|----------------------------------|--------------------------|
| Session start | `hooks/scripts/session-start-inject.sh` (bash, `jq`, `git`) | Reads `~/.cortex/config.json`, the top-level names under the vault's `Notes/` and `Projects/`, and pending takeoff batons; counts unpushed vault commits; writes the menu to `$CLAUDE_PLUGIN_ROOT/.deck/<session_id>.json` | The repo name, vault path, topic names and baton summaries enter the session context, which Anthropic processes under your own account |
| Session start (new sessions only, `pip`-installed `cortex-vec` only) | `hooks/scripts/cvec_sync.py` (python3) | When the installed CLI differs from the copy inside the plugin, reinstalls that copy in the background with `pip install --no-deps --force-reinstall`; state and log in `~/.cortex/cvec-sync/` | pip may download the `setuptools` build backend from your configured package index (PyPI by default) when it is not cached |
| During the session | `hooks/deck.tsx` (hooks module) | Reads the menu from the session context or the deck file above and draws it as a band | Nothing |
| Session end | `hooks/scripts/session-end-record.sh` and `filter-transcript.py` (bash, python3) | Reads the session transcript, filters it, replaces credential-shaped strings, writes it to `Raw/` in the vault, removes earlier snapshots of the same conversation, and commits to the vault's local git repo | Text blocks over 12 KB (at most 5 per session) go to Anthropic through your own `claude` CLI to be classified (`CORTEX_NO_CLASSIFIER=1` turns this off); a `git push` to your remote only when `git.auto_push` is on (off by default) |
| When you index or search | `cortex-vec` CLI | Indexes under `~/.cortex/` | Vault page content to OpenAI, or the endpoint you set in [`models`](#models), only when `OPENAI_API_KEY` (or the variable `models.*.api_key_env` names) is set |

Recording is automatic; `CORTEX_SKIP_RECORD=1` skips a session. Nothing goes
to the Cortexes authors: there is no server, no account and no telemetry.
[`PRIVACY.md`](PRIVACY.md) documents every flow in full.

## Quick Start

### 1. Install the plugin

```bash
# Add the marketplace, then install the plugin from it
/plugin marketplace add https://github.com/XBlueSky/cortexes.git#plugin
/plugin install cortexes@cortex
```

The marketplace is named `cortex` and the plugin inside it is `cortexes` —
hence `cortexes@cortex`. The marketplace name is kept from 1.x on purpose so
that existing `marketplace add` registrations keep working.

### 2. Install the cortex-vec CLI

The CLI is published on PyPI as
[`cortex-vec`](https://pypi.org/project/cortex-vec/):

```bash
# Recommended: isolated tool install via uv
uv tool install cortex-vec

# Or with pip
pip install cortex-vec
```

Upgrade with `uv tool upgrade cortex-vec` (or `pip install -U cortex-vec`)
after a plugin update. `/cortexes:genesis` checks for the CLI and offers this
install when it is missing. To run the unreleased development version
instead, install from the repo:

```bash
uv tool install "git+https://github.com/XBlueSky/cortexes.git@plugin#subdirectory=cortex-vec"
```

A `pip` install is also kept in step automatically. When the installed
`cortex-vec` differs from the copy the plugin ships, the next session
reinstalls that copy in the background (from the plugin's own source; pip
may still fetch the `setuptools` build backend from your package index when
it is not cached) and says so at the top
of the menu ("updating", then "updated" once). If the reinstall fails, every
session warns with the log path and the command to run until it is fixed.
A `uv tool` install lives outside the session's `python3` and an editable
install (`pip install -e`) is yours to manage, so the sync leaves both
alone. The check needs `timeout` (or Homebrew's `gtimeout` on macOS) and is
skipped without it.

`OPENAI_API_KEY` is **optional**. Setting it enables embeddings, and with
them semantic (vector) search. Without it nothing breaks: `search` runs on
the local BM25 index, entirely on your machine and with nothing sent to
OpenAI — see [Environment Variables](#environment-variables).

### 3. Initialize

```bash
/cortexes:genesis /path/to/your/vault
```

This sets the vault path and author info, and builds the semantic index.

### 4. Start using it

```
"save to cortex"     → manually save knowledge
"check cortex"       → semantic search over the vault
"distill"            → extract knowledge from Raw/
"broadcast"          → fuse new Raw content into existing pages
```

## Upgrading from 1.x to 2.0

2.0.0 renames the **plugin** from `cortex` to `cortexes`. Your vault, config
and indexes are untouched — there is no data migration.

1. **Update the marketplace.** In Claude Code run
   `/plugin marketplace update cortex` (or remove and re-add it).
2. **Start a new session.** The marketplace manifest ships a `renames`
   mapping (`cortex` → `cortexes`), so the rename is carried for you: the
   update re-points your enabled plugin at `cortexes@cortex`, and the next
   session start materializes it at 2.0.0. You do **not** need to uninstall
   and reinstall. In between the two steps `/plugin` may still list the old
   `cortex` row annotated `Renamed to "cortexes" in the "cortex"
   marketplace` — that is the migration staged, not an error. If you ever do
   reinstall from scratch, the id is `/plugin install cortexes@cortex`.
3. **Use the new command prefix.** `/cortex:*` no longer resolves; every
   command moved to `/cortexes:*` (`/cortexes:genesis`, `/cortexes:evolve`,
   `/cortexes:distill`, `/cortexes:query`, `/cortexes:broadcast`,
   `/cortexes:takeoff`). Natural-language triggers are unchanged — "存到
   cortex" and "查 cortex" still work.
4. **If your vault has a `Weekly/` directory, move what you still want.**
   `Weekly/` is no longer part of the vault taxonomy: 2.0 does not create it,
   index it, search it, or list it. It was already unreachable — the weekly
   report skill went in 0.22.0 and `Weekly/` left the index back in 0.5.0 —
   so this changes nothing about what you can find. Cortexes will **not**
   move, rewrite, or delete an existing `Weekly/`; copy anything still worth
   keeping into `Notes/` or `Projects/` yourself, at your own pace, and
   whatever you leave stays where it is.
5. **Upgrade the CLI too.**

   ```bash
   uv tool upgrade cortex-vec    # or: pip install -U cortex-vec
   ```

   `cortex-vec` 0.14.0 is the version this plugin release ships against. 0.8.0
   is what carried the Weekly removal into the CLI — `--type weekly` is gone
   from `search --help` and `Weekly/` is no longer classified as a content
   type — 0.9.0 adds the cosine backfill and the retrieval-filter fixes
   that 2.1.0's dedup and scoped search depend on, 0.10.0 adds the quiet
   stderr and classified exit codes the 2.2.0 query skill reads, 0.11.0
   adds the `raw-map --find` paging the 2.3.0 distill skill uses, 0.12.0
   adds the [`models`](#models) block 2.4.0 documents, and 0.13.0 adds the
   `http` embedding type and the `models.rerank` endpoint type 2.5.0
   documents, and 0.14.0 adds the time-phrase parsing and `--since` /
   `--until` the 2.6.0 query skill uses. Older CLIs keep working, but a scoped search on one still
   leaks out-of-scope pages and a keyword-only hit still reports `0.00`.
6. **Nothing else changes.** `~/.cortex/config.json`, the vector/BM25 indexes
   and caches, and the `CORTEX_*` environment variables all keep their names
   and paths. No rebuild, no re-index, no config edit.

## Website

Live docs and changelog: <https://cortexes.pages.dev> (Cloudflare Pages,
generated from `.cc-marketspec/dist/manifest.json`).
See [`site/README.md`](site/README.md) for local builds.

## Commands & Skills

### Commands

| Command | Description |
|---------|-------------|
| `/cortexes:genesis` | Initialize the vault — set path, author, rebuild the index |
| `/cortexes:evolve` | Manually save knowledge to Notes or Projects (also writes `log.md`) |
| `/cortexes:distill` | Distill Raw/ session records into Notes/Projects (map-first navigation + two-stage evaluation + pending-merge exit) |
| `/cortexes:query` | Search the vault — semantic (`cortex-vec`) with grep and BM25 fallbacks. Running it counts as an explicit request, so it searches even when the session opted out |
| `/cortexes:broadcast` | Fuse newly distilled content into related existing pages (llm-wiki-style ingest) |
| `/cortexes:takeoff` | Hand-off batons — curate temporary, non-git hand-offs for a later session to resume, one per work line (`[topic]` / `resume [topic]` / `done [topic]` subcommands) |

### Skills (auto-triggered)

| Skill | Trigger |
|-------|---------|
| cortex-evolve | "save to cortex", "note this down", "remember this" |
| cortex-distill | "distill", "clean up raw", "distill raw records" |
| cortex-broadcast | "broadcast", "merge pending-merge", "fuse this into the vault" |
| cortex-takeoff | "hand off", "takeoff", "hand off to next session", "context is running low" |
| cortex-query | "check cortex", "have I noted this before", "is this in cortex" |

### Hooks

| Hook | Event | Behavior |
|------|-------|----------|
| Session Report | SessionEnd | On session end, filters the transcript through a TOML pipeline before writing to Raw/ |
| Memory Injection | SessionStart | Interactive menu — checks vault backlog status and asks what to do next |
| Deck | hooks module (`hooks/deck.tsx`) | Draws the SessionStart menu as a band above the prompt (digits 1–9 press its buttons) and offers a takeoff hand-off once per context window at 70% use. Without the module the model shows the text menu as before |

> **Recording is automatic.** Every session over 4 KB is written to your
> vault when it ends — there is no per-session prompt. Set
> `CORTEX_SKIP_RECORD=1` to skip a session, and see
> [`PRIVACY.md`](PRIVACY.md) for exactly what is captured, what is
> excluded, and what (if anything) leaves your machine.

#### Transcript Filter (0.9.0+)

Before writing to Raw/, the SessionEnd hook runs a TOML-driven filter pipeline that
strips tool output with no knowledge value (e.g. `ls`, volume listings,
repetitive build logs) — you can write custom filters per slash command so
what lands in Raw/ actually carries signal.

## Architecture

![Cortexes architecture: the plugin, the vault, the derived index, and the two optional model APIs](docs/images/architecture.svg)

```
cortex repo
├── plugin branch (orphan)     ← the Claude Code plugin (this file lives here)
└── main branch                ← Obsidian vault data

~/.cortex/
├── config.json                ← settings produced by genesis
└── vectorstore/                ← ChromaDB semantic index (local only, not in git)
```

### Vault Structure

```
Raw/YYYY/MM/DD/                ← session dumps (complete, distilled on demand)
Notes/<category>/              ← distilled technical knowledge
Projects/<repo-name>/          ← project notes organized by repo
_index.md                      ← vault-wide summary index
log.md                         ← chronological history of evolve/distill
```

Nothing machine-checks `_index.md` for consistency (reorganizing pages is the
one path that changes the index with no skill involved). See
[`docs/index-audit.md`](docs/index-audit.md) for the audit, and for the regex
traps that let a naive check pass while reporting the wrong set.

### Data Flow

```
Every session:
  SessionStart → surfaces available memory → user decides whether to load it
  ...work happens...
  session ends → SessionEnd hook → filter → Raw/   (automatic, no prompt)

Anytime:
  /cortexes:evolve    → Notes/Projects + _index.md + log.md + vector store
  /cortexes:query     → vector search → precise file reads

Periodically:
  /cortexes:distill   → Raw → Notes/Projects (+ pending-merge → broadcast)
  /cortexes:broadcast → pending-merge → fused into existing Notes/Projects
```

### Retrieval Strategy

![Hybrid retrieval in cortex-vec: BM25, vector and graph streams fused by RRF, with optional rerank](docs/images/retrieval.svg)

**Hybrid retrieval** (0.4.0+) — BM25 + vector dual streams, fused with
Reciprocal Rank Fusion (RRF, k=60), default weights w_bm25=0.4 / w_vec=0.6:

- **BM25 stream** — exact lexical matching (function names, repo names,
  issue IDs), with jieba CJK segmentation for mixed Chinese/English queries.
  The index persists at `~/.cortex/bm25/`, kept in sync with ChromaDB by
  `rebuild`/`upsert`/`delete`.
- **Vector stream** — OpenAI `text-embedding-3-small` semantic search,
  dual-vector (document body + bilingual summary), covering cases that are
  semantically close but lexically different.
- **Degradation strategy** — without `OPENAI_API_KEY`, or offline, this
  automatically falls back to BM25-only, with no dependency on the
  skill-layer grep fallback.

Other layers:

1. **Raw search** (on demand) — only queries original session records when
   tracing history

## cortex-vec CLI

The vault's semantic indexing tool, built on ChromaDB + OpenAI
`text-embedding-3-small`, paired with `gpt-5.4-mini` to generate a bilingual
summary as a second embedding (dual-vector) to improve recall for mixed
Chinese/English queries.

```bash
cortex-vec status                          # view index status
cortex-vec rebuild                         # full index rebuild
cortex-vec search "nginx certificate"      # semantic search
cortex-vec search "oauth" --repo acme-core # filter by repo (narrows Projects/ only; Notes/ always pass)
cortex-vec search "sharing" --type project # filter by type
cortex-vec upsert Notes/Nginx/new.md       # add/update a single document
cortex-vec delete Notes/Nginx/old.md       # delete a document
```

`upsert` and `delete` take a path relative to the vault root. An absolute path
inside the vault also works and is indexed under its relative path, the same
id `rebuild` gives the note. A path outside the vault is an error.

### Time phrases in queries

A query that names a time ("2026 年 8 月 nginx", "上個月 nginx", "上週",
"3 天前", "last week") is read as a date window: the phrase is removed from
the text the streams match, each stream contributes 20 pages instead of n,
and pages alive in the window (created before its end, last touched on or
after its start) rank first, in their usual order. It is a preference rather
than a filter, so a wrong reading reorders results and never empties them;
the [recency stream](#recency-stream) is skipped for such queries. Vague
words such as 最近 or "recently" stay text, and tokens such as
`CVE-2026-42945` are never read as dates. stderr reports
`time window: <start>..<end>`.

`--since YYYY-MM-DD` / `--until YYYY-MM-DD` give the window explicitly, and
`--no-time` turns the parsing off. Page creation dates come from the BM25
index; after upgrading, run `cortex-vec rebuild --bm25-only` once.

> Measured on the author's vault: R@5 0.56 → 0.83 on six month-named
> queries; no query in the other eval sets contains a time phrase, and their
> rankings did not change.

### Hybrid Retrieval (0.4.0+)

`cortex-vec search` now defaults to BM25 + vector RRF hybrid, balancing exact
lexical matches with semantic similarity:

```bash
cortex-vec search "nginx certificate"           # hybrid (default)
cortex-vec search "nginx certificate" --no-bm25 # vector only (debug/eval)
cortex-vec search "nginx certificate" --no-vector # BM25 only (debug/eval)
cortex-vec status                               # shows both vector and BM25 entry counts
```

### Distillation navigation (1.0.0+)

`/cortexes:distill` drives these read-only commands to walk a Raw **without
ever loading the whole file into context**. A Raw is parsed once into a
gap-free, overlap-free source partition; `raw-span` is the only reader that
returns original text, and every page is hard-capped so an oversized session
distills across bounded continuations instead of overflowing context:

```bash
cortex-vec distill-queue --root <vault>/Raw --stat        # per-Raw projected sizes before a batch
cortex-vec raw-view <raw.md>                              # budget-bounded L0–L3 projection
cortex-vec distill-plan start <raw.md>                    # open a coverage/budget plan → plan_id
cortex-vec raw-map  <raw.md> --plan-id <id>               # navigation cards (kind/size/range/anchors)
cortex-vec raw-span <raw.md> --plan-id <id> --span-id <n> # exact original text, one bounded page
cortex-vec distill-plan status --plan-id <id>             # coverage + no-insight gate state
```

The per-Raw plan lives under `$XDG_CACHE_HOME/cortex/distill-plans/` with an
`active.json` pointer enforcing one active Raw at a time (atomic writes,
user-only permissions, fail-closed on corruption or identity drift).

### Raw snapshot reclaim (1.1.0+)

SessionEnd fires more than once per conversation (`/clear`, exit + `--resume`)
and re-filters the same growing transcript each time, so the earlier Raws are
strict prefixes of the latest one. The hook now removes those automatically;
this command is the manual form, and the only way to clean up a backlog
recorded before 1.1.0:

```bash
cortex-vec reclaim-superseded --root <vault>/Raw            # list the whole queue's duplicates
cortex-vec reclaim-superseded --root <vault>/Raw --apply \
  --vault <vault>                                           # remove them (staged with git rm)
```

Only files in the undistilled queue are candidates — a Raw already carrying a
`<!-- distilled: -->` marker is never touched — and a candidate must be a
prefix of its survivor, so the failure mode is "duplicate stays", never
"content lost".

### Retrieval Evaluation

```bash
# Step 1: have an LLM draft candidate queries; a human reviews and confirms
# gold paths before they can be used
cortex-vec eval propose --queries eval-data/cortex-vault-v1.jsonl

# Step 2: run all adapters, print NDJSON results, and write a markdown scorecard
cortex-vec eval run \
  --queries eval-data/cortex-vault-v1.jsonl \
  --adapters grep,vector,bm25,hybrid \
  --k 5 \
  --out docs/benchmarks/$(date +%Y-%m-%d)-cortex-vault-v1.md
```

Supported adapters: `grep` / `vector` / `bm25` / `hybrid`, and
`hybrid-recency` (hybrid with the [recency stream](#recency-stream) forced on).
Metrics: P@5 / R@5 / MRR / hit.

A query may also list `stale` pages, older pages its gold page supersedes:

```json
{"id": "c-001", "query": "nginx reload leaves a stale socket", "type": "currency", "gold": ["Projects/nginx/reload socket fix.md"], "stale": ["Projects/nginx/reload socket workaround.md"]}
```

For such queries the scorecard adds **Currency win**: the share where the
best gold page outranks every stale one in the top k (a stale page outside
the top k counts as beaten, a gold page outside it as a loss).

### Advanced Retrieval (off by default)

The enhancements below are all disabled by default and require explicit
configuration to enable. **Always measure the P@5 / R@5 / MRR lift with
`cortex-vec eval run`** before and after enabling any of them, before
deciding what's worth defaulting to on and what should be reverted.

#### Synonym expansion

Controlled by config `retrieval.synonym_weight` (`0` = off; try `0.7`). The
BM25 stream boosts documents that match a synonym by that weight, so "OAuth"
can match synonyms like "SSO / auth / authorization."

The synonym table lives at `cortex-vec/src/cortex_vec/synonyms.py`
(common Chinese/English technical terms included) and can be extended.

#### Wikilink graph-boost

Enabled via `cortex-vec search --graph` (or config `retrieval.graph: true`).
Treats "wikilink neighbors of matched results" as a **third RRF stream**
fused into the ranking — surfacing notes that are clearly linked from a hit
but don't directly match the query themselves (recovering neighbors that
vector/BM25 alone would miss).

Tunable parameters: `retrieval.graph_hops` (propagation hops),
`retrieval.w_graph` (the graph stream's weight in RRF, default `0.3`),
`retrieval.graph_top_k` (how many top hits seed the BFS).

> Uses rank-based RRF fusion (not additive boosting), so it's **neutral for
> typical queries and doesn't hurt ranking** — it only adds recall for
> "linked" queries. Measured: no difference on a 20-query general corpus
> with it on/off; R@5 0.50→0.667 on a wikilink-stress corpus.

#### LLM rerank

Enabled via `cortex-vec search --rerank` (or config `retrieval.rerank:
true`). Calls the chat model — `retrieval.rerank_model` if set, otherwise
`models.chat.model` (default `gpt-5.4-mini`) — to re-rank the top
`retrieval.rerank_window` (default 15) hybrid results, replacing pure score
ranking with LLM relevance judgment. Any failure (API error / timeout)
automatically falls back to the original RRF order without affecting search
availability, and leaves one `rerank failed … order unchanged` line on stderr.

With `models.rerank.type` set to `endpoint` (see [Models](#models)), the same
window is sent to that rerank endpoint instead, one `title — summary` text
per result, and reordered by `relevance_score`. Results the endpoint does not
score keep their original order after the scored ones. Failures are handled
the same way.

#### max-per-repo diversification

Controlled by config `retrieval.max_per_repo` (`0` = unlimited), caps how
many results from the same repo can appear in the top-k, preventing one
large repo from drowning out results from other sources.

#### Recency stream

Enabled via `cortex-vec search --recency` (or config `retrieval.recency:
true`). Every page carries a date: the latest of its frontmatter `updated`,
`created` and `date` and its last git commit (broadcast edits pages without
bumping `updated`, so the commit is the only trace of those edits). `upsert`
of a page with uncommitted changes uses today. The top n results of the other
streams are ranked newest first and fused as one more RRF stream with weight
`retrieval.w_recency` (default `0.5`).

The stream only reorders the top n: which pages make the cut never changes,
so a recent but weakly matching page cannot push a relevant older one out.
Because RRF works on ranks, it settles cases where the other streams
disagree, and cannot overturn vector and BM25 agreeing on the older page.
Keep `w_recency` above `w_vec - w_bm25` (0.2) or it settles nothing. `score`
stays the vector cosine, so the distill and broadcast thresholds are
unaffected. With rerank on as well, the `llm` rerank type sees each
candidate's date and is told to prefer the newer of two pages that cover the
same topic and disagree; the `endpoint` type scores the text alone.

Dates live in the BM25 index: run `cortex-vec rebuild --bm25-only` once after
upgrading to fill them in (free, no embedding calls). Search output carries a
`date` field per hit.

> Measured on the author's vault: currency win 0.375 → 0.625 on 8
> hand-labelled superseded-page queries and no change on the general set,
> but a query naming a past month lost its answer from rank 1 to 3, and with
> rerank on the gain disappeared into the reranker's noise. That is why it
> stays off by default.

#### Embedding context

Config `retrieval.embed_context: true`. The body vector is embedded from the
title, a context line (`[project | repo: nginx | tags: … | 2026-11]`) and
then the body, so a query that names the repo, category or month lands
nearer the page. The stored text is still title + body, so what search
displays does not change. It applies to pages indexed after you turn it on;
run `cortex-vec rebuild` for the rest.

> Measured on the author's vault: no change on the general set, and worse on
> synonym queries (R@5 0.40 → 0.10) and month-named queries (MRR 0.71 →
> 0.60). Off by default; kept for vaults where it may measure differently.

#### Full `retrieval` config example

The advanced keys under `retrieval` in `~/.cortex/config.json` and their
defaults:

```json
{
  "retrieval": {
    "synonym_weight": 0,
    "graph": false,
    "graph_hops": 1,
    "w_graph": 0.3,
    "graph_top_k": 5,
    "rerank": false,
    "rerank_window": 15,
    "max_per_repo": 0,
    "recency": false,
    "w_recency": 0.5,
    "embed_context": false
  }
}
```

`rerank_model` is left out on purpose: when it is not set, rerank uses
`models.chat.model` (see [Models](#models)). Set it only to give rerank a
different model from the one that writes summaries. It belongs to the default
`llm` rerank type: with `models.rerank.type` set to `endpoint` it is a setup
error (exit code 3), and the endpoint's model goes in `models.rerank.model`.

Using it with CLI flags:

```bash
# Enable graph-boost + rerank (one-off test)
cortex-vec search "OAuth token" --graph --rerank

# Set synonym_weight, then run eval to confirm the lift
cortex-vec eval run \
  --queries eval-data/cortex-vault-v1.jsonl \
  --adapters hybrid \
  --k 5 \
  --out docs/benchmarks/$(date +%Y-%m-%d)-synonym-0.7.md
```

## Configuration

`~/.cortex/config.json` (generated by genesis):

```json
{
  "vault_path": "/path/to/vault",
  "author": "your-name",
  "author_email": "you@example.com",
  "git": {
    "auto_commit": true,
    "auto_push": false,
    "commit_trailer": ""
  }
}
```

`git.commit_trailer` (optional, defaults to `""`): when non-empty, distill and
evolve append it as the last line of their commit messages, for git hosting
that requires a specific trailer. Only those two commit kinds — the ones that
add new Notes / Projects pages — carry it; the SessionEnd raw commit and
broadcast commits do not.

Raw commits need no trailer, because a Raw is already cleaned at capture time
of the two things a git host rejects: line breaks are normalized to `\n`, and
credential-shaped strings (GitLab PATs, OpenAI / Anthropic keys, AWS keys, JWTs,
session cookies, curl and Authorization header credentials, passwords in URLs,
a value with a digit typed right after `password` / `密碼`, `*_TOKEN=`
environment values) are replaced with `REDACTED` placeholders. The
audit comment at the top of each Raw records `redactions=N`.

A failing `auto_push` is no longer silent: the remote's error is appended to
`~/.cortex/push-failures.log`, and the next session's opening status line
reports how many commits are still unpushed.

### Models

By default every model call goes to OpenAI: `text-embedding-3-small` for
embeddings, and `gpt-5.4-mini` for summaries, `eval propose` and LLM rerank.
The optional `models` block in `~/.cortex/config.json` points any of its three
roles (embedding, chat and rerank) at another endpoint. Every key can be left
out; these are the defaults:

```json
{
  "models": {
    "embedding": {
      "type": "openai",
      "model": "text-embedding-3-small",
      "base_url": null,
      "api_key_env": "OPENAI_API_KEY"
    },
    "chat": {
      "type": "openai",
      "model": "gpt-5.4-mini",
      "base_url": null,
      "api_key_env": "OPENAI_API_KEY",
      "api_version": null
    },
    "rerank": {
      "type": "llm"
    }
  }
}
```

| Role | `type` | Talks to | Notes |
|------|--------|----------|-------|
| `embedding` | `openai` | Any OpenAI-compatible `/embeddings` endpoint | |
| `embedding` | `http` | An endpoint that takes `POST {base_url}/embeddings` with a bearer key | For gateways that do not answer in the OpenAI shape. The reply may be the OpenAI `data` list, `{"embedding": [[…]]}` or `{"embeddings": [[…]]}`. Needs a URL: `base_url`, or else `OPENAI_BASE_URL` |
| `chat` | `openai` | An OpenAI-compatible chat completions endpoint | The model must accept the chat parameters below |
| `chat` | `azure` | Azure OpenAI | `model` is the deployment name; `base_url` and `api_version` are required. The deployment must accept the chat parameters below |
| `rerank` | `llm` | The `chat` role's endpoint and client | The model is `retrieval.rerank_model`, or else `models.chat.model`. Takes no other field |
| `rerank` | `endpoint` | An endpoint that takes `POST {base_url}/rerank` with a bearer key | The body is `{"query": …, "documents": […]}`, plus `model` only when it is set. The reply is a list of `index` / `relevance_score` items under `results` or `data`; it may score only some of the documents, but a reply that scores none of them is a failure. Needs a URL: `base_url`, or else `OPENAI_BASE_URL`. `model` is unset by default; `api_key_env` defaults to `OPENAI_API_KEY` |

- **`base_url`** — when omitted, the OpenAI SDK's default applies, including
  the `OPENAI_BASE_URL` environment variable. The `http` embedding type and
  the `endpoint` rerank type call the endpoint themselves, so each must have
  a URL: the `base_url` in the block, or else
  `OPENAI_BASE_URL`, and it must be an `http://` or `https://` URL with a
  host. With neither, or with a value that is not such a URL, it is a setup
  error: every command that reads `models` exits with code 3, `search`,
  `status` and `delete` included, instead of falling back to BM25 (for the
  `endpoint` rerank type, even when rerank is off). So when the
  block leaves `base_url` out, every command needs `OPENAI_BASE_URL` in its
  environment. A `base_url` in the block wins over the environment variable,
  so leave it out if you want to send a single command to another gateway
  with `OPENAI_BASE_URL=… cortex-vec …`.
- **`api_key_env`** — the *name* of the environment variable that holds the
  key: uppercase letters, digits and underscores. The key itself never goes
  into `config.json`.
- **`max_input_tokens`** (`embedding` only, a positive integer) — the longest
  text, in estimated tokens, sent to the embedding model. A longer page is
  cut to it before it is embedded; the stored text and the BM25 index still
  cover the whole page. The default, 7000, leaves a margin under
  `text-embedding-3-small`'s 8191. Set it lower for a model with a smaller
  input, e.g. `480` for a 512-token model, or higher for one with a larger
  input, e.g. `30000` for a 32k model, which would otherwise embed only the
  start of long pages. A run that cuts a page says so once on stderr. The estimate counts a CJK
  character as 1.5 tokens and other text as a third of a token per
  character, with no tokenizer, so keep a margin below the model's real limit.
- **`retrieval.rerank_model`** belongs to the `llm` rerank type. With
  `models.rerank.type` set to `endpoint` it is a setup error (exit code 3);
  the endpoint's model goes in `models.rerank.model`.
- **Chat parameters** — every chat call (summaries, `eval propose`, LLM
  rerank) sends `max_completion_tokens` and `reasoning_effort: "none"`, which
  suit the default `gpt-5.4-mini`. They are not configurable. A model or
  endpoint that rejects either one fails every chat call: summaries fall back
  to title + tags with a warning on stderr, and rerank keeps the original
  order.
- **Mistakes fail fast** — when the `models` block is wrong (an unknown role,
  type or field, or a missing required field), `search`, `upsert`, `rebuild`,
  `status`, `delete` and `eval` exit with code 3 and name the field.
  `rebuild --bm25-only` does not read `models`.

Example — embeddings through an OpenAI-compatible gateway, summaries on Azure
OpenAI:

```json
{
  "models": {
    "embedding": {
      "type": "openai",
      "model": "my-embedding-model",
      "base_url": "https://llm.example.com/v1",
      "api_key_env": "MY_GATEWAY_KEY"
    },
    "chat": {
      "type": "azure",
      "model": "my-chat-deployment",
      "base_url": "https://YOUR-RESOURCE.openai.azure.com",
      "api_version": "2024-06-01",
      "api_key_env": "AZURE_OPENAI_API_KEY"
    }
  }
}
```

Example — embeddings from a gateway that does not answer in the OpenAI shape:

```json
{
  "models": {
    "embedding": {
      "type": "http",
      "model": "my-embedding-model",
      "base_url": "https://llm.example.com/v1",
      "api_key_env": "MY_GATEWAY_KEY"
    }
  }
}
```

The request is `POST https://llm.example.com/v1/embeddings` with the header
`Authorization: Bearer <key>` and the body
`{"model": "my-embedding-model", "input": ["…"]}`. It gives up after 10
seconds without a connection or 60 seconds without a reply, is not retried,
and redirects are not followed. The key comes from the variable named by
`api_key_env`; without `api_key_env`, the key sent to this endpoint is
`OPENAI_API_KEY`. A query string in `base_url` is kept after the path:
`https://llm.example.com/v1?code=…` sends
`POST https://llm.example.com/v1/embeddings?code=…`. Error messages give the
HTTP status and, for a reply that cannot be read, its top-level field names,
but never the reply body or the query, since an endpoint may echo the key
back. To see the endpoint's own explanation, call it with `curl`.

Example — rerank through a gateway's `/rerank` endpoint:

```json
{
  "models": {
    "rerank": {
      "type": "endpoint",
      "base_url": "https://llm.example.com/v1",
      "api_key_env": "MY_GATEWAY_KEY"
    }
  }
}
```

This only picks how results are reranked; rerank itself is still turned on
with `--rerank` or `retrieval.rerank`. The request is
`POST https://llm.example.com/v1/rerank` and goes through the same code as
the `http` embedding type: the same timeouts, no retry, no redirects, and the
same rules for the key, a query in `base_url` and error messages. Leave
`model` out if the endpoint does not take one.

**Changing the embedding model needs a rebuild.** Vectors from different
models cannot be compared, so the index records the `type` and `model` it was
built with (an index built before this setting existed counts as `openai` +
`text-embedding-3-small`). When `models.embedding` no longer matches, `upsert`
stops and says how to fix it, `search` falls back to BM25-only with a note,
and `status` shows a warning. `cortex-vec rebuild` re-embeds the vault with
the current setting. It deletes the existing vectors first, then embeds one
note at a time. If it stops along the way, for example because the new
endpoint fails, the vector index keeps only the notes embedded before that
(none, if it stopped before the first note) until a `rebuild` succeeds. In the
meantime `search` finds the other notes through BM25 alone. The BM25 index is
rewritten only after the embedding finishes, so a failed rebuild leaves it as
it was.
Switching `type` between `openai` and `http` counts as a change too, even
when the model name stays the same. Changing only `base_url` or `api_key_env`
needs no rebuild.

### Environment Variables

| Variable | Required | Description |
|----------|:--------:|-------------|
| `OPENAI_API_KEY` | No* | Default API key for embeddings, summaries and rerank; `models.*.api_key_env` can name a different variable. Required for `rebuild`/`upsert`/vector search; `search` automatically falls back to BM25-only without it |
| `OPENAI_BASE_URL` | No | Read by the OpenAI SDK when `models.*.base_url` is not set; points the default `openai` type at an OpenAI-compatible endpoint. The `http` embedding type reads it too when `models.embedding.base_url` is not set, and so does the `endpoint` rerank type when `models.rerank.base_url` is not set |
| `CORTEX_VAULT_PATH` | No | Read only by `session-start-inject.sh` and the `takeoff.sh` helper. It is **not** a general vault switch: `cortex-vec`, the SessionEnd recorder, and the evolve/distill/broadcast skills all resolve the vault from `config.json`, and the BM25/vector indexes live at a fixed `~/.cortex/` path either way — so pointing it at a second vault would split reads from writes across one shared index. A real multi-vault design is deferred; see [#20](https://github.com/XBlueSky/cortexes/pull/20) |
| `CORTEX_SKIP_RECORD` | No | When set (e.g. `=1`), the SessionEnd hook skips recording this session into Raw/ — for launcher/probe sessions that carry no distill-worthy content |
| `CORTEX_NO_CLASSIFIER` | No | When set to `1`, the transcript filter never calls the LLM classifier; oversized blocks are kept verbatim instead. Disables **only** the filter's nested classifier calls — it does not affect normal Claude Code session processing, including SessionStart metadata and vault content loaded by commands and skills |
| `CORTEX_FORCE_RECORD` | No | When set (e.g. `=1`), records a headless session that the `sdk-cli` entrypoint guard would otherwise drop — for schedulers whose `claude -p` runs are real work |
| `CORTEX_FILTER_TIMEOUT` | No | Seconds the SessionEnd hook waits for the transcript filter before giving up (default `600`). A non-numeric value falls back to the default rather than stubbing every session |

## Dependencies

| Package | Purpose |
|---------|---------|
| [ChromaDB](https://www.trychroma.com/) | Semantic vector index |
| [OpenAI](https://platform.openai.com/) | text-embedding-3-small embedding model |
| [python-frontmatter](https://python-frontmatter.readthedocs.io/) | YAML frontmatter parsing |
| pysqlite3-binary | SQLite 3.35+ compatibility (needed when the system SQLite is too old) |

Install:

```bash
uv tool install cortex-vec
```

## Privacy

Cortexes is local-first: your vault is Markdown on your own disk, the index
is local, and the authors receive nothing — there is no server, no account,
and no telemetry.

That is not the same as "nothing leaves your machine". Cortexes is a Claude
Code plugin, so the vault pages a query, distill, broadcast, or takeoff
resume reads become part of the active session and are processed by
Anthropic under your own account — ordinary Claude Code processing, not a
Cortexes channel. The SessionStart hook additionally puts the repo name, the
vault path, and your `Notes/`/`Projects/` topic names into that context
before the menu appears; page contents are not injected there, but may be
loaded later once you pick a menu option, run a command, or make a request
that matches a `using-cortex` signal.

Three flows are initiated by the plugin's own code, all under your control:
the transcript filter sends oversized blocks (>12 KB, capped at 5 per
session) to Anthropic through your own Claude Code to classify them for
compression — `CORTEX_NO_CLASSIFIER=1` disables it, and stops only those
nested calls, not normal session processing; semantic indexing sends vault
page content to OpenAI (or the endpoint you set in [`models`](#models)) for
embeddings, only if you set `OPENAI_API_KEY` (or the variable
`models.embedding.api_key_env` names), and without it retrieval runs on the
local BM25 index; and `git push` to a remote you configured, only if you turn
it on (off by default).

[`PRIVACY.md`](PRIVACY.md) documents every data flow in full: what a session
record contains, what is stripped before writing, where files live, git
commit and push behaviour, how to turn each feature off, and how to delete
your data.

## Project Structure

```
commands/       Slash commands (/cortexes:*)
skills/         Self-triggering skills
hooks/          SessionStart/SessionEnd lifecycle hooks
cortex-vec/     Python semantic indexing CLI
site/           Static site generator for cortexes.pages.dev
docs/           Design specs, plans, and benchmark reports
scripts/        Dev tooling (e.g. run-checks.sh)
tests/          Plugin-level tests
```

## Contributing

Contributions are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md) for dev
setup, tests, and the PR process. Please also read the
[Code of Conduct](CODE_OF_CONDUCT.md). Security issues should be reported
privately — see [SECURITY.md](SECURITY.md).

## Changelog

See [CHANGELOG.md](CHANGELOG.md) for version history.

## License

Licensed under the [Apache License 2.0](LICENSE) — see `LICENSE` for the
full text.
Copyright 2026 XBlueSky (see [NOTICE](NOTICE)).
