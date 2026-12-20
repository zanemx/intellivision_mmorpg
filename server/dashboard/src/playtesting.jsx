import { adminFetch } from "./access";
import React, { useEffect, useRef, useState } from "react";
import { delta, filterIssues, formatElapsed, levelIntervals, resolveReport, sections } from "./playtest-model.mjs";

const base = "/dashboard/assets/playtesting/";
const link = (report, section, item) =>
  ["#playtesting", report.id, section, item].filter(Boolean).join("/");

function Capture({ report, id: first, more = [] }) {
  const dialog = useRef(null);
  const [index, select] = useState(0);
  const shots = [first, ...more];
  const id = shots[index];
  const src = base + report.id + "/" + id + ".png";
  const caption = report.captures[id];
  const move = offset => select(i => (i + offset + shots.length) % shots.length);
  const controls = more.length > 0 && (
    <div className="pt-gallery">
      <button type="button" aria-label="Previous screenshot" onClick={() => move(-1)}>←</button>
      <span aria-live="polite">{index + 1} / {shots.length}</span>
      <button type="button" aria-label="Next screenshot" onClick={() => move(1)}>→</button>
    </div>
  );
  return (
    <figure onKeyDown={event => {
      if (more.length && ["ArrowLeft", "ArrowRight"].includes(event.key)) {
        event.preventDefault();
        move(event.key === "ArrowLeft" ? -1 : 1);
      }
    }}>
      <button className="pt-frame" onClick={() => dialog.current.showModal()} aria-label={"Enlarge " + caption}>
        <img loading="lazy" width="640" height="480" src={src} alt={caption}/>
        <span aria-hidden="true">⤢</span>
      </button>
      <figcaption>{controls}{caption}</figcaption>
      {more.length > 0 && <div className="pt-thumbs">
        {shots.map((name, i) => <button key={name} aria-label={report.captures[name]}
          aria-current={index === i ? "true" : undefined} onClick={() => select(i)}>
          <img loading="lazy" width="80" height="60" src={base + report.id + "/" + name + ".png"} alt=""/>
        </button>)}
      </div>}
      <dialog ref={dialog} aria-label={caption} onClick={event => {
        if (event.target === dialog.current) dialog.current.close();
      }}>
        <img loading="lazy" width="640" height="480" src={src} alt={caption}/>
        <form method="dialog">{controls}<span>{caption}</span><button autoFocus>Close</button></form>
      </dialog>
    </figure>
  );
}

function Experience({ report }) {
  const data = report.experience;
  const max = Math.max(...data.rows.map(row => row.combat + row.quest));
  return (
    <section className="pt-box pt-xp">
      <h2>Where XP came from</h2>
      <p>{data.period}</p>
      <ul>
        {data.rows.map(({ level, kills, combat, quest }) => (
          <li key={level}>
            <b>Level {level}</b> · {kills} kills
            <span className="pt-bar" aria-hidden="true">
              <i style={{width: 100 * combat / max + "%"}}/>
              <i style={{width: 100 * quest / max + "%"}}/>
            </span>
            <small><span>Combat {combat.toLocaleString("en-US")} XP</span> · <span>Quests {quest} XP</span></small>
          </li>
        ))}
      </ul>
      <p>{data.note}</p>
      {report.progression && <a href={link(report, "progression")}>Compare every level →</a>}
    </section>
  );
}

