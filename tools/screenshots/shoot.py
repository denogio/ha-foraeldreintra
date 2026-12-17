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
    ("messages-reply-light.png", "theme=light&view=messages&write=reply&open=" + quote("Pakkeliste til lejrskolen"), (760, 900)),
    ("messages-new-dark.png", "theme=dark&view=messages&write=new", (760, 900)),
    ("messages-confirm-mobile-light.png", "theme=light&view=messages&write=confirm", (390, 1100)),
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
    problems += check_messages_children(browser, base)
    problems += check_mark_read(browser, base)
    problems += check_reply(browser, base)
    problems += check_new_message(browser, base)
    problems += check_focus_rings(browser, base)
    problems += check_text_contrast(browser, base)
    return problems


def _open_page(browser, base: str, query: str):
    context = browser.new_context(viewport={"width": 760, "height": 1200}, locale="da-DK", timezone_id="Europe/Copenhagen")
    page = context.new_page()
    page.goto(f"{base}?view=messages&{query}&theme=light")  # a theme in query comes first and wins
    page.wait_for_function("window.__ready === true")
    return context, page, page.locator("foraeldreintra-messages-card")


def _focused_id(page) -> str:
    return page.evaluate("(document.activeElement && document.activeElement.shadowRoot && document.activeElement.shadowRoot.activeElement || {}).id || ''")


def _described_by_status(page, text: str) -> bool:
    """The focused control's aria-describedby names an element containing text."""
    return page.evaluate(
        """(text) => {
          const root = document.activeElement && document.activeElement.shadowRoot;
          const el = root && root.activeElement;
          const ids = ((el && el.getAttribute("aria-describedby")) || "").split(/\\s+/).filter(Boolean);
          return ids.some((id) => { const d = root.getElementById(id); return d && d.textContent.includes(text); });
        }""",
        text,
    )


FOCUS_WALK = """() => {
  const host = document.querySelector("foraeldreintra-messages-card");
  const root = host.shadowRoot;
  const probe = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
  const rgba = (css) => {
    probe.clearRect(0, 0, 1, 1);
    probe.fillStyle = "#000"; probe.fillStyle = css; probe.fillRect(0, 0, 1, 1);
    return [...probe.getImageData(0, 0, 1, 1).data];
  };
  const lum = ([r, g, b]) => {
    const f = (c) => { c /= 255; return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; };
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
  };
  const behind = (el, inset) => {
    // An inset ring sits on the element itself; an outset one on what is behind it.
    let node = inset ? el : el.parentElement || el.getRootNode().host;
    while (node) {
      const c = rgba(getComputedStyle(node).backgroundColor);
      if (c[3] === 255) return c;
      node = node.parentElement || (node.getRootNode() && node.getRootNode().host) || null;
    }
    return rgba(getComputedStyle(document.body).backgroundColor);
  };
  const el = root.activeElement;
  if (!el) return null;
  const st = getComputedStyle(el);
  const ring = rgba(st.outlineColor);
  const bg = behind(el, parseFloat(st.outlineOffset) < 0);
  const [a, b] = [lum(ring), lum(bg)].sort((x, y) => y - x);
  return { id: el.id || el.className || el.tagName, tag: el.tagName, style: st.outlineStyle, width: parseFloat(st.outlineWidth), ratio: (a + 0.05) / (b + 0.05) };
}"""


TEXT_CONTRAST = """(sel) => {
  const root = document.querySelector("foraeldreintra-messages-card").shadowRoot;
  const probe = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
  const rgba = (css) => { probe.clearRect(0, 0, 1, 1); probe.fillStyle = "#000"; probe.fillStyle = css; probe.fillRect(0, 0, 1, 1); return [...probe.getImageData(0, 0, 1, 1).data]; };
  const lum = ([r, g, b]) => { const f = (c) => { c /= 255; return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; }; return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b); };
  return [...root.querySelectorAll(sel)].map((el) => {
    let node = el; let bg = null;
    while (node && !bg) { const c = rgba(getComputedStyle(node).backgroundColor); if (c[3] === 255) bg = c; node = node.parentElement || (node.getRootNode().host) || null; }
    const [a, b] = [lum(rgba(getComputedStyle(el).color)), lum(bg || [255, 255, 255])].sort((x, y) => y - x);
    return (a + 0.05) / (b + 0.05);
  });
}"""


