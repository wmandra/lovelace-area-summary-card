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
  below_size: "18px",
  chip_size: "14px",
  line_height: "1.1",
};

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

function asNormalize(config) {
  if (!asIsObject(config)) throw new Error("Invalid configuration");
  const out = { ...AS_DEFAULTS, ...config };
  if (out.above !== undefined && out.above !== null) {
    if (!asIsObject(out.above) || typeof out.above.type !== "string") {
      throw new Error("'above' must be a card configuration with a 'type'");
    }
  } else {
    delete out.above;
  }
  out.below = asNormalizeLines(out.below, "below");
  out.chips = asNormalizeLines(out.chips, "chips");
  if (out.above && out.chips.length) {
    throw new Error("Use either 'above' (a card) or 'chips', not both");
  }
  if (!AS_ALIGN.includes(out.align)) {
    throw new Error(`'align' must be one of: ${AS_ALIGN.join(", ")}`);
  }
  if (!AS_VALIGN.includes(out.vertical_align)) {
    throw new Error(`'vertical_align' must be one of: ${AS_VALIGN.join(", ")}`);
  }
  if (out.above_width !== undefined && out.above_width !== null && asLength(out.above_width) === null) {
    throw new Error("'above_width' must be a number of pixels or a CSS length");
  }
  if (out.name !== undefined && out.name !== null && typeof out.name !== "string") {
    out.name = String(out.name);
  }
  return out;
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

  static getStubConfig() {
    return { type: "custom:area-summary-card", name: "Welcome" };
  }

  setConfig(config) {
    const cfg = asNormalize(config);
    this._unsubscribeAll();
    this._tpl = {};
    this._config = cfg;
    this._build();
    this._ensureSubs();
    this._update();
  }

  set hass(hass) {
    this._hass = hass;
    if (this._aboveCard) this._aboveCard.hass = hass;
    this._ensureSubs();
    this._update();
  }

  getCardSize() {
    return 3;
  }

  getGridOptions() {
    return { columns: "full", min_columns: 3, rows: "auto" };
  }

  connectedCallback() {
    this._ensureSubs();
  }

  disconnectedCallback() {
    this._unsubscribeAll();
  }

  /* ----- build ----- */

  _build() {
    const c = this._config;
    const root = this.shadowRoot;
    root.innerHTML = `
      <style>
        :host { display: block; height: 100%; }
        .root {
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
        .chips { display: flex; flex-wrap: wrap; gap: var(--area-summary-card-chip-gap, 6px 16px); }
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
        .lines { display: flex; flex-direction: column; gap: var(--area-summary-card-line-gap, 4px); max-height: var(--area-summary-card-below-max-height, none); overflow-y: auto; overscroll-behavior: contain; scrollbar-width: thin; }
        .line {
          font-size: var(--area-summary-card-below-size, 18px);
          font-weight: var(--area-summary-card-below-weight, 400);
          line-height: 1.3;
        }
        .group { display: contents; }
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
        <div class="above"></div>
        <div class="chips" hidden></div>
        <div class="namerow" hidden><ha-icon class="nameicon" hidden></ha-icon><div class="name" hidden></div></div>
        <div class="lines" hidden></div>
      </div>`;
    const rootEl = root.querySelector(".root");
    const size = asLength(c.name_size);
    const below = asLength(c.below_size);
    const chip = asLength(c.chip_size);
    if (chip && c.chip_size !== AS_DEFAULTS.chip_size) rootEl.style.setProperty("--area-summary-card-chip-size", chip);
    const lh = c.line_height === undefined || c.line_height === null ? null : String(c.line_height);
    if (size && c.name_size !== AS_DEFAULTS.name_size) rootEl.style.setProperty("--area-summary-card-name-size", size);
    if (below && c.below_size !== AS_DEFAULTS.below_size) rootEl.style.setProperty("--area-summary-card-below-size", below);
    if (lh && c.line_height !== AS_DEFAULTS.line_height) rootEl.style.setProperty("--area-summary-card-line-height", lh);

    const bmh = asLength(c.below_max_height);
    if (bmh) rootEl.style.setProperty("--area-summary-card-below-max-height", bmh);

    const aw = asLength(c.above_width);
    if (aw) root.querySelector(".above").style.width = aw;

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
      console.error("area-summary-card: could not create the 'above' card", err);
      return null;
    }
  }

  _makeTappable(el, action, detailConfig) {
    if (!asActive(action)) return;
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
    let nameIcon = c.name_icon || "";
    if (nameIcon === "area") {
      const area = c.area && this._hass && this._hass.areas && this._hass.areas[c.area];
      nameIcon = (area && area.icon) || "";
    }
    if (nameIcon) this._nameIconEl.setAttribute("icon", nameIcon);
    this._nameIconEl.hidden = !nameIcon || head.text === "";
    this._nameRowEl.hidden = head.text === "";
    this._nameEl.classList.toggle("error", head.error);
    this._lineEls.forEach((rec, i) => (rec.group ? this._updateGroup(rec) : this._updateLine(rec, `line${i}`)));
    this._chipEls.forEach((rec, i) => (rec.group ? this._updateGroup(rec) : this._updateLine(rec, `chip${i}`)));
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
  align: "Alignment",
  vertical_align: "Vertical alignment",
  above_width: "Width of the card above",
  name_icon: "Icon next to the name",
  name_size: "Name size",
  below_size: "Text size below",
  below_max_height: "Maximum height of the lines below",
  chip_size: "Chip size",
  line_height: "Name line height",
  tap_action: "Tap action on the name",
};

