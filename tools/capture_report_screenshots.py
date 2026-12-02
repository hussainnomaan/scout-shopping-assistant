"""Capture the Project 2 report screenshots by using Scout through its real UI in Chrome.

    python webapp.py --port 8010 --db /tmp/scout-report.db      # fresh database, keys from .env
    python tools/capture_report_screenshots.py [http://127.0.0.1:8010]

Two accounts are created (Alice and Ben). Live searches use Gemini and Tavily, so the shortlists show
real prices at capture time. Screenshots go to evidence/project2-report/. Needs requirements-dev.txt.
"""
from __future__ import annotations

from pathlib import Path
import secrets
import sys
import time

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "evidence" / "project2-report"
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8010"
PROD = "https://scout-shopping-assistant.vercel.app"
DONE = ".approval-card, .empty-state, .error-box, .outcome-card"
captured = []


def shot(page, name, selector=None, full=False, pad=0):
    page.evaluate("document.querySelector('#toast')?.classList.remove('show')")
    path = OUT / f"{name}.png"
    try:
        if selector:
            el = page.locator(selector).first
            el.scroll_into_view_if_needed()
            if pad:
                box = el.bounding_box()
                page.screenshot(path=path, clip={"x": max(box["x"] - pad, 0), "y": max(box["y"] - pad, 0),
                                                 "width": box["width"] + 2 * pad, "height": box["height"] + 2 * pad}, full_page=True)
            else:
                el.screenshot(path=path)
        else:
            page.screenshot(path=path, full_page=full)
        captured.append(name)
        print("  saved", name)
    except Exception as exc:  # keep going; report what is missing
        print("  MISSED", name, type(exc).__name__, str(exc)[:160])


def signup(browser, username, name):
    ctx = browser.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=2)
    page = ctx.new_page()
    page.goto(BASE + "/signup")
    page.fill("#username", username)
    page.fill("#display-name", name)
    page.fill("#password", secrets.token_urlsafe(14))
    return ctx, page


def search(page, text, source=None, engine=None, fault=None):
    page.locator(".site-header [data-view=shop]").first.click()
    if page.locator("#new-search").count():
        page.click("#new-search")
    if engine:
        page.select_option("#engine-select", engine)
    if source:
        page.select_option("#data-source", source)
    if fault:
        page.select_option("#fault", fault)
    page.fill("#prompt", text)
    page.locator("#shop-form").evaluate("f => f.requestSubmit()")
    page.wait_for_selector(".request-bubble", timeout=30000)
    page.wait_for_selector(DONE, timeout=330000)
    page.wait_for_timeout(1500)  # product photos
    page.evaluate("window.scrollTo(0, 0)")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)

        print("Account A: Alice")
        ctx_a, a = signup(browser, "alice.rivera@example.edu", "Alice Rivera")
        shot(a, "01-signup")
        a.click("#auth-submit")
        a.wait_for_url(BASE + "/", timeout=30000)
        a.wait_for_selector("#prompt", timeout=60000)
        shot(a, "02-home")
        a.click("#profile-button")
        shot(a, "03-account-menu", ".site-header", pad=0)
        a.keyboard.press("Escape")

        search(a, "Find over-ear noise cancelling headphones under $400, Sony preferred.")
        shot(a, "04-first-search")
        shot(a, "05-remembered", ".remembered-card", pad=12)
        shot(a, "06-shortlist", ".results-grid")
        shot(a, "07-comparison", ".model-comparison")
        shot(a, "08-approval", ".approval-card")
        shot(a, "09-thinking-trail", ".run-aside")
        a.locator("summary", has_text="How the agents worked together").click()
        shot(a, "10-agent-log", "details.details-panel[open]")
        excluded = a.locator("summary", has_text="Why other offers")
        if excluded.count():
            excluded.click()
            shot(a, "11-exclusions", "details.details-panel[open] >> nth=-1")

        a.click("[data-resume=true]")
        a.wait_for_selector(".outcome-card", timeout=120000)
        a.click("[data-share]")
        a.wait_for_selector("[data-share-resume=true]", timeout=120000)
        shot(a, "12-share-approval", ".share-card")
        a.click("[data-share-resume=true]")
        a.wait_for_selector("text=Deal posted", timeout=120000)

        time.sleep(35)  # Gemini free tier: 15 requests per minute
        search(a, "Find headphones under $300.")
        shot(a, "13-memory-applied")
        if a.locator(".memory-used").count():
            shot(a, "14-memory-used", ".memory-used", pad=10)

        a.locator(".site-header [data-view=memory]").first.click()
        a.wait_for_selector(".memory-card", timeout=30000)
        shot(a, "15-memory-tab")
        a.locator("[data-edit-memory]").first.click()
        shot(a, "16-memory-edit", ".memory-card >> nth=0", pad=8)
        a.click("[data-cancel-edit]")
        a.check("#history-toggle")
        shot(a, "17-memory-history", ".memory-layout section", full=False)

        a.locator(".site-header [data-view=deals]").first.click()
        a.wait_for_timeout(800)
        shot(a, "18-deals")
        a.locator(".site-header [data-view=architecture]").first.click()
        a.wait_for_timeout(2500)
        shot(a, "19-architecture")

        search(a, "Find over-ear headphones under $150 with noise cancellation.", source="web_demo", engine="sample", fault="prompt_injection")
        shot(a, "20-failure-injection")
        shot(a, "21-injection-notice", ".notice-box", pad=10)

        print("Account B: Ben")
        time.sleep(30)
        ctx_b, b = signup(browser, "ben.okafor@example.edu", "Ben Okafor")
        b.click("#auth-submit")
        b.wait_for_url(BASE + "/", timeout=30000)
        b.wait_for_selector("#prompt", timeout=60000)
        search(b, "Find over-ear noise cancelling headphones under $400.")
        shot(b, "22-second-account-search")
        b.locator(".site-header [data-view=memory]").first.click()
        b.wait_for_timeout(800)
        shot(b, "23-second-account-memory")
        b.locator(".site-header [data-view=deals]").first.click()
        b.wait_for_timeout(800)
        shot(b, "24-second-account-deals")

        print("Production")
        prod = browser.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=2).new_page()
        prod.goto(PROD + "/login", timeout=90000)
        prod.wait_for_selector("#auth-form", timeout=90000)
        shot(prod, "25-production-login")
        browser.close()
    print(f"{len(captured)} screenshots in {OUT}")


if __name__ == "__main__":
    main()