def check_text_contrast(browser, base: str) -> list[str]:
    """Gate 40 on the states HA's theme colours made hard: errors, links, locked fields, filter buttons."""
    problems: list[str] = []
    cases = [
        ("fail=send&write=confirm", "#fim-new-confirm", ".compose.new .error", "send error"),
        ("write=confirm", None, ".field[readonly]", "locked field"),
        ("open=" + quote("Forældremøde i januar"), None, ".text a", "message link"),
        ("", None, '.seg[aria-pressed="false"]', "filter button"),
    ]
    for theme in ("light", "dark"):
        for query, click, sel, what in cases:
            context, page, card = _open_page(browser, base, f"theme={theme}&{query}")
            if click:
                card.locator(click).click()
                page.wait_for_timeout(600)
            ratios = page.evaluate(TEXT_CONTRAST, sel)
            if not ratios:
                problems.append(f"messages ({theme}): no {what} to measure")
            elif min(ratios) < 4.5:
                problems.append(f"messages ({theme}): {what} text at {min(ratios):.2f}:1, want 4.5:1")
            context.close()
    return problems


def check_focus_rings(browser, base: str) -> list[str]:
    """Gate 26a: Tab through the card; every control shows an outline at 3:1 or better."""
    problems: list[str] = []
    for theme in ("light", "dark"):
        for query, what in ((f"theme={theme}&write=reply&open=" + quote("Pakkeliste til lejrskolen"), "Svar"), (f"theme={theme}&write=new", "Ny besked"), (f"theme={theme}&open=" + quote("Forældremøde i januar"), "link")):
            context, page, _card = _open_page(browser, base, query)
            # Start before the card, whatever the harness focused last.
            page.evaluate("""() => { const b = document.createElement('button'); b.textContent = 'start';
              document.body.prepend(b); b.focus(); }""")
            seen = 0
            entered = False
            reached_link = False
            for _ in range(80):
                page.keyboard.press("Tab")
                ring = page.evaluate(FOCUS_WALK) if page.evaluate("document.activeElement && document.activeElement.tagName") == "FORAELDREINTRA-MESSAGES-CARD" else None
                if ring is None:
                    if entered:
                        break
                    continue
                entered = True
                seen += 1
                reached_link = reached_link or ring["tag"] == "A"
                if ring["style"] == "none" or ring["width"] < 2 or ring["ratio"] < 3:
                    problems.append(f"messages ({theme}, {what}): focus ring on {ring['id']} is {ring['style']} {ring['width']}px at {ring['ratio']:.2f}:1")
            if what == "link" and not reached_link:
                problems.append(f"messages ({theme}): Tab never reached the link in the message")
            if seen < 8:
                problems.append(f"messages ({theme}, {what}): Tab reached only {seen} controls in the card")
            context.close()
    return problems


def _calls(page, service: str) -> list[dict]:
    return [c for c in page.evaluate("window.__calls") if c["service"] == service]


