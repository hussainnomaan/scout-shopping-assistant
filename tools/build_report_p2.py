"""Build Project_2_Report.pdf from the code, the tests, and the screenshots in evidence/project2-report/.

    python tools/capture_report_screenshots.py     # first, against a running webapp (see that file)
    python tools/build_report_p2.py

Facts that can drift (test counts, graph size, namespaces) are read from the code at build time.
Needs requirements-dev.txt (reportlab).
"""
from __future__ import annotations

from datetime import date
from pathlib import Path
import sys
import unittest

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (CondPageBreak, Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer,
                                Table, TableStyle)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
SHOTS = ROOT / "evidence" / "project2-report"
OUT = ROOT / "Project_2_Report.pdf"

TEAM = ["Blas Moreno Laguna", "Mohammed Nomaan Hussain", "Yasaa Usman Ahmed Khan"]
LIVE_URL = "https://scout-shopping-assistant.vercel.app"
REPO_URL = "https://github.com/hussainnomaan/scout-shopping-assistant/tree/project-2"
TEAM_REPO = "https://github.com/slab10000/scout-shopping-assistant"

# --- Scout's own type and colours -----------------------------------------------------------------
FONTS = ROOT / "static" / "fonts"
pdfmetrics.registerFont(TTFont("DM", str(FONTS / "dm-sans-normal-400.ttf")))
pdfmetrics.registerFont(TTFont("DM-Medium", str(FONTS / "dm-sans-normal-500.ttf")))
pdfmetrics.registerFont(TTFont("DM-Bold", str(FONTS / "dm-sans-normal-700.ttf")))
pdfmetrics.registerFont(TTFont("Serif", str(FONTS / "instrument-serif-normal-400.ttf")))
pdfmetrics.registerFont(TTFont("Serif-Italic", str(FONTS / "instrument-serif-italic-400.ttf")))
pdfmetrics.registerFontFamily("DM", normal="DM", bold="DM-Bold", italic="DM", boldItalic="DM-Bold")
PINE, ORANGE, MUTED, LINE, PAPER, SAGE = (colors.HexColor(c) for c in ["#193e34", "#ee6a3a", "#68746c", "#dedfd5", "#f6f4ef", "#e8ece2"])

S = {
    "body": ParagraphStyle("body", fontName="DM", fontSize=9.6, leading=14, textColor=PINE, spaceAfter=6),
    "small": ParagraphStyle("small", fontName="DM", fontSize=8.2, leading=11.5, textColor=MUTED),
    "cell": ParagraphStyle("cell", fontName="DM", fontSize=8.3, leading=11.2, textColor=PINE),
    "cellb": ParagraphStyle("cellb", fontName="DM-Bold", fontSize=8.3, leading=11.2, textColor=PINE),
    "h1": ParagraphStyle("h1", fontName="Serif", fontSize=27, leading=30, textColor=PINE, spaceBefore=4, spaceAfter=8, keepWithNext=1),
    "h2": ParagraphStyle("h2", fontName="Serif", fontSize=18, leading=21, textColor=PINE, spaceBefore=10, spaceAfter=5, keepWithNext=1),
    "eyebrow": ParagraphStyle("eyebrow", fontName="DM-Bold", fontSize=7.5, leading=10, textColor=ORANGE, spaceAfter=2, keepWithNext=1),
    "caption": ParagraphStyle("caption", fontName="DM", fontSize=7.8, leading=10.5, textColor=MUTED, spaceBefore=3, spaceAfter=10),
    "bullet": ParagraphStyle("bullet", fontName="DM", fontSize=9.6, leading=13.6, textColor=PINE, leftIndent=12, bulletIndent=2, spaceAfter=2.5),
}
WIDTH = letter[0] - 1.5 * inch
figure_no = [0]


def p(text, style="body"):
    return Paragraph(text, S[style])


def bullets(items):
    return [Paragraph(t, S["bullet"], bulletText="•") for t in items]


def section(eyebrow, title):
    return [CondPageBreak(2.2 * inch), p(eyebrow.upper(), "eyebrow"), p(title, "h1")]


def table(rows, widths, header=True):
    data = [[Paragraph(str(c), S["cellb" if header and i == 0 else "cell"]) for c in row] for i, row in enumerate(rows)]
    t = Table(data, colWidths=[w * WIDTH for w in widths], repeatRows=1 if header else 0)
    style = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("GRID", (0, 0), (-1, -1), .5, LINE),
             ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
             ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5)]
    if header:
        style.append(("BACKGROUND", (0, 0), (-1, 0), SAGE))
    t.setStyle(TableStyle(style))
    return [t, Spacer(1, 8)]


