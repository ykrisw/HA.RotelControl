const labels = {
  en: {
    source: "Source", volume: "Volume", audio: "Digital Audio",
    power: "Power", mute: "Mute", down: "Volume down", up: "Volume up",
    analog: "ANALOG", noSignal: "NO SIGNAL",
    unavailable: "ROTEL unavailable", failed: "The ROTEL command could not be confirmed.",
  },
  pl: {
    source: "Źródło", volume: "Głośność", audio: "Dźwięk cyfrowy",
    power: "Zasilanie", mute: "Wyciszenie", down: "Zmniejsz głośność", up: "Zwiększ głośność",
    analog: "ANALOG", noSignal: "NO SIGNAL",
    unavailable: "ROTEL jest niedostępny", failed: "Nie udało się potwierdzić polecenia ROTEL.",
  },
};
const analogInputs = new Set(["PHONO", "CD", "XLR", "TUNER", "AUX"]);
const holdDelay = 500;
const holdRepeat = 250;

const template = document.createElement("template");
template.innerHTML = `
  <style>
    :host {
      display: block;
      height: 100%;
      background: var(--lovelace-background, var(--ha-panel-background, var(--primary-background-color)));
      --rotel-accent: #03A9F4;
      --rotel-red: #FF3030;
    }
    main {
      box-sizing: border-box;
      max-width: 516px;
      margin-inline: auto;
      padding: 56px 8px 24px;
      display: grid;
      gap: 8px;
    }
    ha-card {
      box-sizing: border-box;
      display: grid;
      position: relative;
      width: 100%;
      color: var(--primary-text-color);
      line-height: normal;
      text-align: center;
      align-items: center;
    }
    ha-icon {
      --mdc-icon-size: var(--rotel-icon-size, 26px);
      width: var(--rotel-icon-size, 26px);
      height: var(--rotel-icon-size, 26px);
      color: var(--rotel-accent);
      pointer-events: none;
    }
    button, select {
      -webkit-tap-highlight-color: transparent;
      color: var(--primary-text-color);
    }
    button {
      box-sizing: border-box;
      font: inherit;
      padding: 0;
      border: var(--ha-card-border-width, 1px) solid var(--ha-card-border-color, var(--divider-color));
      box-shadow: var(--ha-card-box-shadow, none);
      border-radius: 12px;
      background: var(--secondary-background-color);
      display: grid;
      place-items: center;
      cursor: pointer;
      touch-action: manipulation;
      -webkit-touch-callout: none;
      -webkit-user-select: none;
      user-select: none;
    }
    button:disabled, select:disabled { cursor: default; }
    button:focus-visible, select:focus-visible {
      outline: 2px solid var(--rotel-accent);
      outline-offset: -2px;
    }
    #power-card { padding: 20px; justify-items: center; }
    #power {
      width: 50px;
      height: 50px;
      border: none;
      background: transparent;
      box-shadow: none;
      --rotel-icon-size: 50px;
    }
    #power ha-icon { color: var(--state-icon-color, #808080); }
    #power[data-power="on"] ha-icon { color: #00C853; }
    #power[data-power="off"] ha-icon { color: var(--rotel-red); }
    #source-card {
      height: 184px;
      padding: 14px;
      grid-template: "source-icon source-label" 1fr "source source" 48px / 40px 1fr;
      row-gap: 12px;
    }
    #source-icon { grid-area: source-icon; justify-self: center; }
    #source-label { grid-area: source-label; justify-self: start; font-size: 14px; }
    #source {
      grid-area: source;
      width: 100%;
      height: 48px;
      border: none;
      border-radius: 12px;
      box-shadow: none;
      background: var(--secondary-background-color);
      font-size: 20px;
      font-weight: 500;
      text-align: center;
      box-sizing: border-box;
      padding: 0 12px;
      touch-action: auto;
      cursor: pointer;
    }
    #volume-card {
      height: 200px;
      padding: 14px;
      grid-template-areas: "volume-icon . mute" "down level up";
      grid-template-rows: 1fr 65px;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 12px;
    }
    #volume-icon { grid-area: volume-icon; margin-inline-start: 7px; }
    #volume-label { position: absolute; inset-inline-start: 58px; top: 48px; font-size: 14px; }
    #level { grid-area: level; font-size: 32px; font-weight: bold; }
    #down, #up { height: 65px; width: 100%; --rotel-icon-size: 32px; }
    #down { grid-area: down; }
    #up { grid-area: up; }
    #mute { grid-area: mute; width: 68px; height: 44px; justify-self: end; }
    #mute ha-icon { color: var(--primary-text-color); }
    #mute[aria-pressed="true"] ha-icon { color: var(--rotel-red); }
    #audio-card { padding: 12px; justify-items: center; --rotel-icon-size: 30px; }
    #audio-label { font-size: 11.9px; }
    #signal { font-size: 26px; font-weight: bold; color: #808080; }
    #signal[data-digital] { color: var(--rotel-accent); }
    #status {
      margin: 0;
      color: var(--secondary-text-color);
      text-align: center;
    }
  </style>
  <ha-top-app-bar-fixed>
    <ha-menu-button slot="navigationIcon"></ha-menu-button>
    <div slot="title">ROTEL</div>
    <main>
      <ha-card id="power-card">
        <button id="power" type="button"><ha-icon icon="mdi:power"></ha-icon></button>
      </ha-card>
      <ha-card id="source-card">
        <ha-icon id="source-icon" icon="mdi:audio-input-rca"></ha-icon>
        <label id="source-label" for="source"></label>
        <select id="source"></select>
      </ha-card>
      <ha-card id="volume-card" aria-labelledby="volume-label">
        <ha-icon id="volume-icon" icon="mdi:volume-high"></ha-icon>
        <span id="volume-label"></span>
        <button id="mute" type="button"><ha-icon icon="mdi:volume-high"></ha-icon></button>
        <button id="down" type="button"><ha-icon icon="mdi:minus"></ha-icon></button>
        <output id="level" aria-labelledby="volume-label">—</output>
        <button id="up" type="button"><ha-icon icon="mdi:plus"></ha-icon></button>
      </ha-card>
      <ha-card id="audio-card">
        <ha-icon icon="mdi:sine-wave"></ha-icon>
        <span id="audio-label"></span>
        <span id="signal"></span>
      </ha-card>
      <p id="status" role="status" hidden></p>
    </main>
  </ha-top-app-bar-fixed>
`;

