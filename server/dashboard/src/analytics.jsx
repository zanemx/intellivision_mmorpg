import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";

// Analytics tab: who plays, for how long, who comes back and where new
// players stop. Data comes from GET /v1/admin/analytics (administrator
// password, the same one Beta keys uses), held in memory only.

const RANGES = [7, 30, 90, 365];

async function fetchReport(password, days) {
  const response = await fetch(`/v1/admin/analytics?days=${days}`, {
    headers: { Authorization: "Bearer " + password },
    cache: "no-store",
    redirect: "error",
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Couldn't load analytics.");
  return data;
}

const num = (v, digits = 0) =>
  v == null || Number.isNaN(Number(v)) ? "–" : Number(v).toLocaleString(undefined, { maximumFractionDigits: digits, minimumFractionDigits: digits });
const pct = (part, whole) => (whole ? Math.round((100 * part) / whole) + "%" : "–");
function duration(minutes) {
  if (minutes == null) return "–";
  const m = Number(minutes);
  if (m < 1) return Math.round(m * 60) + "s";
  if (m < 60) return Math.round(m) + " min";
  const h = Math.floor(m / 60);
  return `${h}h ${String(Math.round(m % 60)).padStart(2, "0")}m`;
}
function ago(when) {
  if (!when) return "never";
  const minutes = Math.floor((Date.now() - new Date(when).getTime()) / 60000);
  if (minutes < 2) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 48) return `${hours} h ago`;
  return `${Math.floor(hours / 24)} days ago`;
}
const shortDay = (day) => new Date(day + "T12:00:00").toLocaleDateString(undefined, { month: "short", day: "numeric" });

export function Analytics() {
  const [password, setPassword] = useState(null);
  const [days, setDays] = useState(30);
  const [report, setReport] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const lock = useCallback(() => { setPassword(null); setReport(null); }, []);

  const load = useCallback(async (pw, range) => {
    setBusy(true);
    setError("");
    try {
      const data = await fetchReport(pw, range);
      setPassword(pw);
      setReport({ ...data, loaded: new Date() });
    } catch (err) {
      setError(err instanceof TypeError ? "Connection lost. Try again." : err.message);
    } finally {
      setBusy(false);
    }
  }, []);

  // Lock after 15 idle minutes or when the page is left, as Beta keys does.
  useEffect(() => {
    if (!password) return undefined;
    let timeout;
    const reset = () => { clearTimeout(timeout); timeout = setTimeout(lock, 15 * 60 * 1000); };
    reset();
    window.addEventListener("keydown", reset);
    window.addEventListener("pointerdown", reset);
    window.addEventListener("pagehide", lock);
    return () => {
      clearTimeout(timeout);
      window.removeEventListener("keydown", reset);
      window.removeEventListener("pointerdown", reset);
      window.removeEventListener("pagehide", lock);
    };
  }, [password, lock]);

  if (!password || !report) {
    return (
      <section className="beta analytics">
        <div className="title"><h1>Analytics</h1></div>
        <form className="panel beta-login" onSubmit={(e) => {
          e.preventDefault();
          load(e.currentTarget.elements.password.value.trim(), days);
        }}>
          <div className="label gold">Administrator access</div>
          <h2>Players and play</h2>
          <label>Administrator password
            <input type="password" name="password" autoComplete="current-password" required />
          </label>
          <button className="primary" disabled={busy}>{busy ? "Loading…" : "Open analytics"}</button>
          {error && <div role="alert">{error}</div>}
        </form>
      </section>
    );
  }

  return (
    <section className="analytics">
      <div className="title">
        <div>
          <h1>Analytics</h1>
          <p>Last {report.days} days · days in {report.timezone} · updated {report.loaded.toLocaleTimeString()}</p>
        </div>
        <div className="an-controls">
          <div className="an-range" role="group" aria-label="Date range">
            {RANGES.map((r) => (
              <button key={r} aria-pressed={r === days} disabled={busy}
                onClick={() => { setDays(r); load(password, r); }}>
                {r === 365 ? "1 year" : `${r} days`}
              </button>
            ))}
          </div>
          <button disabled={busy} onClick={() => load(password, days)}>{busy ? "Loading…" : "Refresh"}</button>
          <button onClick={lock}>Lock</button>
        </div>
      </div>
      {error && <div role="alert" className="notice">{error}</div>}
      <Report r={report} />
    </section>
  );
}

function Report({ r }) {
  const n = r.names || {};
  const area = (id) => (id == null ? "–" : n.areas?.[String(id)] ?? `Area ${id}`);
  const quest = (id) => n.quests?.[id] ?? id;
  const cls = (code) => n.classes?.[code] ?? `Class ${code}`;
  const s = r.summary || {};
  return (
    <>
      <section className="metrics an-tiles" aria-label="Headline numbers">
        <Tile label="Online now" value={num(s.online_now)} />
        <Tile label="Played today" value={num(s.active_today)} />
        <Tile label="Played this week" value={num(s.active_7d)} />
        <Tile label="Played this month" value={num(s.active_30d)} />
        <Tile label="New players" value={num(s.new_players)} note={`last ${r.days} days`} />
        <Tile label="Play time" value={num(s.play_hours, 1) + " h"} note={`${num(s.sessions)} sessions`} />
        <Tile label="Median session" value={duration(s.median_session_minutes)} note={`mean ${duration(s.avg_session_minutes)}`} />
        <Tile label="Per player" value={num(s.hours_per_player, 1) + " h"} note={`${num(s.sessions_per_player, 1)} sessions each`} />
      </section>

      <Panel kicker="Friction" title="Where new players stop"
        intro={`Everyone who made a hero in the last ${r.days} days, step by step. The biggest drop is the first thing to fix.`}>
        <Funnel steps={r.funnel} />
      </Panel>

      <Stopped r={r} area={area} quest={quest} cls={cls} />

      <Panel kicker="Retention" title="Who comes back"
        intro="Players grouped by the day they first played. Day 1, 7 and 30 show the share who played again exactly that many days later; Returned is any later day.">
        <Cohorts cohorts={r.cohorts} />
      </Panel>

      <div className="an-grid">
        <Panel kicker="Players" title="Played each day">
          <Bars data={r.daily.map((d) => ({ x: shortDay(d.day), y: d.active_players, tip: `${d.active_players} players · ${d.new_players} new · ${d.sessions} sessions` }))} />
        </Panel>
        <Panel kicker="Players" title="New players each day">
          <Bars data={r.daily.map((d) => ({ x: shortDay(d.day), y: d.new_players, tip: `${d.new_players} new players` }))} />
        </Panel>
        <Panel kicker="Time" title="Minutes played each day">
          <Bars data={r.daily.map((d) => ({ x: shortDay(d.day), y: Math.round(d.minutes), tip: `${duration(d.minutes)} played` }))} />
        </Panel>
        <Panel kicker="Time" title="When sessions start" intro={`Hour of day, ${r.timezone}.`}>
          <Bars data={Array.from({ length: 24 }, (_, h) => {
            const row = r.hours.find((x) => x.hour === h);
            return { x: String(h), y: row?.sessions ?? 0, tip: `${h}:00 · ${row?.sessions ?? 0} sessions by ${row?.players ?? 0} players` };
          })} />
        </Panel>
      </div>

      <Panel kicker="Characters" title="Classes"
        intro="Deaths and kills are per hour played. Played 2+ days is the share of that class's heroes whose owner came back on another day.">
        <Table cols={["Class", "Heroes", "Avg level", "Top level", "Hours played", "Played 2+ days", "Deaths / h", "Kills / h"]}
          rows={r.classes.map((c) => [cls(c.class), num(c.heroes), num(c.avg_level, 1), num(c.max_level), num(c.play_hours, 1),
            pct(c.played_2_days, c.heroes), c.play_hours ? num(c.deaths / c.play_hours, 1) : "–",
            c.play_hours ? num(c.kills / c.play_hours, 1) : "–"])} />
        <div className="an-grid an-split">
          <Shares title="Races" rows={r.makeup.races.map((x) => [n.races?.[x.code] ?? x.code, x.heroes])} />
          <Shares title="Specializations" rows={r.makeup.specializations.map((x) => [n.specializations?.[x.code] ?? x.code, x.heroes])} />
          <Shares title="Talents picked" rows={r.makeup.talents.map((x) => [x.talent.replaceAll("_", " "), x.heroes])} empty="No talents learned yet." />
        </div>
      </Panel>

      <Panel kicker="Progression" title="Play time to reach each level"
        intro="Median minutes of play (not calendar time) a hero had before reaching the level, across all time. A jump between levels is a slow stretch.">
        <Table cols={["Level", "Heroes reached", "Median play time", "Median sessions"]}
          rows={r.progression.map((p) => [num(p.level), num(p.heroes), duration(p.median_minutes), num(p.median_sessions, 1)])}
          empty="No one has levelled up yet." />
      </Panel>

      <Panel kicker="World" title="Rooms" intro="Where heroes spend their time, and what happens there.">
        <Table cols={["Room", "Time spent", "", "Visits", "Heroes", "Deaths", "Wolves killed", "Fish caught"]}
          rows={(() => {
            const top = Math.max(1, ...r.rooms.map((x) => x.minutes));
            return r.rooms.map((x) => [area(x.area_id), duration(x.minutes), <Meter key="m" value={x.minutes / top} />,
              num(x.visits), num(x.heroes), num(x.deaths), num(x.kills), num(x.fish)]);
          })()}
          empty="No room data yet." />
      </Panel>

      <Panel kicker="Quests" title="Quest completion"
        intro="Acceptances in this period, and whether they were finished or abandoned. A low finish rate or a long median time points at a confusing or tedious quest.">
        <Table cols={["Quest", "Accepted", "Finished", "Abandoned", "Finish rate", "Median time to finish"]}
          rows={r.quests.map((q) => [quest(q.quest), num(q.accepted), num(q.completed), num(q.abandoned),
            pct(q.completed, q.accepted), duration(q.median_minutes)])}
          empty="No quests accepted in this period." />
      </Panel>

      <Economy r={r} />

      <Panel kicker="Activity" title="What heroes did" intro="Every recorded action in this period.">
        <Table cols={["Action", "Times", "Heroes"]}
          rows={r.activity.map((a) => [KIND_LABELS[a.kind] ?? a.kind, num(a.kind === "fish" ? a.fish : a.events), num(a.heroes)])}
          empty="Nothing recorded yet." />
      </Panel>

      <Panel kicker="Players" title="Everyone" intro="Each player with their heroes, newest activity first. Beta testers show their label.">
        <Table cols={["Player", "Heroes", "Plays on", "Sessions", "Play time", "Days played", "First played", "Last played", "Room"]}
          rows={r.players.map((p) => [
            p.tester ? <span key="t">{p.tester}{p.revoked && <small> revoked</small>}</span> : `#${p.player_id}`,
            p.heroes.map((h) => `${h.name} (${cls(h.class)} ${h.level})`).join(", "),
            p.client ?? "–", num(p.sessions), duration(p.minutes), num(p.days),
            p.first_seen ? new Date(p.first_seen).toLocaleDateString() : "–", ago(p.last_seen), area(p.area_id)])}
          empty="No players yet." />
        <div className="an-clients">
          {r.clients.map((c) => (
            <span key={c.client}><b>{c.client === "web" ? "Web player" : "Desktop"}</b> {num(c.players)} players · {num(c.sessions)} sessions · {num(c.hours, 1)} h</span>
          ))}
        </div>
      </Panel>
    </>
  );
}

const KIND_LABELS = {
  room: "Changed room", level_up: "Levelled up", death: "Died", revive: "Came back to life", kill: "Killed a wolf",
  fish: "Fish caught", fishing_level: "Fishing level gained", quest_accept: "Accepted a quest",
  quest_complete: "Finished a quest", quest_abandon: "Abandoned a quest", item: "Bag item gained or lost",
  coin: "Coin changed hands", silver: "Silver changed hands", gold: "Gold changed hands", talent: "Learned a talent rank",
  talent_reset: "Reset a talent", party_join: "Joined a party", chat: "Quick chat", chapter: "Changed chapter",
  hero_created: "Made a hero", hero_deleted: "Deleted a hero",
};

function Stopped({ r, area, quest, cls }) {
  const list = r.stopped;
  const tally = (key) => {
    const counts = new Map();
    for (const p of list) for (const k of [].concat(key(p) ?? "–")) counts.set(k, (counts.get(k) ?? 0) + 1);
    return [...counts].sort((a, b) => b[1] - a[1]);
  };
  const oneSession = list.filter((p) => p.sessions <= 1).length;
  return (
    <Panel kicker="Friction" title={`Players who stopped (unseen ${r.lapsed_days}+ days)`}
      intro="Where each player was at the end of their last session. Clusters at one level, room or quest are likely friction points.">
      {list.length === 0 ? <p className="an-empty">Nobody has stopped playing in this period.</p> : (
        <>
          <div className="an-callout">
            <b>{list.length}</b> players stopped · <b>{oneSession}</b> ({pct(oneSession, list.length)}) never came back after their first session ·
            median play time before stopping <b>{duration(median(list.map((p) => p.minutes)))}</b>
          </div>
          <div className="an-grid an-split">
            <Shares title="Hero level" rows={tally((p) => (p.level == null ? "–" : `Level ${p.level}`))} />
            <Shares title="Last room" rows={tally((p) => area(p.area_id))} />
            <Shares title="Quest in progress" rows={tally((p) => (p.open_quests?.length ? p.open_quests.map(quest) : "No open quest"))} />
          </div>
          <Table cols={["Player", "Hero", "Level", "Last room", "Open quests", "Play time", "Sessions", "Last played"]}
            rows={list.map((p) => [p.tester ?? `#${p.player_id}`, p.name ?? "–", p.level == null ? "–" : `${cls(p.class)} ${p.level}`,
              area(p.area_id), p.open_quests?.map(quest).join(", ") || "–", duration(p.minutes), num(p.sessions), ago(p.last_seen)])} />
        </>
      )}
    </Panel>
  );
}

// 100 copper = 1 silver, 100 silver = 1 gold.
export function coins(copper) {
  const c = Number(copper || 0);
  const parts = [];
  if (c >= 10000) parts.push(`${num(Math.floor(c / 10000))}g`);
  if (Math.floor(c / 100) % 100) parts.push(`${Math.floor(c / 100) % 100}s`);
  if (c % 100 || !parts.length) parts.push(`${c % 100}c`);
  return parts.join(" ");
}

function Economy({ r }) {
  const sum = (key) => r.economy.reduce((t, d) => t + Number(d[key] || 0), 0);
  return (
    <Panel kicker="Economy" title="Money and items"
      intro="Money entering the world (loot, rewards, sales) against money leaving it (purchases, fees). Earning far more than spending means prices will need to rise.">
      <section className="metrics an-tiles">
        <Tile label="Coin earned" value={coins(sum("copper_earned"))} />
        <Tile label="Coin spent" value={coins(sum("copper_spent"))} />
        <Tile label="Coin held now" value={coins(r.wealth.copper_held)} note="all heroes" />
      </section>
      <Table cols={["Item", "Gained", "Lost or used"]}
        rows={r.items.map((i) => [i.item.replaceAll("_", " "), num(i.gained), num(i.lost)])}
        empty="No items changed hands in this period." />
    </Panel>
  );
}

function median(values) {
  const v = values.filter((x) => x != null).map(Number).sort((a, b) => a - b);
  if (!v.length) return null;
  const mid = Math.floor(v.length / 2);
  return v.length % 2 ? v[mid] : (v[mid - 1] + v[mid]) / 2;
}

// ---- Building blocks -------------------------------------------------------

function Panel({ kicker, title, intro, children }) {
  return (
    <section className="panel an-panel">
      <div className="label gold">{kicker}</div>
      <h2>{title}</h2>
      {intro && <p className="an-intro">{intro}</p>}
      {children}
    </section>
  );
}

function Tile({ label, value, note }) {
  return (
    <div className="panel an-tile">
      <span className="label">{label}</span>
      <strong>{value}</strong>
      {note && <small>{note}</small>}
    </div>
  );
}

function Meter({ value }) {
  return <span className="an-meter" aria-hidden="true"><i style={{ width: `${Math.max(2, value * 100)}%` }} /></span>;
}

function Table({ cols, rows, empty = "No data yet." }) {
  if (!rows.length) return <p className="an-empty">{empty}</p>;
  return (
    <div className="an-table">
      <table>
        <thead><tr>{cols.map((c, i) => <th key={i} scope="col">{c}</th>)}</tr></thead>
        <tbody>{rows.map((row, i) => <tr key={i}>{row.map((cell, j) => <td key={j}>{cell}</td>)}</tr>)}</tbody>
      </table>
    </div>
  );
}

function Funnel({ steps }) {
  const first = steps[0]?.players || 0;
  if (!first) return <p className="an-empty">No new players in this period yet.</p>;
  let biggest = -1, biggestAt = -1;
  steps.forEach((s, i) => {
    if (i === 0) return;
    const drop = steps[i - 1].players - s.players;
    if (drop > biggest) { biggest = drop; biggestAt = i; }
  });
  return (
    <ol className="an-funnel">
      {steps.map((s, i) => {
        const prev = i ? steps[i - 1].players : s.players;
        const lost = prev - s.players;
        return (
          <li key={s.step} className={i === biggestAt && biggest > 0 ? "an-worst" : ""}
            title={`${s.players} of ${first} players (${pct(s.players, first)})${i ? ` · ${lost} lost at this step` : ""}`}>
            <span className="an-step">{s.step}</span>
            <span className="an-track"><i style={{ width: `${Math.max(1, (100 * s.players) / first)}%` }} /></span>
            <span className="an-count">{num(s.players)} <small>{pct(s.players, first)}</small></span>
            <span className="an-lost">{i && lost > 0 ? `−${lost}` : ""}{i === biggestAt && biggest > 0 ? " biggest drop" : ""}</span>
          </li>
        );
      })}
    </ol>
  );
}

function Cohorts({ cohorts }) {
  if (!cohorts.length) return <p className="an-empty">No players started in this period yet.</p>;
  const total = (key) => {
    const known = cohorts.filter((c) => c[key] != null);
    const players = known.reduce((t, c) => t + c.players, 0);
    return players ? known.reduce((t, c) => t + c[key], 0) / players : null;
  };
  const cell = (value, players) => {
    if (value == null) return <td className="an-heat an-na" title="Not that many days yet">·</td>;
    const share = players ? value / players : 0;
    return (
      <td className="an-heat" style={{ "--heat": share }} title={`${value} of ${players} players`}>
        {Math.round(share * 100)}%
      </td>
    );
  };
  return (
    <div className="an-table">
      <table className="an-cohorts">
        <thead><tr><th scope="col">First played</th><th scope="col">Players</th><th scope="col">Day 1</th><th scope="col">Day 7</th><th scope="col">Day 30</th><th scope="col">Returned</th></tr></thead>
        <tbody>
          <tr className="an-overall">
            <td>All</td><td>{num(cohorts.reduce((t, c) => t + c.players, 0))}</td>
            {["d1", "d7", "d30", "returned"].map((k) => {
              const v = total(k);
              return v == null ? <td key={k} className="an-heat an-na">·</td>
                : <td key={k} className="an-heat" style={{ "--heat": v }}>{Math.round(v * 100)}%</td>;
            })}
          </tr>
          {cohorts.map((c) => (
            <tr key={c.day}>
              <td>{shortDay(c.day)}</td><td>{num(c.players)}</td>
              {cell(c.d1, c.players)}{cell(c.d7, c.players)}{cell(c.d30, c.players)}{cell(c.returned, c.players)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Shares({ title, rows, empty = "No data yet." }) {
  const top = Math.max(1, ...rows.map((r) => r[1]));
  const total = rows.reduce((t, r) => t + r[1], 0);
  return (
    <div className="an-shares">
      <h3>{title}</h3>
      {rows.length === 0 ? <p className="an-empty">{empty}</p> : (
        <ul>
          {rows.slice(0, 8).map(([label, value]) => (
            <li key={label} title={`${value} (${pct(value, total)})`}>
              <span>{label}</span><Meter value={value / top} /><b>{num(value)}</b>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

// A single-series column chart with a hover tooltip.
function Bars({ data }) {
  const [hover, setHover] = useState(null);
  const box = useRef(null);
  const W = 520, H = 150, pad = { l: 34, r: 6, t: 8, b: 22 };
  const max = Math.max(1, ...data.map((d) => d.y));
  const step = niceStep(max);
  const top = Math.ceil(max / step) * step;
  const bw = (W - pad.l - pad.r) / Math.max(1, data.length);
  const y = (v) => pad.t + (H - pad.t - pad.b) * (1 - v / top);
  const ticks = useMemo(() => Array.from({ length: Math.round(top / step) + 1 }, (_, i) => i * step), [top, step]);
  const labelEvery = Math.ceil(data.length / 8);
  return (
    <div className="an-chart" ref={box} onPointerLeave={() => setHover(null)}>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Column chart">
        {ticks.map((t) => (
          <g key={t}>
            <line x1={pad.l} x2={W - pad.r} y1={y(t)} y2={y(t)} className="an-grid-line" />
            <text x={pad.l - 6} y={y(t) + 3} textAnchor="end" className="an-axis">{num(t)}</text>
          </g>
        ))}
        {data.map((d, i) => {
          const x = pad.l + i * bw;
          const h = Math.max(0, y(0) - y(d.y));
          const w = Math.max(1, bw - 2);
          return (
            <g key={i} onPointerEnter={() => setHover(i)}>
              <rect x={x} y={pad.t} width={bw} height={H - pad.t - pad.b} fill="transparent" />
              {d.y > 0 && <path className={"an-bar" + (hover === i ? " on" : "")}
                d={roundedTop(x + 1, y(d.y), w, h, Math.min(4, w / 2, h))} />}
              {i % labelEvery === 0 && <text x={x + bw / 2} y={H - 6} textAnchor="middle" className="an-axis">{d.x}</text>}
            </g>
          );
        })}
      </svg>
      {hover != null && (
        <div className="an-tip" style={{ left: `${((pad.l + (hover + 0.5) * bw) / W) * 100}%` }}>
          <b>{data[hover].x}</b> {data[hover].tip}
        </div>
      )}
    </div>
  );
}

function roundedTop(x, y, w, h, r) {
  if (h <= 0) return "";
  return `M${x},${y + h}V${y + r}Q${x},${y} ${x + r},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + h}Z`;
}

function niceStep(max) {
  const raw = max / 4;
  const mag = 10 ** Math.floor(Math.log10(raw || 1));
  const n = raw / mag;
  return Math.max(1, (n <= 1 ? 1 : n <= 2 ? 2 : n <= 5 ? 5 : 10) * mag);
}
