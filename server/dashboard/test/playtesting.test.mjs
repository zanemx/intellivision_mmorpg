import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { delta, filterIssues, formatElapsed, levelIntervals, resolveReport } from "../src/playtest-model.mjs";

const assets = new URL("../public/playtesting/", import.meta.url);
const data = JSON.parse(readFileSync(new URL("reports.json", assets)));

test("deep links fall back to a valid report, section and session", () => {
  const { reports } = data;
  const first = reports[0];
  const fallback = resolveReport(reports, "missing/toString/missing");
  assert.equal(fallback.report, first);
  assert.equal(fallback.section, "journey");
  assert.equal(fallback.session, first.sessions[0]);
  const session = first.sessions.at(-1);
  assert.equal(resolveReport(reports, first.id + "/scores/" + session.id).session, session);
  assert.equal(resolveReport(reports, first.id + "/issues/PT-001").item, "PT-001");
  assert.equal(resolveReport([{ ...first, progression: null }], first.id + "/progression").section, "journey");
});

test("compare the same play style on the previous distinct build", () => {
  const fixture = (id, commit, ...styles) => ({ id, commit, sessions: styles.map(id => ({ id })) });
  const reports = [fixture("current", "c", "new", "party"), fixture("repeat", "c", "party"),
    fixture("middle", "b", "new"), fixture("old", "a", "party")];
  assert.equal(resolveReport(reports, "current/scores/party").previous, reports[3]);
  assert.equal(resolveReport(reports, "current/scores/new").previous, reports[2]);
  assert.equal(resolveReport(reports, "old/scores/party").previous, undefined);
  assert.deepEqual([[0,0],[10,8],[0,1],[null,1],[9,null]].map(args => delta(...args)),
    ["±0", "+2", "-1", null, null]);
});

test("findings search combines words, location, ID and severity", () => {
  const { issues } = data.reports.find(report => report.id === "finkeep");
  const match = (term, severity = "All") => filterIssues(issues, severity, term).map(i => i.id);
  assert.deepEqual(match(" pt-014  LaKe  BEA ", "P1"), ["PT-014"]);
  assert.deepEqual(match("PT-014", "P3"), []);
  assert.deepEqual(match("   "), issues.map(i => i.id));
  assert.deepEqual(match("["), []);
});

test("every report has unique links, evidence and complete scorecards", () => {
  assert.equal(new Set(data.categories).size, 14);
  const { reports } = data;
  assert.ok(reports.length);
  const unique = items => assert.equal(new Set(items.map(item => item.id)).size, items.length);
  unique(reports);
  for (const report of reports) {
    assert.match(report.id, /^[a-z0-9-]+$/);
    assert.match(report.commit, /^[a-f0-9]{40}$/);
    assert.ok(report.sessions.length);
    unique(report.sessions);
    unique(report.issues);
    for (const [, , id] of report.priorities) {
      if (id) assert.ok(report.issues.some(i => i.id === id), "priority links to " + id);
    }
    for (const [level] of report.journey) assert.match(level, /^L\d+$/);
    const referenced = [...report.network.flatMap(scene => scene.shots),
      ...(report.progression?.observations ?? []).flatMap(scene => scene.shots ?? []),
      ...report.journey.map(step => step[3]).filter(Boolean)];
    for (const rows of [report.emulators, report.waves]) {
      for (const [clients, admitted, full, median, p95] of rows) {
        assert.equal(clients, admitted + full);
        assert.ok(p95 >= median && median >= 0);
      }
    }
    for (const session of report.sessions) {
      assert.match(session.id, /^[a-z0-9-]+$/);
      assert.equal(session.scores.length, data.categories.length);
      for (const [value, reason] of session.scores) {
        assert.ok(value === null || Number.isInteger(value) && value >= 0 && value <= 10);
        assert.ok(reason.trim());
      }
      referenced.push(session.shot, ...(session.more ?? []));
    }
    for (const issue of report.issues) {
      assert.match(issue.id, /^PT-\d+$/);
      assert.match(issue.severity, /^P[0-3]$/);
      for (const field of ["title","system","zone","hero","frequency","steps","expected","actual","cause","fix","log","shots"]) {
        assert.ok(issue[field].length, issue.id + " " + field);
      }
      referenced.push(...issue.shots);
    }
    for (const id of referenced) assert.ok(report.captures[id], id);
    assert.deepEqual(new Set(referenced), new Set(Object.keys(report.captures)));
    for (const [id, caption] of Object.entries(report.captures)) {
      assert.match(id, /^[a-z0-9-]+$/);
      assert.ok(caption.trim());
      const image = readFileSync(new URL(report.id + "/" + id + ".png", assets));
      assert.equal(image.toString("ascii", 1, 4), "PNG");
      assert.equal(image.readUInt32BE(16) * 3, image.readUInt32BE(20) * 4, id);
    }
    for (const zone of report.comparison.zones) {
      if (zone.source) assert.equal(new URL(zone.source).protocol, "https:");
    }
  }
});

test("level intervals reconcile time and XP at the actual crossings", () => {
  const report = data.reports.find(r => r.id === "finkeep");
  const intervals = levelIntervals(report.progression.levels);
  assert.equal(resolveReport([report], "finkeep/progression").section, "progression");
  assert.deepEqual([...new Set(report.journey.map(step => step[0]))], ["L1","L2","L3","L4","L5"]);
  assert.deepEqual(intervals.map(i => i.end), [426, 1350, 2727, 4817, 6171]);
  assert.equal(intervals.at(-1).label, "L5 hunt");
  assert.equal(formatElapsed(intervals[3].seconds), "34m 3s");
  assert.equal(formatElapsed(intervals[4].seconds), "41m 25s");
  assert.equal(intervals.reduce((n, row) => n + row.kills, 0), 89);
  assert.equal(intervals.reduce((sum, i) => sum + i.unique, 0), 14);
  for (const [index, row] of intervals.entries()) {
    assert.equal(row.level, index + 1);
    assert.ok(row.elapsed > 0);
    assert.equal(row.repeat, row.deliveries * 120);
    assert.equal(row.start, intervals[index - 1]?.end ?? 0);
    assert.equal(row.end - row.start, row.earned);
  }
  assert.equal(formatElapsed(intervals[3].elapsed), "13m 23s");
  assert.equal(formatElapsed(3599.75), "1h 0m");
});

test("the first journey reconciles every reward through the final hunt", () => {
  const report = data.reports.find(r => r.id === "finkeep");
  const { rows } = report.experience;
  const totals = rows.reduce(([kills, xp], r) => [kills + r.kills, xp + r.quest + r.combat], [0,0]);
  assert.deepEqual(totals, [89, 6171]);
  const index = rows.findIndex(row => row.level === 5);
  assert.equal(rows.slice(0,index).reduce((sum, r) => sum + r.quest + r.combat, 0), 4817);
  for (const key of ["new","casual","explorer","completionist","minmax","adversarial","returning"]) {
    assert.ok(report.sessions.find(s => s.playStyle && s.id === key), "missing " + key);
  }
  assert.equal(report.sessions.filter(s => s.playStyle).length, 7);
});
