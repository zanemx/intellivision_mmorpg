// Optional end-to-end checks against the running field lab. Run from repo root.
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { chromium } = require("playwright");
const data = require("../../server/dashboard/public/playtesting/reports.json");

const origin = "http://127.0.0.1:28743";
const address = origin + "/dashboard";
const report = data.reports.find(r => r.id === "finkeep");
const widths = [1366, 1024, 961, 900, 801, 768, 671, 670, 600, 551, 550, 480, 390, 360, 320];

async function check(browser) {
  const page = await browser.newPage({ viewport: { width: 1366, height: 920 } });
  page.setDefaultTimeout(6000);
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  page.on("response", response => {
    if (response.status() >= 400) errors.push(response.status() + " " + response.url());
  });
  let mode = "live";
  await page.route("**/*", async route => {
    const url = route.request().url();
    if (new URL(url).origin !== origin) {
      errors.push("External request " + url);
      return route.abort();
    }
    if (url.endsWith("/playtesting/reports.json")) {
      if (mode === "offline") return route.abort();
      if (mode === "history") {
        const prior = structuredClone(report);
        prior.id = "older";
        prior.commit = "b".repeat(40);
        prior.sessions[0].scores[0][0] -= 1;
        return route.fulfill({ json: { ...data, reports: [report, prior] } });
      }
    }
    if (url.includes("/playtesting/older/")) return route.continue({ url: url.replace("/older/", "/finkeep/") });
    return route.continue();
  });

  const visible = selector => page.locator(selector).first().waitFor({ state: "visible" });
  const go = async (path, selector) => {
    await page.goto(address + "#playtesting/finkeep/" + path);
    await visible(selector);
  };
  await page.goto(address);
  await visible(".lore");
  assert.deepEqual(await page.locator(".dashboard-tabs a").allTextContents(), ["Lore", "Armory"]);
  await page.locator('.dashboard-tabs a[href="#armory"]').click();
  await visible(".armory");
  await page.goto(address + "#playtesting");
  await visible(".beta-login");
  const password = readFileSync("playtesting/state/local/dashboard-28743.key", "utf8").trim();
  await page.getByLabel("Administrator password").fill(password);
  await page.locator(".beta-login button.primary").click();
  await visible(".pt-cover");
  await page.locator('.dashboard-tabs a[href="#overview"]').click();
  await page.locator('.dashboard-tabs a[href="#playtesting"]').click();
  await visible(".pt-cover");
  await go("journey", ".pt-xp");
  const level = page.getByLabel("Journey level");
  const shots = page.getByLabel("Screenshots", { exact: true });
  await level.selectOption("L5");
  assert.equal(await page.locator(".pt-timeline li").count(), report.journey.filter(i => i[0] === "L5").length);
  await shots.uncheck();
  assert.equal(await page.locator(".pt-frame").count(), 0);
  await shots.check();
  await level.selectOption("");
  assert.equal(await page.locator(".pt-timeline li").count(), report.journey.length);
  await page.locator(".pt-xp a").click();
  const metric = page.getByLabel("Progression metric");
  await metric.waitFor();
  const fourth = page.locator(".pt-interval").nth(3);
  assert.equal(await page.locator(".pt-interval").count(), report.progression.levels.length);
  assert.equal(await fourth.locator("strong").innerText(), "2,090 XP");
  await fourth.locator("summary").click();
  await fourth.getByText("2,727 → 4,817").waitFor();
  await metric.selectOption("elapsed");
  assert.equal(await fourth.locator("strong").innerText(), "13m 23s");
  await metric.selectOption("earned");
  const sections = [
    ["journey", ".pt-xp"], ["progression", ".pt-interval"], ["scores/completionist", ".pt-thumbs"], ["network", ".pt-scene"],
    ["comparison", ".pt-compare"], ["issues/PT-011", ".pt-issue[open] pre"],
  ];
  for (const width of widths) {
    await page.setViewportSize({ width, height: 900 });
    for (const [path, selector] of sections) {
      await go(path, selector);
      if (path === "progression") await fourth.locator("summary").click();
      if (path.startsWith("scores")) await page.locator(".pt-perspectives summary").click();
      const spill = await page.evaluate(async () => {
        await document.fonts.ready;
        const elements = document.querySelectorAll("html, .dashboard-tabs a, .pt, .pt li, .pt details, .pt pre, .pt .pt-box, .pt table, .pt dl, .pt .pt-nav, .pt-nav a");
        return [...elements].filter(el => el.clientWidth && el.scrollWidth > el.clientWidth + 1)
          .map(el => el.tagName + "." + el.className);
      });
      assert.deepEqual(spill, [], "Horizontal overflow at " + width + " on " + path + " " + spill);
      if (path.startsWith("issues")) {
        const offset = await page.evaluate(() =>
          document.querySelector(".pt-issue[open]").getBoundingClientRect().top -
          document.querySelector(".pt-nav").getBoundingClientRect().bottom);
        assert.ok(offset >= -1, "Finding hidden under sticky tabs at " + width);
      }
    }
  }
  await go("network", ".pt-scene");
  const topic = page.getByRole("combobox", { name: "Topic" });
  assert.equal(await page.locator(".pt-scene").count(), report.network.length);
  for (const name of new Set(report.network.map(s => s.topic))) {
    await topic.selectOption({ label: name });
    const scenes = report.network.filter(s => s.topic === name);
    assert.deepEqual(await page.locator(".pt-scene h3").allTextContents(), scenes.map(s => s.title));
    assert.equal(await page.locator(".pt-scene details[open]").count(), 1);
    for (const [i, scene] of scenes.entries()) {
      const group = page.locator(".pt-scene").nth(i);
      if (i) await group.locator("summary").click();
      assert.deepEqual(await group.locator(".pt-frame img:visible").evaluateAll(items => items.map(el => el.alt)),
        scene.shots.map(key => report.captures[key]));
    }
  }
  await topic.selectOption("");
  assert.equal(await page.locator(".pt-scene").count(), report.network.length);
  await go("scores/new", ".pt-picker select");
  await page.locator(".pt-perspectives summary").click();
  const compare = page.locator(".pt-perspectives");
  const styles = report.sessions.filter(s => s.playStyle);
  assert.equal(await compare.locator("dt").count(), 7);
  for (const [i, name] of data.categories.entries()) {
    await compare.getByLabel("Category").selectOption({ label: name });
    const reasons = await compare.locator("dd:last-child").allTextContents();
    assert.deepEqual(reasons, styles.map(s => s.scores[i][1]));
  }
  await compare.getByRole("link", { name: "Explorer" }).click();
  await page.locator(".pt-body h3").filter({ hasText: "Explorer" }).waitFor();
  await page.locator(".pt-picker select").selectOption("cooperation");
  await page.locator(".pt-body h3").filter({ hasText: "Two classes at the lake" }).waitFor();
  await page.setViewportSize({ width: 1366, height: 920 });
  for (const session of report.sessions) {
    await go("scores/" + session.id, ".pt-scores");
    await page.locator(".pt-body h3").filter({ hasText: session.title }).waitFor();
    assert.equal(await page.locator(".pt-picker select").inputValue(), session.id);
    if (session.playStyle) {
      await page.locator(".pt-sessions a[aria-current]").filter({ hasText: session.title }).waitFor();
    }
    assert.equal(await page.locator(".pt-scores dt").count(), 14);
    assert.equal(await page.locator(".pt-scores meter").count(), session.scores.filter(i => i[0] != null).length);
    assert.equal(await page.locator("aside .pt-frame img").getAttribute("alt"), report.captures[session.shot]);
  }
  await go("scores/completionist", ".pt-thumbs");
  const current = report.sessions.find(s => s.id === "completionist");
  await page.locator(".pt-gallery:visible button").last().click();
  await page.locator(".pt-frame").click();
  await visible("dialog[open] img");
  await page.keyboard.press("ArrowRight");
  assert.equal(await page.locator("dialog[open] img").getAttribute("alt"), report.captures[current.more[1]]);
  await page.keyboard.press("Escape");
  assert.equal(await page.locator("dialog[open]").count(), 0);
  await page.locator(".pt-thumbs button").last().click();
  assert.equal(await page.locator(".pt-frame img").getAttribute("alt"), report.captures[current.more.at(-1)]);

  await go("issues", ".pt-issue");
  for (const severity of ["P0", "P1", "P2", "P3", "All"]) {
    await page.getByLabel("Severity").selectOption(severity);
    assert.equal(await page.locator(".pt-issue").count(),
      report.issues.filter(i => severity === "All" || i.severity === severity).length);
  }
  await page.getByLabel("Search findings").fill("pt-014");
  assert.equal(await page.locator(".pt-issue").count(), 1);
  await page.getByLabel("Severity").selectOption("P3");
  await page.getByText("Clear filters").click();
  for (const issue of report.issues) {
    await go("issues/" + issue.id, ".pt-issue[open] pre");
    await page.locator(".pt-issue[open] summary").filter({ hasText: issue.id }).waitFor();
    assert.equal(await page.locator(".pt-issue[open] pre").innerText(), issue.log);
  }
  await go("comparison", ".pt-compare");
  const sources = page.locator('.pt-compare a[href^="https://"]');
  assert.deepEqual(await sources.evaluateAll(links => links.map(a => a.href)),
    report.comparison.zones.map(z => z.source).filter(Boolean));
  await page.locator('.pt-compare a[href$="/journey"]').click();
  await visible(".pt-timeline");
  await page.locator('.dashboard-tabs a[href="#features"]').click();
  await page.locator("article.pt").waitFor({ state: "detached" });
  mode = "offline";
  await page.goto(address + "#playtesting");
  await visible(".pt[role=status] button");
  mode = "history";
  await page.getByText("Try again").click();
  await visible(".pt-heading select");
  await page.locator('.pt-nav a[href$="/scores"]').click();
  await visible(".pt-scores");
  assert.match(await page.locator(".pt-scores").innerText(), /\(\+1\)/);
  await page.locator(".pt-heading select").selectOption("older");
  await page.waitForURL("**#playtesting/older/scores/new");
  await page.getByText("Baseline for this play style", { exact: false }).waitFor();
  assert.deepEqual(errors, []);
  console.log("Verified", widths.length, "widths,", report.sessions.length, "sessions,",
    report.issues.length, "findings, keyboard controls, search, retry and previous-build fixture.");
}

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROME_BIN });
  try {
    await check(browser);
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
