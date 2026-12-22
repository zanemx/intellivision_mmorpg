export const sections = {
  journey: "Journey",
  progression: "Progression",
  scores: "Scorecards",
  issues: "Findings",
  network: "Multiplayer",
  comparison: "Vanilla WoW",
};

export function formatElapsed(seconds) {
  const total = Math.round(seconds);
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor(total / 60) % 60;
  return hours ? hours + "h " + minutes + "m" : minutes + "m " + (total % 60) + "s";
}

export function levelIntervals(levels) {
  let xp = 0;
  let time = 0;
  return levels.map(row => {
    const earned = row.combat + row.first + row.repeat;
    const elapsed = row.seconds - time;
    const start = xp;
    xp += earned;
    time = row.seconds;
    return { ...row, earned, elapsed, start, end: xp };
  });
}

export function resolveReport(reports, route = "") {
  const [id, tab, item] = route.split("/");
  const index = Math.max(0, reports.findIndex(report => report.id === id));
  const report = reports[index];
  const valid = Object.hasOwn(sections, tab) && (tab !== "progression" || report.progression);
  const section = valid ? tab : "journey";
  const session = report.sessions.find(s => s.id === item) ?? report.sessions[0];
  const previous = reports.slice(index + 1).find(r =>
    r.commit !== report.commit && r.sessions.some(s => s.id === session.id));
  return { report, section, session, previous, item };
}

export function delta(score, prior) {
  if (score == null || prior == null) return null;
  return score === prior ? "±0" : score > prior ? "+" + (score - prior) : String(score - prior);
}

export function filterIssues(issues, severity, query) {
  const terms = query.toLowerCase().trim().split(/\s+/);
  return issues.filter(issue => {
    if (severity !== "All" && issue.severity !== severity) return false;
    const text = [issue.id, issue.severity, issue.title, issue.system, issue.zone,
      issue.hero, issue.expected, issue.actual, issue.cause, issue.fix, ...issue.steps]
      .join(" ").toLowerCase();
    return terms.every(term => text.includes(term));
  });
}
