# Scout — Project 2 write-up (draft)

ITS 58100 · Team 1 · Blas Moreno Laguna, Yasaa Usman Ahmad Khan, Mohammad Noman Hussain

## Goal, inputs, outputs

**Goal:** help a shopper pick wireless headphones from real or sample offers they can trust, with every consequential step approved by the shopper.
**Input:** a natural-language request (budget, fit, features, priority, optional ZIP), plus the chosen data source.
**Output:** a verified shortlist with sources and quoted prices, a comparison, one recommendation with its tradeoff, an estimated tax, and a simulated purchase that waits for approval. Optionally, a deal the shopper chose to share.

## What changed from Project 1

| Project 1 commitment ("next steps") | Project 2 result |
| --- | --- |
| Live product data via real APIs, CSV as fallback | Tavily (primary) → Parallel (backup) web search with failover; labeled CSV fallback when every provider fails; recorded web demo for offline runs |
| More tools | Web search, source verification, shared price history, ZIP-based tax estimate. *Not built:* coupon checker, price-drop alerts. Rainforest/BlueCart were replaced by general web search plus verified extraction, which needs no paid retailer API. |
| Planner, Researcher, Reviewer with per-role permissions | Implemented. Researcher and Reviewer are compiled LangGraph subgraphs. Permissions are enforced by `agent_view()` (state allow-list) and `SharedStore` (namespace guard). |
| Multiple shoppers, private namespaces, shared deal board | Real accounts (sign-up, log-in, hashed passwords, server-side sessions); each account has its own namespace and threads; a consent interrupt before any shared write |
| Memory that helps without a manual step | The Planner learns stated preferences automatically under a written policy, infers brand and fit from approved purchases, and shows every save with Undo |
| SQLite persistence | `SqliteSaver` + `SqliteStore` + thread registry + users and sessions in one file; survives restarts, including pending approvals and log-ins |

## Architecture

See the Architecture tab, `architecture.svg` (supervisor graph), and `static/architecture/{researcher,reviewer}-subgraph.png`.

* **Collaboration:** Planner → Researcher → Reviewer → (Reviewer may send feedback back to Researcher once) → Planner compares and recommends → human approval.
* **Human approval before consequential actions:** `approve_purchase`, `approve_memory`, and `approve_share` are `interrupt()` nodes that accept only a strict boolean. No agent can resume them.
* **Information formed, retrieved, used later:**
  - private preference: formed in the memory path, retrieved by the Planner in a later thread, changes constraints;
  - shared deal: formed by one shopper's approved share, retrieved by another shopper's Planner as a lead, re-found by their Researcher;
  - price history: formed by the Reviewer from verified offers, used for later price insights for any shopper.
* **Thread state vs reusable memory:** checkpoints per `thread_id`; memory in store namespaces keyed by account or `shared`.

## Database

One SQLite file (`data/scout.db`):

| Table / namespace | Contents |
| --- | --- |
| `scout_users` | Account ID, unique username or email, display name, per-user salt, scrypt password hash, created time |
| `scout_sessions` | SHA-256 of each session token, account, created and expiry times (7 days) |
| `scout_threads` | Which account owns each thread, its mode and request, and any error it stopped with |
| store `("users", account, "shopping")` | Preferences with source (stated / inferred), how saved (auto / approved / edited), importance, source thread and request, status, and history |
| store `("users", account, "purchases")` | Approved simulated purchases, used only to infer preferences |
| store `("shared", "deals")`, `("shared", "price_history", …)` | Shared, anonymous deals and price observations |
| `checkpoints`, `writes` | LangGraph thread state |

Data from the earlier simulated shoppers (`shopper-001`…) is kept but is not attached to any account.

## Memory policy

