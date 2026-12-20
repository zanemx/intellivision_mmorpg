import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { colors } from "./map";
import { RealmAtlas } from "./atlas";
import { Armory } from "./armory";
import { useAccess, SignIn, Staff } from "./access";
import { BetaKeys } from "./beta-keys";
import { Database } from "./database";
import { Analytics } from "./analytics";
import { Features } from "./features";
import { Playtesting } from "./playtesting";

const glyphs = {
  tower: [
    "11011011",
    "11111111",
    "01111110",
    "01100110",
    "01111110",
    "01100110",
    "11100111",
    "11100111",
  ],
  hero: [
    "0011100",
    "0111110",
    "0011100",
    "0001000",
    "0111110",
    "1101011",
    "0011100",
    "0110110",
  ],
  gem: ["0011100", "0111110", "1111111", "0111110", "0011100", "0001000"],
  flag: [
    "1100000",
    "1111110",
    "1111100",
    "1111110",
    "1100000",
    "1100000",
    "1100000",
  ],
  book: ["1110111", "1010101", "1010101", "1010101", "1111111", "0001000"],
};
function Icon({ name }) {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 8 8"
      className="pixel-icon"
      shapeRendering="crispEdges"
    >
      {glyphs[name].flatMap((row, y) =>
        [...row].map((v, x) =>
          v === "1" ? (
            <rect
              key={y * 8 + x}
              x={x}
              y={y}
              width="1"
              height="1"
              fill="currentColor"
            />
          ) : null,
        ),
      )}
    </svg>
  );
}
function useRealm() {
  const [state, set] = useState({ data: null, failed: false });
  useEffect(() => {
    let active = true,
      timer;
    const controller = new AbortController();
    async function refresh() {
      const request = new AbortController();
      const timeout = setTimeout(() => request.abort(), 7000);
      function cancel() {
        request.abort();
      }
      controller.signal.addEventListener("abort", cancel, { once: true });
      try {
        const r = await fetch("/v1/dashboard", {
          signal: request.signal,
          cache: "no-store",
        });
        if (!r.ok) throw Error();
        const data = await r.json();
        if (active)
          set((previous) => {
            const sha = data.last_git_restart?.commit;
            // Keep the atlas layout and painted terrain when only player positions change.
            const areas = previous.data?.areas;
            const sameAreas = areas && JSON.stringify(areas) === JSON.stringify(data.areas);
            return {
              data: sameAreas ? { ...data, areas } : data,
              failed: false,
              lastSeenCommit: sha || previous.lastSeenCommit,
              noticedCommit:
                sha &&
                previous.lastSeenCommit &&
                sha !== previous.lastSeenCommit
                  ? sha
                  : previous.noticedCommit,
            };
          });
      } catch {
        if (active) set((s) => ({ ...s, failed: true }));
      } finally {
        clearTimeout(timeout);
        controller.signal.removeEventListener("abort", cancel);
        if (active) timer = setTimeout(refresh, 5000);
      }
    }
    refresh();
    return () => {
      active = false;
      clearTimeout(timer);
      controller.abort();
    };
  }, []);
  return state;
}
function RealmNotifications({ data }) {
  const previous = React.useRef(null);
  const [notice, setNotice] = useState(null);
  useEffect(() => {
    if (!data?.server_instance || !Array.isArray(data.events)) return;
    const last = previous.current;
    previous.current = data;
    if (!last) return;
    const seen = new Set(last.events.map((event) => event.id));
    const arrivals = [];
    let registrations = 0;
    for (const event of data.events) {
      if (seen.has(event.id)) continue;
      if (event.kind === "arrival") arrivals.push(event.name);
      if (event.kind === "registration") registrations++;
    }
    const messages = [];
    if (last.server_instance !== data.server_instance)
      messages.push("The realm server restarted.");
    if (registrations)
      messages.push(
        registrations === 1
          ? "A new player registered."
          : `${registrations} new players registered.`,
      );
    if (arrivals.length)
      messages.push(
        `${arrivals.slice(0, 3).join(", ")}${arrivals.length > 3 ? " and " + (arrivals.length - 3) + " more" : ""} entered the realm.`,
      );
    if (messages.length) setNotice(messages);
  }, [data]);
  useEffect(() => {
    if (!notice) return;
    const timer = setTimeout(() => setNotice(null), 12000);
    return () => clearTimeout(timer);
  }, [notice]);
  return (
    <div className="realm-notifications">
      <div role="status" aria-live="polite" aria-atomic="true">
        {notice && (
          <div className="realm-notice">
            <div>
              <span className="label gold">Realm activity</span>
              {notice.map((message) => (
                <p key={message}>{message}</p>
              ))}
            </div>
            <button
              type="button"
              aria-label="Dismiss realm notification"
              onClick={() => setNotice(null)}
            >
              ×
            </button>
          </div>
        )}
      </div>
    </div>
  );
}

