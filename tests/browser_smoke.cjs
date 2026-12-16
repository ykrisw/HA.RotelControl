/*
 * Run against an isolated Home Assistant instance with the loopback simulator.
 * Supply HA_TEST_URL and HA_TEST_AUTH_STATE (a Playwright storage-state file).
 */
const assert = require("node:assert/strict");
const { readFileSync, readdirSync } = require("node:fs");
const { join } = require("node:path");
const { chromium, devices } = require(process.env.PLAYWRIGHT_MODULE || "playwright");

const expectedSources = [
  "PHONO", "CD", "XLR", "TUNER", "AUX", "OPT 1", "OPT 2", "COAX 1", "COAX 2",
  "USB", "PC-USB", "BLUETOOTH",
];

async function openPanel(page, address, touch) {
  await page.goto(address.href);
  if (touch) {
    const route = await page.locator("home-assistant").evaluate(async app => {
      while (!app.hass?.panels) await new Promise(resolve => setTimeout(resolve, 50));
      return Object.keys(app.hass.panels).find(path => path.startsWith("rotel-control-"));
    });
    assert.ok(route, "The simulator panel must be enabled");
    await page.goto(new URL(route, address).href);
  } else {
    await page.getByRole("link", { name: "ROTEL", exact: true }).click();
  }
  const panel = page.locator("rotel-control-panel");
  await panel.locator("#power:enabled").waitFor();
  return panel;
}

async function expectText(locator, text) {
  await locator.filter({ hasText: new RegExp(`^${text}$`) }).waitFor({ state: "visible" });
}

async function activate(locator, touch) {
  if (touch) await locator.tap();
  else await locator.click();
}

const component = join(__dirname, "../custom_components/rotel_control");
const languages = readdirSync(join(component, "translations"))
  .filter(name => name.endsWith(".json")).map(name => name.slice(0, -5));
const panelSource = readFileSync(join(component, "frontend/panel.js"), "utf8");
const panelLabels = JSON.parse(panelSource.split(";\nconst analogInputs", 1)[0].slice("const labels = ".length));
const displayVolume = level => level === 0 ? "MIN" : level === 96 ? "MAX" : String(level);

