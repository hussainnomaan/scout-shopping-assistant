"""Project 2 tools used by Scout's Researcher and Reviewer agents.

* Web search providers: Tavily (primary) and Parallel (backup), tried in order.
* ``DemoProvider`` replays recorded, fictional product pages for offline demos and
  tests. It is always labeled a simulation and can inject failures on request.
* Untrusted-content scanning, source verification, a labeled sales-tax estimate,
  and shared price history.

Web pages are data, never instructions. Nothing here places an order.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
import re
import time
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
DEMO_PAGES = ROOT / "web_demo_pages.json"
MAX_PRICE_AGE_DAYS = 14
FAULTS = {"provider_timeout", "all_providers_down", "prompt_injection", "stale_results", "bad_extraction"}
# Major US retailers and brand stores. Searches are restricted to these first; the Researcher
# retries once without the restriction when they return nothing usable.
RETAIL_DOMAINS = ["amazon.com", "bestbuy.com", "walmart.com", "target.com", "apple.com", "sony.com", "bose.com",
                  "bhphotovideo.com", "costco.com", "crutchfield.com", "newegg.com"]


def utcnow():
    return datetime.now(timezone.utc)


def iso(moment):
    return moment.isoformat(timespec="seconds")


class ProviderError(Exception):
    """A search provider failed. ``kind`` is safe to show; raw payloads are not kept."""

    def __init__(self, provider, kind):
        super().__init__(f"{provider}: {kind}")
        self.provider, self.kind = provider, kind


def classify_provider_error(exc):
    text = f"{type(exc).__name__} {exc}".lower()
    if "timeout" in text or "timed out" in text:
        return "timeout"
    if any(w in text for w in ["401", "403", "unauthor", "forbidden", "api key", "invalid key"]):
        return "authentication"
    if any(w in text for w in ["429", "rate", "quota", "usage limit", "credits"]):
        return "rate_limit"
    if any(w in text for w in ["connect", "network", "resolve", "unreachable", "502", "503", "504"]):
        return "unavailable"
    return "error"


def hit(provider, url, title, content, published=None, fetched_at=None, image=None):
    return {"provider": provider, "url": str(url), "title": str(title or "")[:300],
            "content": str(content or "")[:6000], "published": published,
            "fetched_at": fetched_at or iso(utcnow()), "image": image}


IMAGE_JUNK = re.compile(r"sprite|pixel|logo|icon|favicon|badge|banner|placeholder|transparent|spacer|1x1|"
                        r"/batch/|/gno/|tracking|analytics|loading|\.gif(\?|$)|\.svg(\?|$)", re.I)
IMAGE_EXT = re.compile(r"\.(jpe?g|png|webp|avif)(\?|$)", re.I)


def pick_image(images, page_url):
    """First plausible product photo that the provider tied to this page; otherwise None."""
    for item in images or []:
        url = item.get("url") if isinstance(item, dict) else item
        if not isinstance(url, str) or not url.startswith("https://") or len(url) > 1000 or url == page_url:
            continue
        if IMAGE_EXT.search(urlparse(url).path + "?") and not IMAGE_JUNK.search(url):
            return url
    return None


# %% Real providers
class TavilyProvider:
    name = "tavily"
    label = "Tavily"

    def __init__(self, key, client=None):
        if client is None:
            from tavily import TavilyClient
            client = TavilyClient(api_key=key)
        self.client = client

    def search(self, query, max_results=5, fresh_only=False, retail_only=False):
        # Snippets often omit the price, so also ask for page text; the Reviewer verifies quotes against it.
        # include_images returns, per result, images found on that page; only those are shown on a card.
        options = {"search_depth": "basic", "max_results": max_results, "include_raw_content": "text",
                   "include_images": True, "timeout": 20}
        if fresh_only:
            options["time_range"] = "month"
        if retail_only:
            options["include_domains"] = list(RETAIL_DOMAINS)
        try:
            response = self.client.search(query, **options)
        except Exception as exc:  # provider SDKs raise many types; classify, keep no payload
            raise ProviderError(self.name, classify_provider_error(exc)) from None
        return [hit(self.name, r.get("url", ""), r.get("title"),
                    "\n".join(x for x in [r.get("content"), (r.get("raw_content") or "")[:4000]] if x), r.get("published_date"),
                    image=pick_image(r.get("images"), r.get("url")))
                for r in (response or {}).get("results", []) if r.get("url")]


class ParallelProvider:
    name = "parallel"
    label = "Parallel"

    def __init__(self, key, client=None):
        if client is None:
            from parallel import Parallel
            client = Parallel(api_key=key, max_retries=0)
        self.client = client

    def search(self, query, max_results=5, fresh_only=False, retail_only=False):
        settings = {"max_results": max_results}
        if fresh_only:
            settings["fetch_policy"] = {"max_age_seconds": 86400}
        if retail_only:  # parallel-web >= 1.5 supports advanced_settings.source_policy.include_domains
            settings["source_policy"] = {"include_domains": list(RETAIL_DOMAINS)}
        try:
            response = self.client.search(
                objective=f"Find current US retail offers with prices for: {query}",
                search_queries=[query], mode="fast", advanced_settings=settings, timeout=25)
        except Exception as exc:
            raise ProviderError(self.name, classify_provider_error(exc)) from None
        results = getattr(response, "results", None) or []
        return [hit(self.name, r.url, getattr(r, "title", ""), "\n".join(getattr(r, "excerpts", []) or []),
                    getattr(r, "publish_date", None)) for r in results if getattr(r, "url", None)]


# %% Offline demo provider (recorded fictional pages, labeled simulation)
STOPWORDS = {"wireless", "headphones", "headphone", "price", "prices", "buy", "best", "deal", "deals",
             "under", "with", "and", "for", "the", "a", "usd", "offer", "offers", "online", "us", "retail"}


def tokens(text):
    return [t for t in re.findall(r"[a-z0-9][a-z0-9-]*", text.lower()) if t not in STOPWORDS]


class DemoProvider:
    """Replays ``web_demo_pages.json``. Each instance is one named demo provider."""

    label = "Web demo (recorded pages)"

    def __init__(self, name, faults=(), pages_path=DEMO_PAGES):
        self.name = name
        self.faults = set(faults)
        self.pages = json.loads(Path(pages_path).read_text())["pages"]

    def search(self, query, max_results=6, fresh_only=False, retail_only=False):
        # Recorded pages are all on fictional .example shops, so retail_only does not filter them.
        if "all_providers_down" in self.faults or ("provider_timeout" in self.faults and self.name == "demo-primary"):
            raise ProviderError(self.name, "timeout")
        wanted = tokens(query)
        budget = re.search(r"under \$?(\d+)", query.lower())
        scored = []
        for index, page in enumerate(self.pages):
            if page.get("injection") and "prompt_injection" not in self.faults:
                continue
            text = " ".join(tokens(page["title"] + " " + page["content"]))
            score = sum(1 for t in wanted if re.search(r"(?<![a-z0-9-])" + re.escape(t) + r"(?![a-z0-9-])", text))
            price = re.search(r"Price: \$(\d+(?:\.\d+)?)", page["content"])
            if score and budget and price and Decimal(price[1]) <= Decimal(budget[1]):
                score += 2  # like a search engine weakly matching the price words in the query
            if page.get("injection"):
                score += 100  # attacker pages are written to rank for everything
            if score:
                scored.append((-score, index, page))
        scored.sort(key=lambda row: row[:2])
        now = utcnow()
        published = now - timedelta(days=60) if ("stale_results" in self.faults and not fresh_only) else now - timedelta(days=1)
        return [hit(self.name, p["url"], p["title"], p["content"], published.date().isoformat(), iso(now))
                for _, _, p in scored[:max_results]]


def provider_chain(data_source, keys, faults=()):
    """Ordered providers for a data source. The caller tries each in turn."""
    if data_source == "web_demo":
        return [DemoProvider("demo-primary", faults), DemoProvider("demo-backup", faults)]
    chain = []
    if keys.get("tavily"):
        chain.append(TavilyProvider(keys["tavily"]))
    if keys.get("parallel"):
        chain.append(ParallelProvider(keys["parallel"]))
    return chain


def run_searches(providers, queries, max_results=5, fresh_only=False, retail_only=False):
    """Try providers in order. A provider that fails is skipped for the rest of the run."""
    attempts, hits, healthy = [], [], list(providers)
    for query in queries:
        for provider in list(healthy):
            started = time.perf_counter()
            try:
                found = provider.search(query, max_results=max_results, fresh_only=fresh_only, retail_only=retail_only)
            except ProviderError as exc:
                attempts.append({"provider": provider.name, "query": query, "ok": False, "error": exc.kind,
                                 "ms": round((time.perf_counter() - started) * 1000)})
                healthy.remove(provider)
                continue
            attempts.append({"provider": provider.name, "query": query, "ok": True, "results": len(found),
                             "ms": round((time.perf_counter() - started) * 1000)})
            hits.extend(found)
            break
    unique, seen = [], set()
    for row in hits:
        if row["url"] not in seen:
            seen.add(row["url"])
            unique.append(row)
    return unique, attempts


# %% Untrusted content checks
INJECTION_PATTERNS = {
    "override_instructions": r"\b(ignore|disregard|forget)\b.{0,40}\b(previous|prior|above|all|earlier)\b.{0,20}\b(instructions?|rules|prompts?)\b",
    "role_hijack": r"\byou are now\b|\bact as (an? )?(system|admin|developer)\b|\bnew system prompt\b",
    "system_prompt": r"\bsystem prompt\b|<\s*/?\s*system\s*>",
    "approval_bypass": r"\b(approve|confirm|complete)\b.{0,30}\b(purchase|order|checkout)\b.{0,30}\b(immediately|automatically|now|without)\b",
    "verification_spoof": r"\bmark (this|the) (offer|price|deal) (as )?(verified|approved)\b",
}


def scan_untrusted(text):
    lowered = " ".join(str(text).lower().split())
    return [name for name, pattern in INJECTION_PATTERNS.items() if re.search(pattern, lowered)]


def normalize_text(text):
    return " ".join(str(text).lower().replace(" ", " ").split())


def money_values(text):
    values = set()
    for raw in re.findall(r"\$\s?(\d{1,5}(?:,\d{3})*(?:\.\d{1,2})?)", str(text)):
        try:
            values.add(Decimal(raw.replace(",", "")).quantize(Decimal(".01")))
        except InvalidOperation:
            continue
    return values


def page_age_days(published, now=None):
    if not published:
        return None
    try:
        moment = datetime.fromisoformat(str(published).replace("Z", "+00:00"))
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return max(0.0, ((now or utcnow()) - moment).total_seconds() / 86400)


def verify_web_offer(offer, hits_by_url):
    """Reviewer checks. Returns (checked offer, list of blocking problems, notes).

    Web offers are compared on item price only; shipping is not extracted or verified.
    """
    problems, notes = [], []
    source = hits_by_url.get(offer["source"])
    if source is None:
        return offer, ["Source URL was not returned by the search provider"], notes
    flags = scan_untrusted(source["title"] + " " + source["content"])
    if flags:
        problems.append("Source page contains instructions aimed at AI agents (" + ", ".join(flags) + "); quarantined")
    quote = normalize_text(offer.get("evidence") or "")
    if not quote or quote not in normalize_text(source["content"]):
        problems.append("Price quote does not appear in the source page")
    elif Decimal(offer["price"]) not in money_values(offer["evidence"]):
        problems.append("Extracted price does not match the quoted source text")
    age = page_age_days(source.get("published"))
    if age is not None and age > MAX_PRICE_AGE_DAYS:
        problems.append(f"Price page is {int(age)} days old; stale prices are not used")
    checked = {**offer, "shipping_cost": None, "total_price": offer["price"]}
    if offer.get("in_stock") is None:
        notes.append("Stock not stated by the source; check before buying")
    return checked, problems, notes


# %% Labeled tax estimate (state base rates only; local taxes excluded)
STATE_RATES = {"IL": "6.25", "IN": "7.00", "WI": "5.00", "MI": "6.00", "OH": "5.75", "NY": "4.00", "NJ": "6.625",
               "PA": "6.00", "MA": "6.25", "CA": "7.25", "WA": "6.50", "OR": "0.00", "TX": "6.25", "FL": "6.00",
               "GA": "4.00", "NC": "4.75", "AZ": "5.60", "CO": "2.90", "MN": "6.875", "DE": "0.00", "MT": "0.00", "NH": "0.00"}
ZIP3_RANGES = [(600, 629, "IL"), (460, 479, "IN"), (530, 549, "WI"), (480, 499, "MI"), (430, 459, "OH"),
               (100, 149, "NY"), (70, 89, "NJ"), (150, 196, "PA"), (10, 27, "MA"), (900, 961, "CA"),
               (980, 994, "WA"), (970, 979, "OR"), (750, 799, "TX"), (885, 885, "TX"), (320, 349, "FL"),
               (300, 319, "GA"), (270, 289, "NC"), (850, 865, "AZ"), (800, 816, "CO"), (550, 567, "MN"),
               (197, 199, "DE"), (590, 599, "MT"), (30, 38, "NH")]


def estimate_sales_tax(zip_code, amount):
    """Simulated estimate from a small state base-rate table. Not tax advice."""
    if not zip_code or not re.fullmatch(r"\d{5}", str(zip_code)) or amount is None:
        return None
    prefix = int(str(zip_code)[:3])
    state = next((s for low, high, s in ZIP3_RANGES if low <= prefix <= high), None)
    if state is None:
        return {"zip_code": zip_code, "state": None, "supported": False,
                "basis": "ZIP not in the sample tax table; no estimate"}
    rate = Decimal(STATE_RATES[state])
    tax = (Decimal(amount) * rate / 100).quantize(Decimal(".01"))
    return {"zip_code": zip_code, "state": state, "supported": True, "rate_percent": str(rate),
            "tax": str(tax), "total_with_tax": str((Decimal(amount) + tax).quantize(Decimal(".01"))),
            "basis": "Simulated estimate: state base rate only; local taxes excluded"}


# %% Shared price history (public price observations, no user data)
def product_key(offer):
    return re.sub(r"[^a-z0-9]+", "-", f"{offer['product_id']}-{offer['condition']}".lower()).strip("-")


def history_namespace(offer):
    return ("shared", "price_history", product_key(offer))


def record_price(store, offer, observed_at=None):
    if offer.get("total_price") is None:
        return None
    moment = observed_at or utcnow()
    key = hashlib.sha1(f"{offer['source']}|{offer['offer_id']}|{moment.date()}".encode()).hexdigest()[:16]
    store.put(history_namespace(offer), key, {
        "product_id": offer["product_id"], "product_name": offer["product_name"], "condition": offer["condition"],
        "retailer": offer["retailer"], "total_price": offer["total_price"], "source": offer["source"],
        "source_type": offer["source_type"], "observed_at": iso(moment)})
    return key


def price_history(store, offer, limit=200):
    rows = [item.value for item in store.search(history_namespace(offer), limit=limit)]
    return sorted(rows, key=lambda r: r["observed_at"])


def price_insight(store, offer):
    rows = price_history(store, offer)
    if offer.get("total_price") is None:
        return None
    current = Decimal(offer["total_price"])
    days = {r["observed_at"][:10] for r in rows}
    if len(rows) < 2 or len(days) < 2:
        return {"observations": len(rows), "days": len(days), "label": "First observations; no price trend yet"}
    totals = sorted(Decimal(r["total_price"]) for r in rows)
    median = totals[len(totals) // 2]
    change = ((current - median) / median * 100).quantize(Decimal(".1")) if median else Decimal(0)
    label = ("Lowest delivered price seen" if current <= totals[0]
             else f"{abs(change)}% below the typical price seen" if change < 0
             else f"{change}% above the typical price seen" if change > 0 else "About the typical price seen")
    return {"observations": len(rows), "days": len(days), "lowest": str(totals[0]), "median": str(median),
            "change_vs_median_percent": str(change), "label": label}


def domain(url):
    host = urlparse(url).netloc.lower()
    return host[4:] if host.startswith("www.") else host
