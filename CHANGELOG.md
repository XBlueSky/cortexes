# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [2.6.0] - 2026-12-17

### Added
- **`cortex-vec` 0.14.0 reads time phrases in search queries.** A query that names a
  time ("2026 年 8 月 nginx", "上個月", "上週", "3 天前", "last week") is read as
  a date window: the phrase is removed from the text the streams match, and
  pages alive in the window rank first. It is a preference, not a filter.
  `--since` / `--until` set a window explicitly and `--no-time` turns the
  parsing off. Run `cortex-vec rebuild --bm25-only` once after upgrading to
  index page creation dates.
- **Opt-in recency stream and embedding context.** Every page carries a date
  (the latest of its frontmatter `updated` / `created` / `date` and its last
  git commit), stored in both indexes and printed per hit.
  `retrieval.recency` (or `--recency`) fuses one more RRF stream that ranks
  the top n by date, weight `retrieval.w_recency` (0.5); with rerank on, the
  `llm` rerank type sees each candidate's date. `retrieval.embed_context`
  embeds the body with its type, repo, tags and month. Both are off by
  default. Run `cortex-vec rebuild --bm25-only` once to fill in dates.
- `cortex-vec eval` queries may list `stale` pages, the scorecard adds a
  Currency win metric, and a `hybrid-recency` adapter runs hybrid with the
  recency stream on.
- `models.embedding.max_input_tokens` caps the text sent to the embedding
  model (see Fixed below).
- **Broadcast triages each page first** — `restates`, `extends` or
  `contradicts`, with one line of evidence the user can override. A Raw that
  only restates a page is cited in the page's `sources:` frontmatter and the
  body is left alone. When a contradiction is resolved in the Raw's favour,
  the old claim stays inline as dated history instead of being deleted.

### Changed
- Generated summaries are cached in `~/.cortex/summary-cache.json`, keyed on
  the `models.chat` type and model and the summarised text, so
  `cortex-vec rebuild` only pays for pages that changed.
- The site's build tooling (`package.json`, `package-lock.json`) moved from
  the repository root to `site/`. The root is the plugin folder, and Claude
  Code installs the packages in a lockfile there when someone installs the
  plugin, so every install pulled in cc-marketspec's dependencies. The
  Cloudflare Pages build command is now
  `npm ci --prefix site && site/node_modules/.bin/cc-marketspec && node site/build.mjs`.
- `plugin.json` sets `icon`, `documentationUrl`, `supportUrl` and
  `privacyPolicyUrl` for the Claude plugin directory listing.
- The READMEs show bundled images with Markdown image syntax and open with a
  table of what runs on your machine and what leaves it.

### Fixed
- A page longer than the embedding model's input (8191 tokens for
  `text-embedding-3-small`) no longer fails `cortex-vec rebuild` or `upsert`:
  its embedding input is cut to an estimated 7000 tokens, or to
  `models.embedding.max_input_tokens` when set (raise it for a model with a
  larger input). The stored text and the BM25 index still cover the whole
  page, and a run that cuts a page says so once on stderr.
- The READMEs said the background `cortex-vec` reinstall needs no network.
  pip builds the bundled copy in an isolated environment and fetches the
  `setuptools` build backend from the package index when it is not cached.

## [2.5.0] - 2026-11-26

### Added
- **`cortex-vec` 0.13.0 adds an `http` embedding type and a rerank endpoint.**
  `models.embedding` also accepts `type: "http"`, for embedding endpoints
  that do not answer in the OpenAI shape. It sends `POST {base_url}/embeddings`
  with a bearer key and reads the OpenAI `data` list, `{"embedding": [[…]]}`
  or `{"embeddings": [[…]]}`. `base_url` falls back to `OPENAI_BASE_URL`.
  Switching between `openai` and `http` needs `cortex-vec rebuild`.
- `httpx` is now a declared dependency of `cortex-vec`. `chromadb` already
  installs it.
- `models.rerank` picks the reranker. `type: "llm"` (the default) is the
  existing chat-model rerank. `type: "endpoint"` sends the rerank window to
  `POST {base_url}/rerank` with a bearer key and reads `index` and
  `relevance_score` from a `results` or `data` list; `model` is sent only when
  set, and `base_url` falls back to `OPENAI_BASE_URL`. `retrieval.rerank_model`
  applies to the `llm` type only.

### Fixed
- `cortex-vec upsert` given an absolute path, or one with `./` or `..` steps,
  indexed the note under that path as written instead of the vault-relative
  id `rebuild` uses, so the note could show up twice in search. `upsert` and
  `delete` now use the vault-relative path, and a path outside the vault is an
  error (exit code 2). The next `upsert` or `delete` of an affected note also
  removes what the absolute path left behind.

## [2.4.0] - 2026-11-25

### Added
- **`cortex-vec` 0.12.0 takes configurable model providers.** A `models`
  block in `~/.cortex/config.json` points the embedding and chat
  models at your own endpoint. Two roles: `embedding` (type `openai`, any
  OpenAI-compatible `/embeddings` endpoint) and `chat` (type `openai` or
  `azure`), each with `model`, `base_url` and `api_key_env`. Without the
  block nothing changes: the same models, the same `OPENAI_API_KEY`, no
  rebuild.
- The index records which embedding model built it. When `models.embedding`
  no longer matches, `upsert` stops and says how to fix it, `search` falls
  back to BM25-only with a note, and `status` shows a warning; `cortex-vec
  rebuild` re-embeds with the current setting.
- `cortex-vec status --json` reports `embedding_provider` and
  `summary_provider`.

### Changed
- `retrieval.rerank_model` now defaults to unset and follows
  `models.chat.model`. With default settings rerank uses the same model as
  before.
- `cortex-vec delete` no longer needs an API key, and removes the note from
  the BM25 index even when there is no vector index.
- Model failures are no longer silent: a failed summary prints one warning
  per run before falling back to title + tags, a failed rerank leaves a
  `rerank failed … order unchanged` note, and chroma's "embedding function
  conflict" error is reported as an index mismatch with the fix instead of
  a traceback.

## [2.3.1] - 2026-11-23

### Fixed
- The password-in-URL redaction now uses the same character classes as a
  git host's secret-check that excludes only a newline. A URL whose
  scheme, user, password and host are quoted pieces joined in code matches
  the host rule across the spaces between them; it used to slip past the
  plugin rule into Raw/, and the host then declined every push until the
  commit was rewritten by hand.
- The transcript classifier no longer boots the whole Claude Code setup.
  Its `claude -p` call started every configured MCP server and ran every
  plugin's hooks just to get a one-word answer; with a typical setup that
  took ~28s, past the 20s timeout, and each killed call left its
  `npm exec <mcp>` wrappers orphaned under init until memory ran out. The
  call now runs with no MCP servers, tools, skills or hooks and answers
  in ~8s.

## [2.3.0] - 2026-11-20

