/*
 * Run against an isolated Home Assistant instance with the loopback simulator.
 * Supply HA_TEST_URL and HA_TEST_AUTH_STATE (a Playwright storage-state file).
 */
const assert = require("node:assert/strict");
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

    const initialVolume = Number(await level.textContent());
    assert.ok(initialVolume < 8, "Start this test with simulator volume below its test cap of 8");
    await activate(plus, touch);
    await expectText(level, initialVolume + 1);
    await activate(minus, touch);
    await expectText(level, initialVolume);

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
        await expectText(level, volume - 1);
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

    await panel.evaluate(element => {
      let host = element.getRootNode().host;
      while (host && host.localName !== "home-assistant") host = host.getRootNode().host;
      element.hass = { ...host.hass, language: "pl" };
    });
    assert.equal(await panel.locator("#source-label").textContent(), "Źródło");
    assert.equal(await panel.locator("#volume-label").textContent(), "Głośność");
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
