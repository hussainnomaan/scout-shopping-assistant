# Scout Shopping Assistant — Project 2

Scout helps a shopper choose wireless headphones. In Project 2 the single agent from Project 1 becomes **three collaborating LangGraph agents with private and shared memory**, and it can search the **live web** through Tavily (primary) and Parallel (backup).

| Agent | Does | Memory access | Can approve? |
| --- | --- | --- | --- |
| **Planner** | Understands the request, applies remembered preferences, learns preferences you state, reads shared deal leads, plans, compares, recommends | Reads and writes this account's private preferences (under the memory policy below); reads the shared deal board | No |
| **Researcher** (subgraph) | Writes web queries, searches Tavily → Parallel with failover, withholds prompt-injection pages, extracts offers with a verbatim price quote; falls back to the labeled CSV if every provider fails | **None**: never receives the user ID, request text, or memories | No |
| **Reviewer** (subgraph) | Verifies every web offer against its page, rejects stale or mismatched prices, ranks deterministically, records shared price history, estimates tax, sends feedback for **one** re-search when nothing passes | Shared namespaces only, through a store wrapper that cannot open private ones | No |
| **You** | Approve every simulated purchase, shared deal, and any preference change the policy does not allow automatically; undo, edit, or delete any preference | — | Yes |

All purchases are simulations. Web-demo pages are fictional recorded pages on reserved `.example` domains. Live web prices are real but unverified by any retailer API; tax is a labeled estimate.

![Scout Project 2 shopping view](evidence/project2-browser/1-recommendation.png)

## Get the project and start the webapp

```sh
git clone https://github.com/slab10000/scout-shopping-assistant.git
cd scout-shopping-assistant
python3 -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
python -m pip install -r requirements.txt
python webapp.py                                          # http://127.0.0.1:8000
```

* **Gemini**: gear button → Google API key (held in server memory only), or `GOOGLE_API_KEY`. The header's **Sample engine · no LLM** runs the same graphs with labeled local rules.
* **Web search**: gear button → Tavily key (free tier: 1,000 credits/month, no card) and optionally a Parallel key, or `TAVILY_API_KEY` / `PARALLEL_API_KEY`. Keys are never written to state, checkpoints, exports, or the database.
* **Accounts**: the app opens on **Log in**; use **Create an account** (username or email, password of at least 8 characters). The avatar shows your initials and opens a menu with **Memory** and **Log out**. Each account has its own threads, approvals, and preferences.
* **Storage**: SQLite at `data/scout.db` by default (accounts, sessions, preferences, shared deals, price history, checkpoints, and the thread list survive restarts). `--db PATH` changes it; `--memory-only` keeps everything in memory.
* **Keys**: put `GOOGLE_API_KEY` and `TAVILY_API_KEY` in `.env` (gitignored) or the environment; `python tools/check_live.py` checks the live path step by step without printing them. Keys are server-wide, not per account, and are never sent to the browser.

## Deployed version (Vercel)

Live at **https://scout-shopping-assistant.vercel.app** (open sign-up; setting `SCOUT_INVITE_CODE` would require an invite code).

