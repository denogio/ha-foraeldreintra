/*
 * ForældreIntra family card.
 *
 * Icons from Lucide, ISC License:
 * Copyright (c) 2026 Lucide Icons and Contributors
 * Permission to use, copy, modify, and/or distribute this software for any
 * purpose with or without fee is hereby granted, provided that the above
 * copyright notice and this permission notice appear in all copies.
 * THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES.
 */
const FORAELDREINTRA_FAMILY_CARD_VERSION = "1.2.1";

const FIC_WEEKDAYS = ["Søndag", "Mandag", "Tirsdag", "Onsdag", "Torsdag", "Fredag", "Lørdag"];
const FIC_WEEKDAYS_SHORT = ["Søn", "Man", "Tir", "Ons", "Tor", "Fre", "Lør"];
const FIC_MONTHS = [
  "januar", "februar", "marts", "april", "maj", "juni",
  "juli", "august", "september", "oktober", "november", "december",
];
const FIC_ACCENT_COUNT = 6;
// Monthly plan PDFs open through HA's signed paths (auth/sign_path): a short
// lived URL that needs no session header, so a plain link works in a browser,
// the companion apps and kiosk mode alike. Links are signed ahead of the tap
// and re-signed well before they expire.
const FIC_SIGN_SECONDS = 3600;
const FIC_SIGN_REFRESH_MS = (FIC_SIGN_SECONDS - 600) * 1000;
const FIC_SIGN_RETRY_MS = 60000;
// Icons: Lucide (https://lucide.dev), lucide-static 1.92.0.
const FIC_ICONS = {
  event: '<path d="M8 2v3"/> <path d="M16 2v3"/> <rect x="3" y="3" width="18" height="18" rx="2"/> <path d="M3 9h18"/>', // calendar
  trip: '<path d="M8 6v6"/> <path d="M15 6v6"/> <path d="M2 12h19.6"/> <path d="M18 18h3s.5-1.7.8-2.8c.1-.4.2-.8.2-1.2s-.1-.8-.2-1.2l-1.4-5C20.1 6.8 19.1 6 18 6H4a2 2 0 0 0-2 2v10h3"/> <circle cx="7" cy="18" r="2"/> <path d="M9 18h5"/> <circle cx="16" cy="18" r="2"/>', // bus
  husk: '<path d="M4 10a4 4 0 0 1 4-4h8a4 4 0 0 1 4 4v10a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2z"/> <path d="M8 10h8"/> <path d="M8 18h8"/> <path d="M8 22v-6a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v6"/> <path d="M9 6V4a2 2 0 0 1 2-2h2a2 2 0 0 1 2 2v2"/>', // backpack
  activity: '<path d="M15.39 4.39a1 1 0 0 0 1.68-.474 2.5 2.5 0 1 1 3.014 3.015 1 1 0 0 0-.474 1.68l1.683 1.682a2.414 2.414 0 0 1 0 3.414L19.61 15.39a1 1 0 0 1-1.68-.474 2.5 2.5 0 1 0-3.014 3.015 1 1 0 0 1 .474 1.68l-1.683 1.682a2.414 2.414 0 0 1-3.414 0L8.61 19.61a1 1 0 0 0-1.68.474 2.5 2.5 0 1 1-3.014-3.015 1 1 0 0 0 .474-1.68l-1.683-1.682a2.414 2.414 0 0 1 0-3.414L4.39 8.61a1 1 0 0 1 1.68.474 2.5 2.5 0 1 0 3.014-3.015 1 1 0 0 1-.474-1.68l1.683-1.682a2.414 2.414 0 0 1 3.414 0z"/>', // puzzle
  warn: '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/> <path d="M12 9v4"/> <path d="M12 17h.01"/>', // triangle-alert
  pdf: '<path d="M6 22a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h8a2.4 2.4 0 0 1 1.704.706l3.588 3.588A2.4 2.4 0 0 1 20 8v12a2 2 0 0 1-2 2z"/> <path d="M14 2v5a1 1 0 0 0 1 1h5"/> <path d="M10 9H8"/> <path d="M16 13H8"/> <path d="M16 17H8"/>', // file-text
  check: '<path d="M20 6 9 17l-5-5"/>', // check
};
const FIC_CALENDAR_TTL_MS = 10 * 60 * 1000;
const FIC_MAX_ITEMS_PER_DAY = 3;
const FIC_TRIP_PATTERN = /\b(tur|udflugt|ekskursion|lejrskole|svømmetur)\b|tur til|\btur\b/i;

const ficIcon = (name) =>
  `<svg class="icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${FIC_ICONS[name] || ""}</svg>`;
const ficEscape = (value) =>
  String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const ficPad = (n) => String(n).padStart(2, "0");
