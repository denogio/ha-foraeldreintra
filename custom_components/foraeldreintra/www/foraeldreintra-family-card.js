const FORAELDREINTRA_FAMILY_CARD_VERSION = "1.0.0";

const FIC_WEEKDAYS = ["Søndag", "Mandag", "Tirsdag", "Onsdag", "Torsdag", "Fredag", "Lørdag"];
const FIC_WEEKDAYS_SHORT = ["Søn", "Man", "Tir", "Ons", "Tor", "Fre", "Lør"];
const FIC_MONTHS = [
  "januar", "februar", "marts", "april", "maj", "juni",
  "juli", "august", "september", "oktober", "november", "december",
];
const FIC_ACCENTS = ["#3d7ea6", "#c0763a", "#4f9a7a", "#9a5fa8", "#c25a6e", "#8a8f3c"];
const FIC_CALENDAR_TTL_MS = 10 * 60 * 1000;
const FIC_MAX_ITEMS_PER_DAY = 3;
const FIC_TRIP_PATTERN = /\b(tur|udflugt|ekskursion|lejrskole|svømmetur)\b|tur til|\btur\b/i;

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
    this._resizeObserver = null;
    this._model = null;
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
      show_messages: c.show_messages !== false,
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
      if (entry.translation_key && !child.entities[entry.translation_key] && hass.states[entityId]) {
        child.entities[entry.translation_key] = entityId;
      }
    }
    const wanted = ["homework", "timetable", "weekplan_tasks", "messages", "monthly_plan", "school_calendar"];
    const children = [...byDevice.values()].filter((c) => wanted.some((k) => c.entities[k]));
    children.forEach((c, i) => {
      c.index = i;
      c.accent = FIC_ACCENTS[i % FIC_ACCENTS.length];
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
      focusModel.hours = starts.length ? `${starts[0]}–${ends.length ? ends[ends.length - 1] : ""}` : "";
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
    const pastNoon = model.focus === model.today ? "I dag" : model.focus === ficAddDays(model.today, 1) ? "I morgen" : "Næste skoledag";
    const eyebrow = cfg.title || pastNoon;
    let updatedHtml = "";
    if (model.updated) {
      const d = new Date(model.updated);
      updatedHtml = `<div class="updated">Opdateret ${ficPad(d.getHours())}:${ficPad(d.getMinutes())}</div>`;
    }
    const header = `
      <header>
        <div>
          <div class="eyebrow">${ficEscape(eyebrow)}</div>
          <h1>${ficEscape(ficLongDate(model.focus))}</h1>
        </div>
        ${updatedHtml}
      </header>`;
    let body;
    if (!children.length) {
      body = `<div class="empty">Ingen børn fundet. Tjek at ForældreIntra-integrationen er sat op og at sensorerne er aktive.</div>`;
    } else {
      body = children.map((row) => this._renderRow(row, model)).join("");
    }
    this.shadowRoot.innerHTML = this._shell(header + `<div class="rows">${body}</div>` + this._renderFooter(children));
    this._applyWidthClass();
  }

  _renderRow(row, model) {
    const { child, focus } = row;
    const cfg = this._config;
    const items = [];

    for (const ev of focus.events) {
      items.push(`<div class="line"><span class="pill ${ev.isTrip ? "trip" : "event"}">${ev.isTrip ? "TUR" : "BEGIVENHED"}</span><span class="txt">${ficEscape(ev.summary)}${ev.time ? ` <span class="muted">kl. ${ficEscape(ev.time)}</span>` : ""}</span></div>`);
    }
    for (const w of focus.warnings) {
      const label = w.absent ? "Lærer fraværende" : "Vikar";
      items.push(`<div class="line"><span class="pill warn">${label}</span><span class="txt">${ficEscape(w.subject)}</span></div>`);
    }
    const homework = focus.homework.map((h) => this._renderHomework(h, false)).join("");
    const reminders = focus.reminders.map((r) => `<div class="line"><span class="pill husk">HUSK</span><span class="txt">${ficEscape(r.tekst)}</span></div>`).join("");
    const activities = focus.activities.map((a) => `<div class="line"><span class="pill act">${ficEscape(a.kind || "Aktivitet")}</span><span class="txt">${ficEscape(a.text)}</span></div>`).join("");
    const nothing = !items.length && !homework && !reminders && !activities;

    const hours = focus.hours
      ? `<span class="hours">${ficEscape(focus.hours)}</span>`
      : focus.noLessons
        ? `<span class="hours muted">Ingen undervisning</span>`
        : "";

    const aheadHtml = row.ahead.map((day) => this._renderAheadDay(day)).join("");
    let later = "";
    if (row.later) {
      later = `<div class="later">Senere: <strong>${ficEscape(row.later.summary)}</strong> · ${ficEscape(ficShortMonthDate(row.later.startDay))}</div>`;
    }
    const aheadSection = cfg.days_ahead > 0
      ? `<section class="ahead"><h3>Kommende dage</h3>${aheadHtml || `<div class="muted small">Ingen flere skoledage</div>`}${later}</section>`
      : "";

    return `
      <article class="child" style="--accent:${child.accent}">
        <section class="focus">
          <div class="child-head">
            <span class="dot"></span>
            <span class="child-name">${ficEscape(child.firstName)}</span>
            ${this._classLabel(child)}
            ${hours}
          </div>
          ${items.join("")}${homework}${reminders}${activities}
          ${nothing ? `<div class="muted nothing">Ingen lektier eller aftaler</div>` : ""}
        </section>
        ${aheadSection}
      </article>`;
  }

  _classLabel(child) {
    const hw = this._attrs(child, "homework");
    const wp = this._attrs(child, "weekplan");
    const cls = (hw && hw.klasse) || (wp && wp.class_or_group) || "";
    return cls ? `<span class="class">${ficEscape(cls)}</span>` : "";
  }

  _renderHomework(h, compact) {
    const done = !!h.completed;
    const links = (h.links || []).filter((l) => l && l.url);
    const linkHtml = !compact && links.length
      ? `<span class="links">${links.map((l) => `<a href="${ficEscape(l.url)}" target="_blank" rel="noopener noreferrer">${ficEscape(l.tekst || "Link")}</a>`).join("")}</span>`
      : "";
    return `
      <div class="line hw ${done ? "done" : ""}">
        <button class="check" type="button" role="checkbox" aria-checked="${done}" data-hw="${ficEscape(h.homework_id)}" data-done="${done}" title="${done ? "Markér som ikke lavet" : "Markér som lavet"}"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3.5 8.5l3 3 6-7" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg></button>
        <span class="txt"><strong>${ficEscape(h.fag || "Lektie")}</strong> ${ficEscape(h.tekst || "")}${linkHtml}</span>
      </div>`;
  }

  _renderAheadDay(day) {
    const entries = [];
    for (const ev of day.events) {
      entries.push(`<div class="line sm"><span class="pill ${ev.isTrip ? "trip" : "event"}">${ev.isTrip ? "TUR" : "BEGIVENHED"}</span><span class="txt">${ficEscape(ev.summary)}</span></div>`);
    }
    for (const r of day.reminders) {
      entries.push(`<div class="line sm"><span class="pill husk">HUSK</span><span class="txt">${ficEscape(r.tekst)}</span></div>`);
    }
    for (const h of day.homework) entries.push(this._renderHomework(h, true).replace('class="line hw', 'class="line sm hw'));
    const shown = entries.slice(0, FIC_MAX_ITEMS_PER_DAY).join("");
    const more = entries.length > FIC_MAX_ITEMS_PER_DAY ? `<div class="more">+${entries.length - FIC_MAX_ITEMS_PER_DAY} mere</div>` : "";
    return `
      <div class="day">
        <div class="day-label">${ficEscape(ficShortDay(day.iso))}</div>
        <div class="day-items">${shown || `<span class="muted small">Ingen lektier</span>`}${more}</div>
      </div>`;
  }

  _renderFooter(rows) {
    const cfg = this._config;
    const parts = [];
    if (cfg.show_messages) {
      const total = rows.reduce((s, r) => s + r.unread, 0);
      const withMsg = rows.filter((r) => r.firstUnread);
      if (total > 0) {
        const chips = withMsg
          .map((r) => `<span class="chip" style="--accent:${r.child.accent}"><span class="dot"></span><span class="chip-name">${ficEscape(r.child.firstName)}</span> ${ficEscape(r.firstUnread.subject || "")}</span>`)
          .join("");
        parts.push(`<div class="foot-group"><span class="mail">✉ ${total} ${total === 1 ? "ulæst" : "ulæste"}</span>${chips}</div>`);
      } else if (rows.some((r) => r.child.entities.messages)) {
        parts.push(`<div class="foot-group muted">✉ Ingen ulæste beskeder</div>`);
      }
    }
    if (cfg.show_monthly_plan) {
      const seen = new Set();
      const links = [];
      for (const r of rows) {
        for (const pdf of r.pdfs) {
          if (!pdf || !pdf.pdf_path || seen.has(pdf.pdf_path)) continue;
          seen.add(pdf.pdf_path);
          const label = rows.length > 1 ? `${pdf.title || pdf.kind || "Månedsplan"} · ${r.child.firstName}` : pdf.title || pdf.kind || "Månedsplan";
          links.push(`<button type="button" class="pdf" data-pdf="${ficEscape(pdf.pdf_path)}" style="--accent:${r.child.accent}">📄 ${ficEscape(label)}</button>`);
        }
      }
      if (links.length) parts.push(`<div class="foot-group">${links.join("")}</div>`);
    }
    return parts.length ? `<footer>${parts.join("")}</footer>` : "";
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
      this._optimistic.set(id, !done);
      this._render();
      Promise.resolve(this._hass.callService("foraeldreintra", done ? "mark_homework_undone" : "mark_homework_done", { homework_id: id }))
        .catch(() => {
          this._optimistic.delete(id);
          this._render();
        });
      return;
    }
    const pdf = target.closest("button.pdf");
    if (pdf && this._hass) this._openPdf(pdf.dataset.pdf);
  }

  async _openPdf(path) {
    const hass = this._hass;
    const url = typeof hass.hassUrl === "function" ? hass.hassUrl(path) : path;
    if (typeof hass.fetchWithAuth !== "function") {
      window.open(url, "_blank", "noopener");
      return;
    }
    const win = window.open("", "_blank");
    try {
      const response = await hass.fetchWithAuth(url);
      if (!response.ok) throw new Error(String(response.status));
      const blob = await response.blob();
      const blobUrl = URL.createObjectURL(blob);
      if (win) win.location.href = blobUrl;
      else window.open(blobUrl, "_blank");
      setTimeout(() => URL.revokeObjectURL(blobUrl), 60000);
    } catch (_err) {
      if (win) win.close();
    }
  }
}