### Added
- **A `pip`-installed `cortex-vec` follows the plugin.** `/plugin update`
  used to leave the CLI behind. At startup `hooks/scripts/cvec_sync.py`
  compares the installed package with the copy the plugin ships, by content
  hash, and reinstalls that copy in the background with no network. The
  menu says "updating", then "updated" once; a failed reinstall warns in
  every session with the log path and the command to run until it is
  fixed. `uv tool` and editable installs are left alone. The check runs
  under a 5 s cap (`timeout`, or Homebrew's `gtimeout` on macOS) and is
  skipped without either. State lives in `~/.cortex/cvec-sync/`.
- **`cortex-vec` 0.11.0 pages `raw-map --find`.** Past 50 hits the result
  now reports `find_total` and `find_truncated`, and `--find-after
  <span-id>` resumes after the last hit shown; the distill skill pages until
  the result is no longer truncated.
- **Passwords typed in prose are redacted.** A value right after
  `password` / `passwd` / `密碼` / `密码` (optionally followed by `:`, `=`,
  `is`, `是`, `為`) is replaced with `REDACTED` when it is 4+ characters and
  contains a digit. The digit keeps prose ("the password field") and code
  (`get_password()`) untouched.
- **Diagrams in the README**: the session loop, the plugin / vault /
  derived-index layers, and cortex-vec's hybrid retrieval.

### Changed
- **The unpushed-commit line needs a failed push.** Being ahead of the
  remote is not by itself a failure: the vault is shared, and a distill in
  another session commits for hours before anything pushes. The line now
  shows only when `push-failures.log` holds a failure of this vault no older
  than the oldest unpushed commit. The menu opens with a status block only
  when there is something to report.

### Fixed
- **`auto_push` pushes again.** genesis writes the flag under `git`, but
  distill and evolve read a top-level key that is always null, so they never
  pushed, and broadcast had no push step. All three now read
  `.git.auto_push`.
- The failure timestamp in `push-failures.log` parses on macOS (BSD
  `date -j -f`) as well as with GNU `date -d`.
- The deck tests pass on newer Claude Code engines, which resolve a mount
  that draws nothing with an empty tree instead of rejecting it.
- PRIVACY lists the per-session deck files (`$CLAUDE_PLUGIN_ROOT/.deck/`)
  and `~/.cortex/cvec-sync/`.

## [2.2.0] - 2026-10-21

### Added
- **The SessionStart menu is a band above the prompt** (`hooks/deck.tsx`, a
  hooks module beside the command hooks). `session-start-inject.sh` fences
  its menu in `<!-- cortex:menu -->` sentinels and writes a JSON deck on the
  block's first line: the unpushed-commit warning, if any, and every
  button's whole prompt. The module cuts the block from the `hook-context`
  row on `session.append`, so the first reply is no longer the menu, and
  draws the deck; a button sends its prompt as the user and the band folds
  on any submitted prompt. Its buttons carry digits 1-9, so a bare digit in
  the empty prompt presses one, and each baton's button shows the baton's
  summary. Once per context window, at 70% use, a toast and a [建立交接]
  button offer a takeoff hand-off; that band outlives prompts, so it
  carries no digit. On a Team or Enterprise account, where Claude Code
  seats a policy plugin and `session.append` passes over the plugins a
  person installs, the script also writes each session's deck to
  `$CLAUDE_PLUGIN_ROOT/.deck/<session_id>.json`, which the module polls once
  a second; `session-end-record.sh` removes it when the session ends, and
  files a crashed session left go after a day. Each deck carries a stamp,
  so one seen through both channels is taken once. Without the module, or
  when it fails or cannot read the deck, the model shows the text menu as
  before. `scripts/run-checks.sh` now also runs `claude plugin validate`
  and `claude plugin test` (a SKIP line without `claude` on PATH).

### Changed
- **`cortex-vec` 0.10.0 speaks a contract agents can act on.** It is quiet
  by default: jieba's `pkg_resources` warning and dictionary-loading log no
  longer reach stderr. stdout carries only data; stderr names what the data
  cannot show — an empty search (`0 results (repo=…)`) or queue, and a
  degraded stream (`results are BM25-only` when `OPENAI_API_KEY` is unset
  or the vector stream fails, `vector-only` when BM25 fails). Exit codes
  are classified, each failure one stderr line with its fix: 2 for a caller
  error, 3 for an environment that is not set up (missing config, invalid
  `vault_path`, missing API key, no index). `search` without a BM25 index
  now exits 3 instead of printing nothing, and `delete` of an unindexed
  path succeeds. `status`, `upsert`, `delete` and `rebuild` take `--json`;
  `distill-queue --json` no longer needs `--stat`. The raw-map / raw-span
  JSON envelope is unchanged. The query skill tells the user when recall is
  degraded and stops on exit 3.

### Fixed
- **The SessionEnd raw commit committed whatever the shared vault index
  held**, not just the Raw it had staged. A distill that had staged a new
  page and paused for the user's ok lost it to the next session's `raw:`
  commit — and since raw commits carry no `git.commit_trailer`, a hosting
  secrets hook could then reject that push (and every push behind it) over
  a page it should never have seen. The commit is now `git commit --
  <paths>`: the Raw just written plus the snapshots reclaim `git rm`ed;
  another session's staged files stay staged for that session. Two
  end-to-end tests drive the hook against a vault holding a foreign staged
  page, and against a second SessionEnd on a grown transcript whose reclaim
  deletion must ride along.
- **Standalone broadcast read the whole Raw** — a full session transcript —
  to pick one search passage: about 171K characters on a 3,805-line Raw.
  Step 4 now reads only the marker, the frontmatter (for `repo:`) and the
  insight passages, paged through a distill plan the way cortex-distill
  Step 2 does, and Step 8 finds more with `raw-map --find` when a page
  needs them; the same run reads about 9.9K. Broadcast never seals or
  completes that plan and clears it on finish, `quit` and `abort`.
- **For outcome `new`, broadcast offered the Raw's own distill targets as
  candidates** — they rank first, so the menu proposed merging the insight
  back into the pages it came from. Step 5 drops every hit whose id equals
  a marker target (split after each `.md`, not at commas) and asks for that
  many extra results so the menu still fills to `target_top_n`.

## [2.1.0] - 2026-09-22

Ported from the upstream `cortex` line (1.4.0 – 1.8.1), minus everything
coupled to internal-only tooling. Fixture and comment references to internal
hosts, repos and issue keys were replaced with public placeholders before
anything landed here.

### Added
- **Credential-shaped strings are redacted at capture time.** The transcript
  filter now replaces GitLab personal-access and OAuth tokens, AWS access-key
  ids, OpenAI and Anthropic API keys, GitLab session cookies, JWTs, `curl -u`
  credentials, `Authorization` / `PRIVATE-TOKEN` header values, passwords
  embedded in URLs and `*_TOKEN=` environment values with `REDACTED`
  placeholders before a Raw is written, and counts them as `redactions=N` in
  the audit comment. Placeholders are chosen so they match neither the rule
  that produced them nor a git host's equivalent secret-check rule. This is
  shape matching, not a secrets scanner — `PRIVACY.md` §1 says so in both
  directions.
- **`cortex-vec raw-map --find-only`.** With `--find`, emits only
  `find_matches` — no cards, no map progress, `next_cursor` null — so locating
  a span costs one ~600-char envelope instead of a ~12K page. Without `--find`
  it fails with `FIND_ONLY_REQUIRES_FIND`. `cortex-distill` Step 2 documents
  the find-first play this enables on Raws too large to page.
- **Auto-push failures are visible.** A rejected push appends the remote's
  message to `~/.cortex/push-failures.log`, and the next session's opening
  menu reports how many commits are still unpushed. Previously
  `git push 2>/dev/null || true` hid it until someone ran `git status`.
- **Filter crashes are diagnosable.** Filter stderr lands in
  `~/.cortex/filter-failures.log` (mode `0600`, passed through the same
  redaction pass as the Raw body), the Raw is assembled in a temp file and
  moved into place only after the filter's exit status is known, and a
  `CORTEX_FILTER_TIMEOUT` bound guards against a hang. Raw frontmatter gains
  a `transcript:` field.
- **`git.commit_trailer` config key.** When non-empty, the distill and evolve
  skills append it as the last line of their commit messages, for git hosting
  that requires a specific trailer. Raw and broadcast commits never carry it.
- **`CORTEX_FORCE_RECORD`.** Records a headless session that the new
  `sdk-cli` entrypoint guard would otherwise drop.

### Fixed
- **Every hit now carries a real cosine.** A page that entered through the
  BM25 or wikilink stream used to report `0.00`, indistinguishable from "no
  overlap" to the absolute-threshold consumers (distill and broadcast dedup) —
  which is how a near-duplicate could be waved through as `new`.
  `store.cosine_for` backfills it in one scoped query, budgeted by the entry
  count the collection reports rather than a per-document guess.
  `cortex-query`'s score bands were rewritten to match: a sub-0.60 score is
  now a measured low overlap, while `0.0` stays documented as ambiguous
  because the backfill needs a live vector stream.
- **Filters are honoured by all three retrieval streams.** `_build_where`
  emits a nested `$or`, which the BM25 matcher never evaluated, so
  `--repo` / `--type` / `--category` stopped filtering that stream entirely;
  the wikilink graph stream was never handed the clause at all. Both now read
  the same query language, a clause the matcher cannot evaluate raises instead
  of passing everything, and graph neighbours order deterministically.
- **`reclaim-superseded` keeps cross-repo prefix Raws.** A session whose cwd
  changes produces two Raws with different `repo:` labels from one transcript;
  deleting the prefix erased that repo's only record. Such a pair is now
  refused and reported.
- **The distilled marker strips as a block.** Two anchoring branches
  disagreed about the blank separator line, so a turnless Raw was left with
  stray whitespace, its `source_sha256` changed, and `complete_plan` rejected
  it as `RAW_CHANGED` forever. A rejection now also attributes itself to the
  stripping rule that reproduces the recorded hash, instead of blaming an
  edit that never happened.
- **The recording pipeline fails open.** A filter that raises costs one tool
  result, not the conversation: unreadable bytes, torn reads, unparseable
  lines, unrenderable records, whole-body transforms and lone surrogates each
  degrade and are counted in the audit comment. `redact_secrets` was made
  linear (128 KB: 17s → 0.04s) with a 300k-case differential confirming
  unchanged semantics. Adds `--until <ISO8601>` for rendering a transcript as
  of a past instant.
- **Headless sessions are no longer recorded by default.** A `claude -p`
  probe clears the 4 KB size gate on system prompt alone; one batch harness
  filed 155 junk Raws. Gated on the `sdk-cli` entrypoint, fail-open on an
  absent or unreadable one.
- **Line breaks in a captured Raw are normalized to `\n`,** so text-mode
  readers and git agree on line counts.

### Changed
- `--repo` semantics are stated identically in `cortex-query`,
  `cortex-distill`, `cortex-broadcast` and both READMEs: it narrows the
  `Projects/` partition only, cross-repo `Notes/` always appear, and a page
  listing several repos passes a filter naming any of them.
- `cortex-distill` Step 1 documents backlog hygiene — run the pairwise
  `reclaim-superseded` first, then treat `raw_bytes` collisions as a triage
  hint, never a deletion list.
- `scripts/` is under the ruff gate.
- `cortex-vec` 0.8.0 → 0.9.0.

## [2.0.0] - 2026-09-01

### Added
- **`/cortexes:query` is a real command.** The docs, the marketplace entry
  and the landing page had listed a `query` command for releases, but
  `commands/` never contained one — the only way in was the skill's natural
  language triggers. `commands/query.md` now delegates to `cortex-query`,
  takes `$ARGUMENTS` as the query verbatim, and asks what to search for when
  invoked bare. Running it counts as an explicit request, so it searches even
  in a session that opted out of the vault. A new `site/tests/commands.test.mjs`
  fails if the marketplace entry ever again documents a command with no file
  behind it. The command is **user-invoked only** — it sets
  `disable-model-invocation: true`, so Claude never fires it on its own and
  running it is unambiguously the user's request.
- `tests/test_query_command_smoke.py` — a runtime smoke test that drives the
  real CLI. It runs `claude -p "/cortexes:query <sentinel>"` with
  `--plugin-dir` and asserts the command resolves, reaches
  `cortexes:cortex-query`, and follows the skill's documented no-vault path;
  and that `/cortex:query` returns `Unknown command`. File-existence and
  `plugin details` inventory checks proved the file shipped; this proves it
  resolves and delegates.
  It is hermetic by construction: nothing under `$HOME` is created or
  removed, a stub `cortex-vec` sits first on `PATH` so no installed build can
  run and no real `~/.cortex` index can be read, and every `CORTEX_*` variable
  plus `OPENAI_API_KEY` is dropped from the subprocess environment. It does
  not assert on retrieved content — the skill resolves the vault from
  `~/.cortex/config.json` and cannot be redirected without writing under
  `$HOME` — and it **skips** outright when a real `~/.cortex/config.json`
  exists, rather than searching someone's own vault. Retrieval behaviour is
  covered by the `cortex-vec` unit suite. Opt-in via `CORTEX_RUNTIME_SMOKE=1`
  (it needs an authenticated CLI and spends tokens, which CI has neither).

### Changed
- **The Claude Code plugin identity is now `cortexes`.** `plugin.json` and
  the marketplace entry in `.claude-plugin/marketplace.json` move from
  `cortex` / `Cortex` to `cortexes` / `Cortexes`, and the version jumps to
  2.0.0. The plugin has always lived in the `cortexes` repository and
  shipped its docs at `cortexes.pages.dev`; the manifest was the last
  place still carrying the singular name. Keeping both spellings in play
  also risked a slug collision in the public plugin directory, where
  `cortex` is a generic enough name to be claimed by something unrelated.
  One name everywhere removes both problems.
- **Slash commands moved from `/cortex:*` to `/cortexes:*`.** Claude Code
  derives the command namespace from the plugin name, so this follows
  directly from the rename and is the one change visible in daily use:
  `/cortex:genesis` → `/cortexes:genesis`, `/cortex:evolve` →
  `/cortexes:evolve`, `/cortex:distill` → `/cortexes:distill`,
  `/cortex:broadcast` → `/cortexes:broadcast`, `/cortex:takeoff` →
  `/cortexes:takeoff`.
  Every reference was updated with them: both READMEs, the command and
  skill files, `docs/`, the cc-marketspec entry (renamed to
  `.cc-marketspec/entries/plugin-cortexes.yaml` to match the plugin id it
  is keyed by), the site templates and their tests, the `cortex-vec`
  README, the CLI's "config not found" error, the takeoff hook script,
  and the bug-report issue template. Muscle memory is the only migration
  cost — typing `/cortex:` no longer resolves.
- The marketplace manifest gained a `renames` mapping (`cortex` →
  `cortexes`), the schema's supported way to tell Claude Code that an
  installed plugin has a new name, so existing installs follow the rename
  instead of looking like a removed plugin plus an unrelated new one. The
  **top-level marketplace name stays `cortex`** on purpose: it is the
  identifier under which people have already run `/plugin marketplace add
  https://github.com/XBlueSky/cortexes.git#plugin`, and changing it would
  orphan those registrations for no benefit.
- Site page titles, the footer line, and the marketplace overlay's intro
  now say Cortexes rather than Cortex.
- The meta-session detector (`hooks/scripts/meta_session.py`) — which keeps
  distill/broadcast/genesis runs from re-entering their own distill queue —
  matched skill ids under the `cortex:` namespace. Claude Code derives the
  skill namespace from the plugin name too, so the rename would have
  silently switched the detector off and let every maintenance run leave a
  self-referential Raw behind. It now matches `cortexes:` and keeps
  `cortex:` alongside it, so transcripts written before 2.0.0 are still
  recognised.
- **Retrieval triggers now match the narrow `using-cortex` policy.** 1.3.2
  narrowed `using-cortex` to four concrete signals, but the two places that
  actually drive retrieval still carried the old "search on speculation"
  wording, which overrode it in practice:
  - `cortex-query`'s description told Claude to fire PROACTIVELY before any
    non-trivial question about ongoing projects, internal tooling, plugin
    development or infrastructure — i.e. on topic resemblance rather than on
    a signal. It now runs only on an explicit request (including
    `/cortexes:query`) or when `using-cortex` routes a request to it, and
    says outright that difficulty is not a signal.
  - The SessionStart hook injected a rule block asserting proactive search
    applied "無論使用者是否選 1-4", told Claude to assume prior context exists
    for any ongoing project or internal tool, argued that "寧可多查一次", and
    ended by restating that option 4 did not stop it. All of that is gone,
    replaced by the same four signals. Choosing option 4 — or skipping the
    menu — now suppresses proactive lookup for the rest of the session, and
    only an explicit request re-opens it. `tests/test_session_start_inject.py`
    pins the injected text against every one of those removed rules.
- The SessionStart hook's vault-topic block is labelled for what it is:
  topic *names*, so a later request can be matched against signal 3. It never
  loaded note contents; the marketplace entry now says so too, instead of
  claiming the hook "injects relevant vault memory ... already loaded".
- The marketplace entry no longer claims a missing `OPENAI_API_KEY` means
  retrieval is unavailable. `cortex-vec` drops the embedding stream and
  searches its local BM25 index instead — lexical, but real. The CLI itself
  is the actual hard requirement.
- The landing page's Recall stage said semantic search was "checked before
  every answer". It is checked when a request points back at prior work.
- The SessionStart label users see is now `[Cortexes]`.
- **Removed the no-op `skills:` frontmatter from every command.** Slash-command
  frontmatter is the skill frontmatter set, and `skills:` is not in it — it is
  a *subagent* field (see the field table at
  code.claude.com/docs/en/slash-commands). Declaring it in a command file
  parses cleanly and does nothing, which is worse than an error because it
  reads like the skill is wired up. All five delegating commands now name
  their skill in the body by its fully qualified id (`cortexes:cortex-query`
  and friends) and say explicitly that frontmatter cannot load it for them.
  `site/tests/commands.test.mjs` gained an allowlist check against the
  documented frontmatter fields so the next no-op field fails the build.
- **Privacy disclosure for SessionStart.** `PRIVACY.md` and
  `PRIVACY.zh-TW.md` now document that the hook adds the repository name, the
  absolute vault path, the `Notes/`/`Projects/` topic names, and each pending
  baton's topic and summary (plus its `workdir:` when it differs from the
  current repo) to the session's context — ordinary context, so it reaches
  Anthropic with the rest of the conversation through the user's own Claude
  Code and credentials. It also states plainly that the injection happens
  **before** the menu and that option 4 cannot retract metadata already in
  context. Both files gain an at-a-glance row and a §7 row for disabling the
  hook, and §7's "stop sending anything to Anthropic" row is corrected to
  "stop the filter's classifier calls", which is all `CORTEX_NO_CLASSIFIER`
  ever did.
