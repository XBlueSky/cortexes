![Cortexes](docs/images/logo.png)

<h1 align="center">Cortexes</h1>

<p align="center">
  Personal knowledge vault plugin for Claude Code — session recording, memory distillation, semantic retrieval.
</p>

<p align="center">
  <a href="LICENSE"><img alt="License: Apache 2.0" src="https://img.shields.io/badge/License-Apache_2.0-blue.svg"></a>
  <a href="https://cortexes.pages.dev"><img alt="Website" src="https://img.shields.io/badge/website-cortexes.pages.dev-000"></a>
  <img alt="Claude Code plugin" src="https://img.shields.io/badge/Claude_Code-plugin-d97757">
  <a href="CONTRIBUTING.zh-TW.md"><img alt="PRs Welcome" src="https://img.shields.io/badge/PRs-welcome-brightgreen.svg"></a>
</p>

<p align="center">
  <sub><a href="README.md">English</a> · <a href="README.zh-TW.md">繁體中文</a></sub>
</p>

## What It Does

Cortexes 把你的工作記憶變成可搜尋的知識庫。每次 Claude Code session 結束時自動記錄，之後可以提煉、檢索。

![Cortexes 的循環：session 開始時回想、工作時搜尋、結束時記錄，之後提煉並 broadcast 回 vault](docs/images/lifecycle.svg)

- **自動記錄** — session 結束時產出完整報告（commits、發現、決策），存到 vault
- **語意搜尋** — 用 OpenAI embedding + ChromaDB，中英文混合搜尋
- **知識提煉** — 從 Raw session dump 萃取踩坑知識、內部慣例、關鍵決策
- **Memory Injection** — 開 session 時偵測當前 repo，詢問是否載入相關記憶

**設計哲學：** Vault 是 source of truth（純 markdown + git），vector store 是可重建的衍生索引。

## 在你的電腦上執行什麼、哪些資料會離開

Cortexes 不只是 skills 和 commands：每個 session 都有兩個 hook 和一個 hooks module
在你的電腦上執行程式碼；`cortex-vec` CLI 在你提供 key 時會呼叫模型 API。

