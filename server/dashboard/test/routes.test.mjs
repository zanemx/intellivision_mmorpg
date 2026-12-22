import test from "node:test";
import assert from "node:assert/strict";
import { tabs, tabHash, canView, parseRoute } from "../src/routes.mjs";
import { tales } from "../src/lore.mjs";

test("only Lore and Armory are public, and staff permissions remain tiered", () => {
  const visible = role => tabs.filter(tab => canView(tab, role));
  assert.deepEqual(visible(), ["Lore", "Armory"]);
  assert.deepEqual(visible("unknown"), visible());
  assert.deepEqual(visible("moderator"), ["Overview", "Features", "Lore", "Armory", "Playtesting", "Analytics"]);
  assert.deepEqual(visible("admin"), tabs.filter(tab => tab !== "Staff"));
  assert.deepEqual(visible("owner"), tabs);
  assert.equal(canView("Unlisted"), false);
  for (const tab of tabs) assert.equal(parseRoute(tabHash(tab)).view, tab);
});

test("every tale has a unique shareable link and a reading", () => {
  assert.equal(new Set(tales.map(t => t.id)).size, tales.length);
  for (const { id, title, paragraphs, quote, voice } of tales) {
    assert.match(id, /^[a-z-]+$/);
    assert.deepEqual(parseRoute("#lore/" + id), { view: "Lore", name: id });
    assert.ok(title && paragraphs.length && voice && quote);
  }
  assert.deepEqual(parseRoute("#armory/vale"), { view: "Armory", name: "VALE" });
  assert.equal(canView(parseRoute("#playtesting/finkeep/issues").view), false);
});