const AS_HELPERS = {
  area: "Shows the area's name. Leave empty if you give a name.",
  name: "Your own text. A template works, for example a greeting that follows the time of day.",
  align: "Where the text sits.",
  vertical_align: "Where the content sits when the card is taller than it needs to be (set the card's rows in the layout options). Name keeps the name at the exact middle of the card, with what is above and below it growing outward, so the name is at the same height on every page.",
  above_width: "Leave empty for the full width. Any CSS length, or a number of pixels.",
  name_icon: "An icon shown before the name. In YAML, area uses the area's own icon.",
  name_size: "Any CSS length, or a number of pixels.",
  below_size: "Any CSS length, or a number of pixels.",
  below_max_height: "Leave empty for no limit. The lines scroll when they are taller than this.",
  chip_size: "Size of the chips above the name.",
  line_height: "A number such as 1.1.",
  tap_action: "What happens when you tap the name.",
};

class AreaSummaryCardEditor extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = { type: "custom:area-summary-card" };
    this._hass = null;
    this._built = false;
    this._last = {};
  }

  setConfig(config) {
    this._config = config || { type: "custom:area-summary-card" };
    if (!this._built) this._build();
    this._refresh();
  }

  set hass(hass) {
    this._hass = hass;
    if (this._form) this._form.hass = hass;
    for (const y of Object.values(this._yamls || {})) y.hass = hass;
  }

  _schema() {
    return [
      { name: "area", selector: { area: {} } },
      { name: "name", selector: { text: { multiline: true } } },
      {
        name: "align",
        selector: {
          select: {
            mode: "dropdown",
            options: [
              { value: "left", label: "Left" },
              { value: "center", label: "Center" },
              { value: "right", label: "Right" },
            ],
          },
        },
      },
      {
        name: "vertical_align",
        selector: {
          select: {
            mode: "dropdown",
            options: [
              { value: "top", label: "Top" },
              { value: "center", label: "Center" },
              { value: "bottom", label: "Bottom" },
              { value: "name", label: "Keep the name centered" },
            ],
          },
        },
      },
      { name: "above_width", selector: { text: {} } },
      { name: "name_icon", selector: { icon: {} } },
      { name: "name_size", selector: { text: {} } },
      { name: "below_size", selector: { text: {} } },
      { name: "below_max_height", selector: { text: {} } },
      { name: "chip_size", selector: { text: {} } },
      { name: "line_height", selector: { text: {} } },
      { name: "tap_action", selector: { ui_action: {} } },
    ];
  }

  _build() {
    this._built = true;
    this._yamls = {};
    this.shadowRoot.innerHTML = `
      <style>
        .section { margin-top: 16px; }
        .title { font-weight: 500; margin-bottom: 4px; }
        .help { color: var(--secondary-text-color); font-size: 12px; margin-bottom: 8px; }
        textarea { width: 100%; min-height: 120px; box-sizing: border-box; font-family: monospace; }
        .error { color: var(--error-color, #db4437); font-size: 12px; }
      </style>
      <ha-form></ha-form>
      <div class="section">
        <div class="title">Card above the name</div>
        <div class="help">YAML for any card, for example a weather card. Leave empty for none. Use this or the chips, not both: filling one clears the other.</div>
        <div id="above"></div>
        <div class="error" id="above-error"></div>
      </div>
      <div class="section">
        <div class="title">Chips above the name</div>
        <div class="help">YAML list of small readouts. Each: <code>entity</code>, optional <code>attribute</code>, <code>icon</code>, <code>label</code>, <code>prefix</code>, <code>suffix</code>, <code>template</code>, <code>tap_action</code>.</div>
        <div id="chips"></div>
        <div class="error" id="chips-error"></div>
      </div>
      <div class="section">
        <div class="title">Lines below the name</div>
        <div class="help">YAML list. Each line: <code>entity</code>, optional <code>attribute</code>, <code>label</code>, <code>prefix</code>, <code>suffix</code>, <code>template</code>, <code>icon</code>, <code>tap_action</code>, <code>for_each</code>, <code>empty</code> (see the README).</div>
        <div id="below"></div>
        <div class="error" id="below-error"></div>
      </div>`;
    this._form = this.shadowRoot.querySelector("ha-form");
    this._form.computeLabel = (s) => AS_LABELS[s.name] || s.name;
    this._form.computeHelper = (s) => {
      const h = AS_HELPERS[s.name];
      const d = AS_DEFAULTS[s.name];
      if (h && d !== undefined) return `${h} (Default: ${d})`;
      return h;
    };
    this._form.addEventListener("value-changed", (ev) => this._formChanged(ev));
    if (this._hass) this._form.hass = this._hass;
    for (const key of ["above", "chips", "below"]) this._buildYaml(key);
  }

  _buildYaml(key) {
    const holder = this.shadowRoot.querySelector(`#${key}`);
    if (customElements.get("ha-yaml-editor")) {
      const y = document.createElement("ha-yaml-editor");
      y.addEventListener("value-changed", (ev) => this._yamlChanged(key, ev));
      if (this._hass) y.hass = this._hass;
      holder.appendChild(y);
      this._yamls[key] = y;
    } else {
      const area = document.createElement("textarea");
      area.addEventListener("change", () => {
        try {
          const text = area.value.trim();
          this._yamlChanged(key, { stopPropagation() {}, detail: { value: text ? JSON.parse(text) : null } });
        } catch (err) {
          this.shadowRoot.querySelector(`#${key}-error`).textContent = "Must be valid JSON here.";
        }
      });
      holder.appendChild(area);
      this._yamls[key] = area;
    }
  }

  _setYaml(key, value) {
    const json = JSON.stringify(value === undefined ? null : value);
    if (json === this._last[key]) return;
    this._last[key] = json;
    const y = this._yamls[key];
    if (y.tagName === "TEXTAREA") y.value = value === undefined ? "" : JSON.stringify(value, null, 2);
    else y.defaultValue = value;
  }

  _refresh() {
    const data = {};
    for (const key of Object.keys(AS_DEFAULTS)) {
      const v = this._config[key];
      data[key] = v === undefined || v === null ? AS_DEFAULTS[key] : v;
    }
    for (const key of ["area", "name", "tap_action", "above_width"]) {
      if (this._config[key] !== undefined) data[key] = this._config[key];
    }
    this._form.data = data;
    this._form.schema = this._schema();
    this._setYaml("above", this._config.above);
    this._setYaml("chips", this._config.chips);
    this._setYaml("below", this._config.below);
  }

  _formChanged(ev) {
    ev.stopPropagation();
    const value = ev.detail && ev.detail.value;
    if (!value) return;
    const keys = [...Object.keys(AS_DEFAULTS), "area", "name", "tap_action", "above_width"];
    const out = { ...this._config };
    for (const key of keys) delete out[key];
    for (const key of keys) {
      const v = value[key];
      if (v === undefined || v === null || v === "") continue;
      if (AS_DEFAULTS[key] !== undefined && String(v) === String(AS_DEFAULTS[key])) continue;
      if (key === "tap_action" && v.action === "none" && Object.keys(v).length === 1) continue;
      out[key] = v;
    }
    this._fire(out);
  }

  _yamlChanged(key, ev) {
    ev.stopPropagation();
    const detail = ev.detail || {};
    if (detail.isValid === false) return;
    const value = detail.value;
    const error = this.shadowRoot.querySelector(`#${key}-error`);
    const out = { ...this._config };
    const empty = value === null || value === undefined || (Array.isArray(value) && value.length === 0) || (asIsObject(value) && Object.keys(value).length === 0);
    if (empty) {
      delete out[key];
    } else if (key === "above") {
      if (!asIsObject(value) || typeof value.type !== "string") {
        error.textContent = "Must be a card with a 'type'.";
        return;
      }
      out.above = value;
      delete out.chips;
    } else if (key === "chips") {
      if (!Array.isArray(value) && !asIsObject(value)) {
        error.textContent = "Must be a list of chips.";
        return;
      }
      out.chips = value;
      delete out.above;
    } else {
      if (!Array.isArray(value) && !asIsObject(value)) {
        error.textContent = "Must be a list of lines.";
        return;
      }
      out.below = value;
    }
    error.textContent = "";
    this._last[key] = JSON.stringify(out[key] === undefined ? null : out[key]);
    this._fire(out);
  }

  _fire(out) {
    this._config = out;
    this.dispatchEvent(new CustomEvent("config-changed", { detail: { config: out }, bubbles: true, composed: true }));
    this._refresh();
  }
}

if (!customElements.get("area-summary-card-editor")) customElements.define("area-summary-card-editor", AreaSummaryCardEditor);

window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === "area-summary-card")) {
  window.customCards.push({
    type: "area-summary-card",
    name: "Area Summary Card",
    description: "A large area name or templated headline, with a card or small readout chips above it and entity or attribute lines below.",
    documentationURL: "https://github.com/wmandra/lovelace-area-summary-card",
  });
}

console.info(
  `%c AREA-SUMMARY-CARD %c v${AS_VERSION} `,
  "color: white; background: #3b82f6; font-weight: 700;",
  "color: #3b82f6; background: white; font-weight: 700;"
);