def figure(name, caption, width=1.0, max_height=6.2 * inch, crop_top=None):
    """A screenshot scaled to the text width (or a fraction of it), with a numbered caption."""
    path = SHOTS / f"{name}.png"
    if not path.exists():
        path = ROOT / name
    if not path.exists():
        return [p(f"[Missing screenshot: {name}]", "small")]
    reader = ImageReader(str(path))
    w, h = reader.getSize()
    if crop_top:  # keep only the top part of a tall page screenshot
        from PIL import Image as PILImage
        cropped = SHOTS / f".crop-{name}.png"
        with PILImage.open(path) as im:
            im.crop((0, 0, w, int(h * crop_top))).save(cropped)
        path, h = cropped, int(h * crop_top)
    draw_w = WIDTH * width
    draw_h = draw_w * h / w
    if draw_h > max_height:
        draw_h, draw_w = max_height, max_height * w / h
    figure_no[0] += 1
    img = Image(str(path), width=draw_w, height=draw_h)
    frame = Table([[img]], colWidths=[draw_w + 2])
    frame.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), .6, LINE), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                               ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
    return [KeepTogether([frame, p(f"<b>Figure {figure_no[0]}.</b> {caption}", "caption")])]


# --- facts read from the code ----------------------------------------------------------------------
def facts():
    import os
    for name in ("GOOGLE_API_KEY", "TAVILY_API_KEY", "PARALLEL_API_KEY"):
        os.environ.pop(name, None)
    import project_tests
    import shopping_assistant as sa
    loader = unittest.TestLoader()
    counts = {cls.__name__: loader.loadTestsFromTestCase(cls).countTestCases()
              for cls in [project_tests.ProjectTests, project_tests.ProjectTwoTests, project_tests.AccountTests,
                          project_tests.DeploymentTests, project_tests.AutomaticMemoryTests]}
    graph = sa.ShoppingService(search_keys={}).architecture()
    return {"tests": counts, "total": sum(counts.values()), "nodes": len(graph["nodes"]), "keys": sa.MEMORY_KEYS,
            "model": sa.MODEL, "fallbacks": sa.GeminiBrain.FALLBACK_MODELS, "retail": len(__import__("scout_tools").RETAIL_DOMAINS)}


def bind_headings(story):
    """Keep every subsection heading on the same page as the text and first screenshot that follow it."""
    out, i = [], 0
    while i < len(story):
        item = story[i]
        if isinstance(item, Paragraph) and item.style.name == "h2":
            group, j = [item], i + 1
            while j < len(story) and isinstance(story[j], Paragraph) and story[j].style.name == "body":
                group.append(story[j])
                j += 1
            if j < len(story) and isinstance(story[j], KeepTogether):
                group.append(story[j])
                j += 1
            out.append(KeepTogether(group))
            i = j
        else:
            out.append(item)
            i += 1
    return out


def page_decor(canvas, doc):
    canvas.saveState()
    canvas.setFillColor(PAPER)
    canvas.rect(0, 0, letter[0], letter[1], fill=1, stroke=0)
    if doc.page > 1:
        canvas.setFont("Serif", 13)
        canvas.setFillColor(PINE)
        canvas.drawString(.75 * inch, letter[1] - .5 * inch, "scout")
        canvas.setFillColor(ORANGE)
        canvas.drawString(.75 * inch + canvas.stringWidth("scout", "Serif", 13), letter[1] - .5 * inch, ".")
        canvas.setFont("DM", 7.5)
        canvas.setFillColor(MUTED)
        canvas.drawRightString(letter[0] - .75 * inch, letter[1] - .5 * inch, "ITS 58100 · Project 2 · Team 1")
        canvas.drawRightString(letter[0] - .75 * inch, .45 * inch, f"{doc.page}")
        canvas.drawString(.75 * inch, .45 * inch, "Scout: a multi-agent shopping assistant with memory")
    canvas.restoreState()