class RotelControlPanel extends HTMLElement {
  #ui;
  #hass;
  #entityId;
  #sources = [];
  #pending = false;
  #held;
  #failed = false;

  constructor() {
    super();
    this.attachShadow({ mode: "open" }).append(template.content.cloneNode(true));
    this.#ui = Object.fromEntries(
      [...this.shadowRoot.querySelectorAll("[id]")].map(element => [element.id, element]),
    );
    const { power, source, mute, down, up } = this.#ui;
    power.addEventListener("click", () => {
      this.#call(this.#player?.state === "on" ? "turn_off" : "turn_on");
    });
    mute.addEventListener("click", () => {
      this.#call("volume_mute", { is_volume_muted: !this.#player?.attributes.is_volume_muted });
    });
    source.addEventListener("change", () => {
      this.#call("select_source", { source: source.value });
      source.blur();
    });
    this.#repeatButton(down, "volume_down");
    this.#repeatButton(up, "volume_up");
  }

  set hass(hass) {
    this.#hass = hass;
    this.#render();
  }

  set panel(panel) {
    const entityId = panel?.config?.entity_id;
    if (entityId !== this.#entityId) {
      this.#stopRepeat();
      this.#entityId = entityId;
      this.#failed = false;
    }
    this.#render();
  }

  set narrow(narrow) {
    this.shadowRoot.querySelector("ha-top-app-bar-fixed").narrow = narrow;
  }

  connectedCallback() {
    document.addEventListener("visibilitychange", this.#cancelWhenHidden);
    window.addEventListener("blur", this.#stopRepeat);
    window.addEventListener("pagehide", this.#stopRepeat);
  }

  disconnectedCallback() {
    this.#stopRepeat();
    document.removeEventListener("visibilitychange", this.#cancelWhenHidden);
    window.removeEventListener("blur", this.#stopRepeat);
    window.removeEventListener("pagehide", this.#stopRepeat);
  }

  get #player() {
    return this.#hass?.states[this.#entityId];
  }

  get #available() {
    return this.#hass?.connected !== false && ["on", "off"].includes(this.#player?.state);
  }

  get #text() {
    return this.#hass?.language?.toLowerCase().startsWith("pl") ? labels.pl : labels.en;
  }

  #render() {
    const player = this.#player;
    const available = this.#available;
    const attrs = player?.attributes ?? {};
    const text = this.#text;
    const { power, source, mute, down, up, level, signal, status } = this.#ui;
    this.#ui["source-label"].textContent = text.source;
    this.#ui["volume-label"].textContent = text.volume;
    this.#ui["audio-label"].textContent = text.audio;
    for (const button of [power, mute, down, up]) {
      button.setAttribute("aria-label", text[button.id]);
    }

    power.disabled = !available;
    power.dataset.power = available ? player.state : "";
    power.setAttribute("aria-pressed", String(player?.state === "on"));
    mute.disabled = !available || attrs.is_volume_muted == null;
    mute.setAttribute("aria-pressed", String(attrs.is_volume_muted === true));
    mute.firstElementChild.icon = attrs.is_volume_muted ? "mdi:volume-off" : "mdi:volume-high";

    const sources = attrs.source_list ?? [];
    if (sources.length !== this.#sources.length || sources.some((item, i) => item !== this.#sources[i])) {
      source.replaceChildren(...sources.map(label => new Option(label, label)));
      this.#sources = [...sources];
    }
    if (!this.#pending || !available) source.value = attrs.source ?? "";
    source.disabled = !available || !sources.length;

    const volume = attrs.volume_level == null ? null : Math.round(attrs.volume_level * 100);
    level.textContent = available && volume != null ? String(volume) : "—";
    down.disabled = up.disabled = !available || player?.state !== "on" || volume == null;
    if (up.disabled) this.#stopRepeat();

    const analog = player?.state === "on" && analogInputs.has(attrs.source);
    const frequency = /^(\d+(?:\.\d+)?)\s*k(?:hz)?$/i.exec(String(attrs.frequency ?? "").trim());
    const digital = player?.state === "on" && attrs.source && !analog && frequency;
    this.#ui["audio-label"].hidden = analog;
    signal.toggleAttribute("data-digital", Boolean(digital));
    signal.textContent = analog ? text.analog : digital ? `${frequency[1]} kHz` : text.noSignal;
    status.hidden = available && !this.#failed;
    status.textContent = available ? (this.#failed ? text.failed : "") : text.unavailable;
  }

  async #call(service, data = {}) {
    if (!this.#available || this.#pending) return;
    this.#pending = true;
    this.#failed = false;
    const entityId = this.#entityId;
    try {
      await this.#hass.callService("media_player", service, data, { entity_id: entityId });
    } catch {
      if (entityId === this.#entityId) this.#failed = true;
      this.#stopRepeat();
    } finally {
      this.#pending = false;
      this.#render();
    }
  }

  #stopRepeat = () => {
    if (!this.#held) return;
    clearTimeout(this.#held.timer);
    clearInterval(this.#held.interval);
    this.#held = undefined;
  };

  #cancelWhenHidden = () => {
    if (document.hidden) this.#stopRepeat();
  };

  #repeatButton(button, service) {
    let press;
    button.addEventListener("pointerdown", event => {
      if (!event.isPrimary || event.button !== 0 || button.disabled) return;
      this.#stopRepeat();
      button.setPointerCapture(event.pointerId);
      const gesture = { pointerId: event.pointerId, repeated: false, tapped: false };
      press = this.#held = gesture;
      gesture.timer = setTimeout(() => {
        if (this.#held !== gesture) return;
        gesture.repeated = true;
        gesture.interval = setInterval(() => this.#call(service), holdRepeat);
      }, holdDelay);
    });
    button.addEventListener("pointerup", event => {
      if (!press || this.#held !== press || press.pointerId !== event.pointerId) return;
      const bounds = button.getBoundingClientRect();
      press.tapped = !press.repeated && event.clientX >= bounds.left && event.clientX <= bounds.right
        && event.clientY >= bounds.top && event.clientY <= bounds.bottom;
      this.#stopRepeat();
    });
    for (const type of ["pointercancel", "lostpointercapture"]) {
      button.addEventListener(type, event => {
        if (press && this.#held === press && press.pointerId === event.pointerId) {
          this.#stopRepeat();
        }
      });
    }
    button.addEventListener("click", event => {
      if ((event.detail === 0 && !event.pointerType) || press?.tapped) this.#call(service);
      press = undefined;
    });
    button.addEventListener("contextmenu", event => event.preventDefault());
  }
}

if (!customElements.get("rotel-control-panel")) {
  customElements.define("rotel-control-panel", RotelControlPanel);
}