- The marketplace entry no longer says option 4 keeps the vault out of the
  session entirely; it prevents subsequent content loading and proactive
  searches.
- **Both READMEs' environment-variable tables are corrected.** They still said
  `CORTEX_NO_CLASSIFIER` meant "Nothing is sent to Anthropic" / 「不會有任何
  資料送往 Anthropic」 long after `PRIVACY.md` had been corrected — and a table
  row is exactly what someone reads before trusting a flag. The rows now say
  the variable disables **only** the transcript filter's nested classifier
  calls, and does not affect normal Claude Code session processing, including
  SessionStart metadata and vault content loaded by commands and skills.
  `tests/test_privacy_claims.py` sweeps both READMEs, both `PRIVACY` files,
  both `SECURITY` files and the marketplace entry for absolute claims, and
  allows "nothing leaves your machine" only where the text goes on to deny it.
- **`PRIVACY` §6 listed a narrower OpenAI surface than §3.** §3 has always
  named three uses — embeddings, summaries, optional reranking — but the
  Telemetry section's outbound-traffic summary said only "the embedding calls
  to OpenAI" / 「對 OpenAI 的 embedding 呼叫」, so the two halves of the same
  policy disagreed about what leaves the machine, and the half a reader skims
  was the narrower one. Both languages now name all three and point at
  `git.auto_push` explicitly; the claims test asserts §6 covers each of them.
- Documentation that described `CORTEX_VAULT_PATH` as read by "the two
  SessionStart-side shell hooks" is corrected: only `session-start-inject.sh`
  is a registered SessionStart hook — `takeoff.sh` is a helper the takeoff
  skill shells out to.
- **`cortex-vec` is released as 0.8.0.** The Weekly removal changed `cli.py`
  and `parser.py`, so "the package is unchanged" stopped being true: without a
  release, `uv tool install cortex-vec` would keep handing users a CLI whose
  `search --help` still advertises `--type weekly`. Both READMEs' upgrade path
  gains `uv tool upgrade cortex-vec`, and `tests/test_release_metadata.py`
  fails if `pyproject.toml`'s version and the version the READMEs name ever
  drift apart. Release order: plugin merge → `cortex-vec-v0.8.0` tag → PyPI →
  plugin `v2.0.0` tag.
- **`CORTEX_VAULT_PATH` is documented for what it actually is: a hook-only
  variable, not a vault switch.** Both READMEs had described it as "overrides
  `vault_path` from config.json", which was never true beyond the SessionStart
  injection script and the `takeoff.sh` helper. Making it a real override was
  attempted here
  and **backed out**: the write side — the SessionEnd recorder, `evolve`,
  `distill`, `broadcast` — resolves the vault from `config.json` alone, and
  the BM25 and vector indexes live at fixed `~/.cortex/` paths with a single
  collection name. Honouring the variable on the read side only would split
  reads from writes across two vaults sharing one index, and a `rebuild` under
  the override would wipe the other vault's index. A real multi-vault design
  needs all of that — hooks, skills, commands, index namespacing, provenance —
  and belongs in its own release, not in a plugin rename. The env-var tables
  now state the true scope; `cortex-query` reads `config.json` and says why.
