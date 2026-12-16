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
const FORAELDREINTRA_MESSAGES_CARD_VERSION = "1.3.0";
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
};

const fimIcon = (name) =>
  `<svg class="icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${FIM_ICONS[name] || ""}</svg>`;
const fimEscape = (value) =>
  String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
// Escape first, then turn plain web addresses into links.
const fimLinkify = (text) =>
  fimEscape(text).replace(/\bhttps?:\/\/[^\s<]+[^\s<.,;:!?)&]/g, (url) => `<a href="${url}" target="_blank" rel="noopener noreferrer">${url}</a>`);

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
    this._onClick = this._onClick.bind(this);
    this.shadowRoot.addEventListener("click", this._onClick);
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
    this._threads.set(key, { state: "loading" });
    this._render(true);
    try {
      const data = await this._hass.callApi("GET", String(conv.thread_path).replace(/^\/api\//, ""));
      this._threads.set(key, { state: "ok", data });
    } catch (_err) {
      this._threads.set(key, { state: "error" });
    }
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
    const head = cfg.title || filter || kids
      ? `<div class="top">${cfg.title ? `<h2>${fimEscape(cfg.title)}</h2>` : "<span></span>"}<div class="tools">${kids}${filter}</div></div>`
      : "";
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
    this.shadowRoot.innerHTML = `<style>${FIM_STYLE}</style><ha-card>${head}${note}${body}</ha-card>`;
    if (focus) {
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

  _renderThread(conv, row) {
    const body = this._renderMessages(conv);
    const entry = this._threads.get(this._cacheKey(conv));
    if (!entry || entry.state !== "ok") return body;
    const marking = this._marking.get(row.key);
    const label = marking === "busy" ? "Markerer …" : row.unread ? "Markér som læst" : "Markér som ulæst";
    const error = marking === "error"
      ? `<p class="error" role="alert">Kunne ikke markere beskeden på ForældreIntra.</p>`
      : "";
    return `${body}<div class="actions">
      <button type="button" class="mark" data-mark="${fimEscape(row.key)}" data-read="${row.unread}"${marking === "busy" ? ' aria-disabled="true"' : ""}>${fimIcon(row.unread ? "check" : "mail")}<span>${label}</span></button>
      ${error}
    </div>`;
  }

  _renderMessages(conv) {
    const entry = this._threads.get(this._cacheKey(conv));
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
    const head = target.closest("button.head");
    if (head) {
      const key = head.dataset.key;
      if (this._open.has(key)) {
        this._open.delete(key);
        this._kept.delete(key);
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
   * nav: kept (the HA dashboard) · signature: the inbox ledger, a message opens in place · states: default, hover, focus, active, open, loading, error, empty, unread, unread only, marking, mark failed, children filtered
   * axes: ha/ha/per-child · posture: ledger · contrast: pass · v1.0.0 */
  /* Hallmark · note · :host is this card's :root (shadow DOM); html and body belong to the Home Assistant document */
  :host {
    --fim-ink: var(--primary-text-color, #1d2125);
    --fim-muted: var(--secondary-text-color, #5b626b);
    --fim-rule: var(--divider-color, #e2e4e7);
    --fim-paper: var(--ha-card-background, var(--card-background-color, #fcfcfb));
    --fim-paper-2: color-mix(in srgb, var(--fim-ink) 6%, var(--fim-paper));
    --fim-focus: var(--primary-color, #2d6a8f);
    --fim-link: var(--primary-color, #2d6a8f);
    --fim-error: var(--error-color, #b3261e);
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
    border: 0; border-radius: 6px; background: transparent; color: var(--fim-muted);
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
  .file, .retry, .mark {
    display: inline-flex; align-items: center; gap: 8px; min-height: 36px; padding: 0 12px; cursor: pointer;
    border: 1px solid var(--fim-rule); border-radius: var(--fim-radius); background: transparent;
    color: var(--fim-ink); font: inherit; font-size: var(--fim-text-sm);
    transition: background-color var(--fim-dur) ease-out, transform var(--fim-dur) ease-out;
  }
  .retry { align-self: flex-start; }
  .file { text-decoration: none; }
  .file .icon { width: 16px; height: 16px; color: var(--fim-muted); }
  .file:hover, .retry:hover, .mark:hover:not([aria-disabled="true"]) { background: var(--fim-paper-2); }
  .file:active, .retry:active, .mark:active:not([aria-disabled="true"]) { transform: translateY(1px); }
  /* Busy keeps focus on the button (a disabled button would drop it), so it is only dimmed. */
  .mark[aria-disabled="true"] { cursor: progress; color: var(--fim-muted); }
  .file:focus-visible, .retry:focus-visible, .mark:focus-visible { outline: 2px solid var(--fim-focus); outline-offset: 2px; }
  .error { color: var(--fim-error); }
  .empty { padding: 16px 0 12px; color: var(--fim-muted); }

  @media (prefers-reduced-motion: reduce) {
    .head, .chev, .file, .retry, .seg, .mark, .kid .initial { transition: none; }
    .file:active, .retry:active, .mark:active { transform: none; }
  }
`;

if (!customElements.get("foraeldreintra-messages-card")) {
  customElements.define("foraeldreintra-messages-card", ForaeldreIntraMessagesCard);
}

window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === "foraeldreintra-messages-card")) window.customCards.push({
  type: "foraeldreintra-messages-card",
  name: "ForældreIntra beskeder",
  description: `Skolens beskeder til alle børn. Åbn en besked for at læse den. (v${FORAELDREINTRA_MESSAGES_CARD_VERSION})`,
  preview: true,
});