function Journey({ report }) {
  const [level, setLevel] = useState("");
  const [illustrated, setIllustrated] = useState(true);
  const levels = [...new Set(report.journey.map(step => step[0]))];
  const steps = report.journey.filter(step => !level || level === step[0]);
  return (
    <div className="pt-columns pt-journey">
      <section>
        <div className="pt-row pt-tools">
          <h2>The route</h2>
          <div className="pt-row">
            <label><input type="checkbox" checked={illustrated}
              onChange={e => setIllustrated(e.target.checked)}/> Screenshots</label>
            <select aria-label="Journey level" value={level} onChange={e => setLevel(e.target.value)}>
              <option value="">All levels</option>
              {levels.map(id => <option key={id} value={id}>Level {id.slice(1)}</option>)}
            </select>
          </div>
        </div>
        <ol className="pt-timeline">
          {steps.map(([level, title, note, shot]) => (
            <li key={title}>
              <div className="pt-marker">{level}</div>
              <div>
                <h3>{title}</h3>
                <p>{note}</p>
                {shot && illustrated && <Capture report={report} id={shot}/>}
              </div>
            </li>
          ))}
        </ol>
      </section>
      <aside>
        {report.verdict && <section className="pt-box pt-verdict">
          <h2>Would I keep playing?</h2>
          <p>{report.verdict}</p>
          <a href={link(report, "scores", "new")}>First impressions →</a>
        </section>}
        {report.experience && <Experience report={report}/>}
        <section className="pt-box">
          <h2>What to change first</h2>
          {report.priorities.map(([heading, copy, id]) => (
            <div key={heading}>
              <h3>{heading}</h3>
              <p>{copy} {id && <a href={link(report, "issues", id)}>{id}</a>}</p>
            </div>
          ))}
          <a href={link(report, "issues")}>View all findings →</a>
        </section>
        <section className="pt-box">
          <h2>How we tested</h2>
          {report.method.map(p => <p key={p}>{p}</p>)}
          <a href={link(report, "scores")}>Read the scorecards →</a>
        </section>
      </aside>
    </div>
  );
}

const number = value => value.toLocaleString("en-US");

function Progression({ report }) {
  const [metric, setMetric] = useState("earned");
  const { levels, intro, timing, observations } = report.progression;
  const intervals = levelIntervals(levels);
  const max = Math.max(...intervals.map(interval => interval[metric]));
  const xp = metric === "earned";
  const repeats = levels.some(row => row.repeat > 0);
  const parts = xp ? ["combat", "first", "repeat"] : ["elapsed"];
  return (
    <div className="pt-columns pt-progression">
      <section>
        <div className="pt-row pt-tools">
          <h2>Level by level</h2>
          <select aria-label="Progression metric" value={metric} onChange={e => setMetric(e.target.value)}>
            <option value="earned">XP earned</option>
            <option value="elapsed">Elapsed time</option>
          </select>
        </div>
        <p>{intro}</p>
        <div className="pt-legend">
          {xp ? <>
            <span className="combat">Combat</span>
            <span className="first">First turn-ins</span>
            {repeats && <span className="repeat">Repeat deliveries</span>}
          </> : <span className="elapsed">Time spent at each level</span>}
        </div>
        {intervals.map(row => (
          <details key={row.level} className="pt-interval">
            <summary>
              <span>{row.label ?? (row.level + " → " + (row.level + 1))}</span>
              <span className="pt-stack" aria-hidden="true">
                {parts.map(part => <i key={part} className={part} style={{ width: 100 * row[part] / max + "%" }}/>)}
              </span>
              <strong>{xp ? number(row.earned) + " XP" : formatElapsed(row.elapsed)}</strong>
            </summary>
            <div>
              <h3>{row.title}</h3>
              <p>{row.note}</p>
              <dl>
                <div><dt>Combat · {row.kills} kills</dt><dd>{number(row.combat)} XP</dd></div>
                <div><dt>First turn-ins · {row.unique}</dt><dd>{number(row.first)} XP</dd></div>
                {repeats && <div><dt>Repeat deliveries · {row.deliveries}</dt><dd>{number(row.repeat)} XP</dd></div>}
                <div><dt>Lifetime XP</dt><dd>{number(row.start)} → {number(row.end)}</dd></div>
                <div><dt>Time at level {row.level}</dt><dd>{formatElapsed(row.elapsed)}</dd></div>
              </dl>
            </div>
          </details>
        ))}
        <p><small>{timing}</small></p>
      </section>
      <aside>
        {observations.map(({ title, copy, shots }) => (
          <section className="pt-box" key={title}>
            <h3>{title}</h3>
            <p>{copy}</p>
            {shots?.length > 0 && <Capture report={report} id={shots[0]} more={shots.slice(1)}/>}
          </section>
        ))}
      </aside>
    </div>
  );
}