- **Complete Anthropic data-flow disclosure.** `PRIVACY.md` /
  `PRIVACY.zh-TW.md` gain a section stating that any page a query, distill,
  broadcast, or takeoff resume reads out of `Notes/`, `Projects/`, `Raw/`, or
  `.takeoff/` enters the active Claude Code context and is processed by
  Anthropic under the user's own account — ordinary Claude Code processing,
  not a Cortexes server or telemetry channel, with the per-flow scope spelled
  out. Three claims that were wrong in light of it are fixed: §6 no longer
  says the OpenAI and Anthropic calls are the *only* outbound requests (it
  now also names `git push`, and separates plugin-originated traffic from
  Claude Code's own session traffic); §7 no longer promises a "fully offline"
  plugin, because query/distill/broadcast are Claude-driven; and
  `CORTEX_NO_CLASSIFIER` is described as stopping the nested classifier calls
  only, not normal session processing. The SessionStart section now also says
  page contents may be loaded later in the session after a menu choice, a
  command, or a qualifying request. Same corrections applied to both READMEs
  and both `SECURITY.md` files, where "nothing leaves your machine" is
  replaced by the accurate split: no vault content goes to OpenAI without a
  key, but retrieved content still enters the Claude Code session.
- `commands/query.md` no longer pre-approves bare `Bash`. A read-only search
  had blanket shell approval for its turn; it is now scoped to
  `cortex-vec search`, `grep`, `git rev-parse` and `git remote get-url` —
  every entry read-only and actually used by the flow. `git remote:*` would
  have covered `add`, `remove`, `rename` and `set-url` as well, and
  `cortex-vec status` is never called by a search. Regression tests reject a
  bare `- Bash`, the unscoped `git remote`, and the unused `status`.

  **Trade-off, verified by the runtime smoke test:** a blanket `Bash`
  approval also escaped the session's workspace boundary. Scoped entries do
  not, so with a vault outside the working directory the *grep fallback* now
  needs `/add-dir <vault_path>` (or a vault inside the workspace).
  `cortex-vec search` takes no path argument and is unaffected, so the normal
  installed-CLI path still works untouched. Both the skill and the command
  now say this explicitly, and instruct Claude to report the boundary rather
  than return an empty result that would read as "nothing in the vault".
- **`cortex-query` no longer reads `score` as a verdict on relevance.**
  `fusion.search()` reports `score` as the vector cosine similarity and
  nothing else — by design, so distill/broadcast's absolute-threshold dedup
  keeps working. It is **not** overall hybrid confidence, and it is not what
  orders the list; RRF fusion, plus rerank when enabled, does that. The skill
  treated it as confidence in two ways:
  - Its table read "< 0.60: Weak match — mention only if nothing better
    found", turning a semantic-overlap number into a relevance verdict. Any
    high-ranked BM25 or graph hit with a low or zero cosine was to be buried —
    in the BM25-only mode this release advertises as real retrieval, that is
    *every* result. Layer 2 was gated on `all scores < 0.60`, always true
    there. A live run reproduced it: the search found the right page, saw
    `score 0.00`, and hedged about whether it counted.
  - `0.0` was explained as the page being "not in the vector index".
    `_vector_stream` returns only its own top-n for the query, so an indexed
    page that merely placed lower in that stream reports `0.0` too. The number
    establishes neither index membership nor BM25-only mode.

  The thresholds are now stated only as semantic-overlap bands; final
  relevance follows the returned order plus the fields the CLI actually
  returns (`title`, `category`, `tags`, `summary`) and exact lexical evidence
  from the Layer 2 grep — Layer 1 returns no excerpt.

  `0.0` is documented as **ambiguous**, not as proof of provenance. The
  implication runs one way only: `store.vector_stream` computes
  `score = round(1 - dist, 4)` and `fusion.search` then reads
  `round(vec_score.get(doc_id, 0.0), 4)`, so a printed `0.0` is a missing
  vector score, a genuine cosine of zero, *or* a cosine that rounds to zero —
  indistinguishable in the output. It establishes neither participation in
  the vector stream, nor membership of the vector index, nor the retrieval
  mode; BM25-only may be named only on independent evidence such as an
  established missing `OPENAI_API_KEY`. `tests/test_query_skill_contract.py`
  pins all of it plus the config-only vault resolution.
- `cortex-takeoff` no longer illustrates the helper path with a hard-coded
  `<...>/cortex/<version>/skills/cortex-takeoff` cache layout — a pre-rename
  path that would now mislead. It documents only the stable relative fact
  (`../../hooks/scripts/takeoff.sh` from the skill base directory) and tells
  Claude to use the base directory it was announced, verbatim.
- Both READMEs now present `OPENAI_API_KEY` as **optional** — it enables
  embeddings and semantic search; without it retrieval runs on the local BM25
  index with nothing sent to OpenAI. The old wording led with "Requires".
- Both READMEs' Quick Start adds the missing `/plugin install cortexes@cortex`
  after `marketplace add`, documents `/cortexes:query` in the command table,
  and gains an "Upgrading from 1.x to 2.0" section covering the marketplace
  update/reload, the `renames` migration, the new command prefix, and the
  fact that the vault, config and indexes need no migration at all.

### Removed
- **`Weekly/` is no longer a Cortexes vault taxonomy or retrieval type.**
  The `cortex-weekly` skill, its command, and the `weekly-compiler` agent
  went in 0.22.0, but the *taxonomy* outlived them: `/cortexes:genesis`
  still created `Weekly/` in every new vault and accepted it as proof that a
  directory was a cortex vault, `cortex-vec` still classified `Weekly/` pages
  as an active `weekly` content type and offered `--type weekly`, and the
  skills still described the vault as containing "Weekly reports". None of it
  was reachable — `Weekly/` came out of the index in 0.5.0 and `rebuild` has
  scanned only `Notes/` and `Projects/` ever since, so `--type weekly` has
  had nothing to filter since April. The plugin was advertising a
  content type it no longer produced, indexed, or searched.
  Genesis now creates `Raw/`, `Notes/`, `Projects/` and nothing else,
  `classify_path` lets `Weekly/` fall through to `unknown`, the search help
  reads `note/project`, and `tests/test_no_weekly_surface.py` plus
  `cortex-vec/tests/test_no_weekly_type.py` fail if any of it comes back.
  The `週報` / `weekly report` synonym pair stays: those are ordinary words
  that can appear inside an ordinary Note, and a synonym is vocabulary, not
  a content type.

### Notes
- **Nothing on disk changes.** This release renames a Claude Code plugin,
  not the storage format or the retrieval backend. The `cortex-vec` CLI
  and its `cortex_vec` Python package keep their names and their PyPI
  listing, `~/.cortex/config.json` keeps its path and its schema, the
  vector store, BM25 index, and caches keep their directories and their
  internal collection names, and the `CORTEX_*` environment variables
  (`CORTEX_SKIP_RECORD` and friends) are untouched. Existing vaults and
  indexes work as-is; no rebuild, no re-index, no config migration.
- **If your vault has a `Weekly/` directory, Cortexes leaves it alone.**
  Nothing in this release moves, rewrites, or deletes it — genesis explicitly
  will not touch an existing one. It is simply no longer created, indexed,
  advertised, or searched, which is what it already was in practice. Move
  anything still worth keeping into `Notes/` or `Projects/` by hand, at your
  own pace; whatever you leave behind stays exactly where it is.

## [1.3.2] - 2026-08-06

### Added
- `PRIVACY.md` (and `PRIVACY.zh-TW.md`), documenting every data flow in
  the plugin: what a session record captures and what is stripped before
  writing, the transcript filter's classifier calls to Anthropic (>12 KB
  blocks, 8 KB sent, 5 per session, through the user's own Claude Code),
  what reaches OpenAI for embeddings, summaries and reranking, where
  every local file lives, git commit and push behaviour, the absence of
  telemetry, how to disable each remote feature, and how to delete
  vault data including from git history. Both READMEs gain a Privacy
  section pointing at it.

### Changed
- The `using-cortex` skill now fires on four concrete signals — an
  explicit request, a reference to earlier work, a topic the SessionStart
  hook actually listed, or a request to resume a session — instead of
  triggering unconditionally at session start and on "any non-trivial
  question". The old wording told Claude to query whenever there was a
  "1% chance" the vault might help, and to keep doing so even after the
  user chose "直接開始工作" from the SessionStart menu. That is broader
  than a capability description should be: it spent the user's tokens on
  speculation and overrode an explicit opt-out. The menu choice is now
  honoured for the rest of the session, and the default when no signal
  matches is to answer directly. The marketplace entry's trigger text for
  `using-cortex` and `cortex-query` was rewritten to match, since it
  feeds the public site.

### Fixed
- Both READMEs described the SessionEnd flow as `hook → confirmation →
  Raw/`. There is no confirmation step and never has been: recording is
  automatic for any transcript over 4 KB, gated only by config presence
  and the `CORTEX_SKIP_RECORD` opt-out. The diagram now says so, and the
  hooks table carries an explicit note.
- `CORTEX_NO_CLASSIFIER` was undocumented despite being the only way to
  stop the filter from sending anything to Anthropic. It is now in both
  environment-variable tables.
- The Dependencies section still said `pip install -e ./cortex-vec`,
  missed when 1.3.1 moved installation to PyPI.

## [1.3.1] - 2026-08-05

### Added
- `cortex-vec` is published to PyPI. A `publish-cortex-vec` workflow
  builds the sdist/wheel and uploads through PyPI Trusted Publishing
  (OIDC, no stored token) whenever a `cortex-vec-v<version>` tag is
  pushed, after verifying the tag matches the version in
  `cortex-vec/pyproject.toml`. Package metadata — readme, license,
  project URLs, classifiers — filled in for the PyPI page.

### Changed
- `cortex-vec` now installs from PyPI (`uv tool install cortex-vec`, or
  pip) instead of an editable install out of Claude Code's plugin cache.
  The cache path is internal layout — it moves on every plugin update,
  silently leaving the CLI pinned to a stale copy, and it breaks outright
  if the cache structure changes. A PyPI install is a normal, upgradable
  package install; a git-URL install stays documented for running the
  unreleased development version. `/cortex:genesis` now starts by
  checking that `cortex-vec` is on PATH and offers the install command
  when it is missing.

### Removed
- The last literal occurrences of the pre-1.2.2 maintainer identity and
  internal tooling names: a changelog note now describes the old author
  metadata without spelling it out, a username-matching example and a
  wikilink test fixture use neutral names, and the website plan
  document's footer credits the project identity.

## [1.3.0] - 2026-08-05

### Added
- Multi-baton takeoff: a repo now holds one baton per work line, keyed by
  a kebab-case topic under `.takeoff/<slug>/<topic>.md`. The SessionStart
  menu lists every pending baton (newest first, numbered from 5), and
  create/resume/done all address a specific topic — explicit argument
  first, the topic this session resumed second, and done refuses to guess
  when neither exists. Legacy single-file batons keep working and retire
  to the new layout on their next hand-off; nothing needs migrating by
  hand because batons are git-ignored, per-machine state. The new menu
  lines brace their `${baton_topic}`/`${baton_workdir}` expansions —
  macOS's stock bash 3.2 otherwise pulls the first byte of a following
  full-width `］`/`）` into the variable name and dies under `set -u`.
- `takeoff.sh list` — one line per baton (`topic<TAB>summary<TAB>path`),
  mtime-newest first, the data source for the menu, the create-time reuse
  proposal, and the done-time disambiguation.

### Changed
- `takeoff.sh clear` is now a soft delete: the baton moves to
  `.takeoff/.trash/<slug>/<topic>-<timestamp>.md` and survives 30 days
  before opportunistic pruning. An August 5 incident deleted the wrong
  repo's baton unrecoverably; printf-style warnings are invisible to an
  agent until after the action, so the fix is recoverability, not output.
- `takeoff.sh` requires an explicit cwd on every subcommand — the `$PWD`
  fallback that let a drifted shell target another repo's baton is gone
  (exit 64 instead). clear additionally verifies the baton's `workdir`
  frontmatter against the caller's repo toplevel (exit 4 on mismatch,
  `--force` to override), which blocks same-slug clones — the vault repo
  and the tool repo both derive the slug `cortex` — from clearing each
  other's lines.