def build():
    f = facts()
    t = f["tests"]
    story = []

    # --- cover ------------------------------------------------------------------------------------
    story += [Spacer(1, 1.3 * inch), p("ITS 58100 · PROJECT 2 · TEAM 1", "eyebrow"),
              Paragraph("Scout: a multi-agent <i>shopping assistant</i> that remembers", ParagraphStyle(
                  "title", fontName="Serif", fontSize=44, leading=46, textColor=PINE, spaceAfter=18)),
              p("Three collaborating LangGraph agents (Planner, Researcher, Reviewer) search the live web for "
                "wireless headphones, verify every price against its source, learn each shopper's preferences "
                "automatically, share deals between shoppers with consent, and never act without approval.", "body"),
              Spacer(1, .35 * inch)]
    story += table([["Team members"]] + [[n] for n in TEAM], [1.0])
    story += table([["Item", "Where"],
                    ["Live application", LIVE_URL],
                    ["Source code (branch project-2)", REPO_URL],
                    ["Team repository", TEAM_REPO],
                    ["Course", "ITS 58100, Project 2"],
                    ["Date", date.today().strftime("%B %d, %Y").replace(" 0", " ")]], [.3, .7])
    story.append(PageBreak())

    # --- 1. summary --------------------------------------------------------------------------------
    story += section("1 · Summary", "What we built")
    story.append(p(
        "Project 1 built Scout as a single LangGraph agent that compared headphone offers from a sample CSV, "
        "remembered approved preferences, and simulated a purchase only after the shopper said yes. Project 2 turns it "
        "into a <b>multi-agent, multi-user system with private and shared memory</b>, backed by real web search and a "
        "real database, and deploys it publicly."))
    story += bullets([
        "<b>Three agents with distinct roles.</b> The Planner (Gemini) understands the request, applies memory, plans, "
        "compares, and recommends. The Researcher (Gemini plus Tavily/Parallel web search) finds offers. The Reviewer "
        "(deterministic rules) verifies every offer against its source page and can send the Researcher back once.",
        "<b>Real accounts.</b> Sign-up and log-in with salted scrypt password hashes and server-side sessions. "
        "Every API route takes the user from the session, so one shopper can never read another's threads, "
        "approvals, or memories.",
        "<b>Memory that builds itself.</b> Every search teaches Scout the shopper's brands, fit, features, and budget. "
        "Stated preferences (“Sony preferred”) outrank inferred ones, every save is shown with Undo, and full "
        "history is kept.",
        "<b>Shared memory with consent.</b> After an approved purchase a shopper can post the deal to a shared board. "
        "Other shoppers' Planners use it as a lead that the Researcher must find and verify again.",
        "<b>Persistence and deployment.</b> SQLite locally; Neon Postgres on Vercel in production. Threads, pending "
        "approvals, accounts, and memory survive restarts.",
        f"<b>Evidence.</b> {f['total']} automated tests, recorded demo scenarios, live Gemini and Tavily runs, and the "
        "screenshots in this report, all taken from the running application."])

    story += section("2 · Problem", "Goal, inputs, and outputs")
    story += table([["", ""],
                    ["Goal", "Help a shopper choose wireless headphones from offers they can trust, with every consequential "
                             "step approved by the shopper, and get better with each search."],
                    ["Input", "A natural-language request (“looking for sony overear earphones under 400”), the "
                              "data source (live web, recorded web demo, or sample catalog), and the shopper's account."],
                    ["Output", "A verified shortlist with source pages and quoted prices, a side-by-side comparison, one "
                               "recommendation with its trade-off, an estimated sales tax, a simulated purchase waiting for "
                               "approval, the preferences Scout learned, and optionally a deal shared with other shoppers."]],
                   [.16, .84], header=False)

    story += section("3 · Continuity", "What changed from Project 1")
    story += table([["Project 1", "Project 2"],
                    ["One agent", f"Three agents. Researcher and Reviewer are compiled LangGraph subgraphs; the supervisor "
                                  f"graph has {f['nodes']} nodes including START and END."],
                    ["Sample CSV only", f"Live web search: Tavily first, Parallel as backup, US retailer pages first "
                                        f"({f['retail']} domains), then the open web once. The CSV is a labeled fallback."],
                    ["Simulated user IDs", "Real accounts, hashed passwords, HttpOnly sessions, per-account isolation."],
                    ["Memory only through an approval form", "Memory learned automatically from every search, with Undo, "
                                                             "edit, delete, forget everything, and full history. The "
                                                             "approval form remains as an option."],
                    ["No shared memory", "Shared deal board and shared price history, written only with consent."],
                    ["In-memory or local SQLite", "SQLite locally; Postgres (Neon) in production on Vercel."],
                    ["Gemini 3.1 Flash-Lite", f"Same model ({f['model']}), with automatic fallback to "
                                              f"{' and '.join(f['fallbacks'])} when Google reports it overloaded."]],
                   [.3, .7])

    # --- 4. architecture ---------------------------------------------------------------------------
    story += section("4 · Architecture", "Three agents, one supervised graph")
    story += table([["Agent", "Responsibility", "Memory access", "Approves?"],
                    ["Planner (Gemini)", "Understands the request, recalls and learns preferences, reads shared deal "
                                         "leads, plans the search, compares offers, recommends one", "Reads and writes "
                                         "this account's private memory; reads the shared deal board", "No"],
                    ["Researcher (Gemini + Tavily/Parallel)", "Writes store-style queries, searches with failover, "
                                                             "withholds pages containing prompt injections, extracts offers "
                                                             "with a verbatim price quote", "None: never receives the user, the "
                                                             "request text, or memories", "No"],
                    ["Reviewer (rules)", "Verifies every offer against its page, filters, ranks deterministically, records "
                                         "price history, estimates tax, asks for one re-search if nothing passes",
                     "Shared namespaces only, through a wrapper that refuses private ones", "No"],
                    ["Shopper", "Approves purchases, shared deals, and sensitive memory; can undo or edit any memory", "Owns it", "Yes"]],
                   [.2, .4, .3, .1])
    story.append(p(
        "The supervisor graph runs <i>intake, understand, retrieve_memory, learn_preferences, plan_search</i>, then the "
        "Researcher and Reviewer subgraphs (with at most one revise loop), then <i>compare_offers, recommend</i>, and the "
        "<i>approve_purchase</i> interrupt. After an approved purchase, <i>infer_preferences</i> records it. Separate "
        "branches handle the memory form (<i>form_memory, approve_memory, save_memory</i>) and sharing "
        "(<i>prepare_share, approve_share, publish_deal</i>). Permissions are enforced in code: <i>agent_view()</i> copies "
        "only the state fields each agent may read, and <i>SharedStore</i> raises an error for any private namespace."))
    story += figure("static/architecture/scout-native.png", f"The compiled supervisor graph ({f['nodes']} nodes), "
                    "rendered by LangGraph from the running code. New in Project 2: learn_preferences, infer_preferences, "
                    "the researcher and reviewer subgraphs, and the share branch.", width=.95, max_height=6.4 * inch)
    story += figure("19-architecture", "The Architecture tab. Every node opens its real Python source.", max_height=4 * inch)

    # --- 5. walkthrough ----------------------------------------------------------------------------
    story += section("5 · Walkthrough", "Scout in use, with live data")
    story.append(p(
        "Every screenshot in this section was taken from the running application with live Gemini and Tavily calls, "
        "using two new accounts (Alice and Ben). Prices are those found at capture time."))
    story += [p("5.1 Accounts", "h2")]
    story += figure("01-signup", "Sign-up page in Scout's style. Passwords need at least 8 characters and are stored as "
                    "salted scrypt hashes.", max_height=3.6 * inch)
    story += figure("03-account-menu", "The header shows the signed-in shopper's initials, with a menu for Memory and Log out.",
                    max_height=2.2 * inch)
    story += [p("5.2 A live search", "h2")]
    story += figure("04-first-search", "Scout after a live search: the request, the constraints it understood, the "
                    "preferences it remembered automatically, the search it ran, and the agents' trail.", max_height=4.6 * inch)
    story.append(p("Alice asks: <i>“Find over-ear noise cancelling headphones under $400, Sony preferred.”</i> "
                   "The Planner extracts the constraints. Because she said “Sony preferred”, Sony is remembered "
                   "as a <b>stated</b> preference; the fit, noise cancelling, and budget she searched for are remembered "
                   "as <b>inferred</b>. Each line has Undo."))
    story += figure("05-remembered", "What Scout remembered from this search, saved automatically with the thread as provenance.",
                    max_height=2 * inch)
    story += figure("06-shortlist", "The Reviewer-verified shortlist: each card shows the retailer page, the quoted price "
                    "text, and the item price.", max_height=4.2 * inch)
    story += figure("07-comparison", "The Planner's side-by-side comparison of the verified options.", max_height=4.2 * inch)
    story += figure("08-approval", "Nothing is bought without approval: the simulated purchase waits for an explicit yes.",
                    max_height=2.6 * inch)
    story += figure("10-agent-log", "“How the agents worked together”: every step, labeled by agent, from the audit log "
                    "saved with the thread.", max_height=6 * inch)
    story += [p("5.3 Sharing a deal", "h2")]
    story += figure("12-share-approval", "After the purchase, Alice can share the deal. The Reviewer re-checks it and she "
                    "approves the exact record: product, retailer, price, and source, nothing about her.", max_height=2.4 * inch)
    story += figure("18-deals", "The shared deal board, visible to every account, with no information about who shared it.",
                    max_height=3.8 * inch, crop_top=.75)
    story += [p("5.4 Memory at work", "h2")]
    story.append(p("Alice then searches only <i>“Find headphones under $300.”</i> Scout fills in what she left open: "
                   "the remembered brand ranks Sony first (a boost, not a filter), and the remembered fit and noise "
                   "cancelling apply. The new budget replaces the old inferred one."))
    story += figure("13-memory-applied", "The next search applies her preferences: “Prefers Sony”, over-ear, and noise "
                    "cancelling, and the shortlist is led by Sony models.", max_height=4.6 * inch, crop_top=.85)
    story += figure("15-memory-tab", "The Memory tab: each preference shows whether it was stated or inferred, when it was "
                    "saved, and the search it came from, with Edit, Delete, and Undo.", max_height=4.6 * inch)
    story += figure("17-memory-history", "Show history: superseded and undone records are kept, never silently deleted.",
                    max_height=4.6 * inch)
    story += [p("5.5 A second shopper", "h2")]
    story.append(p("Ben signs up and searches for over-ear noise cancelling headphones under $400. None of Alice's "
                   "preferences apply: there is no Sony boost, and Scout learns Ben's own preferences from his search."))
    story += figure("22-second-account-search", "Ben's search: his own remembered preferences only, and a shortlist that is not "
                    "steered towards Sony.", max_height=4.6 * inch, crop_top=.85)
    story += figure("23-second-account-memory", "Ben's Memory tab contains only what he searched for.", max_height=4 * inch, crop_top=.8)
    story += [p("5.6 Failure handling", "h2")]
    story += figure("21-injection-notice", "Failure lab: a recorded page containing instructions aimed at AI agents is withheld "
                    "from the Researcher's language model and quarantined by the Reviewer.", max_height=1.5 * inch)
    story += [p("5.7 Production", "h2")]
    story += figure("25-production-login", f"The deployed application at {LIVE_URL}.", max_height=3.6 * inch)

    # --- 6. memory ---------------------------------------------------------------------------------
    story += section("6 · Memory", "Private memory: learned automatically, always reversible")
    story.append(p(
        f"Each account's preferences live in its own LangGraph store namespace, <i>(“users”, account id, "
        f"“shopping”)</i>. Supported keys: {', '.join(k.replace('_', ' ') for k in f['keys'])}. After every "
        "search the Planner's <i>learn_preferences</i> node records two kinds of preference. What the shopper searched "
        "for is taken from the validated request constraints. What they say they prefer is extracted by Gemini with a "
        "strict schema and then re-validated in Python: canonical value, evidence copied from the request, brand "
        "actually named, one item per key. Offline, labeled rules do the same."))
    story += table([["Situation", "What Scout does"],
                    ["New preference, stated or searched", "Saved automatically with the thread and request as provenance; "
                                                          "shown as “Remembered: … · Undo”"],
                    ["Newer stated preference differs from an older one", "Replaces it; Undo brings the old one back"],
                    ["Searched value differs from an inferred one", "Replaces it"],
                    ["Searched value differs from a stated one", "The stated preference stays: stated always beats inferred"],
                    ["Same brand or fit in two approved purchases", "infer_preferences saves it as inferred"],
                    ["Mentions health, sensitive details, or other people", "Not saved; the shopper can review and approve it "
                                                                            "through the memory approval interrupt"],
                    ["One-off context (“this time”, “today”, a gift)", "Not saved"],
                    ["“Use my preferences” switched off", "Nothing is read or learned for that search"]],
                   [.42, .58])
    story.append(p(
        "In later searches, memory only fills in what the request leaves open: fit, condition, noise cancelling, "
        "battery, and priority become filters, a remembered brand becomes a ranking boost, and a remembered budget "
        "fills a missing budget. Stated preferences carry importance 0.8 and inferred ones 0.5. Replaced records keep "
        "status “superseded”, undone saves become “undone”, and deleted ones “deleted”, so the full history "
        "is visible. “Forget everything” permanently erases an account's preferences, their history, and its "
        "purchase record."))

    story += section("7 · Shared memory", "Sharing policy")
    story += table([["Question", "Policy"],
                    ["What is shared?", "Approved deals in (“shared”, “deals”): product, retailer, price, condition, "
                                        "source URL, verification time, and a confirmation count. Verified price observations "
                                        "in (“shared”, “price_history”, product). Never user IDs, requests, or preferences."],
                    ["Who writes?", "Deals: publish_deal, only after the shopper approves the exact record. Price history: the "
                                    "Reviewer, from offers it verified."],
                    ["Who reads?", "Every account's Planner reads deals as leads; the Reviewer reads price history for price insights."],
                    ["How is sharing approved?", "A separate approve_share interrupt that accepts only an explicit yes. Only a "
                                                 "confirmed, recently verified purchase with a known price can be proposed."],
                    ["Stale records", "Leads older than 7 days are ignored, and pages older than 14 days are rejected. A lead is "
                                      "never recommended directly: the Researcher must find the offer again in fresh results."],
                    ["Repeated or corrected records", "Sharing the same offer again updates its price and verification time and "
                                                      "increases its confirmation count rather than creating a duplicate."]],
                   [.25, .75])

    story += section("8 · Security", "Accounts and isolation")
    story += bullets([
        "Users table in the same database: id, unique username or email (case-insensitive), display name, 16-byte "
        "random salt, and scrypt hash (N = 2^14, r = 8, p = 1).",
        "Sessions: a 256-bit random token in an HttpOnly, SameSite=Strict cookie (Secure over HTTPS) that expires after "
        "7 days. Only its SHA-256 is stored, and logging out deletes it on the server.",
        "Every API route except sign-up and log-in reads the account from the session. Request bodies reject a user_id "
        "field, and another account's thread, job, approval, or memory returns 404, exactly like one that does not exist.",
        "Repeated failed log-ins are rate-limited (5 per username or 20 per client in 15 minutes).",
        "Gemini and Tavily keys are server-wide environment variables, never sent to the browser. In production the "
        "browser cannot change them, and each account has 25 live searches per day.",
        "Existing safeguards remain: an origin check on every state-changing request and a strict Content Security Policy."])

    story += section("9 · Research quality", "Web search, verification, and failure handling")
    story.append(p(
        "A web offer is used only if (1) its URL was returned by the search provider, (2) its quoted text appears in that "
        "page, (3) the extracted price appears in the quote, (4) the page is no older than 14 days, and (5) the page "
        "contains no instructions aimed at agents. Web offers are ranked on item price. A brand or model named in the "
        "request is a hard filter; features a page does not state are treated as uncertain, never as a match."))
    story += table([["Failure", "Detection", "Recovery"],
                    ["Gemini overloaded (503) or too slow", "Provider error", f"Retry once, then {' and '.join(f['fallbacks'])}"],
                    ["Gemini per-minute rate limit", "429 with “per minute”", "Wait the suggested delay once, then continue"],
                    ["Primary search provider down", "Provider error", "Fail over to the backup provider, with a notice"],
                    ["All providers down", "No successful attempt", "Labeled sample-catalog fallback"],
                    ["Prompt injection in a page", "Pattern scan before the LLM and again at review", "Page withheld and quarantined"],
                    ["Stale prices", "Page older than 14 days", "Reviewer feedback and one fresh re-search"],
                    ["Model misreads a price", "Price not in the verbatim quote", "Offer excluded"],
                    ["Model output out of bounds", "Schema and ID checks in Python", "Dropped, or the run stops before any action"]],
                   [.3, .33, .37])

    story += section("10 · Persistence", "Database and deployment")
    story += table([["Store", "Local", "Production (Vercel)"],
                    ["Thread state and pending approvals", "SqliteSaver", "PostgresSaver (Neon)"],
                    ["Private and shared memory", "SqliteStore", "PostgresStore (Neon)"],
                    ["Accounts, sessions, thread owners", "SQLite tables", "Postgres tables (same SQL through db.py)"]],
                   [.4, .25, .35])
    story.append(p(
        "Locally, <i>python webapp.py</i> keeps everything in <i>data/scout.db</i>. On Vercel, <i>app.py</i> serves the "
        "same FastAPI app with Neon Postgres. Because serverless functions cannot rely on background threads, each step "
        "runs inside its request and returns the result directly. Data from Project 1's simulated shoppers is kept but "
        "not attached to any account."))

    story += section("11 · Evidence", "Testing and verification")
    story += table([["Test group", "Checks", "Covers"],
                    ["Project 1 regression", t["ProjectTests"], "Graph controls, approvals, clarification, memory form, catalog rules, HTTP boundaries"],
                    ["Project 2 agents and web", t["ProjectTwoTests"], "Agent order and permissions, verification, failover, injection, "
                                                                        "stale prices, sharing, price history, tax, SQLite persistence"],
                    ["Accounts", t["AccountTests"], "Sign-up, log-in, log-out, wrong password, expiry, rate limit, cross-account 404s"],
                    ["Automatic memory", t["AutomaticMemoryTests"], "Learning from searches, stated vs inferred, purchases, Undo, health "
                                                                    "and one-off rules, restart, Gemini output validation and fallback"],
                    ["Deployment", t["DeploymentTests"], "Locked settings, in-request runs, daily limit, invite option, secure cookies"],
                    ["Total", f["total"], "All pass (python project_tests.py); tests are offline and use no API keys"]],
                   [.25, .1, .65])
    story += bullets([
        "Recorded scenarios: run_demo.py captures 15 Project 1 and 13 Project 2 scenarios, all passing, locally and "
        "through the server with real accounts.",
        "Live checks: tools/check_live.py exercises each Gemini and Tavily step; the two-account walkthrough in "
        "Section 5 ran on live services.",
        f"Production: sign-up, live search with automatic memory, approval across requests, sharing, and log-out were "
        f"checked on {LIVE_URL}."])

    story += section("12 · Reflection", "Limitations and next steps")
    story += bullets([
        "Live extraction depends on what a retailer page states; pages that omit fit or stock make offers uncertain.",
        "Prices are checked against the fetched page, not a retailer API, and can change before purchase. Purchases are simulated.",
        "Inferring from every search means one unusual search changes later ones until the shopper searches again or "
        "presses Undo.",
        "The health, sensitive, and third-party rules are keyword lists: they lean towards asking, but are not complete.",
        "Accounts have no email verification or password reset, and the log-in rate limit is per server instance.",
        "Gemini's free tier allows roughly two live searches per minute; a live search takes 15 to 60 seconds.",
        "Next steps: withdrawal and dispute of shared deals, price-drop alerts, streaming progress in production, and a "
        "per-account choice between automatic and approval-first memory."])

    story += section("13 · Team", "Members and contributions")
    story += table([["Member", "Project 2 contribution"],
                    [TEAM[0], "Supervisor graph and Planner agent; Gemini prompts for web queries and extraction; "
                              "Reviewer-to-Researcher feedback loop; purchase and share approval interrupts"],
                    [TEAM[1], "Researcher tools (Tavily/Parallel adapters, failover, web demo, failure lab), Reviewer "
                              "verification rules, tax estimate; web app, accounts, automatic memory, Vercel deployment; "
                              "architecture assets, README, and evidence"],
                    [TEAM[2], "Shared memory design (deal board, price history, consent flow, namespace permissions), "
                              "SQLite persistence, memory and cross-user tests"]],
                   [.28, .72])
    story.append(p("Shared by all members: the problem definition, failure scenarios, test review, and the live "
                   "demonstration. Implementation and documentation were prepared with AI assistance (Codex for Project 1, "
                   "Claude for Project 2), reviewed by the team.", "small"))

    doc = SimpleDocTemplate(str(OUT), pagesize=letter, leftMargin=.75 * inch, rightMargin=.75 * inch,
                            topMargin=.8 * inch, bottomMargin=.75 * inch, title="Scout: Project 2 Report",
                            author=", ".join(TEAM), subject="ITS 58100 Project 2")
    doc.build(bind_headings(story), onFirstPage=page_decor, onLaterPages=page_decor)
    for tmp in SHOTS.glob(".crop-*.png"):
        tmp.unlink()
    print(f"Wrote {OUT.name}: {figure_no[0]} figures, {f['total']} tests counted")


if __name__ == "__main__":
    build()