function StyleComparison({ report, styles, categories }) {
  const [category, choose] = useState(0);
  return <details className="pt-perspectives">
    <summary>Compare {styles.length} play styles by category</summary>
    <label>Category
      <select value={category} onChange={event => choose(Number(event.target.value))}>
        {categories.map((name, i) => <option key={name} value={i}>{name}</option>)}
      </select>
    </label>
    <dl>
      {styles.map(s => {
        const [rating, reason] = s.scores[category];
        return <div key={s.id}>
          <dt><a href={link(report, "scores", s.id)}>{s.title}</a></dt>
          <dd>{rating == null ? "N/A" : rating + "/10"}</dd>
          <dd>{reason}</dd>
        </div>;
      })}
    </dl>
  </details>;
}

function Scores({ report, session, previous, categories }) {
  const prior = previous?.sessions.find(s => s.id === session.id);
  const styles = report.sessions.filter(s => s.playStyle);
  const scenarios = report.sessions.filter(s => !s.playStyle && !s.followup);
  const followups = report.sessions.filter(s => s.followup);
  const options = sessions => sessions.map(s => <option key={s.id} value={s.id}>{s.title}</option>);
  return (
    <section>
      <div className="pt-row pt-score-heading">
        <h2>Session scorecards</h2>
        <label className="pt-picker">Session
          <select value={session.id} onChange={e => { window.location.hash = link(report, "scores", e.target.value); }}>
            {styles.length > 0 && <optgroup label="Play styles">{options(styles)}</optgroup>}
            {scenarios.length > 0 && <optgroup label="Focused tests">{options(scenarios)}</optgroup>}
            {followups.length > 0 && <optgroup label="Follow-up">{options(followups)}</optgroup>}
          </select>
        </label>
      </div>
      {styles.length > 0 && <nav className="pt-sessions" aria-label="Choose a play style">
        {styles.map(s => <a key={s.id} href={link(report, "scores", s.id)}
          aria-current={s === session ? "true" : undefined}>{s.title}</a>)}
      </nav>}
      {styles.length > 1 && <StyleComparison key={session.id} report={report} categories={categories} styles={styles}/>}
      <div className="pt-columns">
        <div>
          <h3>{session.followup && "Follow-up · "}{session.title} · {session.actor}</h3>
          <p>{session.note}</p>
          <small>{previous ? "Change since " + previous.commit.slice(0,7) : "Baseline for this play style"} · N/A means untested or unavailable.</small>
          <dl className="pt-scores">
            {categories.map((category, i) => {
              const [value, reason] = session.scores[i];
              const change = delta(value, prior?.scores[i][0]);
              return <div key={category}>
                <dt>{category}</dt>
                <dd>
                  <strong>{value == null ? "N/A" : value + "/10"}</strong>
                  {change && <small> ({change})</small>}
                  {value != null && <meter value={value} min="0" max="10" aria-label={category}/>}
                </dd>
                <dd>{reason}</dd>
              </div>;
            })}
          </dl>
        </div>
        <aside>
          <Capture key={session.id} report={report} id={session.shot} more={session.more}/>
        </aside>
      </div>
    </section>
  );
}

