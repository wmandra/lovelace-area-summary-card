/*
 * Area Summary Card for Home Assistant
 *
 * A large headline with an optional card above it and one or more lines
 * below. The headline is an area name or your own text (a template works, so
 * a greeting can follow the time of day). Each line below is an entity's state,
 * an attribute, or a template. Everything is drawn in the card, so it does not
 * need card-mod to set sizes or backgrounds.
 *
 * https://github.com/wmandra/lovelace-area-summary-card
 */

const AS_VERSION = "0.1.0";

const AS_DEFAULTS = {
  align: "left",
  vertical_align: "top",
  name_size: "60px",
  status_size: "18px",
  sensor_size: "14px",
  line_height: "1.1",
  show_icon: false,
  disable_tap_actions: false,
  show_background: false,
  background_opacity: 100,
};

/* Names that were changed; the card says so instead of quietly ignoring them. */
const AS_RENAMED = {
  chip_size: "sensor_size",
  above: "heading_card",
  chips: "sensors",
  below: "status",
  name_icon: "icon",
  above_width: "heading_width",
  below_size: "status_size",
  below_max_height: "status_max_height",
};

/* occupancy.options defaults: a warm glow that breathes slowly behind the name while the room is occupied. */
const AS_GLOW_DEFAULTS = { color: "var(--state-binary_sensor-occupancy-on-color, var(--state-binary_sensor-on-color, var(--state-binary_sensor-active-color, #ffc45a)))", strength: 30, pulse: 8, edge: "medium", size: "", style: "", contain: false };
const AS_GLOW_EDGES = { soft: 100, medium: 45, crisp: 12 };

const AS_ALIGN = ["left", "center", "right"];
const AS_VALIGN = ["top", "center", "bottom", "name"];

/* ---------- helpers ---------- */

function asIsObject(v) {
  return v !== null && typeof v === "object" && !Array.isArray(v);
}