def check_reply(browser, base: str) -> list[str]:
    """Svar in an open thread: sent once, text kept over re-renders, and the error when it fails."""
    problems: list[str] = []
    text = "Tak for listen.\n\nVi låner en sovepose."
    context, page, card = _open_page(browser, base, "open=" + quote("Pakkeliste til lejrskolen"))
    button = card.locator("button[data-reply]")
    if button.count() != 1:
        problems.append("messages: an open thread has no Svar button")
        context.close()
        return problems
    button.click()
    page.wait_for_timeout(100)
    box = card.locator("textarea[data-reply-text]")
    if box.count() != 1 or not _focused_id(page).startswith("fim-reply-"):
        problems.append("messages: Svar does not open a focused reply box")
    if "Svar til Mette Madsen" not in card.locator(".compose.reply .label").inner_text():
        problems.append("messages: the reply box does not say who it goes to")
    card.locator("button[data-reply-send]").click()
    page.wait_for_timeout(100)
    if "Skriv et svar først" not in " ".join(card.locator('.compose.reply [role="alert"]').all_inner_texts()) or _calls(page, "reply_message"):
        problems.append("messages: an empty reply is not stopped in the card")
    box.fill(text)
    card.locator("button.mark").click()  # re-renders the card
    page.wait_for_timeout(400)
    if card.locator("textarea[data-reply-text]").input_value() != text:
        problems.append("messages: the reply text is lost when the card re-renders")
    send = card.locator("button[data-reply-send]")
    send.click()
    page.wait_for_timeout(50)
    if send.get_attribute("aria-disabled") != "true" or "Sender" not in send.inner_text():
        problems.append("messages: the reply button is not busy while sending")
    send.click(force=True)  # a second click while busy must not send again
    page.wait_for_timeout(600)
    calls = _calls(page, "reply_message")
    if len(calls) != 1:
        problems.append(f"messages: {len(calls)} reply calls, want exactly 1")
    elif calls[0]["data"] != {"thread_id": "31", "text": text, "child": "103"}:
        problems.append(f"messages: reply sent with {calls[0]['data']}")
    if "Svaret er sendt til Mette Madsen" not in " ".join(card.locator('[role="status"]').all_inner_texts()):
        problems.append("messages: no confirmation after a reply")
    if card.locator("textarea[data-reply-text]").count() or not _focused_id(page).startswith("fim-reply-btn-"):
        problems.append("messages: after sending, the box stays open or focus is not on Svar")
    if not _described_by_status(page, "Svaret er sendt"):
        problems.append("messages: the focused Svar button does not point at the sent confirmation")
    if card.locator(".panel .msg").count() != 3:
        problems.append(f"messages: the thread shows {card.locator('.panel .msg').count()} messages after a reply, want 3")
    context.close()

    context, page, card = _open_page(browser, base, "fail=reply&open=" + quote("Pakkeliste til lejrskolen"))
    card.locator("button[data-reply]").click()
    page.wait_for_timeout(100)
    card.locator("textarea[data-reply-text]").fill(text)
    card.locator("button[data-reply-send]").click()
    page.wait_for_timeout(600)
    alert = " ".join(card.locator('.compose.reply [role="alert"]').all_inner_texts())
    if "Sendte beskeder" not in alert:
        problems.append(f"messages: a failed reply shows {alert!r}, not the integration's error")
    if card.locator("textarea[data-reply-text]").input_value() != text or card.locator('button[data-reply-send][aria-disabled="true"]').count():
        problems.append("messages: a failed reply loses the text or leaves the button disabled")
    # Focus on Send svar would make one Enter send again before Sendte beskeder is checked.
    if not _focused_id(page).startswith("fim-reply-") or _focused_id(page).endswith("-send") or not _described_by_status(page, "Sendte beskeder"):
        problems.append(f"messages: after a failed reply focus is on {_focused_id(page)!r}, not the text with its error")
    context.close()
    return problems