function Findings({ report, item }) {
  const [filter, setFilter] = useState("All");
  const [query, setQuery] = useState("");
  const target = useRef(null);
  useEffect(() => {
    if (target.current) target.current.scrollIntoView({ block: "start" });
  }, [item]);
  const issues = filterIssues(report.issues, filter, query);
  return (
    <section>
      <div className="pt-row pt-tools">
        <h2>Open findings</h2>
        <div className="pt-row">
          <input type="search" aria-label="Search findings" placeholder="Search findings" value={query}
            onChange={e => setQuery(e.target.value)}/>
          <label>Severity <select value={filter} onChange={e => setFilter(e.target.value)}>
            {["All", "P0", "P1", "P2", "P3"].map(level => <option key={level} value={level}>
              {level} ({report.issues.filter(i => level === "All" || i.severity === level).length})
            </option>)}
          </select></label>
        </div>
      </div>
      <small role="status">{issues.length} of {report.issues.length} · P0 Blocker or data loss · P1 Major failure · P2 Gameplay or usability · P3 Polish</small>
      {!issues.length && <p>No matching findings. <button onClick={() => { setQuery(""); setFilter("All"); }}>Clear filters</button></p>}
      {issues.map(issue => (
        <details className="pt-issue" key={issue.id} open={item === issue.id}
          ref={item === issue.id ? target : null}>
          <summary>
            <span className={"pt-severity " + issue.severity}>{issue.severity}</span>
            <code>{issue.id}</code>
            <strong>{issue.title}</strong>
          </summary>
          <div className="pt-columns">
            <div>
              <small>{issue.system} · {issue.zone} · {issue.hero} · {issue.frequency}</small>
              <small className="pt-build">Tested on <code>{report.commit}</code></small>
              <h3>Reproduce</h3>
              <ol>{issue.steps.map(step => <li key={step}>{step}</li>)}</ol>
              <p><b>Expected</b> {issue.expected}</p>
              <p><b>Observed</b> {issue.actual}</p>
              <p><b>Likely cause</b> {issue.cause}</p>
              <p><b>Recommendation</b> {issue.fix}</p>
              <pre>{issue.log}</pre>
              <a href={link(report, "issues", issue.id)}>Link to {issue.id} ↗</a>
            </div>
            <aside><Capture report={report} id={issue.shots[0]} more={issue.shots.slice(1)}/></aside>
          </div>
        </details>
      ))}
    </section>
  );
}

function CohortTable({ rows, caption }) {
  return <table>
    <caption>{caption}</caption>
    <thead><tr><th>Players</th><th>In</th><th>Full</th><th>Median</th><th>p95</th></tr></thead>
    <tbody>{rows.map(row =>
      <tr key={row[0]}>{row.map((value,i) => <td key={i}>{value}</td>)}</tr>
    )}</tbody>
  </table>;
}

function Network({ report }) {
  const [topic, select] = useState("");
  const topics = [...new Set(report.network.map(scene => scene.topic).filter(Boolean))];
  const scenes = topic ? report.network.filter(scene => scene.topic === topic) : report.network;
  return <div className="pt-columns">
    <section>
      <div className="pt-row pt-tools">
        <h2>Inside the emulator</h2>
        {topics.length > 0 && <label className="pt-picker">Topic
          <select value={topic} onChange={event => select(event.target.value)}>
            <option value="">All tests ({report.network.length})</option>
            {topics.map(name => <option key={name}>{name}</option>)}
          </select>
        </label>}
      </div>
      {scenes.map(({title, copy, shots}, i) => <section key={topic + title} className="pt-scene">
        <h3>{title}</h3>
        <p>{copy}</p>
        <details open={i === 0}>
          <summary>{shots.length} screenshots<span className="pt-scene-label"> · {title}</span></summary>
          <div className="pt-pair">{shots.map(id => <Capture key={id} report={report} id={id}/>)}</div>
        </details>
      </section>)}
    </section>
    <aside>
      <section className="pt-box">
        <h2>Emulator clients</h2>
        <CohortTable rows={report.emulators} caption="Server processing time in milliseconds"/>
        <p>{report.timing}</p>
      </section>
      <section className="pt-box">
        <h2>Simulated clients</h2>
        <CohortTable rows={report.waves} caption="Loopback HTTP round trip in milliseconds"/>
        <p>{report.load}</p>
      </section>
    </aside>
  </div>;
}