function asIsTemplate(text) {
  return typeof text === "string" && /\{\{|\{%|\{#/.test(text);
}

function asActive(action) {
  return asIsObject(action) && action.action && action.action !== "none";
}

function asLength(value) {
  if (value === undefined || value === null || value === "") return null;
  if (typeof value === "number") return `${value}px`;
  if (typeof value !== "string") return null;
  const s = value.trim();
  if (/^\d+(\.\d+)?$/.test(s)) return `${s}px`;
  return s || null;
}

/* A margin: a number of pixels, or one to four lengths where a plain number is pixels and negatives are allowed. */
function asMargin(value) {
  if (value === undefined || value === null || value === "") return null;
  if (typeof value === "number") return `${value}px`;
  if (typeof value !== "string") return null;
  const tokens = [];
  let depth = 0;
  let cur = "";
  for (const ch of value.trim()) {
    if (ch === "(") depth += 1;
    if (ch === ")") depth -= 1;
    if (/\s/.test(ch) && depth === 0) {
      if (cur) tokens.push(cur);
      cur = "";
    } else cur += ch;
  }
  if (cur) tokens.push(cur);
  if (!tokens.length) return null;
  return tokens.map((t) => (/^-?(?:\d+\.?\d*|\.\d+)$/.test(t) ? (Number(t) === 0 ? "0" : `${Number(t)}px`) : t)).join(" ");
}

function asBool(v) {
  return v === true || v === "true";
}

/* An image path or URL becomes a url(); anything else is used as a CSS background (a gradient, a color). */
function asBackgroundCss(value) {
  const v = String(value).trim();
  if (/^(\/|\.\/|https?:\/\/|data:)/i.test(v)) return { image: `url("${v.replace(/["\\]/g, "\\$&")}")` };
  return { css: v };
}

function asNormalizeLines(list, key) {
  let lines = list;
  if (lines === undefined || lines === null) lines = [];
  else if (!Array.isArray(lines)) lines = [lines];
  return lines.map((line, i) => {
    if (typeof line === "string") return { entity: line };
    if (!asIsObject(line)) throw new Error(`'${key}' entry ${i + 1} must be an entity id or a mapping`);
    if (!line.entity && !line.template) {
      throw new Error(`'${key}' entry ${i + 1} needs an 'entity' or a 'template'`);
    }
    if (line.for_each !== undefined && (typeof line.for_each !== "string" || !line.entity || !line.attribute)) {
      throw new Error(`'${key}' entry ${i + 1}: 'for_each' is a text with {Field} names and needs an 'entity' and an 'attribute' that holds a list`);
    }
    return { ...line };
  });
}

/* occupancy: { entity: <id or list of ids>, options: { color, strength, pulse, edge } } -> { entities, color, strength, pulse, edge } */
function asNormalizeOccupancy(raw) {
  if (raw === undefined || raw === null) return null;
  if (!asIsObject(raw)) throw new Error("'occupancy' must have an 'entity' and optional 'options'");
  const list = Array.isArray(raw.entity) ? raw.entity : raw.entity === undefined || raw.entity === null ? [] : [raw.entity];
  const entities = list.filter((e) => typeof e === "string" && e.trim() !== "").map((e) => e.trim());
  if (!entities.length) return null;
  const opts = raw.options === undefined || raw.options === null ? {} : raw.options;
  if (!asIsObject(opts)) throw new Error("'occupancy.options' must be a mapping");
  const g = { ...AS_GLOW_DEFAULTS };
  for (const key of Object.keys(opts)) {
    if (!(key in AS_GLOW_DEFAULTS)) throw new Error(`'occupancy.options.${key}' is not an option (color, strength, pulse, edge, size, style, contain)`);
    if (opts[key] !== undefined && opts[key] !== null && opts[key] !== "") g[key] = opts[key];
  }
  if (typeof g.contain !== "boolean") throw new Error("'occupancy.options.contain' must be true or false");
  g.strength = Number(g.strength);
  g.pulse = Number(g.pulse);
  if (!Number.isFinite(g.strength) || g.strength < 0 || g.strength > 100) throw new Error("'occupancy.options.strength' must be a percentage from 0 to 100");
  if (!Number.isFinite(g.pulse) || g.pulse <= 0) throw new Error("'occupancy.options.pulse' must be a number of seconds above 0");
  if (!(g.edge in AS_GLOW_EDGES)) throw new Error(`'occupancy.options.edge' must be one of: ${Object.keys(AS_GLOW_EDGES).join(", ")}`);
  if (typeof g.color !== "string") throw new Error("'occupancy.options.color' must be a CSS color");
  if (g.size !== "" && asLength(g.size) === null) throw new Error("'occupancy.options.size' must be a number of pixels or a CSS length");
  if (g.style !== "" && typeof g.style !== "string" && !asIsObject(g.style)) throw new Error("'occupancy.options.style' must be CSS text or a mapping of CSS properties");
  return { entities, ...g };
}

function asNormalize(config) {
  if (!asIsObject(config)) throw new Error("Invalid configuration");
  const out = { ...AS_DEFAULTS, ...config };
  for (const [old, now] of Object.entries(AS_RENAMED)) {
    if (config[old] !== undefined) throw new Error(`'${old}' was renamed to '${now}'`);
  }
  if (config.heading_card !== undefined && config.heading_card !== null) {
    if (!asIsObject(config.heading_card) || typeof config.heading_card.type !== "string") {
      throw new Error("'heading_card' must be a card configuration with a 'type'");
    }
    out.above = config.heading_card;
  } else {
    delete out.above;
  }
  delete out.heading_card;
  out.below = asNormalizeLines(config.status, "status");
  delete out.status;
  /* A sensor without its own tap_action gets sensor_tap_action. */
  let sensors = asNormalizeLines(config.sensors, "sensors");
  if (asActive(out.sensor_tap_action)) {
    sensors = sensors.map((line) => (line.tap_action === undefined ? { ...line, tap_action: out.sensor_tap_action } : line));
  }
  /* show_sensors picks which of the two is shown above the name, and both can be configured: the sensors
     (default) or the heading card. With a card and no sensors (and no show_sensors) the card shows. */
  let showSensors = config.show_sensors;
  if (showSensors === undefined || showSensors === null) showSensors = !(out.above && !sensors.length);
  showSensors = showSensors !== false && showSensors !== "false";
  if (showSensors) delete out.above;
  else sensors = [];
  delete out.sensors;
  out.chips = sensors;
  if (!AS_ALIGN.includes(out.align)) {
    throw new Error(`'align' must be one of: ${AS_ALIGN.join(", ")}`);
  }
  if (!AS_VALIGN.includes(out.vertical_align)) {
    throw new Error(`'vertical_align' must be one of: ${AS_VALIGN.join(", ")}`);
  }
  if (out.margin !== undefined && out.margin !== null && out.margin !== "") {
    const tokens = asMargin(out.margin);
    if (tokens === null || tokens.split(/\s+(?![^(]*\))/).length > 4) throw new Error("'margin' must be a number of pixels or one to four CSS lengths");
  }
  for (const key of ["heading_width", "sensor_width", "status_max_height", "height", "padding"]) {
    if (out[key] !== undefined && out[key] !== null && asLength(out[key]) === null) {
      throw new Error(`'${key}' must be a number of pixels or a CSS length`);
    }
  }
  if (out.name !== undefined && out.name !== null && typeof out.name !== "string") {
    out.name = String(out.name);
  }
  out.show_icon = asBool(out.show_icon);
  out.disable_tap_actions = asBool(out.disable_tap_actions);
  out.show_background = asBool(out.show_background);
  if (out.background !== undefined && out.background !== null && typeof out.background !== "string") {
    throw new Error("'background' must be an image path or URL, or a CSS background");
  }
  out.background_opacity = Number(out.background_opacity);
  if (!Number.isFinite(out.background_opacity) || out.background_opacity < 0 || out.background_opacity > 100) {
    throw new Error("'background_opacity' must be a percentage from 0 to 100");
  }
  out.glow = asNormalizeOccupancy(config.occupancy);
  delete out.occupancy;
  return out;
}

/* ---------- dashboard templates ---------- */

/* `area_templates` is a dashboard-level key, keyed by area id. A card with an `area` takes the entry of that
   area as its base; the card's own options win. The entry may hold keys of other cards (a card that is not
   this one prefixes its keys with its own name, for example `navigation_path`): they are ignored here. */
const AS_DASH_CACHE = new Map();
const AS_KNOWN_TEMPLATES = new Map();

function asDashboardPath() {
  const segment = location.pathname.split("/").filter(Boolean)[0] || "";
  return !segment || segment === "lovelace" ? null : segment;
}

/* The entries read the last time, so a card created later can use them straight away. */
function asKnownTemplates() {
  return AS_KNOWN_TEMPLATES.get(String(asDashboardPath())) || null;
}

function asLoadTemplates(hass) {
  const urlPath = asDashboardPath();
  const key = String(urlPath);
  const hit = AS_DASH_CACHE.get(key);
  if (hit && Date.now() - hit.at < 5000) return hit.promise;
  const promise = Promise.resolve(hass.callWS({ type: "lovelace/config", url_path: urlPath })).then((dashboard) => {
    const templates = dashboard && dashboard.area_templates;
    const out = asIsObject(templates) ? templates : {};
    AS_KNOWN_TEMPLATES.set(key, out);
    return out;
  });
  AS_DASH_CACHE.set(key, { at: Date.now(), promise });
  promise.catch(() => AS_DASH_CACHE.delete(key));
  return promise;
}

/* Objects merge, everything else (lists included) is replaced. `null` in the card removes what the template
   gives for that key. */
function asMerge(base, over) {
  if (!asIsObject(base) || !asIsObject(over)) return over === undefined ? base : over;
  const out = { ...base };
  for (const key of Object.keys(over)) {
    if (over[key] === null && key in base) delete out[key];
    else out[key] = asMerge(base[key], over[key]);
  }
  return out;
}

function asTemplateEntry(config) {
  if (!asIsObject(config) || typeof config.area !== "string" || !config.area) return null;
  const templates = asKnownTemplates();
  const entry = templates && templates[config.area];
  return asIsObject(entry) ? entry : null;
}

/* ---------- card ---------- */

class AreaSummaryCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = null;
    this._hass = null;
    this._subs = new Map();
    this._tpl = {};
    this._aboveCard = null;
    this._lineEls = [];
    this._chipEls = [];
    this._nameEl = null;
  }

  static getConfigElement() {
    return document.createElement("area-summary-card-editor");
  }

  /* The card picker previews the card with this. It picks the area that has a picture (if any has), then the
     most temperature, humidity and light level sensors (an entity is in an area through its own area, or else
     its device's), shows up to three of them, the area's occupancy sensor as the glow and the area's picture as
     the background. It falls back to a plain headline when no area has such a sensor. */
  static getStubConfig(hass) {
    const stub = { type: "custom:area-summary-card", name: "Welcome" };
    const areas = (hass && hass.areas) || {};
    const states = (hass && hass.states) || {};
    const wanted = ["temperature", "humidity", "illuminance"];
    const found = {};
    const occupancy = {};
    for (const id of Object.keys(states)) {
      const dc = states[id].attributes && states[id].attributes.device_class;
      const isSensor = id.startsWith("sensor.") && wanted.includes(dc);
      const isOcc = id.startsWith("binary_sensor.") && dc === "occupancy";
      if (!isSensor && !isOcc) continue;
      const reg = hass.entities && hass.entities[id];
      const dev = reg && reg.device_id && hass.devices ? hass.devices[reg.device_id] : null;
      const area = (reg && reg.area_id) || (dev && dev.area_id) || null;
      if (!area || !areas[area]) continue;
      if (isSensor) (found[area] = found[area] || []).push(id);
      else (occupancy[area] = occupancy[area] || []).push(id);
    }
    const pic = (a) => (areas[a] && areas[a].picture ? 1 : 0);
    const best = Object.keys(found).sort((a, b) => pic(b) - pic(a) || found[b].length - found[a].length || a.localeCompare(b))[0];
    if (!best) return stub;
    const rank = (id) => wanted.indexOf(states[id].attributes.device_class);
    const sensors = found[best].sort((a, b) => rank(a) - rank(b) || a.localeCompare(b)).slice(0, 3);
    const out = { type: "custom:area-summary-card", area: best, sensors: sensors.map((entity) => ({ entity, icon: "auto" })) };
    if (occupancy[best]) out.occupancy = { entity: occupancy[best].sort()[0] };
    if (pic(best)) out.show_background = true;
    return out;
  }

  setConfig(config) {
    this._raw = config;
    this._applyRaw();
    this._tplAsked = false;
    this._loadTemplates();
  }

  /* The card's own config on top of the dashboard's `area_templates` entry for its area. */
  _applyRaw() {
    const entry = asTemplateEntry(this._raw);
    const merged = entry ? asMerge(entry, this._raw) : asIsObject(this._raw) ? { ...this._raw } : this._raw;
    /* null on an option with a default means "use the default" (also before the template has arrived). */
    if (asIsObject(merged)) for (const key of Object.keys(merged)) if (merged[key] === null && key in AS_DEFAULTS) delete merged[key];
    const cfg = asNormalize(merged);
    this._entryUsed = entry ? JSON.stringify(entry) : "";
    this._unsubscribeAll();
    this._tpl = {};
    this._config = cfg;
    this._build();
    this._ensureSubs();
    this._update();
  }

  /* Read the dashboard's templates once there is a `hass`; when the entry for this area differs from the one
     used for the first render, render again. Without templates or without access the card works as before. */
  async _loadTemplates() {
    const raw = this._raw;
    if (this._tplAsked || !this._hass || !this._hass.callWS || !asIsObject(raw) || typeof raw.area !== "string" || !raw.area) return;
    this._tplAsked = true;
    try {
      await asLoadTemplates(this._hass);
    } catch (err) {
      return;
    }
    if (this._raw !== raw) return;
    const entry = asTemplateEntry(raw);
    if ((entry ? JSON.stringify(entry) : "") === this._entryUsed) return;
    try {
      this._applyRaw();
    } catch (err) {
      this.shadowRoot.innerHTML = `<ha-card><div style="padding:16px;color:var(--error-color,#db4437)">Area summary card: ${String(err && err.message ? err.message : err).replace(/</g, "&lt;")}</div></ha-card>`;
    }
  }

  static _resetTemplates() {
    AS_DASH_CACHE.clear();
    AS_KNOWN_TEMPLATES.clear();
  }

  set hass(hass) {
    this._hass = hass;
    this._loadTemplates();
    if (this._aboveCard) this._aboveCard.hass = hass;
    this._ensureSubs();
    this._update();
    this._syncPointer();
  }

  getCardSize() {
    return 3;
  }

  getGridOptions() {
    return { columns: "full", min_columns: 3, rows: "auto" };
  }

  connectedCallback() {
    this._ensureSubs();
    this._watchClip();
    this._watchPointer();
  }

  disconnectedCallback() {
    this._unsubscribeAll();
    this._unwatchClip();
    clearInterval(this._peTimer);
    this._peTimer = null;
  }

  /* The card's glow room switches pointer events off on the card and back on for its content. When
     whatever the card sits in has pointer events off (the dashboard editor does that so a click selects
     the card), the content must stay off too, or it takes the click that selects the card. */
  _watchPointer() {
    if (this._peTimer) return;
    this._syncPointer();
    this._peTimer = setInterval(() => this._syncPointer(), 500);
  }

  _syncPointer() {
    // The card usually sits straight in a shadow root (hui-card's): then its parent is that root's host.
    let parent = this.assignedSlot || this.parentNode;
    if (parent && parent.nodeType === 11) parent = parent.host;
    if (!parent || parent.nodeType !== 1) return;
    this.classList.toggle("as-ptr-off", getComputedStyle(parent).pointerEvents === "none");
  }

  /* The glow is clipped vertically so a large glow can never make the page scroll, but not at the card's
     own edges: the card's clipping box is padded at the bottom down to the bottom of the window (and a little
     at the top), and a negative margin of the same size keeps the layout unchanged. Sideways it fades out. */
  _watchClip() {
    if (this._clipWatching) return;
    this._clipWatching = true;
    this._clipFrame = 0;
    this._clipUpdate = () => {
      if (this._clipFrame) return;
      this._clipFrame = requestAnimationFrame(() => {
        this._clipFrame = 0;
        this._setClipMargin();
      });
    };
    window.addEventListener("resize", this._clipUpdate);
    if (typeof ResizeObserver !== "undefined") {
      this._clipObserver = new ResizeObserver(this._clipUpdate);
      this._clipObserver.observe(this);
    }
    this._clipUpdate();
  }

  _unwatchClip() {
    if (!this._clipWatching) return;
    this._clipWatching = false;
    window.removeEventListener("resize", this._clipUpdate);
    if (this._clipObserver) this._clipObserver.disconnect();
    this._clipObserver = null;
    if (this._clipFrame) cancelAnimationFrame(this._clipFrame);
    this._clipFrame = 0;
  }

  /* The outermost element the card sits in that scrolls by itself (Home Assistant scrolls inside its own
     container); null when the page itself scrolls. */
  _scrollParent() {
    let found = null;
    for (let n = this.assignedSlot || this.parentNode || this.getRootNode().host; n; n = n.assignedSlot || n.parentNode || (n.getRootNode && n.getRootNode().host)) {
      if (n.nodeType !== 1 || n === document.documentElement || n === document.body) continue;
      const o = getComputedStyle(n).overflowY;
      if (o === "auto" || o === "scroll" || o === "overlay") found = n;
    }
    return found;
  }

  /* The room below the card is measured from where the scrolling area starts, not from what is on screen
     now, so scrolling cannot change it (a value that followed the scroll made Safari scroll without end). */
  _setClipMargin() {
    if (!this.isConnected || !this.classList.contains("has-glow")) return;
    const root = this.shadowRoot.querySelector(".root");
    if (!root) return;
    const bottom = root.getBoundingClientRect().bottom;
    const sc = this._scrollParent();
    let room;
    if (sc) {
      const r = sc.getBoundingClientRect();
      room = sc.clientHeight - (bottom - r.top - sc.clientTop + sc.scrollTop);
    } else {
      room = window.innerHeight - (bottom + window.scrollY);
    }
    room = Math.max(0, Math.round(room));
    const glowSize = this._glowEl ? parseFloat(getComputedStyle(this._glowEl).width) || 0 : 0;
    this.style.setProperty("--as-clip-room", `${room}px`);
    this.style.setProperty("--as-clip-top", `${Math.round(glowSize)}px`);
  }



  /* ----- build ----- */

  _build() {
    const c = this._config;
    const root = this.shadowRoot;
    root.innerHTML = `
      <style>
        :host { display: block; height: var(--as-height, 100%); }
        :host(.has-glow) {
          /* inline-block: a block's negative margins collapse through a plain block parent (the dashboard
             editor wraps cards in one) and push the whole card up; an inline-block's do not. */
          display: inline-block;
          vertical-align: top;
          width: 100%;
          overflow-x: visible;
          overflow-y: clip;
          box-sizing: border-box;
          pointer-events: none;
          padding-top: var(--as-clip-top, 0px);
          padding-bottom: var(--as-clip-room, 0px);
          margin-top: calc(-1 * var(--as-clip-top, 0px));
          margin-bottom: calc(-1 * var(--as-clip-room, 0px));
          height: calc(var(--as-height, 100%) + var(--as-clip-top, 0px) + var(--as-clip-room, 0px));
        }
        :host(.has-glow) .root { pointer-events: auto; }
        :host(.has-glow.as-ptr-off) .root { pointer-events: none; }
        .root {
          position: relative;
          isolation: isolate;
          display: flex;
          flex-direction: column;
          justify-content: flex-start;
          height: 100%;
          align-items: flex-start;
          gap: var(--area-summary-card-gap, 8px);
          padding: var(--area-summary-card-padding, 0 16px);
          box-sizing: border-box;
          color: var(--area-summary-card-text-color, var(--primary-text-color));
          font-family: var(--area-summary-card-font-family, inherit);
        }
        .bg {
          position: absolute;
          inset: 0;
          z-index: -1;
          pointer-events: none;
          overflow: hidden;
          border-radius: var(--area-summary-card-radius, var(--ha-card-border-radius, 12px));
          background-size: cover;
          background-position: center;
          background-repeat: no-repeat;
        }
        .bg[hidden] { display: none; }
        .root.center { align-items: center; text-align: center; }
        .root.right { align-items: flex-end; text-align: right; }
        .root.v-center { justify-content: center; }
        .root.v-bottom { justify-content: flex-end; }
        /* name: the name sits at the exact vertical middle of the card, whatever is above or below it. */
        .root.v-name { display: grid; grid-template-rows: 1fr auto 1fr; justify-items: start; align-items: start; }
        .root.v-name.center { justify-items: center; }
        .root.v-name.right { justify-items: end; }
        .root.v-name .above, .root.v-name .chips { grid-row: 1; align-self: end; }
        .root.v-name .namerow { grid-row: 2; }
        .root.v-name .lines { grid-row: 3; align-self: start; }
        .above { width: 100%; max-width: 100%; }
        .above:empty { display: none; }
        .name {
          font-size: var(--area-summary-card-name-size, 60px);
          line-height: var(--area-summary-card-line-height, 1.1);
          font-weight: var(--area-summary-card-name-weight, 400);
          letter-spacing: var(--area-summary-card-name-letter-spacing, normal);
          overflow-wrap: anywhere;
        }
        .namerow { display: flex; align-items: center; gap: var(--area-summary-card-name-icon-gap, 0.2em); max-width: 100%; }
        .root.center .namerow { justify-content: center; }
        .root.right .namerow { justify-content: flex-end; }
        .nameicon { --mdc-icon-size: var(--area-summary-card-name-icon-size, calc(var(--area-summary-card-name-size, 60px) * 0.8)); flex: 0 0 auto; display: inline-flex; color: var(--area-summary-card-name-icon-color, currentColor); }
        .nameicon[hidden], .namerow[hidden] { display: none; }
        .name[hidden], .lines[hidden], .chips[hidden] { display: none; }
        .chips { display: flex; flex-wrap: wrap; max-width: 100%; gap: var(--area-summary-card-chip-gap, 6px 16px); }
        .root.center .chips { justify-content: center; }
        .root.right .chips { justify-content: flex-end; }
        .chip {
          display: flex;
          align-items: center;
          gap: 0.4em;
          font-size: var(--area-summary-card-chip-size, 14px);
          font-weight: var(--area-summary-card-chip-weight, 400);
          line-height: 1.3;
        }
        .chip[hidden] { display: none; }
        .lines { display: flex; flex-direction: column; gap: var(--area-summary-card-line-gap, 4px); max-height: var(--area-summary-card-status-max-height, none); overflow-y: auto; overscroll-behavior: contain; scrollbar-width: thin; }
        .line {
          font-size: var(--area-summary-card-status-size, 18px);
          font-weight: var(--area-summary-card-status-weight, 400);
          line-height: 1.3;
        }
        .root.contain-glow { overflow: hidden; }
        .group { display: contents; }
        .namerow { position: relative; isolation: isolate; }
        .glow {
          position: absolute;
          z-index: -1;
          pointer-events: none;
          left: var(--area-summary-card-glow-x, 25%);
          top: 50%;
          width: var(--area-summary-card-glow-size, calc(var(--area-summary-card-name-size, 60px) * 5));
          aspect-ratio: 1;
          border-radius: 50%;
          background: radial-gradient(closest-side, color-mix(in srgb, var(--glow-color) var(--glow-strength), transparent) var(--glow-solid), transparent 100%);
          transform: translate(-50%, -50%) scale(0.82);
          opacity: 0;
          transition: opacity 0.6s ease;
        }
        .root.center .glow { --area-summary-card-glow-x: 50%; }
        .root.right .glow { --area-summary-card-glow-x: 75%; }
        .glow.on { opacity: 1; animation: glow-pulse var(--glow-pulse, 8s) ease-in-out infinite; }
        .glow[hidden] { display: none; }
        @keyframes glow-pulse {
          0%, 100% { transform: translate(-50%, -50%) scale(0.82); opacity: 0.5; }
          50% { transform: translate(-50%, -50%) scale(1.12); opacity: 1; }
        }
        @media (prefers-reduced-motion: reduce) {
          .glow.on { animation: none; transform: translate(-50%, -50%) scale(1); opacity: 0.8; }
        }
        .line[hidden] { display: none; }
        .label { opacity: var(--area-summary-card-label-opacity, 0.7); margin-right: 0.75em; }
        .line { display: flex; align-items: center; gap: 0.5em; }
        .line .text { min-width: 0; }
        .line .value { white-space: pre-line; }
        .icon { --mdc-icon-size: 1.3em; flex: 0 0 auto; display: inline-flex; color: var(--area-summary-card-icon-color, currentColor); }
        .icon[hidden] { display: none; }
        .tappable { cursor: pointer; -webkit-tap-highlight-color: transparent; }
        .tappable:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; }
        .error { opacity: 0.6; font-style: italic; }
      </style>
      <div class="root ${c.align} v-${c.vertical_align}">
        <div class="bg" hidden></div>
        <div class="above"></div>
        <div class="chips" hidden></div>
        <div class="namerow" hidden><div class="glow" hidden></div><ha-icon class="nameicon" hidden></ha-icon><div class="name" hidden></div></div>
        <div class="lines" hidden></div>
      </div>`;
    const rootEl = root.querySelector(".root");
    const size = asLength(c.name_size);
    const statusSize = asLength(c.status_size);
    const chip = asLength(c.sensor_size);
    if (chip && c.sensor_size !== AS_DEFAULTS.sensor_size) rootEl.style.setProperty("--area-summary-card-chip-size", chip);
    const lh = c.line_height === undefined || c.line_height === null ? null : String(c.line_height);
    if (size && c.name_size !== AS_DEFAULTS.name_size) rootEl.style.setProperty("--area-summary-card-name-size", size);
    if (statusSize && c.status_size !== AS_DEFAULTS.status_size) rootEl.style.setProperty("--area-summary-card-status-size", statusSize);
    if (lh && c.line_height !== AS_DEFAULTS.line_height) rootEl.style.setProperty("--area-summary-card-line-height", lh);

    const smh = asLength(c.status_max_height);
    if (smh) rootEl.style.setProperty("--area-summary-card-status-max-height", smh);

    const hw = asLength(c.heading_width);
    if (hw) root.querySelector(".above").style.width = hw;
    const sw = asLength(c.sensor_width);
    if (sw) root.querySelector(".chips").style.width = sw;

    const padding = asLength(c.padding);
    if (padding) rootEl.style.setProperty("--area-summary-card-padding", padding);
    const margin = asMargin(c.margin);
    if (margin) this.style.setProperty("margin", margin);
    else this.style.removeProperty("margin");
    const height = asLength(c.height);
    if (height) this.style.setProperty("--as-height", height);
    else this.style.removeProperty("--as-height");
    this._bgEl = root.querySelector(".bg");
    this._bgEl.style.opacity = String(c.background_opacity / 100);
    this._bgKey = null;
    this._glowEl = root.querySelector(".glow");
    this.classList.toggle("has-glow", !!c.glow && !c.glow.contain);
    root.querySelector(".root").classList.toggle("contain-glow", !!(c.glow && c.glow.contain));
    if (c.glow) this._clipUpdate && this._clipUpdate();
    if (c.glow) {
      const g = c.glow;
      const set = (k, v) => this._glowEl.style.setProperty(k, v);
      /* The color and strength can come from the theme when the card does not set them. */
      set("--glow-color", g.color !== AS_GLOW_DEFAULTS.color ? g.color : `var(--area-summary-card-glow-color, ${AS_GLOW_DEFAULTS.color})`);
      set("--glow-strength", g.strength !== AS_GLOW_DEFAULTS.strength ? `${g.strength}%` : `var(--area-summary-card-glow-strength, ${AS_GLOW_DEFAULTS.strength}%)`);
      set("--glow-solid", `${100 - AS_GLOW_EDGES[g.edge]}%`);
      set("--glow-pulse", `${g.pulse}s`);
      if (g.size !== "") set("--area-summary-card-glow-size", asLength(g.size));
      /* style: extra CSS for the glow, e.g. "translate: 20px -10px" (translate composes with the pulse). */
      if (asIsObject(g.style)) {
        for (const [k, v] of Object.entries(g.style)) set(k, String(v));
      } else if (g.style) {
        this._glowEl.style.cssText += `;${g.style}`;
      }
    }
    this._nameEl = root.querySelector(".name");
    this._nameRowEl = root.querySelector(".namerow");
    this._nameIconEl = root.querySelector(".nameicon");
    this._linesEl = root.querySelector(".lines");
    this._aboveEl = root.querySelector(".above");
    this._aboveCard = null;

    this._makeTappable(this._nameEl, c.tap_action, { tap_action: c.tap_action });

    this._lineEls = c.below.map((def) => this._buildAny(def, "line", this._linesEl));
    this._chipsEl = root.querySelector(".chips");
    this._chipEls = c.chips.map((def) => this._buildAny(def, "chip", this._chipsEl));
    this._chipsEl.hidden = this._chipEls.length === 0;
    this._linesEl.hidden = this._lineEls.length === 0;

    if (c.above) {
      this._createCard(c.above).then((card) => {
        if (!card || this._config !== c) return;
        if (this._hass) card.hass = this._hass;
        this._aboveCard = card;
        this._aboveEl.appendChild(card);
      });
    }
  }

  _buildAny(def, cls, container) {
    if (def.for_each === undefined) return this._buildLine(def, cls, container);
    const wrap = document.createElement("div");
    wrap.className = "group";
    container.appendChild(wrap);
    return { group: true, wrap, def, cls, sig: null };
  }

  _updateGroup(rec) {
    const { def, wrap, cls } = rec;
    const hass = this._hass;
    let texts = [];
    let error = false;
    const stateObj = hass && hass.states && hass.states[def.entity];
    if (hass && !stateObj) {
      texts = [`${def.entity} not found`];
      error = true;
    } else if (stateObj) {
      const raw = stateObj.attributes ? stateObj.attributes[def.attribute] : undefined;
      const items = Array.isArray(raw) ? raw : [];
      const fill = (item) =>
        def.for_each.replace(/\{([^{}]+)\}/g, (m, k) => {
          const v = asIsObject(item) ? item[k.trim()] : k.trim() === "value" ? item : undefined;
          return v === undefined || v === null ? "" : typeof v === "object" ? JSON.stringify(v) : String(v);
        }).trim();
      texts = items.map(fill).filter((t) => t !== "");
      if (!texts.length && def.empty) texts = [String(def.empty)];
    }
    const sig = JSON.stringify([texts, error]);
    if (sig === rec.sig) return;
    rec.sig = sig;
    wrap.textContent = "";
    texts.forEach((t) => {
      const row = this._buildLine({ icon: def.icon, tap_action: def.tap_action, entity: def.entity, prefix: def.prefix, suffix: def.suffix }, cls, wrap);
      row.value.textContent = `${def.prefix || ""}${t}${def.suffix || ""}`;
      row.value.classList.toggle("error", error);
      if (row.icon && def.icon === "auto") {
        row.icon.hass = hass;
        row.icon.stateObj = stateObj;
      }
    });
  }

  _buildLine(def, cls, container) {
    const el = document.createElement("div");
    el.className = cls;
    let icon = null;
    if (def.icon) {
      icon = document.createElement(def.icon === "auto" ? "ha-state-icon" : "ha-icon");
      icon.className = "icon";
      if (def.icon !== "auto") icon.setAttribute("icon", def.icon);
      el.appendChild(icon);
    }
    const text = document.createElement("span");
    text.className = "text";
    const label = document.createElement("span");
    label.className = "label";
    label.hidden = true;
    const value = document.createElement("span");
    value.className = "value";
    text.append(label, value);
    el.appendChild(text);
    container.appendChild(el);
    this._makeTappable(el, def.tap_action, { entity: def.entity, tap_action: def.tap_action });
    return { el, label, value, def, icon };
  }

  async _createCard(config) {
    try {
      const helpers = await window.loadCardHelpers();
      return helpers.createCardElement(config);
    } catch (err) {
      console.error("area-summary-card: could not create the heading card", err);
      return null;
    }
  }

  _makeTappable(el, action, detailConfig) {
    /* With disable_tap_actions nothing in the card is tappable, so a tap reaches whatever holds the card. */
    if (this._config.disable_tap_actions || !asActive(action)) return;
    el.classList.add("tappable");
    el.setAttribute("role", "button");
    el.tabIndex = 0;
    const fire = () => {
      this.dispatchEvent(
        new CustomEvent("hass-action", {
          bubbles: true,
          composed: true,
          detail: { config: { ...detailConfig, tap_action: action }, action: "tap" },
        })
      );
    };
    el.addEventListener("click", fire);
    el.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter" || ev.key === " ") {
        ev.preventDefault();
        fire();
      }
    });
  }

  /* ----- templates ----- */

  _ensureSubs() {
    const c = this._config;
    const conn = this._hass && this._hass.connection;
    if (!c || !conn || !this.isConnected) return;
    const wanted = [];
    if (asIsTemplate(c.name)) wanted.push(["name", c.name]);
    c.below.forEach((def, i) => {
      if (def.template) wanted.push([`line${i}`, def.template]);
    });
    c.chips.forEach((def, i) => {
      if (def.template) wanted.push([`chip${i}`, def.template]);
    });
    const variables = {};
    if (c.area) {
      variables.area_id = c.area;
      const area = this._hass.areas && this._hass.areas[c.area];
      if (area) variables.area_name = area.name;
    }
    for (const [key, template] of wanted) {
      if (this._subs.has(key)) continue;
      const entry = { unsub: null, dead: false };
      this._subs.set(key, entry);
      conn
        .subscribeMessage(
          (msg) => {
            if (msg && msg.error) this._tpl[key] = { error: String(msg.error) };
            else this._tpl[key] = { result: msg ? msg.result : "" };
            this._update();
          },
          { type: "render_template", template, variables, strict: false, report_errors: true }
        )
        .then((unsub) => {
          if (entry.dead) unsub();
          else entry.unsub = unsub;
        })
        .catch((err) => {
          this._tpl[key] = { error: String((err && err.message) || err) };
          this._update();
        });
    }
  }

  _unsubscribeAll() {
    for (const entry of this._subs.values()) {
      entry.dead = true;
      if (entry.unsub) {
        try {
          entry.unsub();
        } catch (err) {
          /* connection already closed */
        }
      }
    }
    this._subs.clear();
  }

  /* ----- display ----- */

  _tplText(key) {
    const t = this._tpl[key];
    if (!t) return { text: "", error: false };
    if (t.error !== undefined) return { text: "Template error", error: true };
    const r = t.result;
    return { text: r === undefined || r === null ? "" : String(r), error: false };
  }

  _headline() {
    const c = this._config;
    if (c.name === "") return { text: "", error: false };
    if (typeof c.name === "string") {
      return asIsTemplate(c.name) ? this._tplText("name") : { text: c.name, error: false };
    }
    if (c.area) {
      const area = this._hass && this._hass.areas && this._hass.areas[c.area];
      return { text: area ? area.name : c.area, error: false };
    }
    return { text: "", error: false };
  }

  _lineValue(def, key) {
    const hass = this._hass;
    if (def.template) return this._tplText(key);
    const stateObj = hass && hass.states && hass.states[def.entity];
    if (!stateObj) return { text: hass ? `${def.entity} not found` : "", error: !!hass };
    try {
      if (def.attribute) {
        const raw = stateObj.attributes ? stateObj.attributes[def.attribute] : undefined;
        if (raw === undefined || raw === null) return { text: "", error: false };
        if (typeof hass.formatEntityAttributeValue === "function") {
          return { text: String(hass.formatEntityAttributeValue(stateObj, def.attribute)), error: false };
        }
        return { text: String(raw), error: false };
      }
      if (typeof hass.formatEntityState === "function") {
        return { text: String(hass.formatEntityState(stateObj)), error: false };
      }
    } catch (err) {
      /* fall through to the raw value */
    }
    return { text: String(stateObj.state), error: false };
  }

  _update() {
    const c = this._config;
    if (!c || !this._nameEl) return;
    const head = this._headline();
    this._nameEl.textContent = head.text;
    this._nameEl.hidden = head.text === "";
    /* The icon is the card's `icon` or else the area's own; show_icon decides whether it is shown. */
    const area = c.area && this._hass && this._hass.areas && this._hass.areas[c.area];
    let nameIcon = "";
    if (c.show_icon) nameIcon = (c.icon && c.icon !== "area" ? c.icon : "") || (area && area.icon) || "";
    if (nameIcon) this._nameIconEl.setAttribute("icon", nameIcon);
    this._nameIconEl.hidden = !nameIcon || head.text === "";
    this._nameRowEl.hidden = head.text === "";
    this._nameEl.classList.toggle("error", head.error);
    this._updateBackground(area);
    if (c.glow && this._glowEl) {
      const states = (this._hass && this._hass.states) || {};
      const occupied = c.glow.entities.some((id) => states[id] && states[id].state === "on");
      this._glowEl.hidden = false;
      this._glowEl.classList.toggle("on", occupied);
    }
    this._lineEls.forEach((rec, i) => (rec.group ? this._updateGroup(rec) : this._updateLine(rec, `line${i}`)));
    this._chipEls.forEach((rec, i) => (rec.group ? this._updateGroup(rec) : this._updateLine(rec, `chip${i}`)));
  }

  /* With show_background the card's `background` is used; without one, the area's picture. */
  _updateBackground(area) {
    const c = this._config;
    const el = this._bgEl;
    if (!el) return;
    let value = "";
    if (c.show_background) value = (typeof c.background === "string" && c.background.trim()) || (area && area.picture) || "";
    if (value === this._bgKey) return;
    this._bgKey = value;
    el.style.background = "";
    el.style.backgroundImage = "";
    if (!value) {
      el.hidden = true;
      return;
    }
    const bg = asBackgroundCss(value);
    if (bg.image) {
      el.style.backgroundImage = bg.image;
    } else {
      el.style.background = bg.css;
    }
    el.hidden = false;
  }

  _updateLine({ el, label, value, def, icon }, key) {
    const v = this._lineValue(def, key);
    if (icon && def.icon === "auto") {
      const stateObj = this._hass && this._hass.states && this._hass.states[def.entity];
      icon.hass = this._hass;
      icon.stateObj = stateObj;
      icon.hidden = !stateObj;
    }
    const body = String(v.text).trim();
    const text = body === "" ? "" : `${def.prefix || ""}${body}${def.suffix || ""}`;
    value.textContent = text;
    value.classList.toggle("error", v.error);
    let labelText = def.label || "";
    if (def.label === "auto") {
      const st = def.entity && this._hass && this._hass.states && this._hass.states[def.entity];
      labelText = st && st.attributes && st.attributes.friendly_name ? String(st.attributes.friendly_name) : "";
    }
    label.textContent = labelText;
    label.hidden = !labelText;
    el.hidden = text === "" && !labelText;
  }
}