def check_new_message(browser, base: str) -> list[str]:
    """Ny besked: child, recipients, subject, text, a confirm step, sent once."""
    problems: list[str] = []
    context, page, card = _open_page(browser, base, "")
    card.locator("button[data-new-open]").click()
    page.wait_for_timeout(100)
    if card.locator(".compose.new").count() != 1 or _focused_id(page) != "fim-new-child":
        problems.append("messages: Ny besked does not open a form with focus on Barn")
        context.close()
        return problems
    if card.locator("button[data-new-open]").count():
        problems.append("messages: Ny besked is still offered while writing one")
    card.locator("#fim-new-send").click()
    page.wait_for_timeout(100)
    alert = " ".join(card.locator('.compose.new [role="alert"]').all_inner_texts())
    if "vælg et barn, vælg en modtager, skriv et emne og skriv en besked" not in alert:
        problems.append(f"messages: missing fields say {alert!r}")
    invalid = card.locator('[aria-invalid="true"]').evaluate_all("els => els.map(e => e.id)")
    if invalid != ["fim-new-child", "fim-new-subject", "fim-new-text"] or not _described_by_status(page, "vælg et barn"):
        problems.append(f"messages: missing fields marked {invalid}, or the focused field does not point at the error")
    card.locator("#fim-new-child").select_option("Anna Bøgh")
    page.wait_for_timeout(500)
    calls = _calls(page, "get_message_recipients")
    if len(calls) != 1 or calls[0]["data"] != {"child": "Anna Bøgh"} or not calls[0]["returnResponse"]:
        problems.append(f"messages: recipients fetched with {calls}")
    if card.locator("#fim-new-to optgroup").count() != 2 or card.locator("#fim-new-to option[value]:not([value=''])").count() != 5:
        problems.append("messages: the recipient list is not grouped into Medarbejdere and Ledelse")
    for rid in ("s2", "m1"):
        card.locator("#fim-new-to").select_option(rid)
        page.wait_for_timeout(100)
    if card.locator(".chip").count() != 2 or card.locator("#fim-new-to option[value='s2']").count():
        problems.append("messages: chosen recipients are not shown as chips, or still offered")
    card.locator("button[data-new-remove='m1']").click()
    page.wait_for_timeout(100)
    if card.locator(".chip").count() != 1 or _focused_id(page) != "fim-new-to":
        problems.append("messages: removing a recipient does not work or loses focus")
    card.locator("#fim-new-to").select_option("m1")
    page.wait_for_timeout(100)
    card.locator("#fim-new-subject").fill("Annas fravær")
    if card.locator("#fim-new-count").inner_text() != "12/50":
        problems.append(f"messages: the subject counter says {card.locator('#fim-new-count').inner_text()}")
    if card.locator("#fim-new-subject").get_attribute("maxlength") != "50":
        problems.append("messages: the subject is not limited to 50 characters")
    card.locator("#fim-new-text").fill("Anna er hos tandlægen tirsdag.")
    card.locator("#fim-new-send").click()
    page.wait_for_timeout(100)
    question = card.locator("#fim-new-question")
    if question.count() != 1 or "Karen Klasselærer og Skolens kontor" not in question.inner_text() or "Annas indbakke" not in question.inner_text():
        problems.append("messages: no confirm step naming recipients and child before sending")
        context.close()
        return problems
    if _calls(page, "send_message") or _focused_id(page) != "fim-new-confirm":
        problems.append("messages: Send besked sends without confirming, or focus is not on Ja, send")
    if card.locator("#fim-new-subject").get_attribute("readonly") is None or card.locator("#fim-new-to").count():
        problems.append("messages: the message can still be changed while confirming")
    card.locator("#fim-new-edit").click()
    page.wait_for_timeout(100)
    if question.count() or _focused_id(page) != "fim-new-text":
        problems.append("messages: Ret beskeden does not go back to the form")
    card.locator("#fim-new-send").click()
    page.wait_for_timeout(100)
    card.locator("#fim-new-confirm").click()
    page.wait_for_timeout(50)
    card.locator("#fim-new-confirm").click(force=True)  # busy: must not send again
    page.wait_for_timeout(50)
    if card.locator('#fim-new-confirm[aria-disabled="true"]').count() != 1:
        problems.append("messages: a click while sending leaves the busy state")
    card.locator("#fim-new-confirm").click(force=True)
    page.wait_for_timeout(600)
    sent = _calls(page, "send_message")
    want = {"child": "Anna Bøgh", "recipients": ["s2", "m1"], "subject": "Annas fravær", "text": "Anna er hos tandlægen tirsdag."}
    if len(sent) != 1 or sent[0]["data"] != want:
        problems.append(f"messages: send_message called {len(sent)} times with {[c['data'] for c in sent]}")
    if card.locator(".compose.new").count() or "Beskeden er sendt til Karen Klasselærer og Skolens kontor" not in card.locator(".sent-note").inner_text():
        problems.append("messages: no confirmation after sending a new message")
    if _focused_id(page) != "fim-new-open":
        problems.append("messages: focus is not back on Ny besked after sending")
    if not _described_by_status(page, "Beskeden er sendt"):
        problems.append("messages: the focused Ny besked button does not point at the sent confirmation")

    # Teachers differ per child: changing child clears the recipients. Anna's list is cached.
    card.locator("button[data-new-open]").click()
    page.wait_for_timeout(100)
    card.locator("#fim-new-child").select_option("Anna Bøgh")
    page.wait_for_timeout(200)
    card.locator("#fim-new-to").select_option("s2")
    page.wait_for_timeout(100)
    card.locator("#fim-new-child").select_option("Jonas Bøgh")
    page.wait_for_timeout(500)
    if card.locator(".chip").count() or len(_calls(page, "get_message_recipients")) != 2:
        problems.append("messages: a new child keeps the old recipients, or Anna's list is fetched again")
    card.locator("#fim-new-to").select_option("s4")
    page.wait_for_timeout(100)
    card.locator("#fim-new-subject").fill("Svømning")
    card.locator("#fim-new-text").fill("Hej")
    card.locator("#fim-new-send").click()
    page.wait_for_timeout(100)
    if "til Per Pedersen fra Jonas' indbakke" not in card.locator("#fim-new-question").inner_text():
        problems.append(f"messages: after changing child the message goes to {card.locator('#fim-new-question').inner_text()!r}")
    card.locator("#fim-new-edit").click()
    page.wait_for_timeout(100)
    card.locator("#fim-new-cancel").click()
    page.wait_for_timeout(100)
    if card.locator(".compose.new").count() or _focused_id(page) != "fim-new-open":
        problems.append("messages: Annuller does not close the form")

    # One child chosen in the filter is picked for you.
    card.locator("button.seg.kid").nth(2).click()
    page.wait_for_timeout(100)
    card.locator("button[data-new-open]").click()
    page.wait_for_timeout(500)
    if card.locator("#fim-new-child").input_value() != "Lars Bøgh" or card.locator("#fim-new-to optgroup").count() == 0:
        problems.append("messages: with one child chosen, Ny besked does not start with that child")
    context.close()

    context, page, card = _open_page(browser, base, "fail=recipients")
    card.locator("button[data-new-open]").click()
    page.wait_for_timeout(100)
    card.locator("#fim-new-child").select_option("Anna Bøgh")
    page.wait_for_timeout(500)
    if "Kunne ikke hente modtagere" not in " ".join(card.locator('[role="alert"]').all_inner_texts()) or card.locator("#fim-new-retry").count() != 1:
        problems.append("messages: a failed recipient list shows no error and no Prøv igen")
    context.close()

    context, page, card = _open_page(browser, base, "fail=send")
    card.locator("button[data-new-open]").click()
    page.wait_for_timeout(100)
    card.locator("#fim-new-child").select_option("Anna Bøgh")
    page.wait_for_timeout(500)
    card.locator("#fim-new-to").select_option("s1")
    page.wait_for_timeout(100)
    card.locator("#fim-new-subject").fill("Spørgsmål")
    card.locator("#fim-new-text").fill("Hej")
    card.locator("#fim-new-send").click()
    page.wait_for_timeout(100)
    card.locator("#fim-new-confirm").click()
    page.wait_for_timeout(600)
    alert = " ".join(card.locator('.compose.new [role="alert"]').all_inner_texts())
    if "Sendte beskeder" not in alert or card.locator("#fim-new-text").input_value() != "Hej":
        problems.append(f"messages: a failed send shows {alert!r} or loses the message")
    if card.locator("#fim-new-send").count() != 1:
        problems.append("messages: after a failed send, Send besked is not offered again")
    context.close()
    return problems


