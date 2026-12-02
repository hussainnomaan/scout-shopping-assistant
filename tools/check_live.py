"""Check the live Gemini + Tavily path one step at a time.

    python tools/check_live.py ["your request"]

Reads GOOGLE_API_KEY and TAVILY_API_KEY from the environment or the project's .env
(through shopping_assistant's load_dotenv). Prints only whether each key is set, never
its value; any error text is scrubbed of key values before printing. Makes real,
billable API calls: about five Gemini calls and up to three Tavily searches for the
steps, plus a full graph run.
"""
from __future__ import annotations

import logging
import os
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import shopping_assistant as sa  # noqa: E402  (loads .env)
import scout_tools as tools  # noqa: E402

KEY_NAMES = ("GOOGLE_API_KEY", "TAVILY_API_KEY", "PARALLEL_API_KEY")
SECRETS = [os.environ[k] for k in KEY_NAMES if os.environ.get(k)]


def scrub(text):
    text = str(text)
    for secret in SECRETS:
        text = text.replace(secret, "<redacted>")
    return text


class ScrubFilter(logging.Filter):
    def filter(self, record):
        record.msg, record.args = scrub(record.getMessage()), None
        return True


def step(name, fn):
    started = time.perf_counter()
    try:
        result = fn()
    except Exception as exc:
        print(f"  FAIL  {name} ({time.perf_counter() - started:.1f}s): {type(exc).__name__}: {scrub(exc)[:600]}")
        return None
    print(f"  ok    {name} ({time.perf_counter() - started:.1f}s)")
    return result


def main():
    handler = logging.StreamHandler()
    handler.addFilter(ScrubFilter())
    handler.setFormatter(logging.Formatter("        log: %(message)s"))
    logging.getLogger("scout").addHandler(handler)
    logging.getLogger("scout").setLevel(logging.WARNING)
    logging.getLogger("scout").propagate = False

    request = " ".join(sys.argv[1:]) or "Find over-ear noise cancelling wireless headphones under $300"
    print("Keys: " + ", ".join(f"{k}={'set' if os.environ.get(k) else 'missing'}" for k in KEY_NAMES))
    if not os.environ.get("GOOGLE_API_KEY") or not os.environ.get("TAVILY_API_KEY"):
        print("GOOGLE_API_KEY and TAVILY_API_KEY are both required (environment or .env).")
        return 2
    print(f"Model: {sa.MODEL}\nRequest: {request}\n")

    brain = sa.GeminiBrain(os.environ["GOOGLE_API_KEY"])
    constraints = step("1. understand (Gemini)", lambda: brain.understand(request))
    if not constraints:
        return 1
    print(f"        constraints: { {k: v for k, v in constraints.items() if v not in (None, '')} }")
    plan = step("2. plan (Gemini)", lambda: brain.plan(constraints))
    if not plan:
        return 1
    queries = step("3. web_queries (Gemini)", lambda: brain.web_queries(plan, None, []))
    if not queries:
        return 1
    print(f"        queries: {queries['queries']}")
    providers = tools.provider_chain("web", {"tavily": os.environ["TAVILY_API_KEY"]})
    found = step("4. Tavily search", lambda: tools.run_searches(providers, queries["queries"], max_results=6))
    if not found or not found[0]:
        print(f"        attempts: {scrub(found[1]) if found else 'none'}")
        return 1
    hits, attempts = found
    clean = [h for h in hits if not tools.scan_untrusted(h["title"] + " " + h["content"])]
    print(f"        {len(hits)} pages ({len(hits) - len(clean)} withheld by the injection scan); "
          + ", ".join(f"{a['provider']}:{'ok' if a['ok'] else a['error']}" for a in attempts))
    extraction = step("5. extract (Gemini)", lambda: brain.extract(plan, clean))
    if extraction is None:
        return 1
    hits_by_url = {h["url"]: h for h in hits}
    passed = 0
    for x in extraction["offers"]:
        record = sa.web_offer_record(x, clean[x["result_index"]], "web", {})
        _, problems, _ = tools.verify_web_offer(record, hits_by_url)
        passed += not problems
        print(f"        ${record['price']:>8} {record['product_name'][:48]:48} {record['retailer'][:24]:24} "
              + ("verified" if not problems else "rejected: " + "; ".join(problems)))
    print(f"        {len(extraction['offers'])} offers extracted, {passed} pass the Reviewer's source checks")

    service = sa.ShoppingService(search_keys={"tavily": os.environ["TAVILY_API_KEY"]})
    result = step("6. full service run (data_source='web')",
                  lambda: service.start("live-check", request, engine="gemini", data_source="web"))
    if result is None:
        return 1
    print(f"        status: {result.get('status')}" + (f"  error: {result['error']}" if result.get("error") else ""))
    rec = (result.get("pending") or {}).get("offer")
    if rec:
        print(f"        recommends: {rec['product_name']} from {rec['retailer']} — ${rec['price']}"
              + (f" + ${rec['shipping_cost']} shipping" if rec.get("shipping_cost") else ""))
    print("        trail: " + " → ".join(e["node"] for e in result.get("audit_log", [])))
    return 0 if not result.get("error") else 1


if __name__ == "__main__":
    raise SystemExit(main())