if (!customElements.get("area-summary-card")) customElements.define("area-summary-card", AreaSummaryCard);

/* ------------------------------------------------------------------ editor */

const AS_LABELS = {
  area: "Area",
  name: "Name",
  icon: "Icon",
  align: "Alignment",
  vertical_align: "Vertical alignment",
  name_size: "Name size",
  line_height: "Name line height",
  show_icon: "Show the icon",
  height: "Height",
  padding: "Padding",
  margin: "Margin",
  show_background: "Show a background",
  background: "Background",
  background_opacity: "Background opacity",
  tap_action: "Tap action on the name",
  disable_tap_actions: "Disable all tap actions",
  show_sensors: "Show sensors",
  sensor_size: "Sensor size",
  sensor_width: "Width of the sensors",
  heading_width: "Width of the card",
  status_size: "Status size",
  status_max_height: "Maximum height",
  sensor_tap_action: "Tap action on the sensors",
  attribute: "Attribute",
  label: "Label",
  prefix: "Before the value",
  suffix: "After the value",
  auto_icon: "Use the entity's own icon",
  template: "Template",
  for_each: "One row per item of a list",
  empty: "Text when the list is empty",
  occupancy_entity: "Occupancy sensor",
  glow_color: "Color",
  glow_strength: "Strength",
  glow_pulse: "Pulse length",
  glow_edge: "Edge",
  glow_size: "Size",
  glow_style: "Style",
  glow_contain: "Keep inside the card",
};