function Metric({ icon, label, value, extra }) {
  return (
    <div className="metric">
      <span className="metric-icon">
        <Icon name={icon} />
      </span>
      <div>
        <div className="label">{label}</div>
        <strong>{value ?? "—"}</strong>
        {extra && <small>{extra}</small>}
      </div>
    </div>
  );
}
function restartAge(date) {
  const minutes = Math.max(
    0,
    Math.floor((Date.now() - date.getTime()) / 60000),
  );
  if (minutes === 0) return "Just now";
  if (minutes < 60)
    return minutes === 1 ? "1 minute ago" : `${minutes} minutes ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return hours === 1 ? "1 hour ago" : `${hours} hours ago`;
  const days = Math.floor(hours / 24);
  return days === 1 ? "1 day ago" : `${days} days ago`;
}

const tabs = ["Overview", "Database", "Features", "Armory", "Playtesting", "Analytics", "Beta keys", "Staff", "Sign in"];
const permissions = {
  Database: ["admin", "owner"],
  Analytics: ["moderator", "admin", "owner"],
  "Beta keys": ["admin", "owner"],
  Staff: ["owner"],
};
const tabHash = tab => "#" + tab.toLowerCase().replaceAll(" ", "-");

function currentRoute() {
  const hash = window.location.hash;
  if (hash.startsWith("#playtesting/")) return { view: "Playtesting", name: hash.slice(13) };
  if (hash.startsWith("#armory/")) return { view: "Armory", name: hash.slice(8).toUpperCase() };
  return { view: tabs.find((tab) => hash === tabHash(tab)) ?? "Overview" };
}

function App() {
  const [{ view, name }, setRoute] = useState(currentRoute);
  useEffect(() => {
    const changed = () => setRoute(currentRoute());
    window.addEventListener("hashchange", changed);
    return () => window.removeEventListener("hashchange", changed);
  }, []);
  const { data, failed, noticedCommit } = useRealm();
  const access = useAccess();
  const allowed = tab => !permissions[tab] || permissions[tab].includes(access.user?.role);
  const restart = data?.last_git_restart;
  const restartDate = restart && new Date(restart.restarted_at * 1000);
  const [selected, setSelected] = useState(null);
  const areas = data?.areas ?? [];
  const count = data?.players.length;
  const refreshed = data
    ? new Date(data.updated * 1000).toISOString().slice(11, 19) + " UTC"
    : "Waiting for data";
  return (
    <>
      <header>
        <div className="bar">
          <div className="brand">
            <Icon name="tower" />
            PARALELLIA
          </div>
          <nav className="dashboard-tabs" aria-label="Dashboard views">
            {tabs.filter(tab => allowed(tab) && tab !== "Sign in").map((tab) => (
              <a key={tab} href={tabHash(tab)} aria-current={view === tab ? "page" : undefined}>
                {tab}
              </a>
            ))}
            {access.user ? (
              <button title={access.user.email + " · " + access.user.role} onClick={access.signOut}>Sign out</button>
            ) : <a href="#sign-in" aria-current={view === "Sign in" ? "page" : undefined}>Sign in</a>}
          </nav>
          <span className={"status " + (failed ? "warn" : "")}>
            <i />
            {failed ? "Feed offline" : data ? "Realm online" : "Connecting"}
          </span>
        </div>
      </header>
      <RealmNotifications data={data} />
      <main>
        {access.error && <p role="alert" className="notice">{access.error}</p>}
        {!allowed(view) || (view === "Sign in" && !access.user) ? (
          <SignIn access={access} />
        ) : view === "Staff" ? (
          <Staff />
        ) : view === "Beta keys" ? (
          <BetaKeys />
        ) : view === "Analytics" ? (
          <Analytics />
        ) : view === "Playtesting" ? (
          <Playtesting route={name} />
        ) : view === "Armory" ? (
          <Armory name={name} realm={data} presenceAvailable={!!data && !failed} />
        ) : view === "Features" ? (
          <Features />
        ) : view === "Database" ? (
          <Database />
        ) : (
          <>
            <div className="title">
              <div>
                <h1>Realm overview</h1>
              </div>
              <div className="stamp">
                <span className="label">Last snapshot</span>
                <time>{refreshed}</time>
              </div>
            </div>
            {failed && (
              <div role="alert" className="notice">
                Realm data is unavailable.{" "}
                {data
                  ? "Showing the last successful snapshot."
                  : "Reconnecting…"}
              </div>
            )}
            <section className="metrics" aria-label="Realm totals">
              <Metric
                icon="hero"
                label="Players online"
                value={count}
                extra={data ? " / " + data.capacity : ""}
              />
              <Metric icon="gem" label="Characters" value={data?.heroes} />
              <Metric
                icon="flag"
                label="Registered profiles"
                value={data?.profiles}
              />
            </section>
            <div className="layout">
              <section className="panel map-panel">
                <div className="panelhead">
                  <h2>Realm atlas</h2>
                </div>
                {areas.length ? (
                  <RealmAtlas areas={areas} players={data.players} selected={selected} />
                ) : (
                  <div className="placeholder">Waiting for terrain…</div>
                )}
                <div className="legend">
                  <span>
                    <b className="marker" /> Player
                  </span>
                  <span>
                    <b className="path" /> Path
                  </span>
                  <span>
                    <b className="water" /> Water
                  </span>
                  <span className="zone">{data?.realm ?? "—"}</span>
                </div>
              </section>
              <aside>
                <section className="panel">
                  <div className="panelhead inline">
                    <h2>Player roster</h2>
                    <span className="counter">{count ?? "—"}</span>
                  </div>
                  {count ? (
                    <ul className="players">
                      {data.players.map((p) => (
                        <li key={p.name}>
                          <button
                            aria-pressed={selected === p.name}
                            onClick={() => setSelected(selected === p.name ? null : p.name)}
                          >
                            <span
                              className="avatar"
                              style={{ color: colors[p.slot] }}
                            >
                              <Icon name="hero" />
                            </span>
                            <span>
                              <strong>{p.name}</strong>
                              <small>
                                Lv. {p.level} · {p.class}
                              </small>
                              <small>{areas.find((item) => item.id === p.area_id)?.name}</small>
                            </span>
                            <code>
                              {p.x}, {p.y}
                            </code>
                          </button>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <div className="empty">
                      <Icon name="hero" />
                      <strong>
                        {data ? "No active players" : "Waiting for roster"}
                      </strong>
                      <small>
                        {data
                          ? "Heroes appear here when they enter the realm."
                          : "Checking realm presence…"}
                      </small>
                    </div>
                  )}
                </section>
                <section
                  className="panel deployment"
                  aria-live="polite"
                  aria-atomic="true"
                >
                  <div className="panelhead">
                    <h2>Last Git restart</h2>
                    {restart ? (
                      <>
                        {noticedCommit === restart.commit && (
                          <strong>Server restarted for a new release</strong>
                        )}
                        <time
                          className="restart-age"
                          dateTime={restartDate.toISOString()}
                          title={restartDate.toUTCString()}
                        >
                          {restartAge(restartDate)}
                        </time>
                        <a
                          href={`https://github.com/zanemx/intellivision_mmorpg/commit/${restart.commit}`}
                        >
                          Commit {restart.commit.slice(0, 7)}
                        </a>
                      </>
                    ) : (
                      <small>
                        {data
                          ? "No confirmed Git restart recorded."
                          : "Waiting for deployment data…"}
                      </small>
                    )}
                  </div>
                </section>
                <section className="panel links">
                  <div className="panelhead">
                    <h2>Quick links</h2>
                  </div>
                  {[
                    ["Swagger docs", "/docs"],
                    ["Realm readiness", "/readyz"],
                    ["Dashboard API", "/v1/dashboard"],
                  ].map(([name, url]) => (
                    <a key={url} href={url}>
                      {name}
                      <span aria-hidden="true">↗</span>
                    </a>
                  ))}
                </section>
              </aside>
            </div>
            <footer>
              <span>
                <i /> Updates every 5 seconds
              </span>
              <span>Intellivision · FujiNet</span>
            </footer>
          </>
        )}
      </main>
    </>
  );
}
createRoot(document.getElementById("root")).render(<App />);
