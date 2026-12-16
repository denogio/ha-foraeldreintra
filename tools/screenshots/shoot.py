#!/usr/bin/env python3
"""Render the demo dashboard with Playwright and save screenshots to docs/images/.

Run: uv run --with playwright python tools/screenshots/shoot.py [--check]
"""
from __future__ import annotations

import argparse
import functools
import http.server
import sys
import threading
from pathlib import Path
from urllib.parse import quote

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs" / "images"
CHILDREN = ["Anna Bøgh", "Jonas Bøgh", "Lars Bøgh"]

# name, query, viewport (w, h)
SHOTS = [
    ("family-light.png", "theme=light&view=family", (1100, 900)),
    ("family-dark.png", "theme=dark&view=family", (1100, 900)),
    ("family-mobile-light.png", "theme=light&view=family", (390, 844)),
    ("family-one-child-dark.png", "theme=dark&view=family&children=" + quote("Lars Bøgh"), (1100, 900)),
    ("homework-light.png", "theme=light&view=homework", (1100, 900)),
    ("messages-light.png", "theme=light&view=messages&open=" + quote("Pakkeliste til lejrskolen"), (760, 900)),
    ("messages-dark.png", "theme=dark&view=messages&open=" + quote("Pakkeliste til lejrskolen"), (760, 900)),
]


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):  # noqa: D401
        pass


def serve() -> tuple[http.server.ThreadingHTTPServer, int]:
    handler = functools.partial(QuietHandler, directory=str(ROOT))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, server.server_address[1]


def launch_browser(p):
    """Launch the bundled Chromium, or fall back to any Chromium already in ~/.cache/ms-playwright."""
    try:
        return p.chromium.launch()
    except Exception:
        cache = Path.home() / ".cache" / "ms-playwright"
        candidates = [
            *sorted(cache.glob("chromium_headless_shell-*/*/chrome-headless-shell"), reverse=True),
            *sorted(cache.glob("chromium-*/chrome-linux*/chrome"), reverse=True),
        ]
        for exe in candidates:
            try:
                return p.chromium.launch(executable_path=str(exe))
            except Exception:
                continue
        raise


def check_messages_card(browser, base: str) -> list[str]:
    """Click through the messages card: reopen a thread, unread count and the unread filter."""
    problems: list[str] = []
    context = browser.new_context(viewport={"width": 760, "height": 900}, locale="da-DK", timezone_id="Europe/Copenhagen")
    page = context.new_page()
    # limit=2 shows fewer messages than there are unread ones: the count must still cover all of them.
    page.goto(f"{base}?theme=light&view=messages&limit=2")
    page.wait_for_function("window.__ready === true")
    card = page.locator("foraeldreintra-messages-card")

    def rows() -> int:
        return card.locator("li.row").count()

    unread_button = card.locator('button.seg[data-filter="unread"]')
    if unread_button.inner_text().split()[-1] != "3":
        problems.append(f"messages: unread count {unread_button.inner_text()!r}, want 3 over all messages")
    if rows() != 2:
        problems.append(f"messages: {rows()} rows with limit 2")

    first = card.locator("button.head").first
    first.click()
    page.wait_for_timeout(150)
    first = card.locator("button.head").first
    first.click()
    page.wait_for_timeout(150)
    if card.locator(".panel").count():
        problems.append("messages: thread still open after closing it")
    card.locator("button.head").first.click()
    page.wait_for_timeout(150)
    if card.locator(".panel .msg").count() == 0:
        problems.append("messages: a closed thread does not open again")

    unread_button.click()
    page.wait_for_timeout(100)
    if card.locator("li.row:not(.unread)").count() or rows() != 2:
        problems.append("messages: the unread filter shows read messages")
    if card.locator('button.seg[data-filter="unread"][aria-pressed="true"]').count() != 1:
        problems.append("messages: the unread filter is not marked as pressed")
    if "ulæst på ForældreIntra" not in (card.locator(".note").all_inner_texts() or [""])[0]:
        problems.append("messages: no note on what unread means")
    card.locator('button.seg[data-filter="all"]').click()
    page.wait_for_timeout(100)
    if card.locator("li.row:not(.unread)").count() == 0 or card.locator(".note").count():
        problems.append("messages: Alle does not show read messages again")
    context.close()
    return problems


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="only assert no console errors and that children render")
    args = parser.parse_args()

    server, port = serve()
    base = f"http://127.0.0.1:{port}/tools/screenshots/harness.html"
    problems: list[str] = []
    OUT.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        browser = launch_browser(p)
        for name, query, (w, h) in SHOTS:
            context = browser.new_context(
                viewport={"width": w, "height": h},
                device_scale_factor=2,
                locale="da-DK",
                timezone_id="Europe/Copenhagen",
            )
            page = context.new_page()
            errors: list[str] = []
            page.on("console", lambda m, e=errors: e.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda exc, e=errors: e.append(str(exc)))
            page.goto(f"{base}?{query}")
            page.wait_for_function("window.__ready === true")
            page.wait_for_timeout(200)
            errors.extend(page.evaluate("window.__errors"))
            if errors:
                problems.append(f"{name}: console errors: {errors}")

            host = page.locator("#card-host > *").first
            text = host.evaluate("el => el.shadowRoot ? el.shadowRoot.textContent : el.textContent")
            if name.startswith("family"):
                expected = ["Lars"] if "one-child" in name else [c.split()[0] for c in CHILDREN]
                for first in expected:
                    if first not in text:
                        problems.append(f"{name}: child {first} not rendered")
                if "one-child" in name and ("Anna" in text or "Jonas" in text):
                    problems.append(f"{name}: filtered children still rendered")

            if name.startswith("family"):
                hrefs = host.evaluate(
                    "el => [...el.shadowRoot.querySelectorAll('a.pdf')].map(a => [a.dataset.signed, a.getAttribute('href')])"
                )
                if not hrefs and "one-child" not in name:
                    problems.append(f"{name}: no monthly plan links")
                for signed, href in hrefs:
                    if signed != "true" or "authSig=" not in (href or ""):
                        problems.append(f"{name}: monthly plan link not signed: {href}")

            if name.startswith("messages"):
                for needed in ("Pakkeliste til lejrskolen", "sovepose", "Pakkeliste.pdf"):
                    if needed not in text:
                        problems.append(f"{name}: {needed!r} not rendered")

            if not args.check:
                box = host.bounding_box()
                pad = 12
                clip = {
                    "x": max(box["x"] - pad, 0),
                    "y": max(box["y"] - pad, 0),
                    "width": min(box["width"] + 2 * pad, w),
                    "height": box["height"] + 2 * pad,
                }
                page.screenshot(path=str(OUT / name), full_page=True, clip=clip)
                size = (OUT / name).stat().st_size
                print(f"{name}: {size // 1024} KiB")
                if size > 1_500_000:
                    problems.append(f"{name}: {size} bytes exceeds 1.5 MB")
            context.close()
        problems.extend(check_messages_card(browser, base))
        browser.close()
    server.shutdown()

    for problem in problems:
        print("PROBLEM:", problem, file=sys.stderr)
    if args.check and not problems:
        print("check ok")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