const AS_HELPERS = {
  area: "Shows the area's name. Leave empty if you give a name.",
  name: "Your own text. A template works, for example a greeting that follows the time of day.",
  icon: "Leave empty to use the area's own icon. It is shown before the name when Show the icon is on.",
  show_icon: "Shows the icon (this field, or else the area's icon) before the name.",
  margin: "Space around the card: a number of pixels (all sides) or one to four CSS lengths such as 0 -8px 0 0 (negatives are allowed, for example to bleed past the section). Leave empty for none.",
  padding: "Space inside the card: a number of pixels (all sides) or CSS shorthand such as 12px 16px 0 (top, sides, bottom). Leave empty for 0 16px.",
  height: "Leave empty for the height the layout gives the card. Any CSS length, or a number of pixels. Use rows: auto in the layout options.",
  show_background: "Shows an image behind the card: the background below, or else the area's picture.",
  background: "An image path or URL, for example /local/kitchen.jpg, or any CSS background such as a gradient. Leave empty to use the area's picture.",
  background_opacity: "How strongly the background shows, in percent.",
  show_sensors: "On shows the sensors above the name. Off shows the heading card there instead. Both can be set up, only one is shown.",
  align: "Where the text sits.",
  vertical_align: "Where the content sits when the card is taller than it needs to be (set the card's rows in the layout options). Name keeps the name at the exact middle of the card, with what is above and below it growing outward, so the name is at the same height on every page.",
  name_size: "Any CSS length, or a number of pixels.",
  line_height: "A number such as 1.1.",
  tap_action: "What happens when you tap the name.",
  disable_tap_actions: "Turns off every tap action in the card (name, sensors and status lines), so a tap goes to whatever holds the card, for example a navigation card tile. The actions stay in the configuration.",
  sensor_size: "Size of the sensors above the name.",
  sensor_width: "Leave empty for the full width. Any CSS length, or a number of pixels. A narrower row follows the alignment.",
  heading_width: "Leave empty for the full width. Any CSS length, or a number of pixels. A narrower card follows the alignment.",
  status_size: "Any CSS length, or a number of pixels.",
  status_max_height: "Leave empty for no limit. The lines scroll when they are taller than this.",
  sensor_tap_action: "Used by every sensor that has no tap action of its own.",
  attribute: "Show this attribute instead of the state.",
  label: "Text before the value. auto uses the entity's name.",
  template: "Shown instead of the entity's value. Leave empty to show the entity.",
  for_each: "Needs an attribute that holds a list. Write the row with {Field} names from each item, for example {Event}: {Headline} ({value} for a plain list).",
  empty: "Shown when the list has no items.",
  occupancy_entity: "The glow pulses behind the name while any of these is on. Leave empty for no glow.",
  glow_color: "Any CSS color, for example green, #ffc45a or var(--primary-color). The default is your theme's color for an occupancy sensor that is on (the same variables as the entity control card, most specific first).",
  glow_strength: "How bright the glow is, in percent.",
  glow_pulse: "Seconds for one full pulse.",
  glow_edge: "How soft the edge of the glow is.",
  glow_size: "Leave empty to follow the name size. A number (pixels) or any CSS length.",
  glow_contain: "Clip the glow to the card, so it cannot spill over its neighbours.",
  glow_style: "Extra CSS for the glow, for example: translate: 20px -10px",
};