def _unread_count(card) -> str:
    return card.locator('button.seg[data-filter="unread"]').inner_text().split()[-1]


def check_messages_children(browser, base: str) -> list[str]:
    """The child filter: Alle, one child, add and remove children, remembered per device."""
    problems: list[str] = []
    context = browser.new_context(viewport={"width": 760, "height": 900}, locale="da-DK", timezone_id="Europe/Copenhagen")
    page = context.new_page()
    page.goto(f"{base}?theme=light&view=messages")
    page.wait_for_function("window.__ready === true")
    card = page.locator("foraeldreintra-messages-card")
    kids = card.locator("button.seg.kid")
    if kids.count() != 3 or card.locator('button.seg[data-kid=""]').count() != 1:
        problems.append(f"messages: {kids.count()} child buttons, want 3 plus Alle")
        context.close()
        return problems

    def who() -> set[str]:
        return {t.strip() for t in card.locator("li.row .who .sr").all_inner_texts()}

    everyone = who()
    kids.nth(0).click()
    page.wait_for_timeout(100)
    first = kids.nth(0).get_attribute("title")
    if who() != {f"{first}:"}:
        problems.append(f"messages: one child chosen still shows {who()}")
    if card.locator('button.seg[data-kid=""]').get_attribute("aria-pressed") != "false":
        problems.append("messages: Alle stays pressed with one child chosen")
    if _unread_count(card) != "1":
        problems.append(f"messages: unread count {_unread_count(card)} for one child, want 1")
    if page.evaluate("document.activeElement && document.activeElement.tagName") != "FORAELDREINTRA-MESSAGES-CARD":
        problems.append("messages: focus left the card after choosing a child")
    kids.nth(1).click()
    page.wait_for_timeout(100)
    if len(who()) != 2:
        problems.append(f"messages: two children chosen shows {who()}")
    page.reload()
    page.wait_for_function("window.__ready === true")
    if len(who()) != 2:
        problems.append("messages: the chosen children are not remembered on this device")
    kids.nth(0).click()
    page.wait_for_timeout(100)
    kids.nth(1).click()  # turning the last one off shows everyone again
    page.wait_for_timeout(100)
    if who() != everyone or card.locator('button.seg[data-kid=""]').get_attribute("aria-pressed") != "true":
        problems.append("messages: removing the last child does not show all again")
    for i in range(3):  # choosing every child one by one is the same as Alle
        kids.nth(i).click()
        page.wait_for_timeout(100)
    saved = page.evaluate("localStorage.getItem('foraeldreintra.messages.children')")
    if saved != "[]" or card.locator('button.seg[data-kid=""]').get_attribute("aria-pressed") != "true":
        problems.append(f"messages: every child chosen is stored as {saved}, want Alle")
    kids.nth(2).click()
    page.wait_for_timeout(100)
    card.locator('button.seg[data-kid=""]').click()
    page.wait_for_timeout(100)
    if who() != everyone:
        problems.append("messages: Alle does not show every child again")
    context.close()
    return problems