## [1.2.2] - 2026-08-05

### Changed
- The public maintainer identity is now the `XBlueSky` handle, superseding the
  "Kept as-is" decisions recorded in 0.23.0 and 1.2.1. `plugin.json` and
  `marketplace.json` carry `author`/`owner` as a name plus a GitHub profile URL
  and no email at all — the field is optional, and the third-party entries in
  Anthropic's own plugin directory omit it too. The Code of Conduct's
  enforcement contact moves to GitHub private vulnerability reporting, the same
  confidential channel `SECURITY.md` already used, so the repo no longer invites
  strangers to mail a work address. Also swept: the `NOTICE` and README
  copyright lines, the website footer, and the `config.json` documentation
  example, which now uses `your-name` / `you@example.com` placeholders as a doc
  example should have from the start.
- The GitLab fixture username in `tests/test_rtk_cmd_mcp_tools.py` is now
  `author1`, pairing with the `reviewer1` already in the same fixture block. It
  was an internal account name that the 0.23.0 de-branding sweep missed —
  fixture data, but a real internal identifier in a public repo.

### Added
- Plugin directory submission metadata. `plugin.json` gains `displayName`,
  `homepage`, `repository`, `license`, `keywords`, and a `$schema` for editor
  autocomplete; the `marketplace.json` entry additionally gains `category`
  (`productivity`), and the marketplace itself a top-level `description`.
  `claude plugin validate . --strict` now passes with no warnings, where the
  missing description previously failed it. `category` is deliberately only in
  the marketplace entry: it is a marketplace-specific field, and an
  unrecognized key in `plugin.json` is a warning that `--strict` escalates to
  an error.

## [1.2.1] - 2026-08-04

### Removed
- The internal-name leftovers that the 0.23.0 de-branding sweep missed —
  including, unnoticed until now, the ones that reach the public website. The
  landing page's demo vault graph (`site/assets/graph.js`) labelled three
  project nodes with an internal repo name and two internal product names, and
  the marketplace presentation entry shipped an internal vault path plus a
  product-name search example; both render on the site. Also swept: the
  `genesis` argument hint and prompt, four skill docs (`cortex-query`,
  `cortex-evolve`, `cortex-broadcast`, `using-cortex`) whose category lists,
  trigger descriptions, and example paths still named internal products, one
  `parser.py` docstring, the README CLI example in both languages, and five
  `cortex-vec` test fixtures. Replacements follow 0.23.0's own mapping
  (`acme-core`/`acme-web` repos, `Nginx`/`Linux` categories, `/srv/cortex`
  paths).
- Internal product and system names from this file's own history entries:
  team chat / mail / issue tracker / support tickets in place of the product
  names, internal MCP plugins described by role instead of named, and one
  colleague's username replaced with a placeholder. Entry structure and claims
  are unchanged — only the identifiers are generalized. This is a
  forward-only edit: it keeps the working tree and the published changelog page
  clean, and deliberately does not rewrite history, so the strings remain in
  older commits' blobs.

Kept as-is: the maintainer's own name/email, as in 0.23.0.

## [1.2.0] - 2026-08-04

### Removed
- The `entries:` count in `_index.md` frontmatter. Three instructions
  incremented it — genesis, distill, evolve — and none ever decremented, so it
  drifted to 280 against a true 238 index rows. Page reorganization is the only
  path that removes a row and the only path with no skill behind it (distill and
  evolve append; broadcast merges content into an existing page without removing
  one), which is why the count could only grow. Nothing reads the field — not
  the CLI, not the hooks, not the skills — and `cortex-vec status` already
  reports the live count, so it is gone rather than propped up by new machinery
  to keep a derived value honest.

### Fixed
- The `/cortex:genesis` index template had drifted from the vault it
  rebuilds, in the direction nobody notices because the steps fail silently.
  It still emitted `## Weekly` and `## Raw (未提煉)` sections that the vault
  deliberately dropped in April 2026, and flat Projects/Notes tables where
  the vault groups rows into `###` sub-sections by repo and by topic — so
  running genesis produced a structurally wrong index. It also counted the
  legacy `Projects/<repo>/_index.md` files as pages.
- `cortex-evolve` documented Projects index rows as one row per repo. They
  are one row per page, under a `###` sub-section named for the repo.

### Added
- `docs/index-audit.md` — how to check `_index.md` against the files on disk
  now that no field claims to, including the regex traps that let a naive
  check pass while reporting the wrong set: an unanchored wikilink pattern
  matches prose and end-of-cell cross-links, `[^\]]+` cannot cross a `]`
  inside a title, and keying by `Path.stem` collapses the per-repo
  `_index.md` files.

## [1.1.0] - 2026-07-28

### Fixed
- **SessionEnd no longer leaves a trail of redundant Raw snapshots.** The hook
  fires more than once per conversation (`/clear`, exit + `--resume`) and the
  transcript it filters is one continuously growing jsonl, but the Raw filename
  was keyed on wall-clock alone — so every firing re-filtered the whole
  transcript into a new file and the earlier ones survived as strict prefixes
  of the latest. Each of those prefixes then sat in the distill queue as its
  own entry, so one conversation was distilled several times over and landed
  duplicate Notes. The newly written Raw now reclaims the undistilled queue
  entries whose conversation body is a prefix of it. Candidates come only from
  `distill_queue()`, so a Raw that already carries a `<!-- distilled: -->`
  marker (and is pointed at by a Note's `source:`) is never touched, and
  comparison starts at the first turn header, skipping the frontmatter clock
  and the audit trailer. Removal is staged with `git rm` so it rides the
  existing vault auto-commit, whose message records the count. Fail-open: any
  error leaves the duplicate in place. Applies to newly recorded Raws; an
  existing backlog needs one manual run.

### Added
- `cortex-vec reclaim-superseded` (no-chromadb fast path) — lists, or with
  `--apply` removes, undistilled Raw snapshots that a longer recording of the
  same session already covers. `--keep <raw>` is the session-end form; omitting
  it scans the whole queue pairwise for backlog cleanup, keeping the later path
  when two bodies are byte-identical.
- `cortex-vec` bumped to 0.7.0.

## [1.0.0] - 2026-07-17

### Added
- **Map-first distillation.** `/cortex:distill` no longer reads whole Raw
  files into context. A Raw is parsed once into a gap-free, overlap-free
  source partition (`cortex-vec raw-source`) that becomes the single parsing
  authority, then navigated through bounded pages: `raw-map` emits navigation
  cards (kind / size / source range / preview / deterministic lexical
  anchors), `raw-span` returns exact original text one bounded page at a
  time, and `raw-view` renders a budget-bounded L0–L3 projection that keeps
  analysis prose while eliding verbatim tool output. A per-Raw `distill-plan`
  tracks coverage intervals and a session-budget ledger, enforcing one active
  Raw at a time with fail-closed, user-only cache state — so large sessions
  distill deterministically across budget-bounded continuations instead of
  overflowing context.
- New `cortex-vec` subcommands: `raw-map`, `raw-span`, `raw-view`, and
  `distill-plan` (`start` / `status` / `resume` / `evidence-add` / `seal` /
  `complete` / `list` / `clear`), plus `distill-queue --stat` (`--json`) for
  per-level projected sizes when scheduling a batch.
- `scripts/raw-map-corpus-check.py` — mechanical map-first corpus validation
  (gap-free partition, page/session budget guarantees) over a vault's Raw/.
- **Record opt-out.** Setting `CORTEX_SKIP_RECORD=1` suppresses recording a
  session into Raw/ — for launcher/probe sessions that carry no
  distill-worthy content — checked before any file or queue work in the
  SessionEnd hook.

### Changed
- The `cortex-distill` skill is rewritten around the map-first navigation
  flow with coverage-gated verdicts. The `no-insight` verdict is now
  mechanical: it requires the whole map traversed and every semantic /
  ambiguous span expanded before it can be proposed.
- `cortex-vec` bumped to 0.6.0.

## [0.23.0] - 2026-07-02

### Removed
- The remaining internal-tool-specific MCP output filters from the
  `rtk_cmd` transcript filter framework: three internal company plugins — a
  diagnostics plugin (its whole `rtk_cmd` module), a chat/mail/support plugin
  (two filter functions in `mcp_tools.py`), and a build plugin (one filter
  function in `mcp_tools.py`) — plus their `_MCP_REGISTRY` entries in
  `dispatch.py` and dedicated tests. These recognized specific internal MCP
  plugins by name to compress their output shape in recorded transcripts —
  useless to an external user who doesn't have those plugins installed, and
  named an internal system by their mere presence. The generic parts of the
  framework (Bash command filters: git/cargo/pytest/eslint/etc., and the
  `zoekt`/`_gitlab__`/`_playwright__` MCP filters, none of which are
  company-specific by name or behavior) are unaffected.
- Illustrative internal-looking strings in test fixtures and skill docs: the
  internal GitLab host in example URLs → `git.example.com`; internal MCP
  tool-name prefixes → generic placeholders; internal example repo names in
  `cortex-vec` tests → `acme-core`/`acme-web`; "internal <company> tooling" →
  "internal company tooling" in `cortex-query`/`using-cortex` skill trigger
  descriptions; the `cortex-distill` convention-tag example row no longer names
  real internal product/file names.

- The two product-name synonym groups (a NAS OS and a router OS, each with its
  product-line alias) and `spk` from the package synonym group, in
  `cortex-vec/src/cortex_vec/synonyms.py`. Test fixtures that exercised those
  groups (`test_synonyms.py`, `test_bm25_synonym.py`) now use non-product
  synonym pairs instead (`perf`/`performance`,
  `login`/`signin`+`authentication`).

Kept as-is at the time: the maintainer's own name/email as plugin author
metadata (replaced by the project identity in 1.2.2).

## [0.22.0] - 2026-07-02

### Removed
- `cortex-weekly` skill, its `/cortex:weekly` command, and the
  `weekly-compiler` agent. This is the public OSS mirror, and the weekly
  report feature's data sources (E: support tickets, F: team-chat posts, G:
  mail) called an internal company-only MCP plugin external users cannot
  install; Sources B–D and the `Ref:`/issue routing similarly depended on a
  second internal plugin (the company GitLab + issue-tracker MCPs). The skill's
  reference docs also embedded real internal hostnames and example data (the
  GitLab and issue-tracker hosts, internal repo names and issue numbers) that
  don't belong in a public repo.