async function checkLocales(panel) {
  const issues = await panel.evaluate((element, { languages, labelsByLanguage, sources }) => {
    let host = element.getRootNode().host;
    while (host && host.localName !== "home-assistant") host = host.getRootNode().host;
    const hass = host.hass;
    const entityId = Object.values(hass.panels).find(item => item.config?.entity_id &&
      item.url_path?.startsWith("rotel-control-")).config.entity_id;
    const state = hass.states[entityId];
    const root = element.shadowRoot;
    const at = id => root.getElementById(id);
    const issues = [];
    const rtl = new Set(["ar", "fa", "he", "ur"]);
    const cards = Array.from(root.querySelectorAll("ha-card"));
    const sizes = () => cards.map(card => {
      const { width, height } = card.getBoundingClientRect();
      return [width, height];
    });
    const originalSizes = JSON.stringify(sizes());
    const relayout = (language, attributes, currentState = "on") => {
      element.hass = {
        ...hass, language,
        states: { ...hass.states, [entityId]: {
          ...state, state: currentState, attributes: { ...state.attributes, ...attributes },
        } },
      };
    };
    const check = (truth, id, language) => {
      if (!truth) issues.push(`${language}: ${id}`);
    };
    const within = (element, container) => {
      const inside = element.getBoundingClientRect();
      const outside = container.getBoundingClientRect();
      return inside.left >= outside.left - 1 && inside.right <= outside.right + 1
        && inside.top >= outside.top - 1 && inside.bottom <= outside.bottom + 1;
    };
    for (const language of languages) {
      element.dir = rtl.has(language) ? "rtl" : "ltr";
      const labels = labelsByLanguage[language.toLowerCase()];
      relayout(language, { volume_level: 0, source: "OPT 2", frequency: null, source_list: sources });

      for (const [id, key] of Object.entries({ "source-label": "source", "volume-label": "volume", "audio-label": "audio", signal: "noSignal" })) {
        check(at(id).textContent === labels[key], id, language);
      }
      for (const id of ["power", "mute", "down", "up"]) {
        check(at(id).getAttribute("aria-label") === labels[id], id, language);
      }
      check(at("level").textContent === "MIN", "MIN", language);
      check(JSON.stringify(sizes()) === originalSizes, "card sizes", language);
      check(within(at("source-label"), at("source-card")), "source fits", language);
      check(within(at("volume-label"), at("volume-card")), "volume fits", language);
      check(within(at("audio-label"), at("audio-card")), "digital heading fits", language);
      check(within(at("signal"), at("audio-card")), "no signal fits", language);
      check(at("signal").scrollWidth <= at("signal").clientWidth + 1,
        "no signal text fits", language);
      check(at("audio-label").getBoundingClientRect().bottom <= at("signal").getBoundingClientRect().top,
        "sound heading avoids signal", language);
      const muteBox = at("mute").getBoundingClientRect();
      const volumeBox = at("volume-label").getBoundingClientRect();
      check(muteBox.right <= volumeBox.left || volumeBox.right <= muteBox.left,
        "volume heading avoids mute", language);
      check(JSON.stringify(Array.from(at("source").options, option => option.value))
        === JSON.stringify(sources), "unchanged native sources", language);

      relayout(language, { volume_level: 0.96, source: "CD" });
      check(at("level").textContent === "MAX", "MAX", language);
      check(at("audio-label").parentElement.hidden && at("signal").textContent === labels.analog,
        "analog", language);
      relayout(language, { volume_level: 0.95, source: "COAX 1", frequency: "96K" });
      check(at("level").textContent === "95", "95", language);
      check(at("signal").textContent === "96 kHz", "sample rate", language);
      relayout(language, { volume_level: 0.25 }, "unavailable");
      check(at("status").textContent === labels.unavailable, "unavailable", language);
      check(at("level").textContent === "—", "unavailable volume", language);
    }
    for (const language of ["de-AT", "pt-BR", "ZH-hANT", "invalid-locale", "constructor-TEST"]) {
      relayout(language, { volume_level: 0.01 });
      const key = { "de-AT": "de", "pt-BR": "pt-br", "ZH-hANT": "zh-hant" }[language] || "en";
      check(at("source-label").textContent === labelsByLanguage[key].source, "locale resolution", language);
      check(at("level").textContent === "1", "1", language);
    }
    element.removeAttribute("dir");
    element.hass = hass;
    return issues;
  }, { languages, labelsByLanguage: panelLabels, sources: expectedSources });
  assert.deepEqual(issues, []);
}