| 時機 | 執行什麼 | 在本機讀寫什麼 | 哪些資料離開你的電腦 |
|------|----------|----------------|----------------------|
| Session 開始 | `hooks/scripts/session-start-inject.sh`（bash、`jq`、`git`） | 讀 `~/.cortex/config.json`、vault 中 `Notes/` 與 `Projects/` 的頂層名稱、待載入的 takeoff 交接；計算 vault 未推送的 commit 數；把選單寫到 `$CLAUDE_PLUGIN_ROOT/.deck/<session_id>.json` | repo 名稱、vault 路徑、主題名稱與交接摘要進入 session context，由 Anthropic 以你自己的帳號處理 |
| Session 開始（僅新 session、僅 `pip` 安裝的 `cortex-vec`） | `hooks/scripts/cvec_sync.py`（python3） | 已安裝的 CLI 與 plugin 內附的版本不同時，在背景以 `pip install --no-deps --force-reinstall` 重裝內附的那份；狀態與 log 在 `~/.cortex/cvec-sync/` | pip 快取中沒有 `setuptools` build backend 時，可能從你設定的套件索引（預設 PyPI）下載 |
| Session 進行中 | `hooks/deck.tsx`（hooks module） | 從 session context 或上述 deck 檔讀取選單，畫成選單列 | 無 |
| Session 結束 | `hooks/scripts/session-end-record.sh` 與 `filter-transcript.py`（bash、python3） | 讀取 session transcript、過濾、替換形似憑證的字串，寫入 vault 的 `Raw/`，移除同一段對話較早的快照，並 commit 到 vault 的本機 git repo | 超過 12 KB 的文字區塊（每個 session 最多 5 個）經由你自己的 `claude` CLI 送到 Anthropic 分類（`CORTEX_NO_CLASSIFIER=1` 可關閉）；只有開啟 `git.auto_push`（預設關閉）時才會 `git push` 到你的 remote |
| 建索引或搜尋時 | `cortex-vec` CLI | `~/.cortex/` 下的索引 | 只有設定 `OPENAI_API_KEY`（或 `models.*.api_key_env` 指定的變數）時，vault 頁面內容才會送到 OpenAI 或你在 [`models`](#models) 設定的 endpoint |

記錄是自動的；設定 `CORTEX_SKIP_RECORD=1` 可略過某個 session。Cortexes 作者收不到任何
資料：沒有伺服器、沒有帳號、沒有 telemetry。完整的資料流見 [`PRIVACY.zh-TW.md`](PRIVACY.zh-TW.md)。

## Quick Start

### 1. 安裝 plugin

```bash
# 先加 marketplace，再從中安裝 plugin
/plugin marketplace add https://github.com/XBlueSky/cortexes.git#plugin
/plugin install cortexes@cortex
```

Marketplace 名稱是 `cortex`，其中的 plugin 是 `cortexes`，所以安裝 id 是
`cortexes@cortex`。Marketplace 名稱刻意沿用 1.x，既有的 `marketplace add`
註冊才不會失效。

### 2. 安裝 cortex-vec CLI

CLI 已發佈在 PyPI，套件名
[`cortex-vec`](https://pypi.org/project/cortex-vec/)：

```bash
# 建議：用 uv 做隔離的工具安裝
uv tool install cortex-vec

# 或用 pip
pip install cortex-vec
```

plugin 更新後用 `uv tool upgrade cortex-vec`（或 `pip install -U
cortex-vec`）升級。`/cortexes:genesis` 會檢查 CLI 是否已安裝，缺少時主動
提供安裝指令。想跑尚未釋出的開發版，可改從 repo 安裝：

```bash
uv tool install "git+https://github.com/XBlueSky/cortexes.git@plugin#subdirectory=cortex-vec"
```

用 `pip` 安裝的 CLI 也會自動跟上：已安裝的 `cortex-vec` 與 plugin 附帶的版本
不同時，下一個 session 會在背景重裝 plugin 附帶的那份（來源是 plugin 本身；pip
快取中沒有 `setuptools` build backend 時仍可能從套件索引下載），並在選單
最上方顯示（「正在更新」，完成後顯示一次「已更新」）。重裝失敗時，每個 session
都會提示 log 路徑與手動指令，直到修好為止。`uv tool` 安裝在 session 的 `python3`
之外，editable 安裝（`pip install -e`）由你自己管理，這兩種都不會被同步。檢查需要
`timeout`（macOS 可用 Homebrew 的 `gtimeout`），沒有時會略過。

`OPENAI_API_KEY` 是**選用的**。設定它會啟用 embedding，也就啟用語意
（向量）搜尋。不設定也不會壞掉：`search` 會走本機 BM25 索引，完全在你的
機器上跑，不會有任何資料送往 OpenAI。

### 3. 初始化

```bash
/cortexes:genesis /path/to/your/vault
```

這會設定 vault 路徑、author 資訊，並建立語意索引。

### 4. 開始使用

```
「存到 cortex」     → 手動存入知識
「查 cortex」       → 語意搜尋 vault
「提煉」           → 從 Raw/ 萃取知識
「broadcast」      → 把新 Raw 融合進既有頁面
```

## 從 1.x 升級到 2.0

2.0.0 把 **plugin** 從 `cortex` 改名為 `cortexes`。你的 vault、設定與索引都
不動 — 沒有任何資料需要遷移。

1. **更新 marketplace。** 在 Claude Code 執行
   `/plugin marketplace update cortex`（或移除後重新 add）。
2. **開一個新 session。** Marketplace manifest 帶了 `renames` 映射
   （`cortex` → `cortexes`），改名會自動接續：update 會把你已啟用的 plugin
   重新指向 `cortexes@cortex`，下一次 session 啟動時就會實體化為 2.0.0，
   **不需要**先解除安裝再裝一次。這兩步之間，`/plugin` 可能還會列出舊的
   `cortex` 那一列並標註 `Renamed to "cortexes" in the "cortex" marketplace`
   —— 那是 migration 已排定，不是錯誤。真的要從頭重裝時，id 是
   `/plugin install cortexes@cortex`。
3. **改用新的指令前綴。** `/cortex:*` 已不再解析，全部移到 `/cortexes:*`
   （`/cortexes:genesis`、`/cortexes:evolve`、`/cortexes:distill`、
   `/cortexes:query`、`/cortexes:broadcast`、`/cortexes:takeoff`）。自然語言
   觸發詞不變 —「存到 cortex」「查 cortex」照常可用。
4. **vault 裡若還有 `Weekly/`，把還要用的內容搬走。** `Weekly/` 已不再屬於
   vault 分類：2.0 不會建立、不索引、不搜尋、也不列出它。它其實早就到不了了
   —— 週報 skill 在 0.22.0 移除，`Weekly/` 更早在 0.5.0 就退出索引 —— 所以
   這不影響你搜得到的東西。Cortexes **不會**搬動、改寫或刪除既有的
   `Weekly/`；還想留的內容請自己複製到 `Notes/` 或 `Projects/`，慢慢來就好，
   沒搬的檔案會原封不動留在原地。
5. **順便升級 CLI。**

   ```bash
   uv tool upgrade cortex-vec    # 或：pip install -U cortex-vec
   ```

   這個 plugin 版本對應的是 `cortex-vec` 0.14.0。Weekly 的移除要靠 0.8.0 才會
   到 CLI 端 —— `search --help` 不再列出 `--type weekly`，`Weekly/` 也不再被
   歸類成 content type —— 0.9.0 補上了 cosine backfill 與檢索過濾的修正，
   2.1.0 的去重與帶範圍搜尋都靠它；0.10.0 則讓 stderr 安靜下來並為 exit code
   分類，2.2.0 的 query skill 會讀這些訊號；
   0.11.0 加上 `raw-map --find` 的分頁，2.3.0 的 distill skill 會用到；
   0.12.0 加上 2.4.0 文件說明的 `models` 區塊；
   0.13.0 加上 2.5.0 文件說明的 `http` embedding type 與 `models.rerank` 的 endpoint type；
   0.14.0 加上 2.6.0 的 query skill 會用到的時間詞解析與 `--since` / `--until`。舊版 CLI 仍可運作，但帶範圍的搜尋還是會
   漏出範圍外的頁面，只靠關鍵字命中的結果也還是回報 `0.00`。
6. **其他都沒變。** `~/.cortex/config.json`、vector/BM25 索引與快取、
   `CORTEX_*` 環境變數，名稱與路徑全部保留。不用重建、不用重新索引、
   不用改設定。

## 官網

線上文件與 changelog：<https://cortexes.pages.dev>（Cloudflare Pages，從 `.cc-marketspec/dist/manifest.json` 自動生成）。
本地 build 見 [`site/README.md`](site/README.md)。

## Commands & Skills

### Commands

| Command | Description |
|---------|-------------|
| `/cortexes:genesis` | 初始化 vault — 設定路徑、author、重建索引 |
| `/cortexes:evolve` | 手動存入知識到 Notes 或 Projects（同時寫 `log.md`） |
| `/cortexes:distill` | 提煉 Raw/ session 記錄到 Notes/Projects（map-first 導覽 + 兩階段評估 + pending-merge 出口） |
| `/cortexes:query` | 搜尋 vault — 語意搜尋（`cortex-vec`），並有 grep 與 BM25 fallback。執行這個指令本身就算明確要求，即使該 session 已選「直接開始工作」也會查 |
| `/cortexes:broadcast` | 把新 distill 的內容融合進相關既有頁面（llm-wiki 式 ingest） |
| `/cortexes:takeoff` | 交接接力棒 — curate 暫時、不進 git 的 hand-off,讓之後的 session 接續;一條工作線一支(`[topic]` / `resume [topic]` / `done [topic]` 子指令) |

### Skills（自動觸發）

| Skill | Trigger |
|-------|---------|
| cortex-evolve | 「存到 cortex」「記一下」「save to cortex」 |
| cortex-distill | 「提煉」「整理 raw」「distill」 |
| cortex-broadcast | 「broadcast」「merge pending-merge」「把這個融入 vault」 |
| cortex-takeoff | 「交接」「takeoff」「交棒給下個 session」「context 快滿了」 |
| cortex-query | 「查 cortex」「之前有記過」「cortex 裡有沒有」 |

### Hooks

| Hook | Event | Behavior |
|------|-------|----------|
| Session Report | SessionEnd | session 結束時先經 TOML transcript filter 過濾，再寫到 Raw/ |
| Memory Injection | SessionStart | 互動式選單：偵測 vault backlog 狀態後詢問下一步 |
| Deck | hooks module（`hooks/deck.tsx`） | 把 SessionStart 選單畫成 prompt 上方的一條 band（數字 1–9 直接按鈕），並在每個 context window 用量達 70% 時提示一次 takeoff 交接。沒有這個 module 時，model 照舊顯示文字選單 |

> **錄製是自動的。** 每個超過 4 KB 的 session 在結束時都會寫進你的
> vault，不會逐次詢問。設定 `CORTEX_SKIP_RECORD=1` 可跳過某次 session；
> 完整的擷取內容、排除項目，以及哪些資料會離開你的機器，見
> [`PRIVACY.zh-TW.md`](PRIVACY.zh-TW.md)。

#### Transcript Filter（0.9.0+）

SessionEnd hook 在寫進 Raw/ 前會跑一條 TOML-driven filter pipeline，把不具知識價值的
tool 輸出（例如 `ls`、卷冊清單、重複的 build log）過濾掉——你可以針對個別 slash
command 寫客製 filter，讓 Raw 存下來的是真正有訊號的內容。

## Architecture

![Cortexes 架構：plugin、vault、衍生索引，以及兩個選用的模型 API](docs/images/architecture.svg)

```
cortex repo
├── plugin branch (orphan)     ← Claude Code plugin（本檔案所在）
└── main branch                ← Obsidian vault 資料

~/.cortex/
├── config.json                ← genesis 產生的設定
└── vectorstore/               ← ChromaDB 語意索引（local only，不在 git）
```

### Vault Structure

```
Raw/YYYY/MM/DD/                ← session dumps（完整，按需提煉）
Notes/<category>/              ← 提煉後的技術知識
Projects/<repo-name>/          ← 以 repo 為主的專案筆記
_index.md                      ← 全 vault 摘要索引
log.md                         ← evolve/distill 的時序歷程
```

`_index.md` 的一致性沒有機器保證（頁面重整是唯一不經 skill 的路徑），稽核方法與
幾個會讓檢查靜默失效的 regex 陷阱見 [`docs/index-audit.md`](docs/index-audit.md)。

### Data Flow

```
每個 session:
  SessionStart → 提示有 memory 可用 → 使用者決定是否載入
  工作...
  session 結束 → SessionEnd hook → 過濾 → Raw/   （自動，不會詢問）

隨時:
  /cortexes:evolve    → Notes/Projects + _index.md + log.md + vector store
  /cortexes:query     → vector search → 精確讀檔

定期:
  /cortexes:distill   → Raw → Notes/Projects (+ pending-merge → broadcast)
  /cortexes:broadcast → pending-merge → 融合進既有 Notes/Projects
```

### Retrieval Strategy

![cortex-vec 的 hybrid 檢索：BM25、向量與 graph 三條流以 RRF 融合，可選 rerank](docs/images/retrieval.svg)

**Hybrid 檢索**（0.4.0+）— BM25 + vector 雙流，以 Reciprocal Rank Fusion（RRF, k=60）融合，預設權重 w_bm25=0.4 / w_vec=0.6：

- **BM25 流** — 精確詞彙匹配（函數名、repo 名、issue ID 等），搭配 jieba CJK 分詞支援中英混合查詢。索引持久化於 `~/.cortex/bm25/`，由 `rebuild`/`upsert`/`delete` 與 ChromaDB 保持同步。
- **Vector 流** — OpenAI `text-embedding-3-small` 語意搜尋，dual-vector（文件 body + 雙語 summary），覆蓋語意相近但詞彙不同的場景。
- **降級策略** — 未設定 `OPENAI_API_KEY` 或離線時，自動退化為 BM25-only，不再依賴 skill-layer grep fallback。

其他分層：

1. **Raw Search**（按需）— 只在追溯時查詢原始 session 記錄

## cortex-vec CLI

Vault 的語意索引工具，用 ChromaDB + OpenAI `text-embedding-3-small`，搭配
`gpt-5.4-mini` 產雙語 summary 作為第二組 embedding（dual-vector）以提升中英混合
查詢的 recall。

```bash
cortex-vec status                          # 查看索引狀態
cortex-vec rebuild                         # 完整重建索引
cortex-vec search "nginx certificate"      # 語意搜尋
cortex-vec search "oauth" --repo acme-core # 按 repo 過濾（只窄化 Projects/，Notes/ 恆通過）
cortex-vec search "sharing" --type project # 按類型過濾
cortex-vec upsert Notes/Nginx/new.md       # 新增/更新單一文件
cortex-vec delete Notes/Nginx/old.md       # 刪除文件
```

`upsert` 與 `delete` 吃的是相對於 vault 根目錄的路徑。vault 裡的絕對路徑也可以，會用相對路徑建索引，跟 `rebuild` 給這篇筆記的 id 相同。vault 外的路徑會報錯。

### 查詢中的時間詞

查詢裡指名時間的詞（「2026 年 8 月 nginx」、「上個月 nginx」、「上週」、「3 天前」、「last week」）會被讀成一個日期區間：這段詞會從各串流比對的文字中移除，每條串流改提供 20 頁而不是 n 頁，在區間內「存活」的頁面（在區間結束前建立、在區間開始當天或之後仍有更新）排在前面，彼此維持原本的順序。這是偏好而不是過濾，讀錯只會改變排序，不會讓結果變空；這類查詢會跳過 [recency 串流](#recency-串流)。「最近」、「recently」這類模糊的詞仍當成文字，`CVE-2026-42945` 這類 token 也不會被當成日期。stderr 會印出 `time window: <start>..<end>`。

`--since YYYY-MM-DD` / `--until YYYY-MM-DD` 可以明確指定區間，`--no-time` 關閉解析。頁面的建立日期來自 BM25 索引；升級後跑一次 `cortex-vec rebuild --bm25-only`。

> 在作者的 vault 上量測：六題指名月份的查詢 R@5 從 0.56 升到 0.83；其他 eval 查詢集沒有任何時間詞，排序也沒有變化。

### Hybrid 檢索（0.4.0+）

`cortex-vec search` 現在預設走 BM25 + vector RRF hybrid，兼顧精確詞彙與語意相似度：

```bash
cortex-vec search "nginx certificate"           # hybrid（預設）
cortex-vec search "nginx certificate" --no-bm25 # 只走 vector（debug/eval 用）
cortex-vec search "nginx certificate" --no-vector # 只走 BM25（debug/eval 用）
cortex-vec status                               # 同時顯示 vector 與 BM25 entry 數量
```

### 提煉導覽指令（1.0.0+）

`/cortexes:distill` 靠這組唯讀指令走訪一份 Raw,**全程不把整個檔案載入 context**。
每份 Raw 只被解析一次成為 gap-free、無重疊的 source partition;`raw-span` 是唯一
會回傳原始文字的 reader,每一頁都有硬上限,因此超大 session 會以 bounded 續頁分批
提煉,而不會撐爆 context:

```bash
cortex-vec distill-queue --root <vault>/Raw --stat        # 開批次前先看每份 Raw 的各級投影大小
cortex-vec raw-view <raw.md>                              # budget-bounded 的 L0–L3 投影
cortex-vec distill-plan start <raw.md>                    # 開一個 coverage/budget plan → plan_id
cortex-vec raw-map  <raw.md> --plan-id <id>               # 導覽卡片(kind/大小/範圍/anchors)
cortex-vec raw-span <raw.md> --plan-id <id> --span-id <n> # 精確原始文字,一次一頁 bounded
cortex-vec distill-plan status --plan-id <id>             # coverage 與 no-insight gate 狀態
```

每份 Raw 的 plan 存於 `$XDG_CACHE_HOME/cortex/distill-plans/`,由 `active.json`
指標強制同一時間只有一份 active Raw(atomic write、user-only 權限,遇到損毀或身分
漂移時 fail-closed)。

### 回收重複的 Raw 快照(1.1.0+)

SessionEnd 在同一場對話裡會觸發多次(`/clear`、離開後 `--resume`),每次都重新過濾
同一份持續增長的 transcript,因此較早的 Raw 都是最新那份的嚴格前綴。現在 hook 會自動
移除它們;這個指令是手動版本,也是清理 1.1.0 之前留下的積壓的唯一方式:

```bash
cortex-vec reclaim-superseded --root <vault>/Raw            # 列出整個 queue 裡的重複快照
cortex-vec reclaim-superseded --root <vault>/Raw --apply \
  --vault <vault>                                           # 移除它們(以 git rm 進 staging)
```

候選只來自未提煉的 queue——已帶 `<!-- distilled: -->` marker 的 Raw 絕不會被動到——
而且候選必須是存活者的前綴,所以失敗模式永遠是「重複的留下來」,不會是「內容遺失」。

### 檢索評測

```bash
# Step 1：讓 LLM 草擬候選查詢，人工審閱並確認 gold paths 後才能使用
cortex-vec eval propose --queries eval-data/cortex-vault-v1.jsonl

# Step 2：跑所有 adapter，印出 NDJSON 結果，並寫 markdown 評分表
cortex-vec eval run \
  --queries eval-data/cortex-vault-v1.jsonl \
  --adapters grep,vector,bm25,hybrid \
  --k 5 \
  --out docs/benchmarks/$(date +%Y-%m-%d)-cortex-vault-v1.md
```

支援的 adapter：`grep` / `vector` / `bm25` / `hybrid`，以及 `hybrid-recency`（強制開啟 [recency 串流](#recency-串流) 的 hybrid）。
評測指標：P@5 / R@5 / MRR / hit。

查詢也可以列出 `stale` 頁面，也就是被 gold 頁面取代的舊頁面：

```json
{"id": "c-001", "query": "nginx reload 留下殘留 socket", "type": "currency", "gold": ["Projects/nginx/reload socket 修正.md"], "stale": ["Projects/nginx/reload socket 暫時解法.md"]}
```

這類查詢的評分表會多一欄 **Currency win**：在前 k 筆中，最佳 gold 頁面排在所有 stale 頁面之前的比例（stale 頁面不在前 k 筆算贏，gold 頁面不在前 k 筆算輸）。

### 進階檢索（預設關閉）

以下增強功能預設全部關閉，需明確設定才會啟用。**開啟前後請務必用 `cortex-vec eval run` 量測 P@5 / R@5 / MRR 的 lift**，再決定哪些值得設為預設開啟、哪些應該回退。

#### Synonym 展開

由 config `retrieval.synonym_weight`（`0` = 關閉；建議試 `0.7`）控制。BM25 流會把命中同義詞的文件以該權重加分，讓「OAuth」可以命中「SSO / 授權 / auth」等同義詞。

同義詞表位於 `cortex-vec/src/cortex_vec/synonyms.py`（內含常見中英技術詞），可自行擴充。

#### Wikilink graph-boost

透過 `cortex-vec search --graph`（或 config `retrieval.graph: true`）啟用。把「命中結果的 `[[wikilink]]` 鄰居」當成**第三條 RRF 串流**融合進來——可把「被明顯命中的筆記連到、自己卻不直接匹配 query」的相關筆記浮上來（連 vector/BM25 漏掉的鄰居也能補進結果）。

可調整的細部參數：`retrieval.graph_hops`（傳播跳數）、`retrieval.w_graph`（graph 串流在 RRF 的權重，預設 `0.3`）、`retrieval.graph_top_k`（取前幾筆命中當 BFS 種子）。

> 採 rank-based RRF 融合（非加法 boost），所以**對一般查詢中性、不傷排序**，只在「連結型」查詢補 recall。eval 量過：20 題一般 corpus 開/關無差、wikilink-stress corpus R@5 0.50→0.667。

#### LLM rerank

透過 `cortex-vec search --rerank`（或 config `retrieval.rerank: true`）啟用。對初步 hybrid 結果的前 `retrieval.rerank_window`（預設 15）筆，呼叫 chat 模型（有設 `retrieval.rerank_model` 就用它，否則用 `models.chat.model`，預設 `gpt-5.4-mini`）重新排序，以 LLM 判斷相關性取代純分數排名。任何失敗（API error / timeout）均自動回退原 RRF 順序，不影響搜尋可用性，並在 stderr 留下一行 `rerank failed … order unchanged`。

`models.rerank.type` 設成 `endpoint` 時（見 [Models](#models)），同一個視窗改送到那個 rerank endpoint，每筆結果是一段 `title — summary` 文字，依 `relevance_score` 重排。endpoint 沒打分的結果照原順序排在有分數的後面。失敗時的處理相同。

#### max-per-repo 多樣化

由 config `retrieval.max_per_repo`（`0` = 不限）控制，限制同一 repo 在前 k 結果中最多出現幾筆，避免某個大型 repo 淹沒其他來源的結果。

#### Recency 串流

透過 `cortex-vec search --recency`（或 config `retrieval.recency: true`）啟用。每個頁面都帶一個日期：frontmatter 的 `updated`、`created`、`date` 與最後一次 git commit 中最新的那個（broadcast 修改頁面時不會更新 `updated`，commit 是這些修改唯一的痕跡）。`upsert` 一個有未提交修改的頁面時用今天的日期。其他串流的前 n 筆結果依日期由新到舊排序，當成另一條 RRF 串流融合，權重為 `retrieval.w_recency`（預設 `0.5`）。

這條串流只重排前 n 筆：哪些頁面入選不會改變，所以一個較新但匹配度低的頁面擠不掉相關的舊頁面。RRF 看的是名次，所以它只在其他串流意見分歧時起作用，無法推翻 vector 與 BM25 一致偏好的舊頁面。`w_recency` 要大於 `w_vec - w_bm25`（0.2），否則不會改變任何排序。`score` 仍是向量 cosine，distill 與 broadcast 的門檻不受影響。同時開啟 rerank 時，`llm` 類型的 rerank 會看到每個候選的日期，並被告知兩個講同一主題且內容衝突的頁面優先選較新的；`endpoint` 類型只依文字打分。

日期存在 BM25 索引裡：升級後跑一次 `cortex-vec rebuild --bm25-only` 補上日期（免費，不呼叫 embedding）。搜尋結果每筆都帶 `date` 欄位。

> 在作者的 vault 上量測：8 題人工標註的「頁面已被取代」查詢，currency win 從 0.375 升到 0.625，一般查詢集沒有變化；但一題指名過去某個月份的查詢，答案從第 1 名掉到第 3 名，而同時開 rerank 時，提升被 reranker 的雜訊吃掉。所以預設關閉。

#### Embedding context

config `retrieval.embed_context: true`。body 向量改用「標題、一行脈絡（`[project | repo: nginx | tags: … | 2026-11]`）、內文」來產生，讓指名 repo、分類或月份的查詢更接近該頁面。儲存的文字仍是標題 + 內文，所以搜尋顯示的內容不變。只影響開啟後才索引的頁面；其餘頁面要跑 `cortex-vec rebuild`。

> 在作者的 vault 上量測：一般查詢集沒有變化，同義詞查詢變差（R@5 0.40 → 0.10），指名月份的查詢也變差（MRR 0.71 → 0.60）。預設關閉，保留給量測結果可能不同的 vault。

#### 完整 `retrieval` 設定範例

以下為 `~/.cortex/config.json` 中 `retrieval` 區塊的進階鍵與其預設值：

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

`rerank_model` 是刻意省略的：沒設定時 rerank 用 `models.chat.model`（見 [Models](#models)）。只有想讓 rerank 用不同於產生摘要的模型時才需要設定。它只屬於預設的 `llm` 類型 rerank：`models.rerank.type` 設成 `endpoint` 時寫了它就是設定錯誤（exit code 3），endpoint 的模型寫在 `models.rerank.model`。

搭配 CLI flag 的用法：

```bash
# 開啟 graph-boost + rerank（一次性測試）
cortex-vec search "OAuth token" --graph --rerank

# 設定 synonym_weight 後跑 eval 確認 lift
cortex-vec eval run \
  --queries eval-data/cortex-vault-v1.jsonl \
  --adapters hybrid \
  --k 5 \
  --out docs/benchmarks/$(date +%Y-%m-%d)-synonym-0.7.md
```

## Configuration

`~/.cortex/config.json`（由 genesis 產生）：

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

`git.commit_trailer`（選填，預設空字串）：非空時，distill 與 evolve 會把這段文字接在
commit message 的最後一行，給 git hosting 要求 commit message 帶特定 trailer 的情況用。
只有 distill 與 evolve 這兩種會新增 Notes / Projects 頁面的 commit 會加；SessionEnd 的
raw commit 與 broadcast 不加。

raw commit 不需要 trailer，因為 Raw 在擷取時就已經處理過兩件會讓 git hosting 拒收的事：
換行字元統一成 `\n`，以及憑證形狀的字串（GitLab PAT、OpenAI / Anthropic key、AWS key、
JWT、session cookie、curl 與 Authorization 標頭的帳密、URL 內的密碼、緊接在 `password`／`密碼`
之後且含數字的值、`*_TOKEN=` 類環境變數值）換成 `REDACTED` 佔位；Raw 開頭的 audit 註解會記 `redactions=N`。

`auto_push` 失敗時不再靜默：遠端的錯誤訊息會附加到 `~/.cortex/push-failures.log`，
下一個 session 的開場狀態列也會顯示「有 N 個 commit 尚未推送」。

### Models

預設所有模型呼叫都送往 OpenAI：embedding 用 `text-embedding-3-small`，摘要、`eval propose` 與 LLM rerank 用 `gpt-5.4-mini`。`~/.cortex/config.json` 裡選用的 `models` 區塊可以把三個接點（embedding、chat、rerank）中的任何一個指到別的 endpoint。每個鍵都可以省略，以下就是預設值：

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

| 接點 | `type` | 連到哪裡 | 備註 |
|------|--------|----------|------|
| `embedding` | `openai` | 任何 OpenAI 相容的 `/embeddings` endpoint | |
| `embedding` | `http` | 接受 `POST {base_url}/embeddings`、以 bearer key 驗證的 endpoint | 給回應不是 OpenAI 格式的 gateway 用。回應可以是 OpenAI 的 `data` 清單、`{"embedding": [[…]]}` 或 `{"embeddings": [[…]]}`。需要 URL：`base_url`，沒寫就用 `OPENAI_BASE_URL` |
| `chat` | `openai` | OpenAI 相容的 chat completions endpoint | 模型必須接受下面的 chat 參數 |
| `chat` | `azure` | Azure OpenAI | `model` 是 deployment 名稱；`base_url` 與 `api_version` 必填。deployment 必須接受下面的 chat 參數 |
| `rerank` | `llm` | `chat` 接點的 endpoint 與 client | 模型是 `retrieval.rerank_model`，沒設就用 `models.chat.model`。不接受其他欄位 |
| `rerank` | `endpoint` | 接受 `POST {base_url}/rerank`、以 bearer key 驗證的 endpoint | body 是 `{"query": …, "documents": […]}`，`model` 有設才帶。回應是放在 `results` 或 `data` 底下的 `index`／`relevance_score` 清單；可以只替部分文件打分，但一筆分數都沒有算失敗。需要 URL：`base_url`，沒寫就用 `OPENAI_BASE_URL`。`model` 預設不設；`api_key_env` 預設是 `OPENAI_API_KEY` |

- **`base_url`** — 省略時沿用 OpenAI SDK 的預設，包含 `OPENAI_BASE_URL` 環境變數。`http` 類型的 embedding 與 `endpoint` 類型的 rerank 自己呼叫 endpoint，所以一定要有 URL：先用區塊裡的 `base_url`，沒寫就用 `OPENAI_BASE_URL`，而且必須是帶主機名稱的 `http://` 或 `https://` URL。兩者都沒有、或值不是這樣的 URL，就是設定錯誤：每個讀 `models` 的指令都會以 exit code 3 結束，`search`、`status`、`delete` 也一樣，不會退回 BM25（`endpoint` 類型的 rerank 即使沒開 rerank 也是如此）。所以區塊沒寫 `base_url` 時，每個指令的環境裡都要有 `OPENAI_BASE_URL`。區塊裡有寫 `base_url` 時以它為準，所以想用 `OPENAI_BASE_URL=… cortex-vec …` 讓單一指令改走另一台 gateway，就不要把它寫進區塊。
- **`api_key_env`** — 填的是存放金鑰的環境變數**名稱**，只能用大寫字母、數字與底線。金鑰本身不會寫進 `config.json`。
- **`max_input_tokens`**（只用於 `embedding`，正整數）— 送給 embedding 模型的文字上限，以估計的 token 數計。較長的頁面會先截到這個長度再產生 embedding；儲存的文字與 BM25 索引仍涵蓋整頁。預設 7000，比 `text-embedding-3-small` 的 8191 留了餘裕。輸入較短的模型要調低，例如 512 token 的模型設 `480`；輸入較長的模型可以調高，例如 32k 的模型設 `30000`，否則長頁面只有開頭會被 embed。截斷頁面時，每次執行會在 stderr 提示一次。估計方式不用 tokenizer：CJK 字元每字算 1.5 token，其他文字每字算三分之一 token，所以請比模型的實際上限留一點餘裕。
- **`retrieval.rerank_model`** 只屬於 `llm` 類型的 rerank。`models.rerank.type` 是 `endpoint` 時寫了它就是設定錯誤（exit code 3）；endpoint 的模型寫在 `models.rerank.model`。
- **Chat 參數** — 每一次 chat 呼叫（摘要、`eval propose`、LLM rerank）都會帶 `max_completion_tokens` 與 `reasoning_effort: "none"`，這是配合預設的 `gpt-5.4-mini` 設的，目前不能調整。模型或 endpoint 若不接受其中任何一個，每次 chat 呼叫都會失敗：摘要退回「標題 + tags」並在 stderr 印出警告，rerank 則維持原本的順序。
- **寫錯會立刻停下** — `models` 區塊有誤時（未知的接點、類型或欄位，或缺少必填欄位），`search`、`upsert`、`rebuild`、`status`、`delete` 與 `eval` 會以 exit code 3 結束並點名是哪個欄位。`rebuild --bm25-only` 不讀 `models`。

範例 — embedding 走 OpenAI 相容的 gateway，摘要用 Azure OpenAI：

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

範例 — embedding 走回應不是 OpenAI 格式的 gateway：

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

請求是 `POST https://llm.example.com/v1/embeddings`，header 為 `Authorization: Bearer <key>`，body 為 `{"model": "my-embedding-model", "input": ["…"]}`。10 秒內連不上、或 60 秒內沒有回應就放棄，不重試，也不跟隨轉址。金鑰取自 `api_key_env` 指名的變數；沒寫 `api_key_env` 時，送到這個 endpoint 的是 `OPENAI_API_KEY`。`base_url` 裡的 query 會保留在路徑之後：`https://llm.example.com/v1?code=…` 送出的是 `POST https://llm.example.com/v1/embeddings?code=…`。錯誤訊息會寫 HTTP 狀態，回應讀不懂時再加上它的頂層欄位名稱，但不會包含回應內文或 query，因為 endpoint 可能把金鑰回印出來。想看 endpoint 自己寫的原因，請用 `curl` 直接呼叫。

範例 — rerank 走 gateway 的 `/rerank` endpoint：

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

這只決定 rerank 怎麼打分，開關仍是 `--rerank` 或 `retrieval.rerank`。請求是 `POST https://llm.example.com/v1/rerank`，與 `http` 類型的 embedding 走同一套程式：逾時相同、不重試、不跟隨轉址，金鑰、`base_url` 裡的 query 與錯誤訊息的規則也相同。endpoint 不接受 `model` 欄位時，就不要寫 `model`。

**換 embedding 模型需要 rebuild。** 不同模型產生的向量無法互相比較，所以 index 會記下建立時用的 `type` 與 `model`（這個設定出現之前建的 index 視為 `openai` + `text-embedding-3-small`）。`models.embedding` 與它不相符時，`upsert` 會停下並說明修正方式，`search` 退回 BM25-only 並留下一條 note，`status` 顯示 warning。`cortex-vec rebuild` 會用現在的設定重新 embed 整個 vault。它先刪掉現有的向量，再一則一則 embed。中途停下時（例如新的 endpoint 失敗），向量 index 只會有停下前已經 embed 的筆記（在第一則之前就停下則是空的），直到 `rebuild` 成功為止；這段期間其他筆記只能靠 BM25 找到。BM25 index 要等 embed 全部完成才會重寫，所以 rebuild 失敗不會動到它。`type` 在 `openai` 與 `http` 之間切換也算換模型，即使模型名稱相同。只改 `base_url` 或 `api_key_env` 不需要 rebuild。

### Environment Variables

| Variable | Required | Description |
|----------|:--------:|-------------|
| `OPENAI_API_KEY` | No* | embedding、摘要與 rerank 的預設 API key；`models.*.api_key_env` 可以改指別的變數。`rebuild`/`upsert`/vector 搜尋時必填；未設定時 `search` 自動降級為 BM25-only |
| `OPENAI_BASE_URL` | No | 沒設 `models.*.base_url` 時由 OpenAI SDK 讀取；可把預設的 `openai` 類型指到 OpenAI 相容的 endpoint。`http` 類型的 embedding 在沒設 `models.embedding.base_url` 時也讀它，`endpoint` 類型的 rerank 在沒設 `models.rerank.base_url` 時也一樣 |
| `CORTEX_VAULT_PATH` | No | 只有 `session-start-inject.sh` 與 `takeoff.sh` helper 會讀。它**不是**通用的 vault 切換開關：`cortex-vec`、SessionEnd recorder，以及 evolve／distill／broadcast 這些 skill 一律從 `config.json` 解析 vault，BM25／向量索引也固定放在 `~/.cortex/` 之下 —— 指向第二個 vault 只會讓讀寫分裂在兩個 vault、卻共用同一份索引。真正的 multi-vault 設計另案處理，見 [#20](https://github.com/XBlueSky/cortexes/pull/20) |
| `CORTEX_SKIP_RECORD` | No | 設定時(例如 `=1`),SessionEnd hook 會跳過把此 session 記錄進 Raw/ — 供沒有提煉價值的 launcher/probe session 使用 |
| `CORTEX_NO_CLASSIFIER` | No | 設為 `1` 時,transcript filter 不會呼叫 LLM classifier,過大的區塊改為原樣保留。**只**停用 transcript filter 額外發出的巢狀分類呼叫；不影響一般 Claude Code session 處理,包括 SessionStart metadata,以及 commands／skills 載入的 vault 內容 |
| `CORTEX_FORCE_RECORD` | No | 設定時(例如 `=1`),即使 session 是 headless 啟動、會被 `sdk-cli` entrypoint 守門擋下,仍然錄製 — 供排程器那些「確實是工作」的 `claude -p` 執行使用 |
| `CORTEX_FILTER_TIMEOUT` | No | SessionEnd hook 等待 transcript filter 的秒數(預設 `600`)。填入非數值時退回預設值,而不是讓每個 session 都變成殘缺記錄 |

## Dependencies

| Package | Purpose |
|---------|---------|
| [ChromaDB](https://www.trychroma.com/) | 語意向量索引 |
| [OpenAI](https://platform.openai.com/) | text-embedding-3-small embedding model |
| [python-frontmatter](https://python-frontmatter.readthedocs.io/) | YAML frontmatter 解析 |
| pysqlite3-binary | SQLite 3.35+ 相容（系統 SQLite 太舊時需要） |

安裝：

```bash
uv tool install cortex-vec
```

## 隱私

Cortexes 是 local-first：vault 是你自己硬碟上的 Markdown，索引建在本機，
作者收不到任何東西——沒有伺服器、沒有帳號、沒有 telemetry。

但這跟「沒有任何資料離開你的機器」不是同一回事。Cortexes 是 Claude Code
plugin，所以 query、distill、broadcast 或 takeoff resume 讀到的 vault 頁面
會成為當前 session 的一部分，並在你自己的帳號底下由 Anthropic 處理——這是
一般的 Claude Code 處理，不是 Cortexes 的通道。SessionStart hook 另外會在
選單出現之前，把 repo 名稱、vault 路徑，以及你的 `Notes/`／`Projects/`
主題名稱放進該 context；頁面內容不會在那時被注入，但可能在你選了選單選項、
執行指令，或提出符合 `using-cortex` 訊號的請求之後才被載入。

由 plugin 自身程式碼發起的流程有三個，全部由你控制：Transcript filter 會
把過大的區塊（>12 KB，每次 session 最多 5 次）透過你自己的 Claude Code 送
給 Anthropic 做壓縮分類——`CORTEX_NO_CLASSIFIER=1` 可停用它，而它只停掉這
組巢狀呼叫，不影響一般 session 處理；語意索引會把 vault 頁面內容送往
OpenAI（或你在 [`models`](#models) 設定的 endpoint）產生 embedding，只在你
設定 `OPENAI_API_KEY`（或 `models.embedding.api_key_env` 指名的變數）時發生，
未設定時檢索走本機 BM25 索引；以及 `git push` 到你設定的 remote，只在你自行
開啟時發生（預設關閉）。

[`PRIVACY.zh-TW.md`](PRIVACY.zh-TW.md) 完整記錄了每一條資料流：session
記錄包含什麼、寫入前排除什麼、檔案存在哪裡、git commit 與 push 行為、
如何逐項關閉，以及如何刪除你的資料。

## Project Structure

```
commands/       Slash commands（/cortexes:*）
skills/         自動觸發的 skills
hooks/          SessionStart/SessionEnd lifecycle hooks
cortex-vec/     Python 語意索引 CLI
site/           cortexes.pages.dev 的靜態網站產生器
docs/           設計文件、計畫與評測報告
scripts/        開發工具（例如 run-checks.sh）
tests/          Plugin 層級測試
```

## Contributing

歡迎貢獻 —— 開發環境、測試與 PR 流程見 [CONTRIBUTING.zh-TW.md](CONTRIBUTING.zh-TW.md)。
請一併閱讀[行為準則](CODE_OF_CONDUCT.zh-TW.md)。
安全性問題請勿公開回報，見 [SECURITY.zh-TW.md](SECURITY.zh-TW.md)。

## Changelog

See [CHANGELOG.md](CHANGELOG.md) for version history.

## License

Licensed under the [Apache License 2.0](LICENSE) — see `LICENSE` for full text.
Copyright 2026 XBlueSky（見 [NOTICE](NOTICE)）。