- `cortex-distill` Step 5.5 ("Write Summary File") and Step 5.6 ("Judge
  Tracker Issue"), including the `Summary/` vault directory and the
  `weekly.repo_issue_map` config field. Both existed solely to feed the
  now-removed `cortex-weekly` Source A/B — the sidecar was never indexed by
  `cortex-vec` or listed in `_index.md`, so with the consumer gone it was
  dead code making an internal issue-tracker MCP call for no reason.
- The `weekly` block from `genesis`'s generated config template (`gitlab_username`,
  `categories`, `repo_issue_map`) and the SessionStart menu's weekly-report
  status line, now that nothing produces or consumes them.

Note: the `Weekly/` vault folder concept and `cortex-vec`'s `weekly` content
type are kept — they're generic vault taxonomy (a user can still manually
drop notes under `Weekly/` and have them indexed), not part of the removed
feature.

## [0.21.1] - 2026-06-30

### Fixed
- README: the cortex-vec install command used `$(claude plugin root cortex)`,
  but `claude plugin` has no `root` subcommand, so the path resolved empty.
  Resolve the installed plugin's `cortex-vec` from the plugin cache (latest
  version) instead.

## [0.21.0] - 2026-06-30

### Added
- `/cortex:takeoff` — a session hand-off "baton". When a long session's
  context fills up, it curates an ephemeral, git-ignored note at
  `<vault>/.takeoff/<repo>.md`; the next session's SessionStart menu surfaces
  it (option 5) for opt-in loading. Repo-scoped (one active baton per repo,
  new overwrites old); cleared on `done` or overwrite, not on load. The baton
  is scaffolding, not knowledge — never committed, distilled, broadcast, or
  indexed. A new `hooks/scripts/lib/repo-slug.sh` shares the repo-slug
  derivation between the create-side helper (`hooks/scripts/takeoff.sh`) and
  the SessionStart detect-side so their paths always agree; the create path
  verifies `.takeoff/` is git-ignored with `git check-ignore` before writing.

## [0.20.0] - 2026-06-22

### Changed
- Weekly Source F (team chat) now collects self-authored contributions via
  `chat_search_posts(from=[self], after, before)` instead of
  `chat_my_recent_activity`. The old tool fetched top-level posts only
  (it called `chat_list_posts` per channel), so the user's replies inside
  other people's threads — root-cause answers, workarounds, technical Q&A —
  were silently dropped from the report. The server-side search is indexed
  over all messages (replies included) and honors both window bounds, so the
  cutoff upper bound is now enforced (the old tool had no `before` param).

### Added
- Optional `weekly.chat_username` config (defaults to `weekly.gitlab_username`)
  to resolve the user's Chat user_id when it differs from their GitLab
  username — mirrors the existing `weekly.css_username` override.

## [0.19.0] - 2026-06-12

### Fixed
- Distill/broadcast queue detection no longer trusts a body-substring scan
  (`grep -rL '<!-- distilled:'`) to decide whether a Raw was processed. A
  pipeline meta-session's body quotes the marker dozens of times (it printfs
  markers onto *other* files; the captured output lands in the transcript), so
  the old scan silently excluded any Raw that merely mentioned the marker once
  — including genuine cross-repo work sessions. Detection is now
  position-anchored: a marker counts only when it appears in the header (before
  the first `### User` turn) or as the last non-empty line. On the maintainer's
  vault this recovered 26 genuinely-undistilled Raw files the old scan had been
  hiding, while correctly continuing to skip the 28 already-distilled
  (header-marker) files.

### Added
- `cortex-vec` subcommands for position-anchored vault-maintenance queries,
  all skipping the heavy vector-store import: `distill-queue` (Raw awaiting
  distillation), `broadcast-queue` (distilled Raw eligible for broadcast), and
  `raw-state <file>` (authoritative single-file classification).

### Changed
- `cortex-distill` Step 1, `cortex-broadcast` Step 2, and the SessionStart
  option-3 hint now call the `cortex-vec` queue commands instead of grepping
  the marker string; the skills document why grepping is unsafe.

## [0.18.1] - 2026-06-09

### Fixed
- `rtk_filter` no longer crashes the SessionEnd filter pipeline when no TOML
  parser is available. It imported `tomllib` unconditionally, so under a
  Python < 3.11 interpreter (e.g. the hook launched with an ambient
  `/usr/bin/python3`) the whole `filter-transcript` run failed at import and
  every Raw record degraded to `(filter failed)`. Now falls back
  `tomllib` → `tomli` → none, and `load_filters()` returns an empty filter
  set (tool output kept verbatim) instead of crashing.

### Added
- Developer test gate: `scripts/run-checks.sh` (ruff + both pytest suites),
  a local `.pre-commit-config.yaml`, and `ruff.toml` pinning the lint rule
  set (`E4`/`E7`/`E9`/`F`, ignoring `E741`, with `E402` per-file-ignored for
  the `pysqlite3` swap in `store.py` and the `sys.path` shim in hook tests).

## [0.18.0] - 2026-06-04

### Added
- SessionEnd hook now detects cortex maintenance-pipeline sessions
  (distill/weekly/broadcast/genesis) and pre-stamps the recorded Raw with a
  `<!-- distilled: ... (skip: meta-session) -->` marker, so these
  self-referential sessions never re-enter their own distill queue — the queue
  can finally reach empty. The Raw is still written as an audit trail; only the
  `grep -rL '<!-- distilled:'` queue scan skips it.
  Detection (`hooks/scripts/meta_session.py`) matches both the `cortex:distill`
  slash-command alias and the dominant `cortex:cortex-distill` plugin:skill id,
  via a structured `Skill` tool_use. `evolve`/`query`/`using-cortex` are
  deliberately excluded — they fire inside real work sessions worth recording.
  (cortex-vec is unaffected: it only indexes `Notes/` + `Projects/`, never
  `Raw/`.)

## [0.17.0] - 2026-06-02

### Added
- SessionEnd filter: the diagnostics plugin's `exec_command` outputs are
  unwrapped from their JSON envelope to a compact `$ <command>` frame, and the
  remote stdout is recursed through the existing `rtk_cmd` Bash filters — so
  every git/ls/grep/cargo/... filter now applies to remote NAS execution too.
- SessionEnd filter: the internal plugin's `codesearch` (shares the zoekt
  result shape) and its support-system activity log (audit-log flatten) are
  now filtered.

### Fixed
- `_MCP_REGISTRY` now matches by server-token substring instead of a full
  plugin-qualified prefix, fixing the silent no-op of already-written filters
  when a plugin is repackaged: `kaer-morhen` playwright, the `build-toolkit`
  build MCP, and the internal diagnostics MCP namespace were all being missed.

## [0.15.1] - 2026-05-28

### Fixed
- `cortex-vec`: `--repo X` no longer excludes cross-repo `Notes/` pages.
  The previous strict-equality semantic (vector: `metadata["repo"]`;
  BM25: list-membership on `rec["repos"]`) hid Notes/ entries entirely
  whenever a repo filter was set, which caused `cortex:distill` dedup
  to return false `new` verdicts on Raws whose true duplicate lived in
  a cross-repo Note (concrete failure: an `acme-web` session-token Raw
  nearly duplicating `Notes/Auth/session token 注入機制 …`). The filter now
  narrows the `Projects/` partition only; `type=note` documents always
  pass through. `cortex-distill` SKILL Step 3.2 gets a one-line
  clarifier documenting the new semantic.
  Spec: `docs/specs/2026-05-27-distill-dedup-repo-filter-blindspot.md`.

## [0.15.0] - 2026-05-27

### Added
- `cortex-weekly`: GitLab activity sweep. The weekly report now captures MR
  review comments (non-approve), non-tracker issue comments, in-review (opened)
  MRs, and no-MR pushes — via a single paginated per-user `list_events` sweep
  that replaces the approvals-only Source C. Reactive items route to `inbound.`;
  authored items route through the existing `fix.`/`feat.`/`misc.` classifier
  (Source A + Step 5b) with an `(in review)` tag for unmerged MRs. Same
  substance bar as the chat/mail sources; overlap/cross-week dedup
  prevents double-listing against Source B/D.