function Comparison({ report }) {
  return <section>
    <h2>Vanilla World of Warcraft</h2>
    <p className="pt-description">{report.comparison.intro}</p>
    <div className="pt-compare">
      {report.comparison.zones.map(zone => <section className="pt-box" key={zone.name}>
        <h3>{zone.name}</h3>
        <small>{zone.location}</small>
        {zone.route && <ol className="pt-route">
          {zone.route.map(stop => <li key={stop}>{stop}</li>)}
        </ol>}
        <p>{zone.note}</p>
        <p>{zone.lesson}</p>
        {zone.source ? <a href={zone.source} target="_blank" rel="noreferrer">{zone.sourceLabel ?? "Classic quest route"} ↗</a>
          : <a href={link(report, "journey")}>See the playthrough →</a>}
      </section>)}
    </div>
    <p className="pt-description">{report.comparison.takeaway}</p>
  </section>;
}

export function Playtesting({ route }) {
  const [data, setData] = useState();
  const [attempt, retry] = useState(0);
  const body = useRef(null);
  useEffect(() => {
    if (!body.current || body.current.querySelector("details[open]")) return;
    if (body.current.getBoundingClientRect().top < 0) body.current.scrollIntoView();
  }, [route]);
  useEffect(() => {
    const controller = new AbortController();
    adminFetch(base + "reports.json", { signal: controller.signal, cache: "no-cache" })
      .then(response => {
        if (!response.ok) throw Error(response.status);
        return response.json();
      })
      .then(result => setData(result.reports?.length ? result : null))
      .catch(() => { if (!controller.signal.aborted) setData(null); });
    return () => controller.abort();
  }, [attempt]);
  if (!data) return <section className="pt" role="status">{data === null ?
    <>Reports unavailable. <button onClick={() => { setData(); retry(a => a+1); }}>Try again</button></> :
    "Loading playtest reports…"}</section>;
  const { reports, categories } = data;
  const current = resolveReport(reports, route);
  const { report, section } = current;
  return (
    <article className="pt">
      <link rel="stylesheet" href="/dashboard/assets/playtesting.css" />
      <div className="pt-row pt-heading">
        <h1>Playtesting</h1>
        {reports.length > 1 ? (
          <label>Report <select value={report.id} onChange={e => {
            const next = reports.find(r => r.id === e.target.value);
            const style = section === "scores" ? next.sessions.find(s => s.id === current.session.id) : null;
            window.location.hash = link(next, section, style?.id);
          }}>
            {reports.map(r => <option key={r.id} value={r.id}>{r.date} · {r.commit.slice(0,7)}</option>)}
          </select></label>
        ) : <time dateTime={report.date}>{report.dateLabel}</time>}
      </div>
      <div className="pt-cover">
        <div className="pt-kicker">Report {report.number} <span>·</span> ROM {report.version} <span>·</span> <code title={report.commit}>{report.commit.slice(0,7)}</code></div>
        <h2>{report.title}</h2>
        <p>{report.summary}</p>
      </div>
      <dl className="pt-highlights">
        {report.stats.map(([caption, value]) => <div key={caption}><dt>{caption}</dt><dd>{value}</dd></div>)}
      </dl>
      <nav className="pt-nav" aria-label="Report sections">
        {Object.entries(sections).map(([key, label]) => (key !== "progression" || report.progression) && <a key={key} href={link(report,key)}
          aria-current={section === key ? "page" : undefined}>{label}
          {key === "issues" && <span>{report.issues.length}</span>}
        </a>)}
      </nav>
      <div className="pt-body" key={report.id} ref={body}>
        {section === "journey" && <Journey report={report}/>}
        {section === "progression" && <Progression report={report}/>}
        {section === "scores" && <Scores {...current} categories={categories}/>}
        {section === "issues" && <Findings key={current.item} {...current}/>}
        {section === "network" && <Network report={report}/>}
        {section === "comparison" && <Comparison report={report}/>}
      </div>
      <div className="pt-end">Tested locally · <code>{report.commit}</code></div>
    </article>
  );
}