* Entry point `app.py` (Vercel's FastAPI support); `vercel.json` allows 300-second functions; `.vercelignore` keeps `.env`, `data/`, `evidence/`, and notebooks out of the upload.
* Storage: Neon Postgres from the Vercel Marketplace (`DATABASE_URL`). LangGraph `PostgresSaver` and `PostgresStore` hold thread state and memory; `scout_users`, `scout_sessions`, and `scout_threads` live in the same database (`db.py` runs the same SQL on SQLite and Postgres).
* Production environment variables: `DATABASE_URL` (added by Neon), `GOOGLE_API_KEY`, `TAVILY_API_KEY`. On Vercel, Scout also locks the key settings in the browser, runs each step inside its request (serverless has no reliable background threads), allows 25 live searches per account per day (`SCOUT_DAILY_RUNS`), and sets `Secure` cookies.
* Redeploy: `npx vercel@latest deploy --prod`. The local app (`python webapp.py`, SQLite) is unchanged.

## Where Scout searches

The composer's **Search** menu selects the data source for each thread:

| Source | What it is |
| --- | --- |
| **Live web search** | Tavily, then Parallel if Tavily fails. Needs at least one key. |
| **Web demo (recorded pages, simulated)** | 73 recorded fictional product pages. No keys, deterministic, and includes the **Failure lab**. |
| **Sample catalog (headphones.csv)** | The Project 1 CSV: 110 fictional offers. |

## Project 2 demonstration script

Use the sample engine and the web demo for a reproducible run, or Gemini with live web for the real thing.

1. **Collaboration.** Ask: `Find over-ear headphones under $150 with noise cancellation. Ship to 60056.` The thinking trail tags each step Planner / Researcher / Reviewer. Cards show the source page, the quoted price text, the price-history insight, and an estimated IL tax. Open **How the agents worked together** for the full agent log.
2. **Automatic memory.** Create account A and ask `over-ear headphones under $400, Sony preferred` (or simply `looking for sony overear headphones under 400`). The result shows **Remembered: prefers Sony · Undo**, plus the fit and budget it learned. Ask `Find headphones under $300.`: the constraint row shows **Prefers Sony**, the Planner's queries lead with Sony, and Sony offers rank first. The Researcher's input never contains the preference (tested). The Memory tab lists it as *stated*, saved automatically, from that search, with Edit, Delete, and Undo.
3. **Shared memory with consent.** Confirm the simulated purchase, then **Share this deal with other shoppers**. The Reviewer re-checks the offer, you approve the exact record (product, retailer, price, source; nothing about you), and it appears in **Deals**.
4. **Another account benefits, privately.** Log out, create account B, and ask the same question. B's Planner gets the deal as a *lead*, the Researcher finds it again in fresh results ("Shared deal · re-checked"), and none of A's preferences, threads, or approvals are visible to B.
5. **Failure lab** (web demo): choose a failure before searching.

| Failure | What Scout does |
| --- | --- |
| Primary provider times out | Researcher fails over to the backup provider; notice shown |
| All providers down | Falls back to the labeled sample catalog: "These are not live prices." |
| Prompt-injection page | Researcher withholds it from the LLM; Reviewer quarantines it; purchase still needs you |
| Stale prices | Reviewer rejects pages older than 14 days and sends feedback; the Researcher re-searches fresh pages (one loop max) |
| Researcher misreads a price | Reviewer finds the price is not in the quoted source text and excludes the offer |

6. **Restart** the server: threads (left panel), preferences, deals, and a pending approval are all still there.

## Architecture

```text
Supervisor graph (27 nodes incl. START/END)
intake ─shop→ understand → retrieve_memory → learn_preferences ─→ plan_search → researcher ⇄ reviewer → compare_offers → recommend → approve_purchase → confirm_purchase → infer_preferences
        │      (Planner)     (Planner:          (Planner: memory     (Planner)    (subgraph)  (subgraph,   (Planner)        (Planner)    (human interrupt)   │                (Planner)
        │                     private + shared)   policy)                                     ≤1 revise)                                                     └→ cancel_purchase
        ├─remember→ form_memory → approve_memory → save_memory | finish_memory
        └─share───→ prepare_share (Reviewer) → approve_share (human) → publish_deal | finish_share
Researcher subgraph: START ─catalog→ catalog_lookup │ ─web→ write_queries → web_search ─ok→ extract_offers │ ─all failed→ catalog_lookup
Reviewer subgraph:   verify_sources → check_prices (writes shared price history) → estimate_tax → decide (pass | revise | no_matches)
```

The Architecture tab shows the native diagram of the compiled supervisor graph. Every node is clickable and opens its real Python source. Below it are the agent permission cards and both subgraph diagrams.

**State vs. memory.** Thread state (request, constraints, plan, research, review, approval, audit log) is checkpointed per `thread_id` by `SqliteSaver`. Reusable memory lives in `SqliteStore`:

| Namespace | Contents | Written by | Read by |
| --- | --- | --- | --- |
| `("users", account id, "shopping")` | Preferences with source (stated / inferred), how saved (auto / approved / edited), source thread and request, and full history | `learn_preferences` and `infer_preferences` under the memory policy; the memory path after approval; the owner's edits in the Memory tab | Planner only |
| `("users", account id, "purchases")` | Approved simulated purchases (product, brand, fit), the evidence for inferred preferences | `infer_preferences` | `infer_preferences` |
| `("shared", "deals")` | Deals a shopper approved for sharing | `publish_deal` after approval | Every shopper's Planner (as leads) |
| `("shared", "price_history", product)` | Verified price observations (no user data) | Reviewer | Reviewer (price insight) |

**Database (`data/scout.db`, one SQLite file).**

| Table | Holds | Notes |
| --- | --- | --- |
| `scout_users` | `id` (`u-` + 16 hex), `username` (unique, case-insensitive), `display_name`, `password_salt`, `password_hash`, `created_at` | `hashlib.scrypt` (N=2^14, r=8, p=1), 16-byte random salt per user |
| `scout_sessions` | SHA-256 of the session token, `user_id`, `created_at`, `expires_at` (7 days) | The raw token exists only in the browser's cookie |
| `scout_threads` | Thread owner, mode, request, source, time, and the error a run stopped with | Ownership check for every thread route |
| `store` | LangGraph `SqliteStore`: the namespaces above | Private and shared memory |
| `checkpoints`, `writes` | LangGraph `SqliteSaver` thread state | Pending approvals survive restarts |

The old demo identities (`shopper-001`, …) and their data are kept as they were. New account IDs can never equal them, so that data is not attached to any account (it is still reachable from the CLI with `--user`).

**Permissions are enforced in code, not just described.** `agent_view()` copies only each agent's allowed state fields into its subgraph. `SharedStore` raises `PermissionError` for any non-shared namespace. Agents cannot resume an interrupt; only a strict boolean from the human can. See `AGENTS` in `shopping_assistant.py`.

**Verification rules (Reviewer).** A web offer is used only if (1) its URL was returned by the search provider; (2) its quoted text appears in that page; (3) the extracted price appears in the quote; (4) the page is not older than 14 days; and (5) the page contains no agent-directed instructions. Web offers are filtered and ranked on **item price only**: shipping is not extracted, verified, or compared (sample-catalog offers still use known delivered cost, and unknown catalog shipping cannot win). A brand named in the request (`brands`) and model (`exact_model`, normalized containment, so "AirPods" matches "AirPods Pro 2") are hard filters ("Different brand" / "Different model"). A *remembered* brand is only a boost (`preferred_brands`): matching offers rank first and queries name it, but nothing is excluded. The Researcher searches major US retailer and brand-store pages first and retries once on the open web if they return no matching offer. Unlisted features (fit, ANC, battery, condition) are *uncertain*, never a match. Budget comparisons stay pre-tax, and the tax estimate is shown separately.

After changing graph nodes or edges: `python tools/build_architecture.py --render` (Mermaid.INK) or `--render --local` (offline, needs `npx mmdc` and Chrome). After editing Python only: `python tools/build_architecture.py`.

## Memory policy

Scout learns from **every** search, with no manual step. After each search the Planner (`learn_preferences`) records:

* **What you searched for**: brand, fit, noise cancelling, condition, minimum battery, ranking priority, and budget (taken from the validated request constraints). These are saved as `source="inferred"` (importance 0.5), and a newer search updates them.
* **What you say you prefer** ("Sony preferred", "I like over-ear", "I always buy new", "I usually spend $100–250"): Gemini returns a strict schema (`PreferenceExtraction`), and Python re-validates every item (canonical value, evidence copied from the request, a brand actually named, one item per key); labeled rules do the same offline. These are saved as `source="stated"` (importance 0.8).

| Situation | What happens |
| --- | --- |
| New preference, stated or searched | Saved automatically, with the thread ID and request as provenance. The result shows **Remembered: … · Undo**. |
| Same as what is already saved | Kept; nothing new is written |
| Newer stated preference differs from an older stated one | Replaces it automatically; **Undo** brings the old one back |
| Searched value differs from an *inferred* one | Replaces it automatically |
| Searched value differs from a *stated* one | The stated preference stays (stated always beats inferred); this search still uses what you asked for |
| Approved purchases: a brand or fit bought at least twice | `infer_preferences` saves it as inferred; it never replaces a stated preference |
| Mentions health, sensitive details (passwords, cards, addresses…), or other people | The only case that asks: nothing is saved until you press **Review** and approve it through the memory approval interrupt |
| One-off context ("this time", "today", "this search", a gift) | Not saved |
| **Use my preferences** turned off | Nothing is read or learned for that search |

In later searches, remembered values fill in only what the request leaves open. Fit, condition, noise cancelling, battery, and priority become filters; a brand becomes a ranking boost; a budget fills a missing budget. Nothing is deleted silently: replaced records keep `status="superseded"`, an undone save becomes `"undone"` (and **Undo** reactivates what it replaced), and a deleted record stays as `"deleted"` in history. **Forget everything** permanently erases the account's preferences, their history, and its purchase record. The Memory tab's **Propose a memory** form is optional.

## Accounts and security

* Every `/api` route except sign-up and log-in reads the account from the session cookie on the server. No route accepts a user ID: request bodies reject unknown fields such as `user_id` (422), and query parameters are ignored. The `?user=` switch and the demo shopper picker are gone.
* Another account's thread, job, approval, or memory returns **404**, exactly like one that does not exist. Without a session the API returns 401 and pages redirect to `/login`.
* Session cookie: a 256-bit random token, `HttpOnly`, `SameSite=Strict`, `Secure` when served over HTTPS, 7-day expiry. Only its SHA-256 is stored, and logging out deletes it on the server. Expired sessions are refused and purged.
* Login rate limit: 5 failed attempts per username or 20 per client within 15 minutes returns 429 with `Retry-After`. An unknown username costs the same scrypt work as a wrong password.
* Shared deals and price history remain shared and hold nothing about the account that produced them.
* The existing origin check (POSTs must come from this app) and CSP still apply. Gemini, Tavily, and Parallel keys are server-wide (environment, `.env`, or Settings) and are never returned to the browser.

## Tests and evidence

```sh
python project_tests.py            # 82 checks: Project 1 regression, Project 2 agents/web/shared memory, accounts, automatic memory
python run_demo.py --project2      # 13 captured Project 2 scenarios -> evidence/project2-sample-web_demo/ (with --server it signs up demo accounts)
python run_demo.py                 # Project 1 scenarios (still pass)
python tools/build_notebook_p2.py  # rebuilds the executed Project 2 notebook
# Live: start webapp with keys, then
python run_demo.py --project2 --source web --server http://127.0.0.1:8000 --engine gemini
```

Project 2 tests cover agent order and labels, the Researcher never receiving private data, the shared-store permission wrapper, source/quote/price verification, item-price ranking, brand and model filters, uncertain unknown features, provider failover, all-provider fallback, prompt-injection quarantine (before extraction and at review), the bounded stale-price feedback loop, misread prices, invented `result_index` values, Tavily/Parallel adapter mapping and error classification (using recorded-shape fakes), the share consent flow and its privacy, cross-user leads, shared price-history insight, tax estimate, SQLite persistence across restart (including a pending approval), concurrent SQLite access from web threads, and the HTTP endpoints (keys never echoed). Account and memory tests cover sign-up, log-in, log-out, wrong passwords, session expiry, the login rate limit, salted hashes, account A being unable to reach account B's threads, jobs, approvals, or memories through any endpoint, rejected `user_id` fields, old demo data staying unattached, automatic saving of a stated preference with provenance, inference after approved purchases (and stated beating inferred), every search learning by itself (no preference wording needed), newer preferences replacing older ones automatically, health, sensitive, and third-party text going through the approval interrupt, one-off context not saved, Undo restoring the replaced record, edit/delete/forget over HTTP, the next search applying a preference, memory and sessions surviving a restart, unusable model memory proposals no longer crashing a thread, failed runs listed as errors, and Gemini output re-validation and per-minute rate-limit retry.

Evidence: `evidence/project2-sample-web_demo/` (scenario states and output), `evidence/project2-browser/` (screenshots from a headless-Chrome run), `evidence/project2_test_output.txt`.

**Live checks:** `python tools/check_live.py` exercises Gemini and Tavily step by step (verified on 30 Nov 2026 with `gemini-3.1-flash-lite`). The two-account walkthrough above was also run live through the webapp. Still to commit: one `run_demo.py --project2 --source web --server … --engine gemini` capture as `evidence/project2-gemini-web/`. On Gemini's free tier (15 requests per minute) a live search makes about seven model calls, so leave a little time between searches; Scout waits out one per-minute limit automatically. When Google reports the chosen model overloaded, unavailable, or too slow, Scout retries the same step on `gemini-3.5-flash-lite`, then `gemini-flash-lite-latest` (override with `GEMINI_FALLBACK_MODELS`).

## Limitations

* Local single-process prototype bound to loopback. Accounts are real (hashed passwords, server-side sessions), but there is no email verification, password reset, or account deletion, and the login rate limit is in memory (it resets on restart). Any signed-in account can change the server-wide API keys in Settings.
* Automatic memory treats every search as evidence, so a one-time search can update an inferred preference (each update is shown with Undo). The deterministic guards for health, sensitive, third-party, and one-off wording are keyword lists: they err towards asking, but they are not complete. Only the supported keys can be remembered.
* Live-web extraction depends on what the page text contains. Pages that omit fit, noise cancelling, or stock make those offers *uncertain* when the request needs them. Some retailers block crawlers.
* Prices are verified against the fetched page, not against a retailer API. Prices can change between search and purchase. Purchases are simulated.
* Tax is a state-base-rate estimate from a small table (local taxes excluded).
* Prompt-injection detection is pattern-based. It catches common phrasings and is backed by structural limits (schema-only LLM output, verbatim-quote checks, no agent approval), but it is not complete.
* The Reviewer allows one re-search per request, by design, to bound cost and latency.
* Price history is per product + condition. Insights only appear after observations on at least two different days.

## Files

* `shopping_assistant.py`: supervisor graph, Planner nodes (including the memory policy), Researcher and Reviewer subgraphs, permissions, persistence, service, CLI (`--source`, `--db`, `--user`).
* `accounts.py`: users, scrypt password hashes, hashed sessions with expiry, login rate limit.
* `scout_tools.py`: Tavily/Parallel/demo providers and failover, injection scan, source verification, tax estimate, price history.
* `webapp.py`, `static/` (`project2.css` holds the new styles; `login.html` and `auth.js` are the log-in and sign-up page): FastAPI backend and frontend with Shopping, Catalog, Memory, Deals, and Architecture tabs.
* `web_demo_pages.json` (built by `tools/build_web_demo.py`), `headphones.csv`.
* `project_tests.py`, `run_demo.py`, `evidence/`, `Project_2_Multi_Agent_Scout.ipynb`, `PROJECT_2.md` (write-up draft), and Project 1's notebook, report, and plan.

---

## Project 1 details (still valid)

The sections below describe Project 1 behaviour that Project 2 keeps: the catalog, the memory policy, and approval. Where they mention in-memory storage, Project 2 now defaults to SQLite (`--memory-only` restores the old behaviour). The `search_catalog` node is now the Researcher's `catalog_lookup` step.

### Shopping and approval

Try:

```text
Find new over-ear headphones under $150 with noise cancellation. Find the cheapest offer.
```

Scout validates extracted constraints, retrieves relevant preferences, writes a search strategy, binds the validated constraints into a structured plan, and reads the CSV. Python checks eligibility and known delivered totals. The `compare_offers` node then calls Gemini with the original request (including any clarification), applied approved preferences, CSV search results, effective constraints, and validated shortlist. Gemini returns two to four comparison bullets per shortlisted offer and overall takeaways. Python rejects invented, duplicate, or missing offer IDs. With no eligible offers, the graph stops without a comparison or recommendation call.

The separate `recommend` node sends the request, preferences, comparison output, and shortlisted offer facts to Gemini. It chooses one eligible offer and writes a paragraph explaining why it wins over the alternatives and what tradeoff remains. The Shopping page shows the bullet-point comparison, product cards, and **Why Scout chose this one** paragraph before the approval controls. Prices are displayed from the CSV; model prose never changes eligibility or approves an action. The explicitly labeled sample engine produces the same output structure using local rules.

The graph pauses at `approve_purchase`. **Confirm simulation** resumes with `True`; **Reject purchase** resumes with `False`. Only the approved branch reaches the separate simulation node. There is no external order or payment. Missing budgets trigger a clarification interrupt before a tool search. No-match requests stop without increasing the budget.

Use **Inspect saved state** to inspect checkpoint values and the waiting node. **Export run** downloads the actual state and audit log. **New thread** creates another execution history; approved user memory remains available in the same running server. A new request does not implicitly continue a previous request or inherit its budget.

### Memory demonstration

In the Memory tab, propose these statements one at a time and approve each exact proposal:

```text
I generally prefer over-ear headphones.
I generally buy new products only.
```

Start a new shopping thread with:

```text
Find the cheapest wireless headphones under $150 with noise cancellation.
```

Both approved memories are retrieved and applied. With **Use my preferences** unchecked, the same request has different eligible offers. For an isolated browser demonstration, create a new account: each has its own memory namespace. The CLI still accepts an explicit `--user` ID for local runs.

Propose and approve this correction:

```text
From now on, refurbished products are acceptable.
```

The new condition record supersedes the old one. **Show history** displays the old value, source thread, approval timestamp, and replacement link. The next shopping thread retrieves the active replacement. Rejecting the correction retains the old value. Repeating an identical approved preference does not duplicate the active record.

`STORE` means eligible for approval, not already written. `TEMPORARY` input, such as “Refurbished is acceptable for this purchase,” is not stored as a general preference. Sensitive, third-party, and unsupported candidates return `HUMAN_REVIEW`, which ends without a write and asks for a supported safe preference. This small prototype supports bounded fit, condition, brand, noise-cancellation, battery, ranking, and typical-budget preferences rather than arbitrary autobiographical memory. Project 2 adds automatic saving of stated preferences (see **Memory policy**).

### Expanded catalog

The catalog contains 36 fictional models and 110 offers across the same three sample retailers. The latest expansion adds 30 independently illustrated models and 90 offers while preserving the original 20 rows. All three form factors, six brands, five colors, ANC and standard audio, varied battery life, new and refurbished conditions, stock exclusions, and unknown shipping are represented. The practice engine recognizes full model names and product IDs directly from the CSV. Gemini extracts the requested model from the request. Gemini writes search steps; Python binds the exact validated filters, ranking, and result limit, so planning cannot introduce extra requirements for unfamiliar models. The frontend counts and suggested product budgets are derived from current offers.

Earlier Gemini and frontend-v2 evidence is preserved as a record of the original catalog. `evidence/catalog-expansion/` captures verification of the current catalog, including a live Gemini request for Orbit Longplay and the updated sample scenarios. The exact prompts for all 30 new images are collected in `tools/catalog_image_prompts.json`.

`evidence/llm-comparison/` captures the current comparison-to-recommendation workflow with live Gemini, including both structured model inputs and outputs. The run verifies that the comparison receives all 110 search results and two applied preferences, and that the final recommendation receives the actual comparison output. Its regression capture contains 31 passing checks, including context handoff, comparison coverage, invalid offer IDs, provider errors, and no-match behavior. The notebook prints the comparison bullets and final explanation using the explicitly labeled sample engine.

### Frontend design

The responsive webapp implements the approved Scout concepts: warm ivory, deep green, orange actions, editorial serif headings, and horizontal navigation. Shopping includes a photographic hero, animated SVG soundwaves, a live reasoning trail, price comparisons, and explicit approval controls. Catalog has searchable offer cards and retailer comparison dialogs. Memory shows readable preferences, approval provenance, correction history, and the exact proposal before saving. Architecture displays the exact native LangGraph PNG with click targets extracted from Mermaid’s rendered node geometry. Selecting any node shows its actual Python function, source line numbers, explanation, directly read and returned state fields, graph routing, and expandable supporting functions. START and END show their real wiring rather than invented functions. The panel also includes graph construction, diagram enlargement, state inspection, and Mermaid export.

All 37 illustrative images were generated with the built-in image generation tool. Thirty-six transparent product cutouts and one editorial hero are served locally as WebP from `static/images/`; their prompts are recorded in `tools/image_assets.json` and `tools/image_batch_a.json`, `tools/image_batch_b.json`, and `tools/image_batch_c.json`. The 30 added product specifications are listed in `tools/catalog_expansion.json`. Product images illustrate fictional catalog entries and are not manufacturer photographs. The conceptual screen images are not embedded as application screens.

DM Sans and Instrument Serif are served from `static/fonts/`, with their SIL Open Font License texts included. There are no runtime font or image downloads, and no added JavaScript framework or backend dependency. Animations respect reduced-motion preferences. The mobile Architecture diagram scrolls within its own frame to keep node labels readable. Selecting a node moves to its code panel; Back to graph returns to that node.

`evidence/frontend-v2/verification.json` records browser verification with the explicitly selected sample engine and an isolated user namespace. The redesign retains the existing Gemini connection, Python implementation, CSV information source, and approval boundaries. Browser-only view state still resets on refresh.

The native architecture assets live under `static/architecture/`. Their image is the original output of `app.get_graph().draw_mermaid_png()`. Code snippets are extracted from the real `build_graph()` node registry in `shopping_assistant.py`, including aliases such as `search_catalog` → `search`. After editing Python source, refresh the source manifest locally with:

```sh
python tools/build_architecture.py
```

If graph nodes or edges change, regenerate both layout and image with `python tools/build_architecture.py --render`. That drawing operation uses LangGraph’s Mermaid.INK renderer and makes no LLM calls. Runtime browsing uses the saved local files. Regression checks reject stale Python snippets or a diagram that no longer matches the compiled graph.

### Architecture and lab continuity

`shopping_assistant.py` uses `# %%` sections, `TypedDict`, small node functions, partial dictionary updates, `StateGraph`, and conditional edges. Gemini integration follows Lab 1; interrupts, strict boolean decisions, checkpoints, and thread IDs follow Lab 2; memory selection and corrections adapt Lab 3; Pydantic output schemas and `InMemoryStore` follow Week 5.

Shopping path:

```text
intake → understand → retrieve_memory → plan_search → search_catalog
       → compare_offers → recommend → approve_purchase
       → confirm_purchase OR cancel_purchase → END
```

Memory path:

```text
intake → form_memory → approve_memory → save_memory → END
                    ↘ temporary/review/rejected → finish_memory → END
```

`InMemorySaver` stores a thread's state and unfinished interrupts. `InMemoryStore` holds approved records under `("users", user_id, "shopping")`. A new thread can retrieve the same user's records without copying old state. Both clear on Python process or kernel restart; persistent storage is outside this milestone.

Memory ranking uses `0.65 * relevance + 0.25 * importance + 0.10 * recency`, where `recency = 1 / (1 + age_days / 30)`. Only active records with relevance at least 0.5 are eligible, with at most three selected. Explicit current constraints override remembered defaults. A general condition preference is scoped to shopping; fit and feature preferences are scoped to headphones.

Catalog comparison uses decimal arithmetic. Unknown shipping cannot win a delivered-cost comparison. Stock, condition, feature, and budget requirements are hard filters. Equivalent offers share exact model/variant and condition; the cheapest known delivered offer is selected before different models are ranked. Price, battery, and noise-cancellation priorities use deterministic ordering. Balanced ranking uses manual weights: 55% inverse cost, 25% battery hours normalized by 60, and 20% ANC presence. This is a transparent comparison policy, not a quality or review rating.

### Tests and captured scenarios

```sh
python project_tests.py
python run_demo.py
python run_demo.py --server http://127.0.0.1:8000 --engine gemini --output-dir evidence/gemini
```

The regression suite uses labeled sample rules and deliberately invalid-output stubs. It checks real LangGraph interrupts, consent, rejection, repeat-resume prevention, exact money totals, unknown shipping, constraints, namespace separation, corrections, history, temporary exceptions, duplicate records, and HTTP boundaries. It does not measure general LLM accuracy.

`run_demo.py` captures actual states for a normal request, two approved memories, later retrieval, rejected purchase, correction, temporary input, rejected memory, and no matching offers. Demo approval decisions are scripted mock-human responses passed through actual interrupts. Live starts are spaced to reduce model rate-limit pressure; each complete run still makes multiple model calls and may need account quota. Partial evidence is saved if a provider error interrupts a live run.

`evidence/sample` and `evidence/gemini` identify their engine in each captured state. `evidence/test_output.txt` contains regression results. Browser screenshots are labeled by their visible engine. The notebook demonstrates the same implementation and provides an explicit live-Gemini option.

The earlier captured submission includes 15 scenario states for each engine on the original six-model catalog. The expanded catalog passes 24 local checks; its updated sample scenarios are under `evidence/catalog-expansion/sample`. The live run used Gemini 3.1 Flash Lite. Provider high-demand and quota errors occurred during earlier attempts; the live harness continued from saved evidence in the same running server, retaining its original approved memory instead of replaying writes. `run_metadata.json` records that continuation. Use `--continue-evidence` only while that original server is still running; a server restart requires a fresh demo.