### Fixed
- `weekly-compiler` agent now resolves team-chat DM participants (adds
  `chat_list_posts` + `chat_list` to its allow-list and the Source F
  resolution step), so DMs render as `` [chat] `@username`: … `` instead of a
  bare `[chat] DM:`. Aligns the agent with SKILL.md Source F.

## [0.14.2] - 2026-05-27

### Fixed
- `cortex-weekly`: resolve team-chat DM participants via
  `chat_list(kind="users")`, tracking the consolidated internal
  Chat tool surface.

### Added
- `cortex-weekly`: Runtime Requirements + graceful-degradation policy.
  When a source's internal MCP plugin (chat/mail/support, or GitLab +
  issue tracker) is missing or unauthenticated, it is skipped and surfaced as
  a note atop the draft instead of aborting the report. The
  `weekly-compiler` agent now returns `skipped_sources`.

## [0.14.1] - 2026-05-26

### Changed
- Wikilink graph-boost reworked from an additive score boost into a
  third RRF stream (rank-based). The additive form added a boost onto
  RRF's compressed score band (~0.001–0.016) and corrupted ordering at
  every weight (measured: MRR 0.875 → 0.49). As a rank-based stream it
  composes cleanly — neutral on normal queries (no change on the
  20-query eval corpus) and recovers wikilink-only-reachable notes
  (R@5 0.50 → 0.667 on a wikilink-stress set), and can now surface
  neighbors that vector/BM25 missed entirely.
- Config key `retrieval.graph_weight` (additive strength) replaced by
  `retrieval.w_graph` (graph RRF-stream weight, default 0.3).

### Fixed
- Test isolation: a `conftest` autouse fixture pins
  `get_retrieval_config` to code defaults, so a local
  `~/.cortex/config.json` (e.g. `rerank: true`) no longer leaks into
  the test suite and breaks default-behavior assertions.

## [0.14.0] - 2026-05-26

### Added
- **Hybrid retrieval** — `cortex-vec search` now fuses BM25 + vector
  via Reciprocal Rank Fusion (RRF, k=60). BM25 restores exact-term
  recall (function names, repo names, issue IDs) that dense embeddings
  blur; CJK-aware tokenization (jieba) handles mixed zh/en queries.
- BM25 index persisted at `~/.cortex/bm25/`, kept in lockstep with the
  vector store on `rebuild` / `upsert` / `delete`. `cortex-vec status`
  now reports both vector and BM25 entry counts.
- `cortex-vec rebuild --bm25-only` — rebuild just the BM25 index from
  the vault in seconds, with no ChromaDB delete and no re-embedding.
- **Retrieval eval harness** — `cortex-vec eval run` compares
  grep / vector / bm25 / hybrid adapters on a hand-labeled query set,
  emitting P@5 / R@5 / MRR / hit + an NDJSON log and a markdown
  scorecard (`docs/benchmarks/`). `cortex-vec eval propose` drafts
  candidate queries (LLM) for the user to confirm.
- Optional, **default-off** retrieval enhancements (each independently
  toggleable and eval-measurable): synonym expansion
  (`retrieval.synonym_weight`), wikilink graph-boost (`--graph` /
  `retrieval.graph`), LLM rerank (`--rerank` / `retrieval.rerank`),
  and max-per-repo diversification (`retrieval.max_per_repo`).

### Fixed
- `cortex-vec search` reports the vector cosine similarity (0–1) as
  `score`, not the RRF fusion score (~0.01). The RRF scale had
  collapsed distill/broadcast dedup, whose thresholds
  (`dedup_threshold_new` 0.45, `..._pending` 0.60,
  `broadcast.target_min_score` 0.40) are calibrated for cosine — every
  Raw was scoring far below threshold. RRF now only orders results.
- `cortex-vec search` degrades to BM25-only when `OPENAI_API_KEY` is
  absent (the embedding function's `sys.exit` no longer escapes the
  stream guard and crashes the query).

### Notes
- `cortex-vec` package bumped to 0.4.0; new deps `rank-bm25`, `jieba`,
  `snowballstemmer`. Search output JSON shape is unchanged.
- With all enhancements off, `cortex-vec search` behaves as before
  (vector-ranked). Run `cortex-vec eval run` to measure lift before
  enabling synonym / graph / rerank as defaults.
- Precise-term dedup scoring (boosting a low-cosine but exact-term
  match) remains intentionally deferred: a naive idf-coverage boost
  over-flags short queries, so it needs eval calibration first.

## [0.13.0] - 2026-05-24

### Changed
- `cortex-distill` Step 2 (has_insight) and Step 3.3 (placement) now
  mandate `AskUserQuestion`: the agent surfaces a candidate verdict and
  waits for user confirmation instead of dispatching unilaterally.
- `cortex-distill` Step 9 drops the (y/n/l) broadcast prompt and
  dispatches `cortex-broadcast` inline for every new / pending-merge
  Raw; escape hatches now live inside broadcast's own quit/abort paths.

## [0.12.0] - 2026-05-22

### Added
- `weekly.repo_issue_map` config field (1:N repo → tracker issue
  mapping). Backward compatible — absent / empty defaults to no
  promotion.
- `cortex-distill` Step 5.6: judges which mapped issue a Raw
  contributes to and writes `issue:` into Summary frontmatter
  (optional 4th field).
- `cortex-weekly` Step 5b: surfaces vault-only tracker-tracked
  progress as `<issue-title> - ([KEY](url)): <one-line>` under
  `feat.` / `fix.`. Lets repos like `acme-cli` (vault-only work,
  no MR this week) appear in the right section instead of `misc.`.
- Per-surface description budgets in `references/draft-template.md`:
  `feat.` group-MR ≤40 chars, `misc.` tag ≤10, `inbound.` mail ≤30,
  others ≤60. Trim weekly for team-meeting paste.

### Changed
- `cortex-weekly` Source A now reads `issue:` from Summary
  frontmatter (when present).
- `cortex-weekly` Step 4 prefers issue-aware MR ↔ Summary join,
  falls back to repo + date when either side lacks the issue field.
- `cortex-weekly` Step 5 classification: `repo_issue_map` is a
  `Ref:` fallback; commit type explicitly does NOT decide section.
- `cortex-weekly` Same-title MR dedup: when all cluster MRs share
  the same effective issue AND that issue has a group heading, the
  dedup bullet now sits **indented inside the group** instead of
  flat at the section top level. Different-issue clusters still go
  flat (current behaviour).
- `[chat]` / `[mail]` brackets in `inbound.` no longer wrap the
  subject — the bracket carries only the source tag, subject moves
  outside. Fixes GFM reference-link-definition collision that
  mangled rendering.
- Same-topic chat thread dedup rule documented: 2+ threads on the
  same topic collapse to one bullet listing all participants.

### Notes
- See `docs/specs/2026-05-22-weekly-skill-revision-design.md` for
  full rationale and `docs/plans/2026-05-22-weekly-skill-revision.md`
  for the per-task implementation history.
- All new fields are optional; existing `~/.cortex/config.json`
  files without `repo_issue_map` continue to work unchanged.

## [0.11.1] - 2026-05-18

### Fixed
- `cortex-distill` Stage 1 `has_insight()` no longer gates on the
  presence of `## Discoveries` / `## Decisions` sections. The
  SessionEnd capture pipeline never produces those sections — it
  writes frontmatter plus filtered transcript — so ~92% of real Raws
  were false-negative `(no insight)` (verified against
  `/srv/cortex/Raw/2026/05/`: 10/125 had structured sections,
  91/125 had inline `★ Insight ─────` callouts). The rule now applies
  to the entire Raw body and recognizes insight in `★ Insight`
  callouts, tables, prose analysis, or legacy structured sections
  alike.
- `cortex-distill` Step 3.2 dedup query text picker correspondingly
  scans the entire Raw for the most content-ful insight passage
  instead of restricting to Discovery/Decision bullets.

### Notes
- Existing Raws marked `(no insight)` under the old rule are NOT
  auto-reprocessed. The fix applies forward from 2026-05-18.
- Spec: see `docs/superpowers/specs/2026-04-17-distill-phase1-extraction-log-design.md`
  "Revision 2026-05-18" section.

## [0.11.0] - 2026-05-12

### Added
- `cortex-distill` Step 5.5: writes a per-Raw summary sidecar at
  `Summary/YYYY/MM/DD/<filename>.md` for every processed Raw,
  regardless of outcome (`new`, `pending-merge`, `skip-routine`,
  `no-insight`). Sidecar has 3-field frontmatter (`raw`, `repo`,
  `distilled`) and a 1–5 sentence prose body. The body deliberately
  does NOT enumerate commits, MR URLs, or issue keys — those are
  GitLab's canonical territory.
- New top-level vault directory `Summary/` mirrors `Raw/`'s date
  tree. Tracked in git alongside Notes/Projects. Not indexed by
  `cortex-vec`, not listed in `_index.md` (it is `cortex-weekly`'s
  internal cache, not user-browsable content).

### Changed
- `cortex-weekly` Source A reads from `Summary/` instead of `Raw/`.
  Per-Raw token cost for the weekly compile drops by roughly the
  ratio between full Raw body size and the ~60–300 char summary.
  Boundary-Friday HHMMSS filter rules carry over unchanged (Summary
  filenames mirror Raw filenames exactly).
- `cortex-weekly` Step 4 dedup against GitLab MRs (Source B) now
  joins MR ↔ Summary by **repo + date** instead of URL-string
  matching inside Raw body. The date window is `[merged_at - 1 day,
  merged_at]` to capture sessions that ran late and crossed midnight
  before the MR was merged the next morning.
- `cortex-weekly` Step 2 (Run Distill) now documented as a hard
  precondition for Source A — if a Raw in the window has no
  corresponding Summary after Step 2 runs, weekly surfaces the
  orphan list to the user and does NOT silently fall back to reading
  the Raw body.

### Notes
- Raw remains immutable. This change adds an additional derived
  artifact (the sidecar), it does not modify any Raw content,
  frontmatter, or existing `<!-- distilled: ... -->` marker.
