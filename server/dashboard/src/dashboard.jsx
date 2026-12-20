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
function AccountBadge({ user, signOut }) {
  const content = (
    <>
      <svg viewBox="0 0 16 16" width="32" height="32" shapeRendering="crispEdges" aria-hidden="true">
        {user ? (
          <>
            <path fill="#ad753d" d="M7 1h2v1h3v1h3v7h-1v2h-2v2h-2v1H6v-1H4v-2H2v-2H1V3h3V2h3z" />
            <path fill="#ffda8b" d="M7 1h2v1h3v1h3v1h-2v6h-1v2h-2v1H8v1H6v-1H4v-2H3V9H2V4H1V3h3V2h3z" />
            <path fill="#22635c" d="M7 3h2v1h3v1h1v4h-1v2h-2v1H9v1H7v-1H6v-1H4V9H3V5h1V4h3z" />
            <path fill="#113c3b" d="M8 3h1v1h3v1h1v4h-1v2h-2v1H9v1H8z" />
            <path fill="#adf5d3" d="M7 5h2v2h2v1H9v2H7V8H5V7h2z" />
          </>
        ) : (
          <>
            <path fill="#aa6c30" fillRule="evenodd" d="M9 1h5v2h2v5h-2v2H9v1H7v2H5v2H1v-4h2V9h2V7h2V3h2zm1 3v3h3V4z" />
            <path fill="#f2b755" fillRule="evenodd" d="M9 1h5v2h1v4h-2v2H9L7 11H5v2H3v1H1v-3h2V9h2V7h2V3h2zm1 2v4h3V3z" />
            <path fill="#fff1af" d="M9 1h5v1H9zM7 3h1v4H7zM5 7h2v1H5zM3 9h2v1H3zM1 11h2v1H1z" />
          </>
        )}
      </svg>
      <span><small>{user?.role ?? "Staff"}</small>{user ? "Sign out" : "Sign in"}</span>
    </>
  );
  return user ? (
    <button className="account-badge" title={user.email} onClick={signOut}>{content}</button>
  ) : (
    <a className="account-badge" href="#sign-in">{content}</a>
  );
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
  const showLogin = !allowed(view) || (view === "Sign in" && !access.user);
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
          </nav>
          <span className={"status " + (failed ? "warn" : "")}>
            <i />
            {failed ? "Feed offline" : data ? "Realm online" : "Connecting"}
          </span>
        </div>
      </header>
      <div className="realm-corner">
        <RealmNotifications data={data} />
        {(access.user || !showLogin) && <AccountBadge user={access.user} signOut={access.signOut} />}
      </div>
      <main>
        {access.error && <p role="alert" className="notice">{access.error}</p>}
        {showLogin ? (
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