const ficIso = (d) => `${d.getFullYear()}-${ficPad(d.getMonth() + 1)}-${ficPad(d.getDate())}`;
const ficParseIso = (iso) => {
  const [y, m, d] = String(iso).slice(0, 10).split("-").map(Number);
  return new Date(y, m - 1, d, 12, 0, 0);
};
const ficAddDays = (iso, n) => {
  const d = ficParseIso(iso);
  d.setDate(d.getDate() + n);
  return ficIso(d);
};
const ficIsWeekday = (iso) => {
  const w = ficParseIso(iso).getDay();
  return w >= 1 && w <= 5;
};
const ficLongDate = (iso) => {
  const d = ficParseIso(iso);
  return `${FIC_WEEKDAYS[d.getDay()]} ${d.getDate()}. ${FIC_MONTHS[d.getMonth()]}`;
};
const ficShortDay = (iso) => {
  const d = ficParseIso(iso);
  return `${FIC_WEEKDAYS_SHORT[d.getDay()]} ${d.getDate()}.`;
};
const ficShortMonthDate = (iso) => {
  const d = ficParseIso(iso);
  return `${d.getDate()}. ${FIC_MONTHS[d.getMonth()].slice(0, 3)}.`;
};

class ForaeldreIntraFamilyCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = null;
    this._hass = null;
    this._calendarCache = new Map();
    this._optimistic = new Map();
    this._pending = new Set();
    this._failed = new Set();
    this._resizeObserver = null;
    this._model = null;
    this._signed = new Map();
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
    this._config = {
      title: c.title || "",
      children: Array.isArray(c.children) ? c.children.map((n) => String(n).trim().toLowerCase()) : [],
      days_ahead: Number.isFinite(Number(c.days_ahead)) ? Math.max(0, Math.min(10, Number(c.days_ahead))) : 4,
      // Off by default: the card is made for shared screens, and messages
      // can be sensitive. Even when on, only administrators see them.
      show_messages: c.show_messages === true,
      show_monthly_plan: c.show_monthly_plan !== false,
      show_calendar: c.show_calendar !== false,
      compact: c.compact === true,
      focus_switch_hour: Number.isFinite(Number(c.focus_switch_hour)) ? Number(c.focus_switch_hour) : 12,
    };
    this._calendarCache.clear();
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  getCardSize() {
    const n = this._model ? this._model.children.length : 1;
    return 2 + n * (this._config && this._config.compact ? 3 : 4);
  }

  connectedCallback() {
    if (typeof ResizeObserver === "function" && !this._resizeObserver) {
      this._resizeObserver = new ResizeObserver(() => this._applyWidthClass());
      this._resizeObserver.observe(this);
    }
    this._applyWidthClass();
  }

  disconnectedCallback() {
    if (this._resizeObserver) {
      this._resizeObserver.disconnect();
      this._resizeObserver = null;
    }
  }

  _applyWidthClass() {
    const card = this.shadowRoot.querySelector("ha-card");
    if (!card) return;
    const width = this.getBoundingClientRect().width;
    card.classList.toggle("wide", width >= 600);
    card.classList.toggle("narrow", width > 0 && width < 600);
  }

  /* ---------- data ---------- */

  _discoverChildren() {
    const hass = this._hass;
    if (!hass || !hass.entities) return [];
    const byDevice = new Map();
    for (const [entityId, entry] of Object.entries(hass.entities)) {
      if (!entry || entry.platform !== "foraeldreintra" || !entry.device_id) continue;
      const device = hass.devices && hass.devices[entry.device_id];
      const name = device && (device.name_by_user || device.name);
      if (!name) continue;
      const childName = String(name).replace(/^Forældre[Ii]ntra\s*/, "").trim();
      if (!childName) continue; // account device
      let child = byDevice.get(entry.device_id);
      if (!child) {
        child = { deviceId: entry.device_id, name: childName, entities: {} };
        byDevice.set(entry.device_id, child);
      }
      const key = entry.translation_key;
      if (key && hass.states[entityId]) {
        // The timetable sensor and the timetable calendar share a translation key: the sensor wins.
        const current = child.entities[key];
        if (!current || (!current.startsWith("sensor.") && entityId.startsWith("sensor."))) child.entities[key] = entityId;
      }
    }
    const wanted = ["homework", "timetable", "weekplan_tasks", "messages", "monthly_plan", "school_calendar"];
    const children = [...byDevice.values()].filter((c) => wanted.some((k) => c.entities[k]));
    children.forEach((c, i) => {
      c.index = i;
      c.firstName = c.name.split(/\s+/)[0];
    });
    const filter = this._config.children;
    if (!filter.length) return children;
    return children.filter((c) => filter.includes(c.name.toLowerCase()) || filter.includes(c.firstName.toLowerCase()));
  }

  _attrs(child, key) {
    const id = child.entities[key];
    const st = id && this._hass.states[id];
    return st && st.attributes ? st.attributes : null;
  }

  _timetableDays(child) {
    const a = this._attrs(child, "timetable");
    const map = new Map();
    if (!a) return map;
    if (Array.isArray(a.days)) {
      for (const day of a.days) {
        if (day && day.date) map.set(day.date, Array.isArray(day.lessons) ? day.lessons : []);
      }
    }
    if (Array.isArray(a.lessons)) {
      for (const lesson of a.lessons) {
        if (!lesson || !lesson.date) continue;
        const list = map.get(lesson.date) || [];
        if (!list.includes(lesson) && !(Array.isArray(a.days) && map.has(lesson.date) && list.length)) list.push(lesson);
        map.set(lesson.date, list);
      }
    }
    return map;
  }

  _isSchoolDay(iso, children) {
    if (!ficIsWeekday(iso)) return false;
    let anyCovered = false;
    for (const child of children) {
      const days = child._days;
      if (!days || !days.size) return true; // no data: assume school day
      const keys = [...days.keys()].sort();
      const covered = iso >= keys[0] && iso <= keys[keys.length - 1];
      if (!covered) return true;
      anyCovered = true;
      const lessons = (days.get(iso) || []).filter((l) => !l.hidden);
      if (lessons.length) return true;
    }
    return !anyCovered;
  }

  _homeworkItems(child) {
    const a = this._attrs(child, "homework");
    const items = a && Array.isArray(a.items) ? a.items : [];
    return items.map((item) => {
      const override = this._optimistic.get(item.homework_id);
      return override === undefined ? item : { ...item, completed: override };
    });
  }

  _reminders(child) {
    const a = this._attrs(child, "weekplan_tasks");
    return a && Array.isArray(a.reminders) ? a.reminders : [];
  }

  _activities(child, iso) {
    const a = this._attrs(child, "monthly_plan");
    const upcoming = a && Array.isArray(a.upcoming) ? a.upcoming : [];
    const out = [];
    for (const day of upcoming) {
      if (day.date !== iso) continue;
      for (const entry of day.entries || []) {
        const text = [...(entry.activities || []), ...(entry.extra || [])].filter(Boolean).join(", ");
        if (text) out.push({ kind: entry.kind || "", text });
      }
    }
    return out;
  }

  _eventsForDay(child, iso) {
    const events = this._calendarEvents(child);
    return events.filter((e) => e.startDay <= iso && iso < e.endDay);
  }

  _calendarEvents(child) {
    if (!this._config.show_calendar) return [];
    const entry = this._calendarCache.get(child.entities.school_calendar);
    return entry && entry.events ? entry.events : [];
  }

  _ensureCalendar(child, fromIso) {
    const entityId = child.entities.school_calendar;
    if (!entityId || !this._config.show_calendar || typeof this._hass.callApi !== "function") return;
    const cached = this._calendarCache.get(entityId);
    const now = Date.now();
    if (cached && (cached.pending || (now - cached.fetchedAt < FIC_CALENDAR_TTL_MS && cached.from === fromIso))) return;
    const entry = cached || { events: [] };
    entry.pending = true;
    entry.from = fromIso;
    entry.fetchedAt = now;
    this._calendarCache.set(entityId, entry);
    const start = `${fromIso}T00:00:00`;
    const end = `${ficAddDays(fromIso, 45)}T00:00:00`;
    const path = `calendars/${entityId}?start=${encodeURIComponent(start)}&end=${encodeURIComponent(end)}`;
    Promise.resolve()
      .then(() => this._hass.callApi("GET", path))
      .then((raw) => {
        entry.events = (Array.isArray(raw) ? raw : []).map((e) => this._normalizeEvent(e)).filter(Boolean);
      })
      .catch(() => {})
      .then(() => {
        entry.pending = false;
        entry.fetchedAt = Date.now();
        this._render();
      });
  }

  _normalizeEvent(e) {
    if (!e || !e.start) return null;
    const allDay = !!e.start.date;
    const startRaw = e.start.date || e.start.dateTime;
    const endRaw = (e.end && (e.end.date || e.end.dateTime)) || startRaw;
    if (!startRaw) return null;
    let startDay;
    let endDay;
    let time = "";
    if (allDay) {
      startDay = String(startRaw).slice(0, 10);
      endDay = String(endRaw).slice(0, 10);
      if (endDay <= startDay) endDay = ficAddDays(startDay, 1);
    } else {
      const s = new Date(startRaw);
      const en = new Date(endRaw);
      startDay = ficIso(s);
      endDay = ficIso(en);
      time = `${ficPad(s.getHours())}:${ficPad(s.getMinutes())}`;
      if (endDay <= startDay || (en.getHours() === 0 && en.getMinutes() === 0)) {
        endDay = ficAddDays(startDay, 1);
      } else {
        endDay = ficAddDays(endDay, 1);
      }
    }
    const summary = String(e.summary || "").trim();
    return {
      summary,
      startDay,
      endDay,
      time,
      location: e.location || "",
      isTrip: FIC_TRIP_PATTERN.test(summary),
    };
  }

  /* ---------- model ---------- */

  _buildModel() {
    const hass = this._hass;
    const cfg = this._config;
    const children = this._discoverChildren();
    children.forEach((c) => {
      c._days = this._timetableDays(c);
    });
    const now = new Date();
    const today = ficIso(now);
    let focus = today;
    const beforeSwitch = now.getHours() < cfg.focus_switch_hour;
    if (!(beforeSwitch && this._isSchoolDay(today, children))) {
      focus = ficAddDays(today, 1);
      for (let i = 0; i < 30 && !this._isSchoolDay(focus, children); i += 1) focus = ficAddDays(focus, 1);
    }
    const ahead = [];
    let cursor = focus;
    for (let i = 0; i < 60 && ahead.length < cfg.days_ahead; i += 1) {
      cursor = ficAddDays(cursor, 1);
      if (this._isSchoolDay(cursor, children)) ahead.push(cursor);
    }
    const lastShown = ahead.length ? ahead[ahead.length - 1] : focus;

    let updated = 0;
    for (const child of children) {
      for (const id of Object.values(child.entities)) {
        const st = hass.states[id];
        const t = st && st.last_updated ? Date.parse(st.last_updated) : NaN;
        if (Number.isFinite(t) && t > updated) updated = t;
      }
      if (cfg.show_calendar) this._ensureCalendar(child, today);
    }

    const rows = children.map((child) => {
      const homework = this._homeworkItems(child);
      const reminders = this._reminders(child);
      const dayModel = (iso) => ({
        iso,
        homework: homework.filter((h) => h.dato === iso),
        reminders: reminders.filter((r) => r.dato === iso),
        events: this._eventsForDay(child, iso),
      });
      const focusModel = dayModel(focus);
      const lessons = (child._days.get(focus) || []).filter((l) => !l.hidden && l.start);
      const hasTimetable = child._days.size > 0;
      const starts = lessons.map((l) => l.start).sort();
      const ends = lessons.map((l) => l.end).filter(Boolean).sort();
      focusModel.hours = starts.length ? (ends.length ? `${starts[0]} til ${ends[ends.length - 1]}` : `fra ${starts[0]}`) : "";
      focusModel.noLessons = hasTimetable && !lessons.length;
      focusModel.warnings = lessons
        .filter((l) => l.has_substitute || l.teacher_absent)
        .map((l) => ({ subject: l.subject || "", absent: !!l.teacher_absent && !l.has_substitute }));
      focusModel.activities = cfg.show_monthly_plan ? this._activities(child, focus) : [];
      const later = this._calendarEvents(child)
        .filter((e) => e.startDay > lastShown && e.startDay <= ficAddDays(today, 30))
        .sort((a, b) => a.startDay.localeCompare(b.startDay))[0];
      const msgState = child.entities.messages && hass.states[child.entities.messages];
      const attrs = this._attrs(child, "messages");
      const convs = attrs && Array.isArray(attrs.conversations) ? attrs.conversations : [];
      const unread = msgState ? parseInt(msgState.state, 10) : NaN;
      const firstUnread = convs.find((c) => c.is_unread);
      const pdfs = (this._attrs(child, "monthly_plan") || {}).pdfs || [];
      return {
        child,
        focus: focusModel,
        ahead: ahead.map(dayModel),
        later,
        unread: Number.isFinite(unread) ? unread : 0,
        firstUnread,
        pdfs: Array.isArray(pdfs) ? pdfs : [],
      };
    });
    return { rows, focus, today, updated };
  }

  /* ---------- rendering ---------- */

  _render() {
    if (!this._config || !this._hass) {
      if (this._config && !this.shadowRoot.querySelector("ha-card")) this.shadowRoot.innerHTML = this._shell("");
      return;
    }
    const model = this._buildModel();
    this._model = model;
    const cfg = this._config;
    const children = model.rows;
    const rel = model.focus === model.today ? "I dag" : model.focus === ficAddDays(model.today, 1) ? "I morgen" : "Næste skoledag";
    const when = `${rel}, ${ficLongDate(model.focus).toLowerCase()}`;
    let updatedHtml = "";
    if (model.updated) {
      const d = new Date(model.updated);
      updatedHtml = `<p class="updated">Opdateret ${ficPad(d.getHours())}:${ficPad(d.getMinutes())}</p>`;
    }
    const heading = cfg.title
      ? `<div><h2>${ficEscape(cfg.title)}</h2><p class="sub">${ficEscape(when)}</p></div>`
      : `<h2>${ficEscape(when)}</h2>`;
    const header = `<header class="top">${heading}${updatedHtml}</header>`;
    let body;
    if (!children.length) {
      body = `<p class="empty">Ingen børn fundet. Tjek at ForældreIntra-integrationen er sat op og at sensorerne er aktive.</p>`;
    } else {
      const colheads = cfg.days_ahead > 0
        ? `<div class="colheads" aria-hidden="true"><span></span><span></span><span>Kommende dage</span></div>`
        : "";
      body = colheads + children.map((row) => this._renderRow(row, model)).join("");
    }
    this.shadowRoot.innerHTML = this._shell(header + `<div class="ledger">${body}</div>` + this._renderFooter(children));
    this._applyWidthClass();
  }

  _line(kind, label, html, sm) {
    return `<li class="line ${kind}${sm ? " sm" : ""}"><span class="lead">${ficIcon(kind)}</span><span class="txt"><span class="sr">${ficEscape(label)}: </span>${html}</span></li>`;
  }

  _eventLine(ev, sm) {
    const time = !sm && ev.time ? ` <span class="muted">kl. ${ficEscape(ev.time)}</span>` : "";
    return this._line(ev.isTrip ? "trip" : "event", ev.isTrip ? "Tur" : "Begivenhed", ficEscape(ev.summary) + time, sm);
  }

  _renderRow(row, model) {
    const { child, focus } = row;
    const cfg = this._config;
    const lines = [];
    for (const ev of focus.events) lines.push(this._eventLine(ev, false));
    for (const w of focus.warnings) {
      const label = w.absent ? "Lærer fraværende" : "Vikar";
      lines.push(this._line("warn", label, `${label}: ${ficEscape(w.subject)}`, false));
    }
    for (const h of focus.homework) lines.push(this._renderHomework(h, false));
    for (const r of focus.reminders) lines.push(this._line("husk", "Husk", ficEscape(r.tekst), false));
    for (const a of focus.activities) {
      const kind = a.kind || "Aktivitet";
      lines.push(this._line("activity", kind, `<span class="kind">${ficEscape(kind)}</span> ${ficEscape(a.text)}`, false));
    }
    const today = lines.length
      ? `<ul class="list">${lines.join("")}</ul>`
      : `<p class="muted nothing">Ingen lektier eller aftaler</p>`;

    const hours = focus.hours
      ? `<span class="hours">${ficEscape(focus.hours)}</span>`
      : focus.noLessons
        ? `<span class="hours muted">Ingen undervisning</span>`
        : "";
    const klasse = this._classLabel(child);
    const meta = klasse || hours ? `<p class="meta">${klasse}${hours}</p>` : "";

    let ahead = "";
    if (cfg.days_ahead > 0) {
      const days = row.ahead.map((day) => this._renderAheadDay(day)).join("");
      const later = row.later
        ? `<p class="later">Senere: <span class="ink">${ficEscape(row.later.summary)}</span> (${ficEscape(ficShortMonthDate(row.later.startDay))})</p>`
        : "";
      ahead = `
        <div class="ahead">
          <p class="colhead">Kommende dage</p>
          ${days ? `<dl class="days">${days}</dl>` : `<p class="muted small">Ingen flere skoledage</p>`}
          ${later}
        </div>`;
    }

    return `
      <section class="child c${child.index % FIC_ACCENT_COUNT}" aria-label="${ficEscape(child.firstName)}">
        <div class="who">
          <span class="initial" aria-hidden="true">${ficEscape(child.firstName.slice(0, 1))}</span>
          <div class="who-text">
            <h3>${ficEscape(child.firstName)}</h3>
            ${meta}
          </div>
        </div>
        <div class="today">${today}</div>
        ${ahead}
      </section>`;
  }

  _classLabel(child) {
    const hw = this._attrs(child, "homework");
    const wp = this._attrs(child, "weekplan");
    const cls = (hw && hw.klasse) || (wp && wp.class_or_group) || "";
    return cls ? `<span class="class">${ficEscape(cls)}</span>` : "";
  }

  _renderHomework(h, compact) {
    const done = !!h.completed;
    const id = String(h.homework_id || "");
    const pending = this._pending.has(id);
    const failed = this._failed.has(id);
    const subject = h.fag || "Lektie";
    const links = (h.links || []).filter((l) => l && l.url);
    const linkHtml = !compact && links.length
      ? `<span class="links">${links.map((l) => `<a href="${ficEscape(l.url)}" target="_blank" rel="noopener noreferrer">${ficEscape(l.tekst || "Link")}</a>`).join("")}</span>`
      : "";
    const action = done ? `Markér ${subject} som ikke lavet` : `Markér ${subject} som lavet`;
    const state = [done ? "done" : "", pending ? "pending" : "", failed ? "failed" : ""].filter(Boolean).join(" ");
    return `
      <li class="line hw${compact ? " sm" : ""}${state ? ` ${state}` : ""}">
        <span class="lead"><button class="check" type="button" role="checkbox" aria-checked="${done}" aria-label="${ficEscape(action)}" title="${failed ? "Kunne ikke gemme. Prøv igen." : ficEscape(action)}"${pending ? ` aria-busy="true" disabled` : ""} data-hw="${ficEscape(id)}" data-done="${done}">${ficIcon("check")}</button></span>
        <span class="txt"><span class="subject">${ficEscape(subject)}</span> ${ficEscape(h.tekst || "")}${linkHtml}</span>
      </li>`;
  }

  _renderAheadDay(day) {
    const entries = [];
    for (const ev of day.events) entries.push(this._eventLine(ev, true));
    for (const r of day.reminders) entries.push(this._line("husk", "Husk", ficEscape(r.tekst), true));
    for (const h of day.homework) entries.push(this._renderHomework(h, true));
    const shown = entries.slice(0, FIC_MAX_ITEMS_PER_DAY).join("");
    const more = entries.length > FIC_MAX_ITEMS_PER_DAY ? `<p class="more">og ${entries.length - FIC_MAX_ITEMS_PER_DAY} mere</p>` : "";
    return `
      <div class="day${shown ? "" : " quiet"}">
        <dt>${ficEscape(ficShortDay(day.iso))}</dt>
        <dd>${shown ? `<ul class="list">${shown}</ul>` : `<span class="muted">Ingen lektier</span>`}${more}</dd>
      </div>`;
  }

  _renderFooter(rows) {
    const cfg = this._config;
    const parts = [];
    if (cfg.show_messages && this._hass && this._hass.user && this._hass.user.is_admin) {
      const total = rows.reduce((s, r) => s + r.unread, 0);
      const withMsg = rows.filter((r) => r.firstUnread);
      if (total > 0) {
        const items = withMsg
          .map((r) => `<li class="msg c${r.child.index % FIC_ACCENT_COUNT}"><span class="initial sm" aria-hidden="true">${ficEscape(r.child.firstName.slice(0, 1))}</span><span class="txt"><span class="sr">${ficEscape(r.child.firstName)}: </span>${ficEscape(r.firstUnread.subject || "")}</span></li>`)
          .join("");
        parts.push(`<div class="foot-block"><h3 class="foot-head">${total} ${total === 1 ? "ulæst besked" : "ulæste beskeder"}</h3><ul class="list">${items}</ul></div>`);
      } else if (rows.some((r) => r.child.entities.messages)) {
        parts.push(`<div class="foot-block"><p class="muted">Ingen ulæste beskeder</p></div>`);
      }
    }
    if (cfg.show_monthly_plan) {
      const seen = new Set();
      const links = [];
      for (const r of rows) {
        for (const pdf of r.pdfs) {
          if (!pdf || !pdf.pdf_path || seen.has(pdf.pdf_path)) continue;
          seen.add(pdf.pdf_path);
          const title = pdf.title || pdf.kind || "Månedsplan";
          const who = rows.length > 1 ? ` <span class="muted">(${ficEscape(r.child.firstName)})</span>` : "";
          const href = this._signedHref(pdf.pdf_path);
          const attrs = href ? `href="${ficEscape(href)}" data-signed="true"` : `href="${ficEscape(this._url(pdf.pdf_path))}"`;
          links.push(`<li><a class="pdf" ${attrs} target="_blank" rel="noopener" data-pdf="${ficEscape(pdf.pdf_path)}">${ficIcon("pdf")}<span>${ficEscape(title)}${who}</span></a></li>`);
        }
      }
      if (links.length) parts.push(`<div class="foot-block"><h3 class="foot-head">Månedsplaner</h3><ul class="pdfs">${links.join("")}</ul></div>`);
    }
    return parts.length ? `<footer class="foot">${parts.join("")}</footer>` : "";
  }

  _shell(inner) {
    return `<style>${FIC_STYLE}</style><ha-card class="${this._config && this._config.compact ? "compact" : ""}">${inner}</ha-card>`;
  }

  /* ---------- actions ---------- */

  _onClick(ev) {
    const target = ev.target instanceof Element ? ev.target : null;
    if (!target) return;
    const check = target.closest("button.check");
    if (check && this._hass) {
      const id = check.dataset.hw;
      const done = check.dataset.done === "true";
      if (this._pending.has(id)) return;
      this._optimistic.set(id, !done);
      this._pending.add(id);
      this._failed.delete(id);
      this._render();
      Promise.resolve(this._hass.callService("foraeldreintra", done ? "mark_homework_undone" : "mark_homework_done", { homework_id: id }))
        .catch(() => {
          this._optimistic.delete(id);
          this._failed.add(id);
          setTimeout(() => {
            this._failed.delete(id);
            this._render();
          }, 5000);
        })
        .finally(() => {
          this._pending.delete(id);
          this._render();
        });
      return;
    }
    const pdf = target.closest("a.pdf");
    // A signed link opens by itself. Not signed yet (first render, or HA was
    // slow): sign now and open, so the tap is never lost.
    if (pdf && pdf.dataset.signed !== "true" && this._canSign()) {
      ev.preventDefault();
      this._sign(pdf.dataset.pdf).then((url) => {
        if (url) window.open(url, "_blank", "noopener");
      });
    }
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
    if (age > FIC_SIGN_REFRESH_MS && Date.now() - failedAt > FIC_SIGN_RETRY_MS) this._sign(path);
    return age < FIC_SIGN_SECONDS * 1000 - 60000 ? hit.url : null;
  }

  /** Sign one path; concurrent calls for the same path share one request. */
  _sign(path) {
    const running = this._signing.get(path);
    if (running) return running;
    const promise = Promise.resolve(this._hass.callWS({ type: "auth/sign_path", path, expires: FIC_SIGN_SECONDS }))
      .then((res) => {
        if (!res || typeof res.path !== "string") throw new Error("no signed path");
        const url = this._url(res.path);
        this._signed.set(path, { url, at: Date.now() });
        this._signFailedAt.delete(path);
        this._render();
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

const FIC_STYLE = `
  /* Hallmark · shape: app screen · genre: editorial · theme: brand (Home Assistant theme variables) · redesign: full
   * paper: the HA card background · accent: one per child, on its initial and its checkboxes only · display: HA body face · body: HA body face
   * nav: kept (the HA dashboard) · signature: the family ledger, one row per child with tomorrow beside the days ahead · states: default, hover, focus, active, pending, failed, done, empty
   * axes: ha/ha/per-child · posture: ledger · contrast: pass · v2.0.0 */
  /* Hallmark · pre-emit critique: P4 H4 E4 S4 R5 V3 · weakest: V, a dashboard card has little room for a voice; the ledger rows and the initials carry it */
  /* Hallmark · note · :host is this card's :root (shadow DOM); html and body belong to the Home Assistant document */
  :host {
    --fic-ink: var(--primary-text-color, #1d2125);
    --fic-muted: var(--secondary-text-color, #5b626b);
    --fic-rule: var(--divider-color, #e2e4e7);
    --fic-paper: var(--ha-card-background, var(--card-background-color, #fcfcfb));
    --fic-paper-2: color-mix(in srgb, var(--fic-ink) 6%, var(--fic-paper));
    --fic-focus: var(--primary-color, #2d6a8f);
    --fic-link: var(--primary-color, #2d6a8f);
    --fic-warn: var(--warning-color, #a86500);
    --fic-error: var(--error-color, #b3261e);
    --fic-on-accent: #fbfbf9;
    --fic-accent-0: #2d6a8f;
    --fic-accent-1: #a5562a;
    --fic-accent-2: #2e7458;
    --fic-accent-3: #7a4a8c;
    --fic-accent-4: #a33f57;
    --fic-accent-5: #63682a;
    --fic-font: var(--ha-font-family-body, var(--paper-font-body1_-_font-family, system-ui, sans-serif));
    --fic-text-xs: 12.5px;
    --fic-text-sm: 13.5px;
    --fic-text: 15px;
    --fic-text-md: 17px;
    --fic-text-lg: 21px;
    --fic-radius: 8px;
    --fic-dur: 120ms;
    display: block;
  }
  ha-card {
    display: block; box-sizing: border-box; padding: 20px 24px 16px;
    color: var(--fic-ink); background: var(--fic-paper);
    font-family: var(--fic-font); font-size: var(--fic-text); line-height: 1.45;
  }
  .c0 { --accent: var(--fic-accent-0); } .c1 { --accent: var(--fic-accent-1); } .c2 { --accent: var(--fic-accent-2); }
  .c3 { --accent: var(--fic-accent-3); } .c4 { --accent: var(--fic-accent-4); } .c5 { --accent: var(--fic-accent-5); }
  h2, h3, p, ul, dl, dd { margin: 0; padding: 0; }
  ul { list-style: none; }
  .sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }
  .muted { color: var(--fic-muted); }

  .top { display: flex; justify-content: space-between; align-items: baseline; gap: 4px 16px; flex-wrap: wrap; padding-bottom: 16px; }
  h2 { font-size: var(--fic-text-lg); font-weight: 500; line-height: 1.2; text-wrap: balance; overflow-wrap: break-word; min-width: 0; }
  .sub { color: var(--fic-muted); font-size: var(--fic-text-sm); margin-top: 4px; }
  .updated { color: var(--fic-muted); font-size: var(--fic-text-xs); font-variant-numeric: tabular-nums; white-space: nowrap; }

  .ledger { border-top: 1px solid var(--fic-rule); }
  .colheads { display: none; }
  .child { display: grid; gap: 12px 24px; padding: 16px 0; border-bottom: 1px solid var(--fic-rule); }
  .wide .colheads, .wide .child { grid-template-columns: minmax(8rem, 10rem) minmax(0, 1.15fr) minmax(0, 1fr); }
  .wide .colheads { display: grid; gap: 0 24px; padding-top: 12px; color: var(--fic-muted); font-size: var(--fic-text-xs); }
  .wide .ahead .colhead { display: none; }
  .wide .colheads + .child { padding-top: 8px; }

  .who { display: flex; align-items: flex-start; gap: 12px; min-width: 0; }
  .initial {
    flex: none; display: inline-grid; place-items: center; width: 32px; height: 32px; border-radius: var(--fic-radius);
    background: var(--accent); color: var(--fic-on-accent); font-weight: 600; font-size: var(--fic-text);
  }
  .initial.sm { width: 22px; height: 22px; border-radius: 6px; font-size: var(--fic-text-xs); }
  .who-text { min-width: 0; }
  h3 { font-size: var(--fic-text-md); font-weight: 600; line-height: 1.2; }
  .meta { display: flex; flex-wrap: wrap; gap: 0 8px; margin-top: 4px; color: var(--fic-muted); font-size: var(--fic-text-sm); font-variant-numeric: tabular-nums; }
  .wide .meta { flex-direction: column; }
  .hours { color: var(--fic-ink); }
  .hours.muted { color: var(--fic-muted); }

  .list { display: flex; flex-direction: column; gap: 8px; }
  .line { display: grid; grid-template-columns: 22px minmax(0, 1fr); gap: 12px; align-items: start; }
  .line .lead { display: inline-grid; place-items: center; height: 22px; color: var(--fic-muted); }
  .line .icon { width: 17px; height: 17px; }
  .line.warn .lead, .line.warn .txt { color: var(--fic-warn); }
  .txt { min-width: 0; overflow-wrap: anywhere; padding-top: 1px; }
  .subject, .kind { font-weight: 600; }
  .nothing { padding-top: 1px; }
  .links { display: flex; flex-wrap: wrap; gap: 0 12px; margin-top: 2px; font-size: var(--fic-text-sm); }
  .links a { color: var(--fic-link); text-underline-offset: 2px; }
  .links a:hover { text-decoration-thickness: 2px; }
  .links a:focus-visible { outline: 2px solid var(--fic-focus); outline-offset: 2px; border-radius: 2px; }

  .check {
    width: 22px; height: 22px; padding: 0; margin: 0; cursor: pointer; position: relative;
    display: inline-grid; place-items: center; box-sizing: border-box;
    border: 2px solid color-mix(in srgb, var(--accent) 72%, var(--fic-ink)); border-radius: 6px;
    background: transparent; color: transparent;
    transition: background-color var(--fic-dur) ease-out, transform var(--fic-dur) ease-out;
  }
  .check::after { content: ""; position: absolute; inset: -11px; }
  .check .icon { width: 15px; height: 15px; stroke-width: 3; }
  .check:hover { background: color-mix(in srgb, var(--accent) 14%, transparent); }
  .check:active { transform: scale(0.92); }
  .check:focus-visible { outline: 2px solid var(--fic-focus); outline-offset: 2px; }
  .check:disabled { cursor: progress; opacity: 0.6; }
  .hw.done .check { background: var(--accent); border-color: var(--accent); color: var(--fic-on-accent); }
  .hw.done .txt { color: var(--fic-muted); text-decoration: line-through; text-decoration-color: color-mix(in srgb, var(--fic-muted) 60%, transparent); }
  .hw.failed .check { border-color: var(--fic-error); }
  .hw.failed .txt::after { content: "Kunne ikke gemme"; display: block; color: var(--fic-error); font-size: var(--fic-text-xs); }

  .colhead { color: var(--fic-muted); font-size: var(--fic-text-xs); margin-bottom: 8px; }
  .narrow .ahead { padding-top: 12px; border-top: 1px solid var(--fic-rule); }
  .days { display: flex; flex-direction: column; gap: 8px; }
  .day { display: grid; grid-template-columns: 3.75rem minmax(0, 1fr); gap: 8px; font-size: var(--fic-text-sm); }
  .day dt { font-weight: 600; padding-top: 2px; white-space: nowrap; font-variant-numeric: tabular-nums; }
  .day.quiet dt { color: var(--fic-muted); font-weight: 500; }
  .day dd .muted { display: inline-block; padding-top: 2px; }
  .line.sm { grid-template-columns: 20px minmax(0, 1fr); gap: 8px; }
  .line.sm .lead { height: 20px; }
  .line.sm .icon { width: 15px; height: 15px; }
  .line.sm .check { width: 18px; height: 18px; border-radius: 5px; }
  .line.sm .check .icon { width: 12px; height: 12px; }
  .line.sm .check::after { inset: -13px; }
  .line.sm .txt { padding-top: 0; }
  .more { color: var(--fic-muted); font-size: var(--fic-text-xs); margin: 4px 0 0 28px; }
  .later { margin-top: 12px; color: var(--fic-muted); font-size: var(--fic-text-sm); }
  .later .ink { color: var(--fic-ink); }

  .foot { display: grid; gap: 16px 24px; padding-top: 16px; }
  .wide .foot { grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); }
  .foot-head { font-size: var(--fic-text-sm); font-weight: 600; margin-bottom: 8px; }
  .msg { display: grid; grid-template-columns: 22px minmax(0, 1fr); gap: 12px; align-items: start; font-size: var(--fic-text-sm); }
  .msg .txt { padding-top: 2px; }
  .pdfs { display: flex; flex-wrap: wrap; gap: 8px; }
  .pdf {
    display: inline-flex; align-items: center; gap: 8px; min-height: 36px; padding: 0 12px; cursor: pointer;
    border: 1px solid var(--fic-rule); border-radius: var(--fic-radius); background: transparent;
    color: var(--fic-ink); font: inherit; font-size: var(--fic-text-sm); text-decoration: none;
    transition: background-color var(--fic-dur) ease-out, transform var(--fic-dur) ease-out;
  }
  .pdf .icon { width: 16px; height: 16px; color: var(--fic-muted); }
  .pdf:hover { background: var(--fic-paper-2); }
  .pdf:active { transform: translateY(1px); }
  .pdf:focus-visible { outline: 2px solid var(--fic-focus); outline-offset: 2px; }
  .pdf:disabled { opacity: 0.5; cursor: default; }
  .empty { padding: 24px 0; color: var(--fic-muted); }

  .compact { padding: 12px 16px 8px; }
  .compact .top { padding-bottom: 8px; }
  .compact .child { padding: 8px 0; gap: 8px 20px; }
  .compact .list { gap: 4px; }
  .compact .days { gap: 4px; }
  .compact .foot { padding-top: 8px; }
  @media (prefers-reduced-motion: reduce) {
    .check, .pdf { transition: none; }
    .check:active, .pdf:active { transform: none; }
  }
`;

if (!customElements.get("foraeldreintra-family-card")) {
  customElements.define("foraeldreintra-family-card", ForaeldreIntraFamilyCard);
}

window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === "foraeldreintra-family-card")) window.customCards.push({
  type: "foraeldreintra-family-card",
  name: "ForældreIntra familie",
  description: `En rolig skoleuge for hele familien: lektier, aftaler og beskeder. (v${FORAELDREINTRA_FAMILY_CARD_VERSION})`,
  preview: true,
});