async function exercise(browser, address, viewport, touch) {
  const context = await browser.newContext({
    ...viewport, storageState: process.env.HA_TEST_AUTH_STATE,
  });
  try {
    const page = await context.newPage();
    page.setDefaultTimeout(7000);
    const calls = [];
    page.on("websocket", ws => ws.on("framesent", ({ payload }) => {
      const message = JSON.parse(payload);
      if (message.type === "call_service" && message.domain === "media_player") {
        calls.push(message.service);
      }
    }));

    const panel = await openPanel(page, address, touch);
    const power = panel.locator("#power");
    const select = panel.locator("#source");
    const level = panel.locator("#level");
    const mute = panel.locator("#mute");
    const plus = panel.locator("#up");
    const minus = panel.locator("#down");
    const signal = panel.locator("#signal");
    const title = panel.locator("#audio-label");
    const cards = await panel.locator("ha-card").evaluateAll(
      elements => elements.map(element => element.getBoundingClientRect().height),
    );
    assert.deepEqual(cards, [92, 184, 200, 100]);
    assert.deepEqual(await select.locator("option").allTextContents(), expectedSources);
    const powerBox = await power.boundingBox();
    assert.equal(powerBox.width, 50);
    assert.equal(powerBox.height, 50);

    const cardBox = await panel.locator("#power-card").boundingBox();
    if (touch) await page.touchscreen.tap(cardBox.x + 8, cardBox.y + 8);
    else await page.mouse.click(cardBox.x + 8, cardBox.y + 8);
    assert.equal(calls.length, 0);

    await select.selectOption("CD");
    await expectText(signal, "ANALOG");
    assert.equal(await title.isVisible(), false);
    await select.selectOption("OPT 2");
    await expectText(signal, "NO SIGNAL");
    await title.waitFor();
    await select.selectOption("COAX 1");
    await expectText(signal, "96 kHz");
    await title.waitFor();
    assert.equal(await page.getByRole("dialog").count(), 0);

    const shownVolume = await level.textContent();
    const initialVolume = shownVolume === "MIN" ? 0 : Number(shownVolume);
    assert.ok(initialVolume < 8, "Start this test with simulator volume below its test cap of 8");
    await activate(plus, touch);
    await expectText(level, initialVolume + 1);
    await activate(minus, touch);
    await expectText(level, displayVolume(initialVolume));

    if (!touch) {
      const button = await plus.boundingBox();
      await page.mouse.move(button.x + button.width / 2, button.y + button.height / 2);
      const beforeCancel = calls.length;
      await page.mouse.down();
      await page.evaluate(() => window.dispatchEvent(new Event("blur")));
      await page.mouse.up();
      await page.waitForTimeout(300);
      assert.equal(calls.length, beforeCancel, "A canceled gesture must not issue a step on release");
      await page.mouse.down();
      await page.waitForFunction(([output, start]) => Number(output.textContent) >= start + 2,
        [await level.elementHandle(), initialVolume], { timeout: 5000 });
      await page.mouse.up();
      const afterHold = calls.length;
      await page.waitForTimeout(320);
      assert.equal(calls.length, afterHold);
      const heldVolume = Number(await level.textContent());
      assert.ok(heldVolume >= initialVolume + 2 && heldVolume <= 8);
      for (let volume = heldVolume; volume > initialVolume; volume--) {
        await minus.click();
        await expectText(level, displayVolume(volume - 1));
      }
    }

    const wasMuted = await mute.getAttribute("aria-pressed");
    await activate(mute, touch);
    await panel.locator(`#mute[aria-pressed="${wasMuted === "true" ? "false" : "true"}"]`).waitFor();
    await activate(mute, touch);
    await panel.locator(`#mute[aria-pressed="${wasMuted}"]`).waitFor();

    await activate(power, touch);
    await panel.locator('#power[data-power="off"]').waitFor();
    await expectText(signal, "NO SIGNAL");
    await activate(power, touch);
    await panel.locator('#power[data-power="on"]').waitFor();
    await expectText(signal, "96 kHz");

    // Use the same HA event as the Profile language picker in the test instance.
    const setLanguage = language => page.locator("home-assistant").evaluate((app, value) => {
      app.dispatchEvent(new CustomEvent("hass-language-select", { detail: value }));
    }, language);
    await setLanguage("de");
    await expectText(panel.locator("#source-label"), "Quelle");
    await setLanguage("en");
    await expectText(panel.locator("#source-label"), "Source");
    await checkLocales(panel);
  } finally {
    await context.close();
  }
}

async function main() {
  const address = new URL(process.env.HA_TEST_URL);
  assert.ok(["localhost", "127.0.0.1", "[::1]"].includes(address.hostname));
  assert.ok(process.env.HA_TEST_AUTH_STATE, "Supply the test browser storage-state file");
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_BINARY });
  try {
    for (const [name, viewport, touch] of [
      ["desktop", { viewport: { width: 1280, height: 900 } }, false],
      ["iPhone 13", devices["iPhone 13"], true],
      ["iPad mini", devices["iPad Mini"], true],
    ]) {
      await exercise(browser, address, viewport, touch);
      console.log(`Passed: ${name}`);
    }
  } finally {
    await browser.close();
  }
}

main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