def check_mark_read(browser, base: str) -> list[str]:
    """Markér som læst / ulæst in an open thread, and the error when it fails."""
    problems: list[str] = []
    context = browser.new_context(viewport={"width": 760, "height": 900}, locale="da-DK", timezone_id="Europe/Copenhagen")
    page = context.new_page()
    page.goto(f"{base}?theme=light&view=messages")
    page.wait_for_function("window.__ready === true")
    card = page.locator("foraeldreintra-messages-card")
    card.locator('button.seg[data-filter="unread"]').click()
    page.wait_for_timeout(100)
    card.locator("li.row.unread button.head").first.click()
    page.wait_for_timeout(200)
    mark = card.locator("button.mark")
    if mark.count() != 1 or "Markér som læst" not in mark.inner_text():
        problems.append("messages: an open unread thread has no Markér som læst button")
        context.close()
        return problems
    mark.click()
    page.wait_for_timeout(200)
    if _unread_count(card) != "2":
        problems.append(f"messages: unread count {_unread_count(card)} after marking, want 2")
    if card.locator("li.row.open").count() != 1 or card.locator("li.row.open.unread").count():
        problems.append("messages: the marked thread left the unread list while open, or is still unread")
        context.close()
        return problems
    if "Markér som ulæst" not in card.locator("button.mark").inner_text():
        problems.append("messages: after marking, the button does not offer Markér som ulæst")
    if page.evaluate("document.activeElement && document.activeElement.shadowRoot ? (document.activeElement.shadowRoot.activeElement || {}).className : ''") != "mark":
        problems.append("messages: focus is lost after marking")
    card.locator("button.mark").click()
    page.wait_for_timeout(200)
    if _unread_count(card) != "3" or card.locator("li.row.open.unread").count() != 1:
        problems.append("messages: Markér som ulæst does not make the thread unread again")
    context.close()

    context = browser.new_context(viewport={"width": 760, "height": 900}, locale="da-DK", timezone_id="Europe/Copenhagen")
    page = context.new_page()
    page.goto(f"{base}?theme=light&view=messages&fail=mark")
    page.wait_for_function("window.__ready === true")
    card = page.locator("foraeldreintra-messages-card")
    card.locator("li.row.unread button.head").first.click()
    page.wait_for_timeout(200)
    card.locator("button.mark").click()
    page.wait_for_timeout(200)
    if card.locator('.actions [role="alert"]').count() != 1 or card.locator('button.mark[aria-disabled="true"]').count():
        problems.append("messages: a failed mark shows no error or leaves the button disabled")
    if _unread_count(card) != "3":
        problems.append("messages: a failed mark changed the unread count")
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

            if name.startswith("messages") and "open=" in query:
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