- No backfill: only Raws distilled after 0.11.0 ships get a Summary.
  Older Raws appearing in a weekly window will trigger the orphan
  prompt; resolution is to re-run distill on those specific files.
- `cortex-broadcast` and `cortex-query` are unaffected — both still
  read full Raw / Notes / Projects respectively.

## [0.10.3] - 2026-05-08

### Fixed
- `cortex-weekly` (Source D, Source E): username matching is now strictly
  literal. The skill no longer infers alternate identities (e.g. `jdoe` is
  NOT treated as a variant of `johndoe`) or accepts substring matches. If
  no activity entry has `user` exactly equal to the configured username,
  the source returns zero bullets for that section. Prevents false-positive
  support / issue-tracker entries from being attributed to users with
  similar-looking names.
- New optional config key `weekly.css_username` (default: same as
  `weekly.gitlab_username`) for users whose support-system SSO differs from
  their GitLab username.
- `cortex-weekly` (Source F, Source G): chat/mail bullets now wrap
  `@username` in backticks (e.g. `` `@coworker` `` instead of `@coworker`)
  so GitLab does not turn them into mention notifications when the weekly
  is pasted into a wiki / MR / issue. Same content, no surprise pings.

## [0.10.2] - 2026-05-08

### Changed
- `cortex-weekly` (Source F — team chat): DM threads no longer auto-drop —
  they go through the same substance filter as public channels. Surviving
  DM threads attribute to `@username` (1:1) or `@user_a, @user_b[, @user_c]`
  (group DM with 2–3 others). 4+ other participants fall back to
  `[chat: DM]`.
- `cortex-weekly` (Source G — mail): 1-on-1 threads attribute to
  `@username` via the `[mail: <subject>] (@username)` shape. Multi-recipient
  threads keep `[mail: <subject>]`.
- `cortex-weekly` redaction rule scoped to customer info / external personal
  identifiers only. Internal company usernames are now allowed (and
  recommended for 1-on-1 attribution).
- `cortex-weekly`: same-title MR dedup. Within `fix.`, `feat.`, or `inbound.`,
  2+ MRs sharing an exact title collapse into one bullet of the form
  `<title> — [!N1](url) / [KEY1](url)、[!N2](url) / [KEY2](url)、...`.
  Single-MR cases keep their existing shape.

### Notes
- Past weekly reports are not regenerated.
- Plugin consumers who relied on the strict-redaction rule (e.g., publishing
  weeklies externally) should review before publishing or fork the skill.

## [0.10.1] - 2026-05-06

### Changed
- `cortex-vec`: summary model upgraded from `gpt-4o-mini` to
  `gpt-5.4-mini`. The new model produces tighter bilingual summaries
  with cleaner inline gloss (e.g. `retrieval recall（檢索召回率）`)
  and no longer leaks prompt-rule examples into output.
- `cortex-vec/store.py`: `_generate_summary()` now uses
  `max_completion_tokens=400` (replaces deprecated `max_tokens`) and
  passes `reasoning_effort="none"` — required for the gpt-5.4 family.
- `cortex-vec` bumped to `0.3.1`.

### Notes
- Existing Chroma `::summary` entries are not regenerated automatically;
  they continue to reflect summaries written by `gpt-4o-mini`. Newly
  added/updated documents will use `gpt-5.4-mini`.
- The embedding model (`text-embedding-3-small`, 1536 dim) is unchanged;
  no Chroma collection rebuild is required.

## [0.10.0] - 2026-05-04

### Added
- **Weekly report — team-chat source** (`skills/cortex-weekly`): Source F
  pulls self-authored chat posts via `chat_my_recent_activity`,
  aggregates by `thread_id`, drops social chatter / MR-link broadcasts /
  DM noise, and emits substantive technical contributions into
  `inbound.` as `[chat: <channel>]: topic → 我的貢獻`.
- **Weekly report — mail source** (`skills/cortex-weekly`): Source G
  reads the Sent folder (`mailbox_id = -4`) instead of the unfilterable
  INBOX, fetches each thread via the mail MCP, drops HR / calendar /
  mass-announcement / logistics replies, and emits work-substantive
  threads into `inbound.` as `[mail: <subject>]: topic → 我的回應`
  (with `Re:` / `Fwd:` prefix stripping).
- `agents/weekly-compiler` allowed-tools extended with
  `chat_my_recent_activity` plus the mail-mailbox, mail-thread, mail-fetch,
  and support-ticket MCP tools.

### Changed
- `references/draft-template.md` documents the inbound shapes for
  chat and mail, with a worked example covering both sources.
- Cross-source dedup rule added to Step 4: chat/mail entries that merely
  announce or coordinate around an MR / issue / support ticket already
  represented elsewhere are dropped.
- Frontmatter description for `cortex-weekly` lists chat and mail
  alongside Raw/, GitLab, and support tickets as report inputs.

### Fixed
- `references/draft-template.md` previously cross-referenced "Source C
  filter" for the tracker-issue reply rule; corrected to "Source D filter".

## [0.9.2] - 2026-04-28

### Added
- **Proactive cortex triggering** — three-layer enforcement so the model
  consults the vault before guessing or asking, instead of waiting for
  explicit "查 cortex" phrases:
  - `skills/cortex-query` description gains proactive trigger clauses
    (ongoing projects, internal tooling, prior-work topics).
  - New `skills/using-cortex` meta-skill establishes vault-first
    discipline at conversation start, regardless of SessionStart menu
    choice (option 4 no longer bypasses the vault).
  - `hooks/scripts/session-start-inject.sh` injects Notes/ and Projects/
    topic list as grounding evidence so topic-match triggers fire.

## [0.9.1] - 2026-04-21

### Changed
- Transcript filter renders Raw/ with plain-text section markers
  (`### Claude`, `### User`, `> [tool]`) instead of emoji, aligning Raw
  output with user preference for emoji-free content. Marker strings are
  factored into `TOOL_HDR` / `CLAUDE_HDR` / `USER_HDR` constants so render
  and detection stay in sync.

## [0.9.0] - 2026-04-17

### Added
- **Transcript filter engine** — TOML-driven pipeline that scrubs session
  transcripts before they are written to `Raw/` (`feat(filter): add TOML-driven
  transcript filter engine`).
- Command-specific transcript filters so noisy tool outputs from a given
  slash-command don't pollute Raw records.
- Bash volume-analysis helpers for inspecting filter rejection ratios.

### Changed
- `Stop` hook now runs the filter pipeline between session capture and Raw
  export, so Raw files stay closer to real signal.

## [0.8.0] - 2026-04-16

### Added
- **`/cortex:broadcast` command + `cortex-broadcast` skill** — llm-wiki style
  ingest that conversationally updates related existing pages when a Raw has
  been distilled.
- `distill` gained a *Step 9 — Ask broadcast now?* so a finished distill can
  chain into broadcast without leaving the flow.
- `evolve` now appends an entry to `log.md` before committing.
- `genesis` creates `log.md` during vault initialization.

### Changed
- `distill` upgraded to two-stage assessment with a `pending-merge` outcome
  for content that needs broadcast reconciliation.

### Fixed
- `broadcast`: zero-candidate branch and pending-merge append clarified.
- `distill`: log-append mechanism and interactive outcome mapping clarified.

## [0.7.0] - 2026-04-15

### Added
- `/cortex:weekly` aligned to the Friday-meeting cycle with a tighter draft
  format and new `inbound.` section alongside `fix.` / `feat.` / `misc.`.
- `references/draft-template.md` plus a leaner `SKILL.md`.

### Changed
- Weekly classifies by **tracker issue type**, not commit type — matches how
  the Friday meeting is actually structured.
- `distill` removed `distill-state.json`; the `<!-- distilled: -->` marker is
  now the single source of truth.

### Performance
- `SessionStart` hook defers `Raw/` scanning until the user explicitly picks
  the "process backlog" option.

### Fixed
- Session-start prompt now correctly injects the vault path.

## [0.6.0] - 2026-04-14

### Added
- Interactive menu on `SessionStart` with vault status detection (weekly
  present? backlog in `Raw/`? etc.) so the first reply can offer concrete
  choices instead of a static greeting.

## [0.5.0] - 2026-04-13

### Added
- **Dual-vector embedding** in `cortex-vec` — stores both the raw document
  embedding and a bilingual summary embedding, improving recall for mixed
  zh/en queries.
- Bilingual summary generation via `gpt-4o-mini`.
- Search dedup across the two vector spaces.

### Changed
- `Weekly/` excluded from the vector index (it's derived output, not source
  knowledge).
- Summary prompt switched to Traditional Chinese output for Chinese-context
  notes.

## [0.4.1] - 2026-04-12

### Fixed
- `SessionStart` hook now prompts the model to ask about memory loading in
  its first reply, instead of relying on the user to remember to mention it.

## [0.4.0] - 2026-04-11

### Added
- **`cortex-vec` as a proper Python package** (was an ad-hoc shell script):
  config, parser, store, and CLI modules; editable install via
  `pip install -e ./cortex-vec`.
- ChromaDB-backed vector store with OpenAI `text-embedding-3-small`.
- `/cortex:query` rewritten around vector-first search with grep fallback.
- `/cortex:distill` gained value assessment and dedup checks.
- `/cortex:evolve` now upserts into the vector store after writing markdown.

### Changed
- `SessionStart` hook rewritten as a lazy-loading prompt — memories are
  surfaced on demand rather than eagerly injected at every session start.
- Switched embedding model from local sentence-transformers to OpenAI
  `text-embedding-3-small`.

### Removed
- Legacy `build-repo-index.sh` script, replaced by `cortex-vec export-repo-index`.
- Old monolithic `cortex-vec` shell script.

## [Earlier versions]

Pre-0.4.0 history lived in individual commits without a formal changelog.
Major themes:
- 0.3.x — first `_repo_index.json` for session-start repo lookup.
- 0.2.x — vault structure split into `Raw/`, `Notes/`, `Projects/`, `Weekly/`.
- 0.1.x — initial plugin skeleton with `evolve`, `distill`, and `weekly`
  commands running against flat markdown.