const FIC_STYLE = `
  :host { display: block; }
  ha-card {
    --fic-text: var(--primary-text-color, #212121);
    --fic-muted: var(--secondary-text-color, #5f6368);
    --fic-line: var(--divider-color, #e0e0e0);
    --fic-bg: var(--card-background-color, #fff);
    --fic-warn: var(--warning-color, #d98200);
    --fic-error: var(--error-color, #db4437);
    display: block; padding: 20px 20px 16px; box-sizing: border-box;
    color: var(--fic-text); background: var(--fic-bg);
    font-family: var(--paper-font-body1_-_font-family, "Roboto", system-ui, sans-serif);
    line-height: 1.4;
  }
  header { display: flex; justify-content: space-between; align-items: flex-end; gap: 12px; margin-bottom: 16px; }
  .eyebrow { font-size: 12px; font-weight: 600; letter-spacing: .08em; text-transform: uppercase; color: var(--fic-muted); }
  h1 { margin: 2px 0 0; font-size: 26px; font-weight: 500; line-height: 1.15; }
  .narrow header { flex-direction: column; align-items: flex-start; gap: 4px; }
  .narrow .updated { order: -1; padding: 0; }
  .updated { font-size: 12px; color: var(--fic-muted); white-space: nowrap; padding-bottom: 4px; }
  .rows { display: flex; flex-direction: column; gap: 12px; }
  .child {
    --tint: color-mix(in srgb, var(--accent) 7%, var(--fic-bg));
    display: grid; grid-template-columns: 1fr; gap: 14px 24px;
    padding: 14px 16px 14px 18px; border-radius: 12px;
    background: var(--tint); border: 1px solid var(--fic-line); border-left: 5px solid var(--accent);
  }
  .wide .child { grid-template-columns: minmax(0, 1.25fr) minmax(0, 1fr); }
  .wide .child .ahead { border-left: 1px solid var(--fic-line); padding-left: 24px; }
  .narrow .child .ahead { border-top: 1px solid var(--fic-line); padding-top: 12px; }
  .child-head { display: flex; align-items: baseline; flex-wrap: wrap; gap: 4px 10px; margin-bottom: 8px; }
  .dot { display: inline-block; width: 10px; height: 10px; border-radius: 50%; background: var(--accent); flex: none; align-self: center; }
  .child-name { font-size: 18px; font-weight: 600; }
  .class { font-size: 13px; color: var(--fic-muted); }
  .hours { margin-left: auto; font-size: 14px; font-variant-numeric: tabular-nums; font-weight: 500; }
  .muted { color: var(--fic-muted); }
  .small { font-size: 13px; }
  .nothing { padding: 4px 0; font-size: 14px; }
  h3 { margin: 0 0 8px; font-size: 12px; font-weight: 600; letter-spacing: .08em; text-transform: uppercase; color: var(--fic-muted); }
  .line { display: flex; align-items: flex-start; gap: 10px; padding: 4px 0; font-size: 15px; }
  .line.sm { font-size: 13.5px; padding: 2px 0; gap: 8px; }
  .txt { min-width: 0; overflow-wrap: anywhere; }
  .links { display: block; }
  .links a { color: var(--primary-color, #03a9f4); font-size: 13px; margin-right: 10px; }
  .hw.done .txt { text-decoration: line-through; color: var(--fic-muted); }
  .check {
    flex: none; width: 20px; height: 20px; margin: 1px 0 0; padding: 0; cursor: pointer;
    border: 2px solid var(--accent); border-radius: 6px; background: transparent; color: transparent;
    display: inline-flex; align-items: center; justify-content: center;
  }
  .check svg { width: 14px; height: 14px; }
  .check:hover { background: color-mix(in srgb, var(--accent) 18%, transparent); }
  .check:focus-visible { outline: 2px solid var(--primary-color, #03a9f4); outline-offset: 2px; }
  .sm .check { width: 16px; height: 16px; border-width: 1.5px; border-radius: 5px; margin-top: 2px; }
  .sm .check svg { width: 11px; height: 11px; }
  .hw.done .check { background: var(--accent); color: #fff; }
  .pill {
    flex: none; display: inline-block; margin-top: 2px; padding: 1px 8px; border-radius: 999px;
    font-size: 10.5px; font-weight: 700; letter-spacing: .06em; line-height: 16px; text-transform: uppercase;
    border: 1px solid currentColor;
  }
  .pill.event { color: var(--accent); }
  .pill.trip { color: var(--accent); background: color-mix(in srgb, var(--accent) 16%, transparent); }
  .pill.husk { color: var(--fic-warn); }
  .pill.act { color: var(--fic-muted); }
  .pill.warn { color: var(--fic-error); background: color-mix(in srgb, var(--fic-error) 12%, transparent); }
  .day { display: grid; grid-template-columns: 52px 1fr; gap: 8px; padding: 6px 0; border-top: 1px dashed var(--fic-line); }
  .day:first-of-type { border-top: 0; padding-top: 0; }
  h3 + .day { border-top: 0; padding-top: 0; }
  .day-label { font-size: 13px; font-weight: 600; padding-top: 2px; white-space: nowrap; }
  .day-items { min-width: 0; }
  .more { font-size: 12px; color: var(--fic-muted); padding: 2px 0 0 24px; }
  .later { margin-top: 8px; padding-top: 8px; border-top: 1px dashed var(--fic-line); font-size: 13px; color: var(--fic-muted); }
  .later strong { color: var(--fic-text); font-weight: 500; }
  footer { margin-top: 14px; padding-top: 12px; border-top: 1px solid var(--fic-line); display: flex; flex-direction: column; gap: 8px; }
  .foot-group { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 8px; font-size: 14px; }
  .mail { font-weight: 600; margin-right: 4px; }
  .chip, .pdf {
    display: inline-flex; align-items: center; gap: 6px; padding: 3px 10px; border-radius: 999px;
    border: 1px solid var(--fic-line); background: transparent; color: var(--fic-text);
    font: inherit; font-size: 13px;
  }
  .chip-name { font-weight: 600; }
  .pdf { cursor: pointer; }
  .pdf:hover { border-color: var(--accent); background: color-mix(in srgb, var(--accent) 10%, transparent); }
  .empty { padding: 24px 8px; text-align: center; color: var(--fic-muted); }
  .compact { padding: 12px 12px 10px; }
  .compact h1 { font-size: 21px; }
  .compact header { margin-bottom: 10px; }
  .compact .rows { gap: 8px; }
  .compact .child { padding: 8px 12px 8px 14px; gap: 8px 18px; }
  .compact .line { padding: 2px 0; font-size: 14px; }
  .compact .line.sm { font-size: 13px; padding: 1px 0; }
  .compact .day { padding: 3px 0; }
  .compact .child-head { margin-bottom: 4px; }
  .compact footer { margin-top: 10px; padding-top: 8px; }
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
