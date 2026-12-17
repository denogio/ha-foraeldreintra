/*
 * ForældreIntra messages card.
 *
 * Icons from Lucide, ISC License:
 * Copyright (c) 2026 Lucide Icons and Contributors
 * Permission to use, copy, modify, and/or distribute this software for any
 * purpose with or without fee is hereby granted, provided that the above
 * copyright notice and this permission notice appear in all copies.
 * THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES.
 */
const FORAELDREINTRA_MESSAGES_CARD_VERSION = "1.4.1";
// Which children the card shows is remembered per device, like the unread filter in HomeBase.
const FIM_KIDS_STORAGE = "foraeldreintra.messages.children";

const FIM_ACCENT_COUNT = 6;
// Attachments open through HA's signed paths (auth/sign_path): a short lived
// URL that needs no session header, so a plain link works in a browser, the
// companion apps and kiosk mode alike. Signed when the thread is shown.
const FIM_SIGN_SECONDS = 3600;
const FIM_SIGN_REFRESH_MS = (FIM_SIGN_SECONDS - 600) * 1000;
const FIM_SIGN_RETRY_MS = 60000;
// Icons: Lucide (https://lucide.dev), lucide-static 1.92.0.
const FIM_ICONS = {
  clip: '<path d="m16 6-8.414 8.586a2 2 0 0 0 2.829 2.829l8.414-8.586a4 4 0 1 0-5.657-5.657l-8.379 8.551a6 6 0 1 0 8.485 8.485l8.379-8.551"/>', // paperclip
  chevron: '<path d="m6 9 6 6 6-6"/>', // chevron-down
  file: '<path d="M6 22a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h8a2.4 2.4 0 0 1 1.704.706l3.588 3.588A2.4 2.4 0 0 1 20 8v12a2 2 0 0 1-2 2z"/> <path d="M14 2v5a1 1 0 0 0 1 1h5"/> <path d="M10 9H8"/> <path d="M16 13H8"/> <path d="M16 17H8"/>', // file-text
  mail: '<path d="m22 7-8.991 5.727a2 2 0 0 1-2.009 0L2 7"/> <rect x="2" y="4" width="20" height="16" rx="2"/>', // mail
  check: '<path d="M20 6 9 17l-5-5"/>', // check
  reply: '<polyline points="9 17 4 12 9 7"/> <path d="M20 18v-2a4 4 0 0 0-4-4H4"/>', // reply
  pen: '<path d="M12 3H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"/> <path d="M18.375 2.625a1 1 0 0 1 3 3l-9.013 9.014a2 2 0 0 1-.853.505l-2.873.84a.5.5 0 0 1-.62-.62l.84-2.873a2 2 0 0 1 .506-.852z"/>', // square-pen
  send: '<path d="M14.536 21.686a.5.5 0 0 0 .937-.024l6.5-19a.496.496 0 0 0-.635-.635l-19 6.5a.5.5 0 0 0-.024.937l7.93 3.18a2 2 0 0 1 1.112 1.11z"/> <path d="m21.854 2.147-10.94 10.939"/>', // send
  x: '<path d="M18 6 6 18"/> <path d="m6 6 12 12"/>', // x
};
// The school's limit for a subject.
const FIM_SUBJECT_MAX = 50;
// Recipient groups as the school's "+" picker names them.
const FIM_GROUPS = [["Staff", "Medarbejdere"], ["SchoolManagement", "Ledelse"]];

const fimIcon = (name) =>
  `<svg class="icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${FIM_ICONS[name] || ""}</svg>`;
const fimEscape = (value) =>
  String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
// Escape first, then turn plain web addresses into links.
const fimLinkify = (text) =>
  fimEscape(text).replace(/\bhttps?:\/\/[^\s<]+[^\s<.,;:!?)&]/g, (url) => `<a href="${url}" target="_blank" rel="noopener noreferrer">${url}</a>`);

const fimSafeId = (value) => String(value).replace(/[^a-zA-Z0-9_-]/g, "_");
// Danish genitive: "Annas", "Jonas'".
const fimGenitive = (name) => (/[sxz]$/i.test(name) ? `${name}'` : `${name}s`);
// "Karen, Bent og Lise".
const fimJoin = (names) => (names.length < 2 ? names.join("") : `${names.slice(0, -1).join(", ")} og ${names[names.length - 1]}`);
// The error text Home Assistant passes on from the integration (Danish), or a fallback.
const fimServiceError = (err, fallback) => {
  const text = err && (err.message || (err.error && err.error.message));
  return text ? String(text) : fallback;
};

const FIM_MONTHS = ["jan", "feb", "mar", "apr", "maj", "jun", "jul", "aug", "sep", "okt", "nov", "dec"];
// The school lists threads by the date it shows, "13. dec." or a time such as "08:12" for today.
// Turn that into a sortable number; the year is the latest one that is not in the future.
const fimDateKey = (text, now = new Date()) => {
  const t = String(text || "").trim().toLowerCase();
  if (/^\d{1,2}[:.]\d{2}$/.test(t)) return now.getFullYear() * 10000 + (now.getMonth() + 1) * 100 + now.getDate();
  const m = /(\d{1,2})\.\s*([a-zæøå]{3})[a-zæøå]*\.?(?:\s+(\d{4}))?/.exec(t);
  if (!m) return 0;
  const month = FIM_MONTHS.indexOf(m[2]);
  if (month < 0) return 0;
  let year = m[3] ? Number(m[3]) : now.getFullYear();
  if (!m[3] && (month > now.getMonth() || (month === now.getMonth() && Number(m[1]) > now.getDate()))) year -= 1;
  return year * 10000 + (month + 1) * 100 + Number(m[1]);
};

class ForaeldreIntraMessagesCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = null;
    this._hass = null;
    this._signature = "";
    this._open = new Set();
    this._unreadOnly = false;
    this._kids = new Set(); // shown children (message sensor ids); empty means all
    this._marking = new Map(); // row key -> "busy" | "error"
    this._kept = new Set(); // rows marked as read here, kept in the unread list until closed
    this._threads = new Map(); // cache key -> { state: "loading" | "ok" | "error", data }
    this._signed = new Map(); // attachment path -> { url, at }
    this._signing = new Map();
    this._signFailedAt = new Map();
    // Writing to the school. Text lives here, so a re-render never loses it.
    this._replies = new Map(); // row key -> { open, text, state: "idle" | "busy" | "error" | "sent", error, to }
    this._compose = null; // the new message being written: { child, to, subject, text, state, error }
    this._sentNote = ""; // "Beskeden er sendt til …", until the next new message
    this._recipients = new Map(); // child name -> { state: "loading" | "ok" | "error", list }
    this._focusNext = null; // element id to focus after the next render
    this._onClick = this._onClick.bind(this);
    this._onInput = this._onInput.bind(this);
    this.shadowRoot.addEventListener("click", this._onClick);
    this.shadowRoot.addEventListener("input", this._onInput);
    this.shadowRoot.addEventListener("change", this._onInput);
  }

  static getStubConfig() {
    return {};
  }

  setConfig(config) {
    const c = config || {};
    const list = (v) => (Array.isArray(v) ? v : v ? [v] : []).map((n) => String(n).trim()).filter(Boolean);
    this._config = {
      title: c.title === undefined ? "Beskeder" : String(c.title || ""),
      entities: list(c.entities || c.entity),
      children: list(c.children).map((n) => n.toLowerCase()),
      limit: Number.isFinite(Number(c.limit)) ? Math.max(1, Math.min(50, Number(c.limit))) : 10,
      unread_only: c.unread_only === true,
    };
    this._unreadOnly = this._config.unread_only;
    this._kids = new Set(this._loadKids());
    this._signature = "";
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  getCardSize() {
    return 2 + Math.min(this._config ? this._config.limit : 10, 10);
  }

  /* ---------- data ---------- */

  _sources() {
    const hass = this._hass;
    const cfg = this._config;
    // Child colours follow the family card: the order in which the child devices first appear.
    const deviceOrder = [];
    const found = [];
    for (const [id, e] of Object.entries(hass.entities || {})) {
      if (!e || e.platform !== "foraeldreintra" || !e.device_id) continue;
      const device = hass.devices && hass.devices[e.device_id];
      const name = device && (device.name_by_user || device.name);
      const isChild = name && String(name).replace(/^Forældre[Ii]ntra\s*/, "").trim();
      if (isChild && !deviceOrder.includes(e.device_id)) deviceOrder.push(e.device_id);
      if (e.translation_key === "messages") found.push(id);
    }
    const ids = cfg.entities.length ? cfg.entities : found;
    const indexOf = (id, i) => {
      const e = hass.entities && hass.entities[id];
      const at = e ? deviceOrder.indexOf(e.device_id) : -1;
      return at >= 0 ? at : i;
    };
    return ids
      .map((id, i) => ({ id, index: indexOf(id, i), st: hass.states[id] }))
      .filter((s) => s.st && Array.isArray(s.st.attributes.conversations))
      .map((s) => {
        const name = String(s.st.attributes.barn || "");
        return { ...s, name, firstName: name.split(/\s+/)[0] || name };
      })
      .filter((s) => !cfg.children.length || cfg.children.includes(s.name.toLowerCase()) || cfg.children.includes(s.firstName.toLowerCase()));
  }

  _rows(sources) {
    // The same message sent to several children is shown once, with each child's initial.
    const rows = new Map();
    for (const src of sources) {
      for (const c of src.st.attributes.conversations) {
        if (!c || !c.thread_id) continue;
        const key = [c.subject, c.sender, c.date_text].join("␟");
        const row = rows.get(key);
        if (row) {
          if (!row.children.some((ch) => ch.id === src.id)) row.children.push(src);
          row.convs.push(c);
          row.unread = row.unread || !!c.is_unread;
          continue;
        }
        rows.set(key, {
          key: `${src.id}:${c.thread_id}`,
          conv: c,
          convs: [c],
          children: [src],
          unread: !!c.is_unread,
          day: fimDateKey(c.date_text),
          order: Number(c.latest_message_id) || 0,
        });
      }
    }
    const list = [...rows.values()];
    list.sort((a, b) => b.day - a.day || b.order - a.order);
    return list;
  }

  _loadKids() {
    try {
      const saved = JSON.parse(window.localStorage.getItem(FIM_KIDS_STORAGE) || "[]");
      return Array.isArray(saved) ? saved.map(String) : [];
    } catch (_err) {
      return [];
    }
  }

  _saveKids() {
    try {
      window.localStorage.setItem(FIM_KIDS_STORAGE, JSON.stringify([...this._kids]));
    } catch (_err) {
      /* private mode: the choice lasts until the page is reloaded */
    }
  }

  /** The children shown: the chosen ones that still exist, or all of them. */
  _shownKids(sources) {
    const chosen = sources.filter((s) => this._kids.has(s.id));
    return chosen.length ? chosen : sources;
  }

  async _markRead(row, read) {
    this._marking.set(row.key, "busy");
    this._render(true);
    const ids = [...new Set(row.convs.map((c) => String(c.thread_id)))];
    try {
      // The integration marks the thread for every child that has it.
      for (const id of ids) {
        await this._hass.callService("foraeldreintra", "mark_message_read", { thread_id: id, read });
      }
      this._marking.delete(row.key);
      if (read) this._kept.add(row.key);
      else this._kept.delete(row.key);
    } catch (_err) {
      this._marking.set(row.key, "error");
    }
    this._render(true);
  }

  _cacheKey(conv) {
    return `${conv.thread_path}@${conv.latest_message_id}`;
  }

  async _loadThread(conv) {
    const key = this._cacheKey(conv);
    const cached = this._threads.get(key);
    if (cached && cached.state !== "error") {
      // Already fetched (or on its way): just show it again.
      this._render(true);
      return;
    }
    // A thread that grew (a reply, or a new message) keeps showing what it had while it is fetched again.
    const prefix = `${conv.thread_path}@`;
    const before = [...this._threads].find(([k, v]) => k !== key && k.startsWith(prefix) && v.state === "ok");
    this._threads.set(key, before ? { state: "ok", data: before[1].data } : { state: "loading" });
    this._render(true);
    try {
      const data = await this._hass.callApi("GET", String(conv.thread_path).replace(/^\/api\//, ""));
      this._threads.set(key, { state: "ok", data });
    } catch (_err) {
      if (!before) this._threads.set(key, { state: "error" });
    }
    if (before) this._threads.delete(before[0]);
    this._render(true);
  }

  /* ---------- render ---------- */

  _render(force = false) {
    if (!this._config || !this._hass) return;
    // Messages can be sensitive: only HA administrators see them. The
    // integration's message endpoints enforce the same rule server side.
    const admin = !!(this._hass.user && this._hass.user.is_admin);
    const sources = admin ? this._sources() : [];
    const signature = `${admin}|` + sources.map((s) => `${s.id}:${s.st.last_updated}`).join("|");
    if (!force && signature === this._signature) return;
    this._signature = signature;

    const active = this.shadowRoot.activeElement;
    const focus = active && active.dataset
      ? ["key", "mark", "kid"].map((k) => [k, active.dataset[k]]).find(([, v]) => v !== undefined)
      : null;
    // A field or button with an id gets focus (and the caret) back after the render.
    const field = active && active.id
      ? { id: active.id, start: active.selectionStart, end: active.selectionEnd }
      : null;
    const cfg = this._config;
    const multi = sources.length > 1;
    const shown = this._shownKids(sources);
    const shownIds = new Set(shown.map((s) => s.id));
    const all = this._rows(sources).filter((r) => r.children.some((ch) => shownIds.has(ch.id)));
    // Counted over every message of the children shown, not only the rows shown,
    // so with all children it matches the sensors.
    const unread = all.filter((r) => r.unread).length;
    // A thread you just marked as read stays in the unread list until you close it.
    const rows = (this._unreadOnly ? all.filter((r) => r.unread || this._kept.has(r.key)) : all).slice(0, cfg.limit);
    // An open thread whose newest message changed (a reply was sent, or a poll) is fetched again.
    for (const r of rows) {
      if (this._open.has(r.key) && !this._threads.has(this._cacheKey(r.conv))) {
        Promise.resolve().then(() => this._loadThread(r.conv));
      }
    }
    const filter = admin && sources.length && (unread || this._unreadOnly)
      ? `<div class="filter" role="group" aria-label="Vis beskeder">
          <button type="button" class="seg" data-filter="all" aria-pressed="${!this._unreadOnly}">Alle</button>
          <button type="button" class="seg" data-filter="unread" aria-pressed="${this._unreadOnly}">Ulæste <span class="count">${unread}</span></button>
        </div>`
      : "";
    const allKids = shown.length === sources.length;
    const kids = admin && multi
      ? `<div class="filter kids" role="group" aria-label="Vis børn">
          <button type="button" class="seg" data-kid="" aria-pressed="${allKids}">Alle børn</button>
          ${sources
            .map((s) => `<button type="button" class="seg kid" data-kid="${fimEscape(s.id)}" aria-pressed="${!allKids && shownIds.has(s.id)}" title="${fimEscape(s.firstName)}"><span class="initial c${s.index % FIM_ACCENT_COUNT}" aria-hidden="true">${fimEscape(s.firstName.slice(0, 1))}</span><span class="sr">${fimEscape(s.firstName)}</span></button>`)
            .join("")}
        </div>`
      : "";
    const write = admin && sources.length && !this._compose
      ? `<button type="button" class="act new" id="fim-new-open" data-new-open="1"${this._sentNote ? ' aria-describedby="fim-new-sent"' : ""}>${fimIcon("pen")}<span>Ny besked</span></button>`
      : "";
    const head = cfg.title || filter || kids || write
      ? `<div class="top">${cfg.title ? `<h2>${fimEscape(cfg.title)}</h2>` : "<span></span>"}<div class="tools">${kids}${filter}${write}</div></div>`
      : "";
    const compose = admin && sources.length ? this._renderCompose(sources) : "";
    const note = this._unreadOnly && admin && sources.length
      ? `<p class="note">Ulæst betyder ulæst på ForældreIntra. At åbne en besked her ændrer det ikke, men Markér som læst gør.</p>`
      : "";

    let body;
    if (!admin) {
      body = `<p class="empty">Beskeder vises kun for administratorer.</p>`;
    } else if (!sources.length) {
      body = `<p class="empty">Ingen beskedsensorer fundet. Slå "Vis beskeder" til i ForældreIntra.</p>`;
    } else if (!rows.length) {
      body = `<p class="empty">${this._unreadOnly ? "Ingen ulæste beskeder" : "Ingen beskeder"}</p>`;
    } else {
      body = `<ul class="ledger">${rows.map((r) => this._renderRow(r, multi)).join("")}</ul>`;
    }
    this.shadowRoot.innerHTML = `<style>${FIM_STYLE}</style><ha-card>${head}${compose}${note}${body}</ha-card>`;
    const next = this._focusNext;
    this._focusNext = null;
    const byId = (id) => (id ? this.shadowRoot.getElementById(id) : null);
    const target = byId(next) || (field && byId(field.id));
    if (target) {
      target.focus();
      if (!next && typeof field.start === "number" && typeof target.setSelectionRange === "function") {
        try {
          target.setSelectionRange(field.start, field.end);
        } catch (_err) {
          /* not a text field */
        }
      }
    } else if (focus) {
      const el = this.shadowRoot.querySelector(`[data-${focus[0]}="${CSS.escape(focus[1])}"]`);
      if (el) el.focus();
    }
  }

  _renderRow(row, multi) {
    const c = row.conv;
    const open = this._open.has(row.key);
    const initials = multi
      ? `<span class="who">${row.children
          .map((ch) => `<span class="initial c${ch.index % FIM_ACCENT_COUNT}" title="${fimEscape(ch.firstName)}">${fimEscape(ch.firstName.slice(0, 1))}</span>`)
          .join("")}<span class="sr">${fimEscape(row.children.map((ch) => ch.firstName).join(" og "))}: </span></span>`
      : "";
    const count = Number(c.messages_count) > 1 ? `${Number(c.messages_count)} beskeder` : "";
    const meta = [c.sender, count].filter(Boolean).map(fimEscape).join(" · ");
    const clip = c.has_attachments ? `<span class="clip" title="Har bilag">${fimIcon("clip")}<span class="sr">Har bilag</span></span>` : "";
    const panelId = `p-${row.key.replace(/[^a-zA-Z0-9_-]/g, "_")}`;
    return `<li class="row${row.unread ? " unread" : ""}${open ? " open" : ""}${multi ? "" : " solo"}">
      <button type="button" class="head" data-key="${fimEscape(row.key)}" data-path="${fimEscape(c.thread_path)}" aria-expanded="${open}" aria-controls="${panelId}">
        ${initials}
        <span class="main">
          <span class="subject">${row.unread ? '<span class="sr">Ulæst: </span>' : ""}${fimEscape(c.subject || "(uden emne)")}</span>
          <span class="meta">${meta}${clip}</span>
        </span>
        <span class="when">${fimEscape(c.date_text || "")}</span>
        <span class="chev">${fimIcon("chevron")}</span>
      </button>
      ${open ? `<div class="panel" id="${panelId}">${this._renderThread(c, row)}</div>` : ""}
    </li>`;
  }

  /** The fetched thread, or what was shown before it grew while the new one is fetched. */
  _threadEntry(conv) {
    const entry = this._threads.get(this._cacheKey(conv));
    if (entry && entry.state !== "loading") return entry;
    const prefix = `${conv.thread_path}@`;
    const before = [...this._threads].find(([k, v]) => k.startsWith(prefix) && v.state === "ok");
    return before ? before[1] : entry;
  }

  _renderThread(conv, row) {
    const body = this._renderMessages(conv);
    const entry = this._threadEntry(conv);
    if (!entry || entry.state !== "ok") return body;
    const marking = this._marking.get(row.key);
    const label = marking === "busy" ? "Markerer …" : row.unread ? "Markér som læst" : "Markér som ulæst";
    const error = marking === "error"
      ? `<p class="error" role="alert">Kunne ikke markere beskeden på ForældreIntra.</p>`
      : "";
    const reply = this._replies.get(row.key) || {};
    const sentId = `fim-reply-sent-${fimSafeId(row.key)}`;
    // The confirmation is new markup on every render, so a live region alone may go unheard:
    // the button that gets focus after sending also points at it.
    const replyButton = reply.open
      ? ""
      : `<button type="button" class="act" id="fim-reply-btn-${fimSafeId(row.key)}" data-reply="${fimEscape(row.key)}"${reply.state === "sent" ? ` aria-describedby="${sentId}"` : ""}>${fimIcon("reply")}<span>Svar</span></button>`;
    const sent = reply.state === "sent"
      ? `<p class="ok" id="${sentId}" role="status">${fimIcon("check")}<span>Svaret er sendt til ${fimEscape(reply.to)}.</span></p>`
      : "";
    return `${body}<div class="actions">
      ${replyButton}
      <button type="button" class="mark" data-mark="${fimEscape(row.key)}" data-read="${row.unread}"${marking === "busy" ? ' aria-disabled="true"' : ""}>${fimIcon(row.unread ? "check" : "mail")}<span>${label}</span></button>
      ${error}${sent}
    </div>${reply.open ? this._renderReply(conv, row, reply, entry.data) : ""}`;
  }

  /** Who "Svar" writes to: the sender of the latest message the parent received. */
  _replyTo(conv, thread) {
    const inbox = Number(conv.latest_inbox_message_id) || 0;
    const messages = thread && Array.isArray(thread.messages) ? thread.messages : [];
    const message = inbox ? messages.find((m) => Number(m.id) === inbox) : null;
    return (message && message.sender) || conv.sender || "afsenderen";
  }

  _renderReply(conv, row, reply, thread) {
    const id = `fim-reply-${fimSafeId(row.key)}`;
    const busy = reply.state === "busy";
    const child = row.children[0];
    const failed = reply.state === "error";
    const error = failed ? `<p class="error" id="${id}-error" role="alert">${fimEscape(reply.error)}</p>` : "";
    const describedBy = failed ? `${id}-error ${id}-hint` : `${id}-hint`;
    return `<div class="compose reply">
      <label class="label" for="${id}">Svar til ${fimEscape(this._replyTo(conv, thread))}</label>
      <textarea id="${id}" class="field" rows="5" data-reply-text="${fimEscape(row.key)}" aria-describedby="${describedBy}"${reply.empty ? ' aria-invalid="true"' : ""}${busy ? " readonly" : ""}>\n${fimEscape(reply.text || "")}</textarea>
      <p class="hint" id="${id}-hint">Sendes via ForældreIntra fra ${fimEscape(fimGenitive(child.firstName))} indbakke og kan ikke fortrydes.</p>
      ${error}
      <div class="actions">
        <button type="button" class="act primary" id="${id}-send" data-reply-send="${fimEscape(row.key)}"${busy ? ' aria-disabled="true"' : ""}>${fimIcon("send")}<span>${busy ? "Sender …" : "Send svar"}</span></button>
        <button type="button" class="act" id="${id}-cancel" data-reply-cancel="${fimEscape(row.key)}"${busy ? ' aria-disabled="true"' : ""}>Annuller</button>
      </div>
    </div>`;
  }

  /** "Ny besked": child, recipients, subject and text. */
  _renderCompose(sources) {
    const c = this._compose;
    if (!c) {
      return this._sentNote
        ? `<p class="ok sent-note" id="fim-new-sent" role="status">${fimIcon("check")}<span>${fimEscape(this._sentNote)}</span></p>`
        : "";
    }
    const busy = c.state === "busy";
    // While confirming, the message is locked: what is confirmed is what is sent.
    const confirming = c.state === "confirm" || (busy && c.confirmed);
    const locked = busy || confirming;
    const ro = locked ? " disabled" : "";
    const bad = new Set(c.state === "error" ? c.missing || [] : []);
    // A missing field says so, and points at the error that names it.
    const invalid = (fieldId, own = "") => {
      const ids = [bad.has(fieldId) ? "fim-new-error" : "", own].filter(Boolean).join(" ");
      return `${bad.has(fieldId) ? ' aria-invalid="true"' : ""}${ids ? ` aria-describedby="${ids}"` : ""}`;
    };
    const src = sources.find((s) => s.name === c.child);
    const childField = sources.length > 1
      ? `<label class="label" for="fim-new-child">Barn</label>
        <select id="fim-new-child" class="field" data-new="child"${invalid("fim-new-child")}${ro}>
          <option value="">Vælg barn</option>
          ${sources.map((s) => `<option value="${fimEscape(s.name)}"${s.name === c.child ? " selected" : ""}>${fimEscape(s.firstName)}</option>`).join("")}
        </select>`
      : "";
    const rec = c.child ? this._recipients.get(c.child) : null;
    let toField;
    if (!c.child) {
      toField = `<p class="label">Til</p><p class="hint">Vælg først et barn.</p>`;
    } else if (!rec || rec.state === "loading") {
      toField = `<p class="label">Til</p><p class="hint" role="status">Henter modtagere …</p>`;
    } else if (rec.state === "error") {
      toField = `<p class="label">Til</p><p class="error" role="alert">Kunne ikke hente modtagere.</p>
        <button type="button" class="act retry-to" id="fim-new-retry" data-new-retry="1">Prøv igen</button>`;
    } else {
      const byId = new Map(rec.list.map((r) => [r.id, r]));
      const chosen = c.to.map((id) => byId.get(id)).filter(Boolean);
      const left = rec.list
        .filter((r) => !c.to.includes(r.id))
        .sort((a, b) => String(a.name).localeCompare(String(b.name), "da"));
      const known = FIM_GROUPS.map(([g]) => g);
      const groups = [...FIM_GROUPS, ["", "Andre"]]
        .map(([g, label]) => {
          const items = left.filter((r) => (g ? r.group === g : !known.includes(r.group)));
          return items.length
            ? `<optgroup label="${label}">${items.map((r) => `<option value="${fimEscape(r.id)}">${fimEscape(r.name)}</option>`).join("")}</optgroup>`
            : "";
        })
        .join("");
      const chips = chosen.length
        ? `<ul class="chips" aria-label="Modtagere">${chosen
            .map((r) => `<li class="chip"><span>${fimEscape(r.name)}</span><button type="button" class="chip-x" id="fim-new-rm-${fimSafeId(r.id)}" data-new-remove="${fimEscape(r.id)}" aria-label="Fjern ${fimEscape(r.name)}"${locked ? ' aria-disabled="true"' : ""}>${fimIcon("x")}</button></li>`)
            .join("")}</ul>`
        : "";
      // Locked: the chips are the whole answer, and the select the label named is gone.
      toField = `${locked ? `<p class="label">Til</p>` : `<label class="label" for="fim-new-to">Til</label>`}${chips}
        ${locked ? "" : `<select id="fim-new-to" class="field" data-new="to"${invalid("fim-new-to")}>
          <option value="">${chosen.length ? "Tilføj modtager" : "Vælg modtager"}</option>${groups}
        </select>`}`;
    }
    const hint = src
      ? `Sendes via ForældreIntra fra ${fimEscape(fimGenitive(src.firstName))} indbakke og kan ikke fortrydes.`
      : "Sendes via ForældreIntra og kan ikke fortrydes.";
    const error = c.state === "error" ? `<p class="error" id="fim-new-error" role="alert">${fimEscape(c.error)}</p>` : "";
    const actions = confirming
      ? `<div class="confirm">
          <p id="fim-new-question">Send „${fimEscape(c.subject.trim())}“ til ${fimEscape(fimJoin(this._recipientNames(c)))} fra ${fimEscape(fimGenitive(src ? src.firstName : c.child))} indbakke?</p>
          <div class="actions">
            <button type="button" class="act primary" id="fim-new-confirm" data-new-send="1" aria-describedby="fim-new-question"${busy ? ' aria-disabled="true"' : ""}>${fimIcon("send")}<span>${busy ? "Sender …" : "Ja, send"}</span></button>
            <button type="button" class="act" id="fim-new-edit" data-new-edit="1"${busy ? ' aria-disabled="true"' : ""}>Ret beskeden</button>
          </div>
        </div>`
      : `<div class="actions">
          <button type="button" class="act primary" id="fim-new-send" data-new-send="1">${fimIcon("send")}<span>Send besked</span></button>
          <button type="button" class="act" id="fim-new-cancel" data-new-cancel="1">Annuller</button>
        </div>`;
    return `<section class="compose new" aria-labelledby="fim-new-title">
      <h3 id="fim-new-title">Ny besked</h3>
      ${childField}
      ${toField}
      <div class="label-row"><label class="label" for="fim-new-subject">Emne</label><span class="counter" id="fim-new-count">${c.subject.length}/${FIM_SUBJECT_MAX}</span></div>
      <input id="fim-new-subject" class="field" type="text" maxlength="${FIM_SUBJECT_MAX}" data-new="subject" value="${fimEscape(c.subject)}"${invalid("fim-new-subject", "fim-new-count")}${locked ? " readonly" : ""} />
      <label class="label" for="fim-new-text">Besked</label>
      <textarea id="fim-new-text" class="field" rows="6" data-new="text"${invalid("fim-new-text", "fim-new-hint")}${locked ? " readonly" : ""}>\n${fimEscape(c.text)}</textarea>
      <p class="hint" id="fim-new-hint">${hint}</p>
      ${error}
      ${actions}
    </section>`;
  }

  _renderMessages(conv) {
    const entry = this._threadEntry(conv);
    if (!entry || entry.state === "loading") return `<p class="muted" role="status">Henter beskeden …</p>`;
    if (entry.state === "error") {
      return `<p class="error" role="alert">Kunne ikke hente beskeden.</p><button type="button" class="retry" data-retry="${fimEscape(conv.thread_path)}">Prøv igen</button>`;
    }
    const messages = Array.isArray(entry.data && entry.data.messages) ? entry.data.messages : [];
    if (!messages.length) return `<p class="muted">Tråden er tom.</p>`;
    return messages
      .map((m) => {
        const when = m.sent_text ? `<span class="muted">${fimEscape(m.sent_text)}</span>` : "";
        const files = (m.attachments || [])
          .map((a) => {
            const href = this._signedHref(a.path);
            const attrs = href ? `href="${fimEscape(href)}" data-signed="true"` : `href="${fimEscape(this._url(a.path))}"`;
            return `<li><a class="file" ${attrs} target="_blank" rel="noopener" data-file="${fimEscape(a.path)}">${fimIcon("file")}<span>${fimEscape(a.title)}</span></a></li>`;
          })
          .join("");
        return `<article class="msg">
          <header class="msg-head"><span class="from">${fimEscape(m.sender || "")}</span>${when}</header>
          <div class="text">${fimLinkify(m.text || "")}</div>
          ${files ? `<ul class="files">${files}</ul>` : ""}
        </article>`;
      })
      .join("");
  }

  /* ---------- actions ---------- */

  _onClick(ev) {
    const target = ev.target instanceof Element ? ev.target : null;
    if (!target || !this._hass) return;
    const seg = target.closest("button.seg[data-filter]");
    if (seg) {
      const only = seg.dataset.filter === "unread";
      if (only !== this._unreadOnly) {
        this._unreadOnly = only;
        this._render(true);
        const again = this.shadowRoot.querySelector(`button.seg[data-filter="${seg.dataset.filter}"]`);
        if (again) again.focus();
      }
      return;
    }
    const kid = target.closest("button.seg[data-kid]");
    if (kid) {
      this._pickKid(kid.dataset.kid);
      return;
    }
    const mark = target.closest("button.mark");
    if (mark) {
      const row = this._rows(this._sources()).find((r) => r.key === mark.dataset.mark);
      if (row && this._marking.get(row.key) !== "busy") this._markRead(row, mark.dataset.read === "true");
      return;
    }
    const button = target.closest("button");
    if (button && this._onWriteClick(button)) return;
    const head = target.closest("button.head");
    if (head) {
      const key = head.dataset.key;
      if (this._open.has(key)) {
        this._open.delete(key);
        this._kept.delete(key);
        const reply = this._replies.get(key);
        if (reply && reply.state === "sent") this._replies.delete(key);
        this._render(true);
        return;
      }
      this._open.add(key);
      const conv = this._findConv(key);
      if (conv) this._loadThread(conv);
      else this._render(true);
      return;
    }
    const retry = target.closest("button.retry");
    if (retry) {
      const conv = this._findConvByPath(retry.dataset.retry);
      if (conv) this._loadThread(conv);
      return;
    }
    const file = target.closest("a.file");
    // A signed link opens by itself. Not signed yet: sign now and open, so
    // the tap is never lost.
    if (file && file.dataset.signed !== "true" && this._canSign()) {
      ev.preventDefault();
      this._sign(file.dataset.file).then((url) => {
        if (url) window.open(url, "_blank", "noopener");
      });
    }
  }

  /** Buttons for writing to the school. Returns true when the click was one of them. */
  _onWriteClick(button) {
    const d = button.dataset;
    const row = (key) => this._rows(this._sources()).find((r) => r.key === key);
    if (d.reply !== undefined) {
      const old = this._replies.get(d.reply);
      this._replies.set(d.reply, { text: old && old.state !== "sent" ? old.text : "", state: "idle", error: "", open: true });
      this._focusNext = `fim-reply-${fimSafeId(d.reply)}`;
      this._render(true);
      return true;
    }
    if (d.replySend !== undefined) {
      const r = row(d.replySend);
      if (r) this._sendReply(r);
      return true;
    }
    if (d.replyCancel !== undefined) {
      const reply = this._replies.get(d.replyCancel);
      if (reply && reply.state === "busy") return true;
      this._replies.delete(d.replyCancel);
      this._focusNext = `fim-reply-btn-${fimSafeId(d.replyCancel)}`;
      this._render(true);
      return true;
    }
    if (d.newOpen !== undefined) {
      this._openCompose();
      return true;
    }
    const c = this._compose;
    if (!c) return false;
    if (d.newSend !== undefined) {
      this._sendNew();
      return true;
    }
    if (c.state === "busy") return true;
    if (d.newEdit !== undefined) {
      Object.assign(c, { state: "idle", confirmed: false });
      this._focusNext = "fim-new-text";
      this._render(true);
      return true;
    }
    if (c.state === "confirm" && d.newRemove !== undefined) return true;
    if (d.newCancel !== undefined) {
      this._compose = null;
      this._focusNext = "fim-new-open";
      this._render(true);
      return true;
    }
    if (d.newRemove !== undefined) {
      c.to = c.to.filter((id) => id !== d.newRemove);
      this._focusNext = "fim-new-to";
      this._render(true);
      return true;
    }
    if (d.newRetry !== undefined) {
      this._loadRecipients(c.child, true);
      return true;
    }
    return false;
  }

  _onInput(ev) {
    const t = ev.target instanceof Element ? ev.target : null;
    if (!t) return;
    if (t.dataset.replyText !== undefined) {
      const reply = this._replies.get(t.dataset.replyText);
      if (reply) reply.text = t.value;
      return;
    }
    const c = this._compose;
    const field = t.dataset.new;
    if (!c || !field || c.state === "busy" || c.state === "confirm") return;
    if (field === "subject") {
      c.subject = t.value;
      const count = this.shadowRoot.getElementById("fim-new-count");
      if (count) count.textContent = `${t.value.length}/${FIM_SUBJECT_MAX}`;
    } else if (field === "text") {
      c.text = t.value;
    } else if (ev.type === "change" && field === "child") {
      // Teachers differ per class: a new child starts with no recipients.
      c.child = t.value;
      c.to = [];
      this._focusNext = "fim-new-child";
      if (c.child) this._loadRecipients(c.child);
      else this._render(true);
    } else if (ev.type === "change" && field === "to" && t.value) {
      if (!c.to.includes(t.value)) c.to.push(t.value);
      this._focusNext = "fim-new-to";
      this._render(true);
    }
  }

  _openCompose() {
    const sources = this._sources();
    const shown = this._shownKids(sources);
    // One child (or one chosen in the filter) is picked for you.
    const only = sources.length === 1 ? sources[0] : shown.length === 1 ? shown[0] : null;
    this._compose = { child: only ? only.name : "", to: [], subject: "", text: "", state: "idle", error: "" };
    this._sentNote = "";
    this._focusNext = only ? "fim-new-to" : "fim-new-child";
    if (only) this._loadRecipients(only.name);
    else this._render(true);
  }

  async _loadRecipients(child, again = false) {
    const hit = this._recipients.get(child);
    if (hit && hit.state !== "error" && !again) {
      this._render(true);
      return;
    }
    this._recipients.set(child, { state: "loading", list: [] });
    this._render(true);
    try {
      const res = await this._hass.callService("foraeldreintra", "get_message_recipients", { child }, undefined, false, true);
      const list = res && res.response && Array.isArray(res.response.recipients) ? res.response.recipients : [];
      this._recipients.set(child, { state: "ok", list });
    } catch (_err) {
      this._recipients.set(child, { state: "error", list: [] });
    }
    if (this._compose && this._compose.child === child && !this._focusNext) {
      const active = this.shadowRoot.activeElement;
      if (!active || active.id === "fim-new-retry" || active.id === "fim-new-open") this._focusNext = "fim-new-to";
    }
    this._render(true);
  }

  /** Send once. The busy state ignores further clicks, so a message is never sent twice. */
  async _sendReply(row) {
    const reply = this._replies.get(row.key);
    if (!reply || reply.state === "busy") return;
    const id = `fim-reply-${fimSafeId(row.key)}`;
    if (!String(reply.text || "").trim()) {
      Object.assign(reply, { state: "error", error: "Skriv et svar først.", empty: true });
      this._focusNext = id;
      this._render(true);
      return;
    }
    const conv = row.conv;
    const thread = (this._threadEntry(conv) || {}).data;
    const to = this._replyTo(conv, thread);
    Object.assign(reply, { state: "busy", error: "", empty: false });
    this._render(true);
    try {
      await this._hass.callService(
        "foraeldreintra",
        "reply_message",
        { thread_id: String(conv.thread_id), text: reply.text, child: String(conv.child_id || row.children[0].name) },
        undefined,
        false
      );
      this._replies.set(row.key, { open: false, text: "", state: "sent", error: "", to });
      this._focusNext = `fim-reply-btn-${fimSafeId(row.key)}`;
    } catch (err) {
      Object.assign(reply, { state: "error", error: fimServiceError(err, "Svaret blev ikke sendt.") });
      // Not on "Send svar": one Enter there would send again before Sendte beskeder is checked.
      this._focusNext = id;
    }
    this._render(true);
  }

  _recipientNames(c) {
    const rec = this._recipients.get(c.child);
    return c.to.map((id) => ((rec && rec.list.find((r) => r.id === id)) || { name: id }).name);
  }

  async _sendNew() {
    const c = this._compose;
    if (!c || c.state === "busy") return;
    const missing = [
      [!c.child, "fim-new-child", "vælg et barn"],
      [!c.to.length, "fim-new-to", "vælg en modtager"],
      [!c.subject.trim(), "fim-new-subject", "skriv et emne"],
      [!c.text.trim(), "fim-new-text", "skriv en besked"],
    ].filter(([bad]) => bad);
    if (missing.length) {
      Object.assign(c, { state: "error", error: `Før beskeden kan sendes: ${fimJoin(missing.map((m) => m[2]))}.`, missing: missing.map((m) => m[1]) });
      this._focusNext = missing[0][1];
      this._render(true);
      return;
    }
    if (c.state !== "confirm") {
      // First click: ask. The second click ("Ja, send") sends.
      Object.assign(c, { state: "confirm", error: "", missing: [] });
      this._focusNext = "fim-new-confirm";
      this._render(true);
      return;
    }
    const names = this._recipientNames(c);
    Object.assign(c, { state: "busy", error: "", confirmed: true });
    this._render(true);
    try {
      await this._hass.callService(
        "foraeldreintra",
        "send_message",
        { child: c.child, recipients: [...c.to], subject: c.subject.trim(), text: c.text },
        undefined,
        false
      );
      this._compose = null;
      this._sentNote = `Beskeden er sendt til ${fimJoin(names)}.`;
      this._focusNext = "fim-new-open";
    } catch (err) {
      Object.assign(c, { state: "error", error: fimServiceError(err, "Beskeden blev ikke sendt."), confirmed: false, missing: [] });
      this._focusNext = "fim-new-send";
    }
    this._render(true);
  }

  /**
   * "Alle" shows every child. With all shown, a child button shows only that
   * child; after that each child button turns that child on or off. Turning
   * the last one off shows all again.
   */
  _pickKid(id) {
    const ids = this._sources().map((s) => s.id);
    const shown = new Set(this._shownKids(this._sources()).map((s) => s.id));
    let next;
    if (!id) next = new Set();
    else if (shown.size === ids.length) next = new Set([id]);
    else {
      next = new Set(shown);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      if (next.size === ids.length) next = new Set();
    }
    this._kids = next;
    this._saveKids();
    this._render(true);
  }

  _findConv(key) {
    for (const src of this._sources()) {
      for (const c of src.st.attributes.conversations) {
        if (c && `${src.id}:${c.thread_id}` === key) return c;
      }
    }
    return null;
  }

  _findConvByPath(path) {
    for (const src of this._sources()) {
      for (const c of src.st.attributes.conversations) {
        if (c && c.thread_path === path) return c;
      }
    }
    return null;
  }

  /* ---------- signed links ---------- */

  _url(path) {
    return this._hass && typeof this._hass.hassUrl === "function" ? this._hass.hassUrl(path) : path;
  }

  _canSign() {
    return !!(this._hass && typeof this._hass.callWS === "function");
  }

  /** The signed URL for a path when one is fresh; starts signing otherwise. */
  _signedHref(path) {
    if (!this._canSign()) return null;
    const hit = this._signed.get(path);
    const age = hit ? Date.now() - hit.at : Infinity;
    const failedAt = this._signFailedAt.get(path) || 0;
    if (age > FIM_SIGN_REFRESH_MS && Date.now() - failedAt > FIM_SIGN_RETRY_MS) this._sign(path);
    return age < FIM_SIGN_SECONDS * 1000 - 60000 ? hit.url : null;
  }

  /** Sign one path; concurrent calls for the same path share one request. */
  _sign(path) {
    const running = this._signing.get(path);
    if (running) return running;
    const promise = Promise.resolve(this._hass.callWS({ type: "auth/sign_path", path, expires: FIM_SIGN_SECONDS }))
      .then((res) => {
        if (!res || typeof res.path !== "string") throw new Error("no signed path");
        const url = this._url(res.path);
        this._signed.set(path, { url, at: Date.now() });
        this._signFailedAt.delete(path);
        this._render(true);
        return url;
      })
      .catch(() => {
        this._signFailedAt.set(path, Date.now());
        return null;
      })
      .finally(() => this._signing.delete(path));
    this._signing.set(path, promise);
    return promise;
  }
}

const FIM_STYLE = `
  /* Hallmark · shape: app screen · genre: editorial · theme: brand (Home Assistant theme variables) · redesign: none, sibling of the family card
   * paper: the HA card background · accent: one per child, on its initial only · display: HA body face · body: HA body face
   * nav: kept (the HA dashboard) · signature: the inbox ledger, a message opens in place · states: default, hover, focus, active, open, loading, error, empty, unread, unread only, marking, mark failed, children filtered, replying, composing, recipients loading, recipients failed, missing fields, confirming, sending, sent, send failed
   * axes: ha/ha/per-child · posture: ledger · contrast: pass · v1.4.1 */
  /* Hallmark · pre-emit critique: P4 H4 E4 S4 R4 V4 · weakest: R, theme colours were trusted as is; focus, links, errors and locked fields are now mixed toward the ink so they hold contrast on any HA theme */
  /* Hallmark · dismissed 26a · sloplint reads document.activeElement, which in a shadow DOM is the card's host element; shoot.py walks Tab through the inbox, Svar and Ny besked and asserts a :focus-visible outline at 3:1 or better on every control */
  /* Hallmark · note · :host is this card's :root (shadow DOM); html and body belong to the Home Assistant document */
  :host {
    --fim-ink: var(--primary-text-color, #1d2125);
    --fim-muted: var(--secondary-text-color, #5b626b);
    --fim-rule: var(--divider-color, #e2e4e7);
    /* Form field edges need 3:1 against the card; the divider colour is lighter than that. */
    --fim-rule-strong: color-mix(in srgb, var(--fim-ink) 55%, var(--fim-paper));
    --fim-paper: var(--ha-card-background, var(--card-background-color, #fcfcfb));
    --fim-paper-2: color-mix(in srgb, var(--fim-ink) 6%, var(--fim-paper));
    /* Theme colours like HA's #03a9f4 and #db4437 are too light on a light card: mixing toward
       the ink darkens them in light themes and lightens them in dark ones. */
    --fim-focus: color-mix(in srgb, var(--primary-color, #2d6a8f) 70%, var(--fim-ink));
    --fim-link: color-mix(in srgb, var(--primary-color, #2d6a8f) 60%, var(--fim-ink));
    --fim-error: color-mix(in srgb, var(--error-color, #b3261e) 75%, var(--fim-ink));
    /* Muted text on the grey surface needs more weight than on the card. */
    --fim-muted-2: color-mix(in srgb, var(--fim-muted) 70%, var(--fim-ink));
    --fim-on-accent: #fbfbf9;
    --fim-accent-0: #2d6a8f;
    --fim-accent-1: #a5562a;
    --fim-accent-2: #2e7458;
    --fim-accent-3: #7a4a8c;
    --fim-accent-4: #a33f57;
    --fim-accent-5: #63682a;
    --fim-font: var(--ha-font-family-body, var(--paper-font-body1_-_font-family, system-ui, sans-serif));
    --fim-text-xs: 12.5px;
    --fim-text-sm: 13.5px;
    --fim-text: 15px;
    --fim-text-lg: 21px;
    --fim-radius: 8px;
    --fim-dur: 120ms;
    display: block;
  }
  ha-card {
    display: block; box-sizing: border-box; padding: 20px 24px 12px;
    color: var(--fim-ink); background: var(--fim-paper);
    font-family: var(--fim-font); font-size: var(--fim-text); line-height: 1.45;
  }
  .c0 { --accent: var(--fim-accent-0); } .c1 { --accent: var(--fim-accent-1); } .c2 { --accent: var(--fim-accent-2); }
  .c3 { --accent: var(--fim-accent-3); } .c4 { --accent: var(--fim-accent-4); } .c5 { --accent: var(--fim-accent-5); }
  h2, p, ul { margin: 0; padding: 0; }
  ul { list-style: none; }
  .sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }
  .muted { color: var(--fim-muted); }

  .top { display: flex; justify-content: space-between; align-items: center; gap: 4px 16px; flex-wrap: wrap; padding-bottom: 12px; }
  h2 { font-size: var(--fim-text-lg); font-weight: 500; line-height: 1.2; text-wrap: balance; }
  .filter { display: inline-flex; gap: 2px; padding: 2px; border-radius: var(--fim-radius); background: var(--fim-paper-2); }
  .seg {
    display: inline-flex; align-items: center; gap: 6px; min-height: 32px; padding: 0 12px; cursor: pointer;
    border: 0; border-radius: 6px; background: transparent; color: var(--fim-muted-2);
    font: inherit; font-size: var(--fim-text-sm); transition: background-color var(--fim-dur) ease-out, color var(--fim-dur) ease-out;
  }
  .seg:hover { color: var(--fim-ink); }
  .seg[aria-pressed="true"] { background: var(--fim-paper); color: var(--fim-ink); font-weight: 600; box-shadow: 0 0 0 1px var(--fim-rule); }
  .seg:focus-visible { outline: 2px solid var(--fim-focus); outline-offset: 1px; }
  .count { font-variant-numeric: tabular-nums; }
  .tools { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
  .kid { padding: 0 6px; min-width: 36px; justify-content: center; }
  /* Not chosen: an outlined initial in ink. Chosen: filled with the child's colour, like the rows. */
  .kid .initial { background: transparent; color: var(--fim-ink); box-shadow: inset 0 0 0 1.5px var(--accent); transition: background-color var(--fim-dur) ease-out, color var(--fim-dur) ease-out; }
  .kid[aria-pressed="true"] .initial { background: var(--accent); color: var(--fim-on-accent); box-shadow: none; }
  .note { padding: 0 0 12px; color: var(--fim-muted); font-size: var(--fim-text-sm); max-width: 68ch; }

  .ledger { border-top: 1px solid var(--fim-rule); }
  .row { border-bottom: 1px solid var(--fim-rule); }
  .row:last-child { border-bottom: 0; }
  .head {
    display: grid; grid-template-columns: auto minmax(0, 1fr) auto auto; align-items: center; gap: 12px;
    width: 100%; box-sizing: border-box; min-height: 48px; padding: 12px 4px; margin: 0; cursor: pointer;
    border: 0; border-radius: var(--fim-radius); background: transparent; color: inherit; font: inherit; text-align: left;
    transition: background-color var(--fim-dur) ease-out;
  }
  .solo .head { grid-template-columns: minmax(0, 1fr) auto auto; }
  .head:hover { background: var(--fim-paper-2); }
  .head:active { background: color-mix(in srgb, var(--fim-ink) 10%, var(--fim-paper)); }
  .head:focus-visible { outline: 2px solid var(--fim-focus); outline-offset: -2px; }
  button:disabled { cursor: default; opacity: 0.5; }

  .who { display: inline-flex; gap: 4px; }
  .initial {
    display: inline-grid; place-items: center; width: 22px; height: 22px; border-radius: 6px;
    background: var(--accent); color: var(--fim-on-accent); font-weight: 600; font-size: var(--fim-text-xs);
  }
  .main { display: flex; flex-direction: column; min-width: 0; }
  .subject { overflow-wrap: anywhere; }
  .unread .subject { font-weight: 600; }
  .meta { display: flex; flex-wrap: wrap; align-items: center; gap: 0 8px; color: var(--fim-muted); font-size: var(--fim-text-sm); }
  .clip { display: inline-grid; place-items: center; }
  .clip .icon { width: 14px; height: 14px; }
  .when { color: var(--fim-muted); font-size: var(--fim-text-sm); font-variant-numeric: tabular-nums; white-space: nowrap; align-self: start; padding-top: 2px; }
  .unread .when { color: var(--fim-ink); }
  .chev { display: inline-grid; place-items: center; color: var(--fim-muted); transition: transform var(--fim-dur) ease-out; }
  .chev .icon { width: 18px; height: 18px; }
  .open .chev { transform: rotate(180deg); }

  .panel { padding: 4px 4px 16px; display: flex; flex-direction: column; gap: 16px; }
  .msg + .msg { padding-top: 16px; border-top: 1px solid var(--fim-rule); }
  .msg-head { display: flex; flex-wrap: wrap; gap: 0 12px; align-items: baseline; font-size: var(--fim-text-sm); margin-bottom: 8px; }
  .from { font-weight: 600; }
  .text { white-space: pre-line; overflow-wrap: anywhere; max-width: 68ch; }
  .text a { color: var(--fim-link); text-underline-offset: 2px; }
  .text a:hover { text-decoration-thickness: 2px; }
  .text a:focus-visible { outline: 2px solid var(--fim-focus); outline-offset: 2px; border-radius: 2px; }
  .files { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 12px; }
  .actions { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 12px; }
  .mark .icon { width: 16px; height: 16px; color: var(--fim-muted); }
  .file, .retry, .mark, .act {
    display: inline-flex; align-items: center; gap: 8px; min-height: 36px; padding: 0 12px; cursor: pointer;
    border: 1px solid var(--fim-rule); border-radius: var(--fim-radius); background: transparent;
    color: var(--fim-ink); font: inherit; font-size: var(--fim-text-sm);
    transition: background-color var(--fim-dur) ease-out, transform var(--fim-dur) ease-out;
  }
  .retry { align-self: flex-start; }
  .file { text-decoration: none; }
  .file .icon { width: 16px; height: 16px; color: var(--fim-muted); }
  .file:hover, .retry:hover, .mark:hover:not([aria-disabled="true"]), .act:hover:not([aria-disabled="true"]) { background: var(--fim-paper-2); }
  .file:active, .retry:active, .mark:active:not([aria-disabled="true"]), .act:active:not([aria-disabled="true"]) { transform: translateY(1px); }
  /* Busy keeps focus on the button (a disabled button would drop it), so it is only dimmed. */
  .mark[aria-disabled="true"], .act[aria-disabled="true"] { cursor: progress; color: var(--fim-muted); }
  .file:focus-visible, .retry:focus-visible, .mark:focus-visible, .act:focus-visible { outline: 2px solid var(--fim-focus); outline-offset: 2px; }
  .act .icon { width: 16px; height: 16px; color: var(--fim-muted); }
  /* Send: the one filled button, in ink, so it reads in both themes. */
  .act.primary { background: var(--fim-ink); border-color: var(--fim-ink); color: var(--fim-paper); font-weight: 600; }
  .act.primary .icon { color: inherit; }
  .act.primary:hover:not([aria-disabled="true"]) { background: color-mix(in srgb, var(--fim-ink) 82%, var(--fim-paper)); }
  .act.primary[aria-disabled="true"] { background: var(--fim-paper-2); border-color: var(--fim-rule); color: var(--fim-muted); }

  .compose { display: flex; flex-direction: column; gap: 6px; }
  .compose > * { max-width: 68ch; }
  .compose.reply { padding-top: 4px; }
  .compose.new { padding: 4px 0 24px; }
  .compose .actions { margin-top: 8px; }
  h3 { margin: 0 0 2px; font-size: var(--fim-text); font-weight: 600; }
  .label { margin-top: 8px; font-size: var(--fim-text-sm); font-weight: 600; }
  .label-row { display: flex; justify-content: space-between; align-items: baseline; gap: 12px; margin-top: 8px; }
  .label-row .label { margin-top: 0; }
  .counter { color: var(--fim-muted); font-size: var(--fim-text-xs); font-variant-numeric: tabular-nums; }
  .field {
    box-sizing: border-box; width: 100%; min-height: 40px; padding: 8px 10px; margin: 0;
    border: 1px solid var(--fim-rule-strong); border-radius: var(--fim-radius);
    background: var(--fim-paper); color: var(--fim-ink); font: inherit; font-size: var(--fim-text);
  }
  textarea.field { min-height: 120px; resize: vertical; line-height: 1.45; }
  .field:focus-visible { outline: 2px solid var(--fim-focus); outline-offset: 1px; }
  /* Locked while confirming: this is the text being checked, so it keeps the ink; the grey says locked. */
  .field[readonly], .field:disabled { color: var(--fim-ink); background: var(--fim-paper-2); }
  .hint { color: var(--fim-muted); font-size: var(--fim-text-sm); }
  .retry-to { align-self: flex-start; }
  .chips { display: flex; flex-wrap: wrap; gap: 6px; }
  .chip { display: inline-flex; align-items: center; gap: 2px; min-height: 32px; padding-left: 12px; border-radius: 16px; background: var(--fim-paper-2); font-size: var(--fim-text-sm); }
  .chip-x { position: relative; display: inline-grid; place-items: center; width: 32px; height: 32px; padding: 0; border: 0; border-radius: 16px; background: transparent; color: var(--fim-muted-2); cursor: pointer; }
  /* A larger hit area than the visible circle, for thumbs. */
  .chip-x::before { content: ""; position: absolute; inset: -6px; }
  .chip-x[aria-disabled="true"] { cursor: default; opacity: 0.4; }
  .chip-x .icon { width: 14px; height: 14px; }
  .chip-x:hover:not([aria-disabled="true"]) { color: var(--fim-ink); }
  .chip-x:focus-visible { outline: 2px solid var(--fim-focus); outline-offset: -2px; }
  .ok { display: inline-flex; align-items: center; gap: 6px; font-size: var(--fim-text-sm); }
  .ok .icon { width: 16px; height: 16px; flex: none; }
  .sent-note { display: flex; padding-bottom: 12px; }
  .confirm { margin-top: 8px; padding: 12px; border-radius: var(--fim-radius); background: var(--fim-paper-2); }
  .confirm p { font-weight: 600; }
  .error { color: var(--fim-error); }
  .empty { padding: 16px 0 12px; color: var(--fim-muted); }

  @media (prefers-reduced-motion: reduce) {
    .head, .chev, .file, .retry, .seg, .mark, .act, .kid .initial { transition: none; }
    .file:active, .retry:active, .mark:active, .act:active { transform: none; }
  }
`;

if (!customElements.get("foraeldreintra-messages-card")) {
  customElements.define("foraeldreintra-messages-card", ForaeldreIntraMessagesCard);
}

window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === "foraeldreintra-messages-card")) window.customCards.push({
  type: "foraeldreintra-messages-card",
  name: "ForældreIntra beskeder",
  description: `Skolens beskeder til alle børn. Læs, svar og skriv nye beskeder. (v${FORAELDREINTRA_MESSAGES_CARD_VERSION})`,
  preview: true,
});