Scout learns from every search with no manual step. What a shopper searches for (brand, fit, features, condition, battery, priority, budget) is saved automatically as `source="inferred"`, and a newer search updates it. Preferences they state ("Sony preferred", "I like over-ear") are extracted by the Planner (Gemini with a strict schema, then Python validation; labeled rules offline) and saved as `source="stated"`. A newer stated preference replaces an older one automatically, and a stated preference always beats an inferred one. A brand or fit bought at least twice in approved purchases is also inferred. Each save carries the thread ID as provenance and appears on the result as **Remembered: prefers Sony · Undo**. The only exceptions: searches mentioning health, sensitive details, or other people go through the existing memory approval interrupt, and one-off context ("this time", "today", a gift) is not saved. The Memory tab lists source, save time, and originating search, with edit, delete, and forget everything. Superseded records keep `status="superseded"`. A remembered brand boosts ranking; it never filters.

## Accounts

Every API route takes the account from an `HttpOnly`, `SameSite=Strict` session cookie on the server. No route accepts a user ID. Another account's threads, approvals, and memories return 404. Logins are rate-limited. Gemini and search keys are server-wide and never reach the browser.

## Failure handling (head start on the Final Project)

| Injected failure | Detection | Recovery | Evidence |
| --- | --- | --- | --- |
| Primary provider timeout | Provider error classified (`timeout`, `authentication`, `rate_limit`, `unavailable`) | Next provider; notice shown | `failure_provider_timeout` |
| All providers down | No successful attempt | Labeled CSV fallback | `failure_all_providers_down` |
| Prompt injection in a page | Pattern scan (Researcher, before LLM) + re-scan (Reviewer) | Page withheld and quarantined; approval still required | `failure_prompt_injection` |
| Stale prices | Page date > 14 days | Reviewer feedback → fresh re-search (max 1) | `failure_stale_results` |
| LLM misreads a price | Price not in verbatim quote / quote not in page | Offer excluded | `failure_bad_extraction` |
| LLM invents a page index or offer | Index bounds / shortlist ID checks | Dropped or run stops before action | unit tests |
| Concurrent web requests on SQLite | Found by a stress test (24 parallel runs) | Registry access serialized; regression test added | `test_sqlite_thread_registry_is_safe_under_concurrent_web_threads` |

## Test evidence

`python project_tests.py` → 82 passing checks, including accounts, cross-account isolation on every endpoint, and the memory policy (`evidence/project2_test_output.txt`). `python run_demo.py --project2` → 13 passing captured scenarios (`evidence/project2-sample-web_demo/`). Browser screenshots: `evidence/project2-browser/`.

Live Gemini + Tavily: `tools/check_live.py` passes every step, and a two-account walkthrough (A states "Sony preferred", Sony is saved automatically, A's next search applies it, B sees none of it) ran live through the webapp on 30 Nov 2026. To do before submission: commit one `run_demo.py --project2 --source web --server … --engine gemini` capture as `evidence/project2-gemini-web/`, and refresh the browser screenshots (they predate accounts).

## Limitations

See the README's Limitations section. Main ones: local accounts without email verification or password reset; the memory policy's guard words are keyword lists that err towards asking; extraction is limited by page text; prices are verified against the page, not a retailer API; tax is estimated; injection detection is pattern-based (with structural safeguards); Gemini's free tier allows about two live searches per minute.

## Member contributions (proposed — confirm with the team)

Continuing Project 1 ownership:

| Member | Project 2 part |
| --- | --- |
| Blas Moreno Laguna | Supervisor graph and Planner agent; Gemini prompts for web queries and extraction; Reviewer→Researcher feedback loop; purchase and share approval interrupts |
| Yasaa Usman Ahmad Khan | Shared memory design: deal board, price history, consent flow, namespace permissions (`SharedStore`), SQLite persistence, memory and cross-user tests |
| Mohammad Noman Hussain | Researcher tools: Tavily/Parallel adapters, failover, web demo and Failure lab, Reviewer verification rules, tax estimate; web app updates (sources, agent trail, Deals tab, threads, settings); architecture assets, notebook, README, evidence |

Shared: problem definition, failure scenarios, test review, and the live demonstration. Implementation and documentation were prepared with AI assistance (Codex for Project 1, Claude for Project 2).