const AS_MAIN_KEYS = ["area", "name", "icon", "show_sensors", "align", "vertical_align", "name_size", "line_height", "show_icon", "height", "padding", "margin", "show_background", "background", "background_opacity", "tap_action", "disable_tap_actions"];
const AS_SENSOR_KEYS = ["sensor_size", "sensor_width", "sensor_tap_action"];
const AS_HEAD_KEYS = ["heading_width"];
const AS_STATUS_KEYS = ["status_size", "status_max_height"];
const AS_GLOW_KEYS = ["glow_color", "glow_strength", "glow_pulse", "glow_edge", "glow_size", "glow_style", "glow_contain"];
const AS_SENSOR_FIELDS = ["attribute", "label", "prefix", "suffix", "icon", "template", "tap_action"];
const AS_LINE_FIELDS = [...AS_SENSOR_FIELDS, "for_each", "empty"];

/* A list of entity rows: an entity picker with a drag handle, remove and edit buttons, and a drill-in editor
 * for one row with a back button. Used for the sensors and for the status lines. */
class AreaSummaryLineList extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._kind = "sensors";
    this._lines = [];
    this._hass = null;
    this._editing = null;
    this._yamlMode = false;
    this._json = null;
    this._built = false;
    this._area = "";
  }

  /* The card's area: the add picker can list only the entities that belong to it. */
  set area(area) {
    this._area = area || "";
    if (this._built) this._applyFilter();
  }

  /* An entity is in the area through its own area, or else through its device's. */
  _inArea(entityId) {
    const h = this._hass;
    if (!h || !this._area) return true;
    const reg = h.entities && h.entities[entityId];
    const dev = reg && reg.device_id && h.devices ? h.devices[reg.device_id] : null;
    const area = (reg && reg.area_id) || (dev && dev.area_id) || null;
    return area === this._area;
  }

  _applyFilter() {
    /* The add picker lists only the entities of the card's area (none of this applies without an area). For
       anything else, put the entity in the YAML. The occupancy list also lists only occupancy sensors. */
    this._addPicker.entityFilter = this._area ? (stateObj) => this._inArea(stateObj && stateObj.entity_id ? stateObj.entity_id : stateObj) : undefined;
    if (this._kind === "occupancy") {
      this._addPicker.includeDomains = ["binary_sensor"];
      this._addPicker.includeDeviceClasses = ["occupancy"];
    } else {
      this._addPicker.includeDomains = undefined;
      this._addPicker.includeDeviceClasses = undefined;
    }
  }

  set kind(kind) {
    this._kind = kind;
    if (this._built) {
      this._head();
      this._applyFilter();
    }
  }

  set hass(hass) {
    this._hass = hass;
    for (const el of this.shadowRoot.querySelectorAll("ha-form, ha-entity-picker, ha-yaml-editor")) el.hass = hass;
  }

  set lines(lines) {
    this._lines = Array.isArray(lines) ? lines : [];
    if (!this._built) this._build();
    const json = JSON.stringify(this._lines);
    if (json === this._json) return;
    this._json = json;
    this._renderList();
    if (this._editing !== null && !this._keep) this._renderSub();
    this._keep = false;
    this._showView();
  }

  get _isStatus() {
    return this._kind === "status";
  }

  _obj(entry) {
    return typeof entry === "string" ? { entity: entry } : { ...entry };
  }

  _build() {
    this._built = true;
    this.shadowRoot.innerHTML = `
      <style>
        .title { font-weight: 500; margin: 8px 0 4px; }
        .row { display: flex; align-items: center; gap: 4px; margin-bottom: 8px; }
        .row .handle { cursor: grab; color: var(--secondary-text-color); display: inline-flex; padding: 4px; }
        .row ha-entity-picker { flex: 1; min-width: 0; }
        .iconbtn { appearance: none; background: none; border: 0; border-radius: 50%; width: 40px; height: 40px; padding: 0; display: inline-flex; align-items: center; justify-content: center; cursor: pointer; color: var(--secondary-text-color); }
        .iconbtn:hover { background: var(--secondary-background-color); }
        .subhead { display: flex; align-items: center; gap: 4px; margin-bottom: 8px; }
        .subhead .subtitle { flex: 1; font-size: 16px; font-weight: 500; }
        .subyaml, ha-form { display: block; }
        .add { margin: 8px 0 16px; }
        .add ha-entity-picker { display: block; }
        [hidden] { display: none !important; }
      </style>
      <div class="listview">
        <div class="title"></div>
        <ha-sortable handle-selector=".handle"><div class="list"></div></ha-sortable>
        <div class="add"></div>
      </div>
      <div class="subview" hidden>
        <div class="subhead">
          <button class="iconbtn back" title="Back"><ha-icon icon="mdi:arrow-left"></ha-icon></button>
          <span class="subtitle"></span>
          <button class="iconbtn codetoggle"><ha-icon icon="mdi:code-braces"></ha-icon></button>
        </div>
        <div class="subbody"></div>
      </div>`;
    const q = (sel) => this.shadowRoot.querySelector(sel);
    this._listEl = q(".list");
    q("ha-sortable").addEventListener("item-moved", (ev) => this._moved(ev));
    q(".back").addEventListener("click", () => this._back());
    q(".codetoggle").addEventListener("click", () => {
      this._yamlMode = !this._yamlMode;
      this._renderSub();
    });
    this._addPicker = document.createElement("ha-entity-picker");
    this._addPicker.addEventListener("value-changed", (ev) => this._added(ev));
    if (this._hass) this._addPicker.hass = this._hass;
    q(".add").appendChild(this._addPicker);
    this._head();
    this._applyFilter();
  }

  _head() {
    this.shadowRoot.querySelector(".title").textContent = this._isStatus ? "Status lines" : this._kind === "occupancy" ? "Occupancy sensors" : "Individual sensor entities";
    this.shadowRoot.querySelector(".subtitle").textContent = this._isStatus ? "Status line editor" : "Sensor editor";
  }

  _emit(lines) {
    this._lines = lines;
    this._json = JSON.stringify(lines);
    this.dispatchEvent(new CustomEvent("lines-changed", { detail: { lines }, bubbles: true, composed: true }));
  }

  _showView() {
    const editing = this._editing !== null && this._editing < this._lines.length;
    if (!editing) this._editing = null;
    this.shadowRoot.querySelector(".listview").hidden = editing;
    this.shadowRoot.querySelector(".subview").hidden = !editing;
  }

  _renderList() {
    this._addPicker.value = "";
    this._listEl.innerHTML = "";
    this._lines.forEach((entry, i) => {
      const obj = this._obj(entry);
      const row = document.createElement("div");
      row.className = "row";
      row.innerHTML = '<span class="handle"><ha-icon icon="mdi:drag"></ha-icon></span>';
      const picker = document.createElement("ha-entity-picker");
      picker.className = "picker";
      picker.value = obj.entity || "";
      if (this._hass) picker.hass = this._hass;
      picker.addEventListener("value-changed", (ev) => this._entityChanged(i, ev));
      row.appendChild(picker);
      const rm = document.createElement("button");
      rm.className = "iconbtn remove";
      rm.title = "Remove";
      rm.innerHTML = '<ha-icon icon="mdi:close"></ha-icon>';
      rm.addEventListener("click", () => this._remove(i));
      const ed = document.createElement("button");
      ed.className = "iconbtn edit";
      ed.title = "Edit";
      ed.innerHTML = '<ha-icon icon="mdi:pencil"></ha-icon>';
      ed.addEventListener("click", () => this._edit(i));
      if (this._kind === "occupancy") row.append(rm);
      else row.append(rm, ed);
      const wrap = document.createElement("div");
      wrap.className = "item";
      wrap.appendChild(row);
      this._listEl.appendChild(wrap);
    });
  }

  _edit(i) {
    this._editing = i;
    this._yamlMode = false;
    this._renderSub();
    this._showView();
  }

  _back() {
    this._editing = null;
    this._showView();
  }

  _schema(data) {
    const schema = [
      { name: "entity", required: true, selector: { entity: {} } },
      { name: "auto_icon", selector: { boolean: {} } },
      ...(data.auto_icon ? [] : [{ name: "icon", selector: { icon: {} }, context: { icon_entity: "entity" } }]),
      { name: "label", selector: { text: {} } },
      { name: "attribute", selector: { attribute: {} }, context: { filter_entity: "entity" } },
      { name: "prefix", selector: { text: {} } },
      { name: "suffix", selector: { text: {} } },
      { name: "template", selector: { template: {} } },
    ];
    if (this._isStatus) {
      schema.push({ name: "for_each", selector: { text: {} } }, { name: "empty", selector: { text: {} } });
    }
    schema.push({ type: "expandable", title: "Interactions", icon: "mdi:gesture-tap", schema: [{ name: "tap_action", selector: { ui_action: {} } }] });
    return schema;
  }

  _renderSub() {
    const body = this.shadowRoot.querySelector(".subbody");
    body.innerHTML = "";
    if (this._editing === null) return;
    const obj = this._obj(this._lines[this._editing] || {});
    const toggle = this.shadowRoot.querySelector(".codetoggle");
    toggle.innerHTML = `<ha-icon icon="${this._yamlMode ? "mdi:list-box-outline" : "mdi:code-braces"}"></ha-icon>`;
    toggle.title = this._yamlMode ? "Show visual editor" : "Show code editor";
    if (this._yamlMode) {
      const y = document.createElement(customElements.get("ha-yaml-editor") ? "ha-yaml-editor" : "textarea");
      y.className = "subyaml";
      if (y.tagName === "TEXTAREA") {
        y.value = JSON.stringify(obj, null, 2);
        y.addEventListener("change", () => {
          try {
            this._subYaml({ stopPropagation() {}, detail: { value: JSON.parse(y.value) } });
          } catch (err) {
            /* keep typing */
          }
        });
      } else {
        y.defaultValue = obj;
        if (this._hass) y.hass = this._hass;
        y.addEventListener("value-changed", (ev) => this._subYaml(ev));
      }
      body.appendChild(y);
      return;
    }
    const form = document.createElement("ha-form");
    form.className = "subform";
    form.computeLabel = (s) => AS_LABELS[s.name] || s.name;
    form.computeHelper = (s) => AS_HELPERS[s.name];
    const data = {};
    for (const k of ["entity", ...AS_LINE_FIELDS]) if (obj[k] !== undefined) data[k] = obj[k];
    if (obj.icon === "auto") {
      data.auto_icon = true;
      delete data.icon;
    }
    form.data = data;
    form.schema = this._schema(data);
    if (this._hass) form.hass = this._hass;
    form.addEventListener("value-changed", (ev) => this._fieldsChanged(this._editing, ev));
    body.appendChild(form);
  }

  _subYaml(ev) {
    ev.stopPropagation();
    const d = ev.detail || {};
    if (d.isValid === false || !d.value || typeof d.value !== "object" || Array.isArray(d.value)) return;
    if (!d.value.entity && !d.value.template) return;
    const lines = this._lines.slice();
    lines[this._editing] = d.value;
    this._keep = true;
    this._emit(lines);
  }

  _fieldsChanged(i, ev) {
    ev.stopPropagation();
    const value = ev.detail && ev.detail.value;
    if (!value) return;
    const lines = this._lines.slice();
    const obj = this._obj(lines[i]);
    if (value.entity) obj.entity = value.entity;
    for (const k of AS_LINE_FIELDS) delete obj[k];
    for (const k of AS_LINE_FIELDS) {
      let v = value[k];
      if (k === "icon" && value.auto_icon) v = "auto";
      if (v === undefined || v === null || v === "") continue;
      if (k === "tap_action" && v.action === "none" && Object.keys(v).length === 1) continue;
      obj[k] = v;
    }
    lines[i] = obj;
    this._emit(lines);
    /* The icon field appears or goes away with the auto icon switch. */
    const form = this.shadowRoot.querySelector(".subform");
    if (form && Boolean(value.auto_icon) !== Boolean(form.data && form.data.auto_icon)) this._renderSub();
  }

  _entityChanged(i, ev) {
    ev.stopPropagation();
    const value = ev.detail && ev.detail.value;
    if (!value) {
      /* A cleared picker is ignored: the remove button is for removing. */
      ev.target.value = this._obj(this._lines[i]).entity || "";
      return;
    }
    const lines = this._lines.slice();
    const was = lines[i];
    const obj = this._obj(was);
    obj.entity = value;
    lines[i] = typeof was === "string" && Object.keys(obj).length === 1 ? value : obj;
    this._emit(lines);
  }

  _added(ev) {
    ev.stopPropagation();
    const value = ev.detail && ev.detail.value;
    if (!value) return;
    // A line added in the editor shows the entity's own icon (it can be turned off per line).
    this._emit(this._lines.concat([this._kind === "occupancy" ? value : { entity: value, icon: "auto" }]));
    this._renderList();
  }

  _remove(i) {
    const lines = this._lines.slice();
    lines.splice(i, 1);
    this._emit(lines);
    this._renderList();
  }

  _moved(ev) {
    ev.stopPropagation();
    const { oldIndex, newIndex } = ev.detail || {};
    if (oldIndex === undefined || newIndex === undefined || oldIndex === newIndex) return;
    const lines = this._lines.slice();
    const [item] = lines.splice(oldIndex, 1);
    lines.splice(newIndex, 0, item);
    this._emit(lines);
    this._renderList();
  }
}

