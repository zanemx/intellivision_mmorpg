import React, { useCallback, useEffect, useRef, useState } from "react";
import { Finkeep } from "./lore";

const SESSION = "/v1/admin/session";

export async function adminFetch(path, options = {}) {
  const response = await fetch(path, {
    ...options, mode: "same-origin", credentials: "same-origin", cache: "no-store", redirect: "error",
    headers: { "X-Dashboard": "1", ...options.headers },
  });
  if (path !== SESSION && [401, 403].includes(response.status)) {
    window.dispatchEvent(new Event("dashboard-access"));
  }
  return response;
}

async function request(path, body, headers) {
  const response = await adminFetch(path, body ? {
    method: "POST", body: JSON.stringify(body), headers: { "Content-Type": "application/json", ...headers },
  } : {});
  const data = await response.json();
  if (!response.ok) throw Error(typeof data.detail === "string" ? data.detail : "Check your details and try again.");
  return data;
}

export function useAccess() {
  const [session, setSession] = useState(null);
  const [error, setError] = useState("");
  const version = useRef(0);
  const refresh = useCallback(async () => {
    const check = ++version.current;
    try {
      const result = await request(SESSION);
      if (version.current === check) {
        setSession(result);
        setError("");
      }
    } catch {
      if (version.current === check) {
        setSession(null);
        setError("Couldn’t check your session.");
      }
    }
  }, []);
  useEffect(() => {
    refresh();
    const timer = setInterval(refresh, 30000);
    window.addEventListener("dashboard-access", refresh);
    window.addEventListener("pageshow", refresh);
    document.addEventListener("visibilitychange", refresh);
    return () => {
      clearInterval(timer);
      window.removeEventListener("dashboard-access", refresh);
      window.removeEventListener("pageshow", refresh);
      document.removeEventListener("visibilitychange", refresh);
    };
  }, [refresh]);

  async function signIn(credential, password) {
    const result = await request(SESSION, { credential }, password ? { Authorization: "Bearer " + password } : {});
    version.current++;
    setSession(result);
    setError("");
    if (location.hash === "#sign-in") location.hash = "#analytics";
  }

  async function signOut() {
    try {
      const result = await request("/v1/admin/logout", {});
      version.current++;
      setSession(result);
      location.hash = "#lore";
    } catch {
      setError("Sign out failed. Check your connection and try again.");
    }
  }
  return { session, user: session?.user, error, refresh, signIn, signOut };
}

let googleScript;
function googleLogin() {
  if (!googleScript) {
    googleScript = new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = "https://accounts.google.com/gsi/client";
      script.async = true;
      script.onload = () => resolve(window.google.accounts.id);
      script.onerror = () => {
        googleScript = null;
        reject(Error("Couldn’t load Google sign-in."));
      };
      document.head.appendChild(script);
    });
  }
  return googleScript;
}

export function SignIn({ access }) {
  const { session, user, signIn } = access;
  const client = session?.google_client_id;
  const button = useRef(null);
  const [attempt, setAttempt] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(credential, password) {
    setBusy(true);
    setError("");
    try {
      await signIn(credential, password);
    } catch (err) {
      setError(err.message);
      setAttempt(n => n + 1);
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    if (!client || user) return;
    let active = true;
    const target = button.current;
    let observer;
    async function render() {
      try {
        const google = await googleLogin();
        if (!active) return;
        const { nonce } = await request("/v1/admin/challenge", {});
        if (!active) return;
        google.initialize({ client_id: client, nonce, callback: ({ credential }) => {
          if (active) submit(credential);
        } });
        // Google's iframe has a fixed pixel width. Resize it without restarting sign-in.
        let width = 0;
        observer = new ResizeObserver(([entry]) => {
          const next = Math.floor(entry.contentRect.width);
          if (!active || !next || width === next) return;
          width = next;
          target.replaceChildren();
          google.renderButton(target, {
            size: "large", type: "standard", theme: "outline", shape: "pill",
            logo_alignment: "center", text: "signin_with", width,
          });
        });
        observer.observe(target);
      } catch (err) {
        if (active) setError(err.message);
      }
    }
    render();
    return () => {
      active = false;
      observer?.disconnect();
      target.replaceChildren();
    };
  }, [client, !!user, attempt]);

  return <section className="beta beta-login" aria-labelledby="signin-heading">
    <Finkeep className="signin-art" />
    <div className="signin-body">
      <div className="label gold">Realm dashboard</div>
      <h1 id="signin-heading">{user ? "Access restricted" : "Staff sign in"}</h1>
      {user ? <p>{user.email} doesn’t have access to this page.</p>
        : !session ? <p>{access.error || "Checking access…"}</p>
        : client ? <>
          <p>Use your approved Google account.</p>
          <div className="google-button" hidden={busy} ref={button} />
          {busy && <p role="status">Signing in…</p>}
        </> : session.password ? <form onSubmit={event => {
          event.preventDefault();
          submit(undefined, event.currentTarget.elements.password.value.trim());
          event.currentTarget.reset();
        }}>
          <label>Administrator password<input type="password" name="password" autoComplete="current-password" required /></label>
          <button className="primary" disabled={busy}>Sign in</button>
        </form> : <p>Staff sign-in is disabled.</p>}
      {error && <div role="alert">{error}</div>}
      {(error || access.error) && <button onClick={() => {
        setError(""); setAttempt(n => n + 1); access.refresh();
      }}>Retry</button>}
    </div>
  </section>;
}

export function Staff() {
  const [data, setData] = useState(null);
  const [busy, setBusy] = useState(true);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  async function update(command) {
    if (command?.role === "revoke" && !confirm("Revoke dashboard access for " + command.email + "?")) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      if (command) {
        await request("/v1/admin/staff", command);
        setNotice("Updated access for " + command.email + ".");
      }
      setData(await request("/v1/admin/staff"));
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }
  useEffect(() => { update(); }, []);

  return <section className="beta staff">
    <div className="title"><div><h1>Staff access</h1>
      <p>Moderators can view Overview, Features, Playtesting and Analytics. Admins can also browse Database and manage Beta keys.</p>
    </div><button disabled={busy} onClick={() => update()}>Refresh</button></div>
    <form className="panel beta-controls" onSubmit={event => {
      event.preventDefault();
      const form = event.currentTarget;
      update({ email: form.elements.email.value.trim(), role: form.elements.role.value });
    }}>
      <label>Gmail or Google Workspace email<input type="email" required name="email" maxLength={254} /></label>
      <label>Role<select name="role"><option value="moderator">Moderator</option><option value="admin">Admin</option></select></label>
      <button className="primary" disabled={busy}>Save access</button>
    </form>
    {error && <p role="alert">{error}</p>}
    {notice && <p role="status">{notice}</p>}
    {data && <>
      <h2>Accounts</h2>
      {data.staff.map(({ email, role, linked }) => <div key={email} className="panel staff-row">
        <strong>{email}</strong><span>{role} · {linked ? "linked" : "pending sign in"}</span>
        {role !== "owner" && <button disabled={busy} onClick={() => update({ email, role: "revoke" })}>Revoke</button>}
      </div>)}
      <h2>Recent activity</h2>
      {data.audit.map(({ at, actor, action, target }, index) => <div className="staff-row" key={index}>
        <time>{new Date(at).toLocaleString()}</time><span>{actor}</span>
        <span>{action.replace(/[._]/g, " ")} {target}</span>
      </div>)}
    </>}
  </section>;
}