if (!customElements.get("area-summary-line-list")) customElements.define("area-summary-line-list", AreaSummaryLineList);

class AreaSummaryCardEditor extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = { type: "custom:area-summary-card" };
    this._hass = null;
    this._built = false;
    this._tab = "main";
  }

  setConfig(config) {
    this._config = config || { type: "custom:area-summary-card" };
    if (!this._built) this._build();
    this._refresh();
  }

  set hass(hass) {
    this._hass = hass;
    for (const el of this.shadowRoot.querySelectorAll("ha-form, area-summary-line-list, hui-card-picker, hui-card-element-editor, ha-yaml-editor")) el.hass = hass;
  }

  _select(opts) {
    return { select: { mode: "dropdown", options: opts } };
  }

  _mainSchema() {
    return [
      { name: "area", selector: { area: {} } },
      {
        type: "expandable",
        title: "Content",
        icon: "mdi:text",
        schema: [
          { name: "name", selector: { text: { multiline: true } } },
          { name: "icon", selector: { icon: {} } },
        ],
      },
      {
        type: "expandable",
        title: "Features",
        icon: "mdi:tune-variant",
        schema: [{ name: "show_sensors", selector: { boolean: {} } }],
      },
      {
        type: "expandable",
        title: "Appearance",
        icon: "mdi:palette-outline",
        schema: [
          {
            name: "align",
            selector: this._select([
              { value: "left", label: "Left" },
              { value: "center", label: "Center" },
              { value: "right", label: "Right" },
            ]),
          },
          {
            name: "vertical_align",
            selector: this._select([
              { value: "top", label: "Top" },
              { value: "center", label: "Center" },
              { value: "bottom", label: "Bottom" },
              { value: "name", label: "Keep the name centered" },
            ]),
          },
          { name: "name_size", selector: { text: {} } },
          { name: "line_height", selector: { text: {} } },
          { name: "show_icon", selector: { boolean: {} } },
          { name: "height", selector: { text: {} } },
          { name: "padding", selector: { text: {} } },
          { name: "margin", selector: { text: {} } },
          { name: "show_background", selector: { boolean: {} } },
          { name: "background", selector: { text: {} } },
          { name: "background_opacity", selector: { number: { min: 0, max: 100, step: 5, mode: "slider", unit_of_measurement: "%" } } },
        ],
      },
      {
        type: "expandable",
        title: "Interactions",
        icon: "mdi:gesture-tap",
        schema: [{ name: "tap_action", selector: { ui_action: {} } }, { name: "disable_tap_actions", selector: { boolean: {} } }],
      },
    ];
  }

  _headSchema() {
    return [
      {
        type: "expandable",
        title: "Appearance",
        icon: "mdi:palette-outline",
        schema: [{ name: "heading_width", selector: { text: {} } }],
      },
    ];
  }

  _occupancySchema() {
    return [
      {
        type: "expandable",
        title: "Appearance",
        icon: "mdi:palette-outline",
        schema: [
          { name: "glow_color", selector: { text: {} } },
          { name: "glow_strength", selector: { number: { min: 0, max: 100, step: 5, mode: "slider", unit_of_measurement: "%" } } },
          { name: "glow_pulse", selector: { number: { min: 1, max: 30, step: 0.5, mode: "slider", unit_of_measurement: "s" } } },
          {
            name: "glow_edge",
            selector: this._select([
              { value: "soft", label: "Soft" },
              { value: "medium", label: "Medium" },
              { value: "crisp", label: "Crisp" },
            ]),
          },
          { name: "glow_size", selector: { text: {} } },
          { name: "glow_style", selector: { text: { multiline: true } } },
          { name: "glow_contain", selector: { boolean: {} } },
        ],
      },
    ];
  }

  _statusSchema() {
    return [
      {
        type: "expandable",
        title: "Appearance",
        icon: "mdi:palette-outline",
        schema: [
          { name: "status_size", selector: { text: {} } },
          { name: "status_max_height", selector: { text: {} } },
        ],
      },
    ];
  }

  _sensorsSchema() {
    return [
      {
        type: "expandable",
        title: "Appearance",
        icon: "mdi:palette-outline",
        schema: [
          { name: "sensor_size", selector: { text: {} } },
          { name: "sensor_width", selector: { text: {} } },
        ],
      },
      {
        type: "expandable",
        title: "Interactions",
        icon: "mdi:gesture-tap",
        schema: [{ name: "sensor_tap_action", selector: { ui_action: {} } }],
      },
    ];
  }

  _computeLabel = (s) => AS_LABELS[s.name] || s.name;
  _computeHelper = (s) => {
    /* Expandable groups have no name; Home Assistant asks for their helper too. */
    const name = typeof s.name === "string" ? s.name : "";
    const h = AS_HELPERS[name];
    const d = name.startsWith("glow_") ? AS_GLOW_DEFAULTS[name.slice(5)] : AS_DEFAULTS[name];
    if (h && d !== undefined && d !== "") return `${h} (Default: ${d})`;
    return h;
  };

  _build() {
    this._built = true;
    this.shadowRoot.innerHTML = `
      <style>
        .tabs { display: flex; border-bottom: 1px solid var(--divider-color); margin-bottom: 16px; overflow-x: auto; }
        .tab { appearance: none; background: none; border: 0; border-bottom: 2px solid transparent; color: var(--secondary-text-color); font: inherit; font-weight: 500; letter-spacing: 0.08em; text-transform: uppercase; padding: 12px 16px; cursor: pointer; flex: 0 0 auto; }
        .tab.active { color: var(--primary-color); border-bottom-color: var(--primary-color); }
        .title { font-weight: 500; margin: 8px 0 4px; }
        .help { color: var(--secondary-text-color); font-size: 12px; margin-bottom: 8px; }
        .notice { background: var(--secondary-background-color); border-left: 4px solid var(--primary-color); border-radius: 4px; padding: 12px 16px; margin-bottom: 16px; font-size: 14px; }
        .iconbtn { appearance: none; background: none; border: 0; border-radius: 50%; width: 40px; height: 40px; padding: 0; display: inline-flex; align-items: center; justify-content: center; cursor: pointer; color: var(--secondary-text-color); }
        .iconbtn:hover { background: var(--secondary-background-color); }
        .headhead { display: flex; align-items: center; padding: 0 0 8px; }
        .headhead .grow { flex: 1; }
        ha-form { display: block; }
        [hidden] { display: none !important; }
      </style>
      <div class="tabs">
        <button class="tab main" data-tab="main">Main</button>
        <button class="tab sensors" data-tab="sensors">Sensors</button>
        <button class="tab heading" data-tab="heading">Heading</button>
        <button class="tab status" data-tab="status">Status</button>
        <button class="tab occupancy" data-tab="occupancy">Occupancy</button>
      </div>
      <div class="pane main-pane"><ha-form class="mainform"></ha-form></div>
      <div class="pane sensors-pane" hidden>
        <div class="notice off" hidden>Not shown right now: Show sensors is off, so the heading card is shown instead.</div>
        <area-summary-line-list class="sensorlist"></area-summary-line-list>
        <ha-form class="sensorsform"></ha-form>
      </div>
      <div class="pane status-pane" hidden>
        <area-summary-line-list class="statuslist"></area-summary-line-list>
        <ha-form class="statusform"></ha-form>
      </div>
      <div class="pane occupancy-pane" hidden>
        <div class="help">The glow pulses behind the name while any of these is on. Leave empty for no glow.</div>
        <area-summary-line-list class="occlist"></area-summary-line-list>
        <ha-form class="occform"></ha-form>
      </div>
      <div class="pane heading-pane" hidden>
        <div class="notice off" hidden>Not shown right now: Show sensors is on, so the sensors are shown instead.</div>
        <div class="notice">The card shown above the name instead of the sensors (turn Show sensors off to show it). Any card works, for example a weather card.</div>
        <div class="headhead" hidden>
          <button class="iconbtn headtoggle" title="Show code editor"><ha-icon icon="mdi:code-braces"></ha-icon></button>
          <span class="grow"></span>
          <button class="iconbtn headdelete" title="Remove the card"><ha-icon icon="mdi:delete"></ha-icon></button>
        </div>
        <div class="headbody"></div>
        <ha-form class="headform"></ha-form>
      </div>`;
    for (const t of this.shadowRoot.querySelectorAll(".tab")) {
      t.addEventListener("click", () => {
        this._tab = t.dataset.tab;
        this._showTab();
      });
    }
    const q = (sel) => this.shadowRoot.querySelector(sel);
    this._mainForm = q(".mainform");
    this._sensorsForm = q(".sensorsform");
    this._statusForm = q(".statusform");
    this._headForm = q(".headform");
    this._occForm = q(".occform");
    for (const f of [this._mainForm, this._sensorsForm, this._statusForm, this._headForm, this._occForm]) {
      f.computeLabel = this._computeLabel;
      f.computeHelper = this._computeHelper;
      if (this._hass) f.hass = this._hass;
    }
    this._mainForm.schema = this._mainSchema();
    this._sensorsForm.schema = this._sensorsSchema();
    this._statusForm.schema = this._statusSchema();
    this._headForm.schema = this._headSchema();
    this._occForm.schema = this._occupancySchema();
    this._occForm.addEventListener("value-changed", (ev) => this._occupancyChanged(ev));
    this._statusForm.addEventListener("value-changed", (ev) => this._optionsChanged(ev, AS_STATUS_KEYS));
    this._headForm.addEventListener("value-changed", (ev) => this._optionsChanged(ev, AS_HEAD_KEYS));
    this._mainForm.addEventListener("value-changed", (ev) => this._optionsChanged(ev, AS_MAIN_KEYS));
    this._sensorsForm.addEventListener("value-changed", (ev) => this._optionsChanged(ev, AS_SENSOR_KEYS));
    this._sensorList = q(".sensorlist");
    this._statusList = q(".statuslist");
    this._sensorList.kind = "sensors";
    this._statusList.kind = "status";
    this._occList = q(".occlist");
    this._occList.kind = "occupancy";
    for (const [el, key] of [[this._sensorList, "sensors"], [this._statusList, "status"], [this._occList, "occupancy"]]) {
      if (this._hass) el.hass = this._hass;
      el.addEventListener("lines-changed", (ev) => {
        ev.stopPropagation();
        this._listChanged(key, ev.detail.lines);
      });
    }
    q(".headtoggle").addEventListener("click", () => {
      if (this._headEditor && this._headEditor.toggleMode) this._headEditor.toggleMode();
    });
    q(".headdelete").addEventListener("click", () => this._headChanged(null));
    this._showTab();
  }

  /* Sensors (the default) or the heading card sit above the name. A config from before show_sensors
     existed, with a card and no sensors, keeps showing its card. */
  _showSensors() {
    const v = this._config.show_sensors;
    if (v !== undefined && v !== null) return v !== false && v !== "false";
    return !(this._headCard() && !this._sensors().length);
  }

  _headCard() {
    const c = this._config.heading_card;
    return c && typeof c === "object" ? c : null;
  }

  _showTab() {
    const q = (sel) => this.shadowRoot.querySelector(sel);
    const sensors = this._showSensors();
    q(".sensors-pane > .notice.off").hidden = sensors;
    q(".heading-pane .notice.off").hidden = !sensors;
    q(".main-pane").hidden = this._tab !== "main";
    q(".sensors-pane").hidden = this._tab !== "sensors";
    q(".status-pane").hidden = this._tab !== "status";
    q(".heading-pane").hidden = this._tab !== "heading";
    q(".occupancy-pane").hidden = this._tab !== "occupancy";
    for (const t of this.shadowRoot.querySelectorAll(".tab")) t.classList.toggle("active", t.dataset.tab === this._tab);
  }

  _optionData(keys) {
    const data = {};
    for (const key of keys) {
      let v = this._config[key];
      if (v === undefined || v === null) v = AS_DEFAULTS[key];
      if (v !== undefined) data[key] = v;
    }
    if (keys.includes("show_sensors")) data.show_sensors = this._showSensors();
    return data;
  }

  _sensors() {
    const raw = this._config.sensors;
    if (raw === undefined || raw === null) return [];
    return Array.isArray(raw) ? raw : [raw];
  }

  _asObject(entry) {
    return typeof entry === "string" ? { entity: entry } : { ...entry };
  }

  _refresh(source) {
    if (source !== this._mainForm) this._mainForm.data = this._optionData(AS_MAIN_KEYS);
    if (source !== this._sensorsForm) this._sensorsForm.data = this._optionData(AS_SENSOR_KEYS);
    if (source !== this._statusForm) this._statusForm.data = this._optionData(AS_STATUS_KEYS);
    if (source !== this._headForm) this._headForm.data = this._optionData(AS_HEAD_KEYS);
    if (source !== this._occForm) this._occForm.data = this._occupancyData();
    this._sensorList.area = this._config.area || "";
    this._statusList.area = this._config.area || "";
    this._occList.area = this._config.area || "";
    this._occList.lines = this._occEntities();
    this._sensorList.lines = this._sensors();
    this._statusList.lines = this._status();
    this._renderHeading();
    this._showTab();
  }

  _occEntities() {
    const occ = asIsObject(this._config.occupancy) ? this._config.occupancy : {};
    return Array.isArray(occ.entity) ? occ.entity : occ.entity ? [occ.entity] : [];
  }

  /* occupancy: { entity, options } is shown to the form as flat glow_* fields; the sensors are the list. */
  _occupancyData() {
    const occ = asIsObject(this._config.occupancy) ? this._config.occupancy : {};
    const opts = asIsObject(occ.options) ? occ.options : {};
    const data = {};
    for (const k of Object.keys(AS_GLOW_DEFAULTS)) data[`glow_${k}`] = opts[k] !== undefined && opts[k] !== null ? opts[k] : AS_GLOW_DEFAULTS[k];
    return data;
  }

  _occupancyChanged(ev) {
    ev.stopPropagation();
    const value = ev.detail && ev.detail.value;
    if (!value) return;
    const out = { ...this._config };
    const ent = this._occEntities();
    const options = {};
    for (const k of Object.keys(AS_GLOW_DEFAULTS)) {
      const v = value[`glow_${k}`];
      if (v === undefined || v === null || v === "" || String(v) === String(AS_GLOW_DEFAULTS[k])) continue;
      options[k] = v;
    }
    this._setOccupancy(out, ent, options);
    this._fire(out, ev.currentTarget || this._occForm, value);
  }

  /* Options are kept while no sensor is chosen yet, so changing them first is not lost. */
  _setOccupancy(out, ent, options) {
    if (!ent.length && !Object.keys(options).length) delete out.occupancy;
    else {
      out.occupancy = {};
      if (ent.length) out.occupancy.entity = ent.length === 1 ? ent[0] : ent;
      if (Object.keys(options).length) out.occupancy.options = options;
    }
  }

  _status() {
    const raw = this._config.status;
    if (raw === undefined || raw === null) return [];
    return Array.isArray(raw) ? raw : [raw];
  }

  _listChanged(key, lines) {
    if (key === "occupancy") {
      const out = { ...this._config };
      const occ = asIsObject(out.occupancy) ? out.occupancy : {};
      this._setOccupancy(out, lines.filter((e) => typeof e === "string" && e), asIsObject(occ.options) ? occ.options : {});
      this._fire(out);
      return;
    }
    const out = { ...this._config };
    if (lines.length) out[key] = lines;
    else delete out[key];
    this._fire(out);
  }

  _optionsChanged(ev, keys) {
    ev.stopPropagation();
    const value = ev.detail && ev.detail.value;
    if (!value) return;
    const out = { ...this._config };
    for (const key of keys) delete out[key];
    for (const key of keys) {
      const v = value[key];
      if (key === "show_sensors") {
        /* Only written when it is not the default, or when an older card-only config needs it to stay explicit. */
        if (v === false) out.show_sensors = false;
        else if (this._headCard() && !this._sensors().length) out.show_sensors = true;
        continue;
      }
      if (v === undefined || v === null || v === "") continue;
      if (AS_DEFAULTS[key] !== undefined && String(v) === String(AS_DEFAULTS[key])) continue;
      if ((key === "tap_action" || key === "sensor_tap_action") && v.action === "none" && Object.keys(v).length === 1) continue;
      out[key] = v;
    }
    this._fire(out, ev.currentTarget || null, value);
  }

  /* The heading card: Home Assistant's card editor, or a card picker when none is set. */
  _renderHeading() {
    const body = this.shadowRoot.querySelector(".headbody");
    const head = this.shadowRoot.querySelector(".headhead");
    const card = this._headCard();
    const json = JSON.stringify(card);
    if (json === this._headJson && this._headBuilt) return;
    if (this._headBuilt && json === this._headEmitted) {
      this._headJson = json;
      return;
    }
    this._headJson = json;
    this._headBuilt = true;
    body.innerHTML = "";
    this._headEditor = null;
    head.hidden = !card;
    if (!card) {
      if (customElements.get("hui-card-picker")) {
        const picker = document.createElement("hui-card-picker");
        if (this._hass) picker.hass = this._hass;
        if (this._lovelace) picker.lovelace = this._lovelace;
        picker.addEventListener("config-changed", (ev) => {
          ev.stopPropagation();
          if (ev.detail && ev.detail.config) this._headChanged(ev.detail.config);
        });
        body.appendChild(picker);
      } else {
        body.appendChild(this._headYaml(null));
      }
      return;
    }
    if (customElements.get("hui-card-element-editor")) {
      const ed = document.createElement("hui-card-element-editor");
      if (this._hass) ed.hass = this._hass;
      if (this._lovelace) ed.lovelace = this._lovelace;
      ed.value = card;
      ed.addEventListener("config-changed", (ev) => {
        ev.stopPropagation();
        const d = ev.detail || {};
        if (!d.config) return;
        this._headEmitted = JSON.stringify(d.config);
        this._headChanged(d.config);
        const t = this.shadowRoot.querySelector(".headtoggle");
        if (t && d.guiModeAvailable !== undefined) t.disabled = !d.guiModeAvailable;
      });
      ed.addEventListener("GUImode-changed", (ev) => {
        ev.stopPropagation();
        const d = ev.detail || {};
        const t = this.shadowRoot.querySelector(".headtoggle");
        if (!t) return;
        t.disabled = d.guiModeAvailable === false;
        t.title = d.guiMode === false ? "Show visual editor" : "Show code editor";
        t.innerHTML = `<ha-icon icon="${d.guiMode === false ? "mdi:list-box-outline" : "mdi:code-braces"}"></ha-icon>`;
      });
      this._headEditor = ed;
      body.appendChild(ed);
    } else {
      body.appendChild(this._headYaml(card));
    }
  }

  _headYaml(card) {
    const y = document.createElement(customElements.get("ha-yaml-editor") ? "ha-yaml-editor" : "textarea");
    y.className = "subyaml";
    const handle = (value) => {
      if (value === null || value === undefined || (asIsObject(value) && !Object.keys(value).length)) this._headChanged(null);
      else if (asIsObject(value) && typeof value.type === "string") {
        this._headEmitted = JSON.stringify(value);
        this._headChanged(value);
      }
    };
    if (y.tagName === "TEXTAREA") {
      y.value = card ? JSON.stringify(card, null, 2) : "";
      y.addEventListener("change", () => {
        try {
          handle(y.value.trim() ? JSON.parse(y.value) : null);
        } catch (err) {
          /* keep typing */
        }
      });
    } else {
      y.defaultValue = card;
      if (this._hass) y.hass = this._hass;
      y.addEventListener("value-changed", (ev) => {
        ev.stopPropagation();
        if (ev.detail && ev.detail.isValid !== false) handle(ev.detail.value);
      });
    }
    return y;
  }

  _headChanged(card) {
    const out = { ...this._config };
    if (card) out.heading_card = card;
    else delete out.heading_card;
    if (!card) this._headEmitted = null;
    this._fire(out);
  }

  set lovelace(lovelace) {
    this._lovelace = lovelace;
  }

  /* source is the form the change came from: it keeps what was typed (an empty field stays empty instead of
     snapping back to its default while you are still typing), the others are refreshed. */
  _fire(out, source, typed) {
    this._config = out;
    this.dispatchEvent(new CustomEvent("config-changed", { detail: { config: out }, bubbles: true, composed: true }));
    this._refresh(source);
    if (source && typed) source.data = typed;
  }
}

if (!customElements.get("area-summary-card-editor")) customElements.define("area-summary-card-editor", AreaSummaryCardEditor);

window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === "area-summary-card")) {
  window.customCards.push({
    type: "area-summary-card",
    name: "Area Summary Card",
    description: "A large area name or templated headline, with a card or small sensors above it and status lines below.",
    documentationURL: "https://github.com/wmandra/lovelace-area-summary-card",
    preview: true,
  });
}

console.info(
  `%c AREA-SUMMARY-CARD %c v${AS_VERSION} `,
  "color: white; background: #3b82f6; font-weight: 700;",
  "color: #3b82f6; background: white; font-weight: 700;"
);
