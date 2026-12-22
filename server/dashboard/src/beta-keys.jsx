import React, { useEffect, useState } from "react";
import { adminFetch } from "./access";

async function request(command) {
  const response = await adminFetch("/v1/admin/beta-keys", {
    method: command ? "POST" : "GET",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(command),
  });
  const data = await response.json();
  if (!response.ok) {
    throw new Error(typeof data.detail === "string" ? data.detail : "Check the tester names and try again.");
  }
  return data;
}

export function BetaKeys() {
  const [rows, setRows] = useState([]);
  const [issued, setIssued] = useState([]);
  const [labels, setLabels] = useState("");
  const [query, setQuery] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const names = labels.split(/[,\n]/).map(s => s.trim()).filter(Boolean);
  const visible = rows.filter(row => [row.label, ...row.heroes].some(
    name => name.toLowerCase().includes(query.trim().toLowerCase())
  ));
  const active = rows.filter(row => !row.revoked_at).length;

  useEffect(() => { update(); }, []);

  async function update(command) {
    setBusy(true);
    setNotice("");
    setError("");
    try {
      const result = await request(command);
      setRows(result.testers);
      if (command?.labels) setLabels("");
      setIssued(Object.entries(result.keys || {}));
      if (command?.action === "revoke") setNotice("Revoked access for " + command.label + ".");
      if (!command) setNotice("Tester list updated.");
    } catch (err) {
      setError(err instanceof TypeError ? "Connection lost. Refresh to check the result before retrying." : err.message);
    } finally {
      setBusy(false);
    }
  }

  function change({ label, revision }, action) {
    const prompt = action === "revoke" ? "Revoke access for " : "Generate a new beta key for ";
    if (confirm(prompt + label + "? The old key and all signed-in browsers will stop working. Heroes are kept.")) {
      update({ label, revision, action });
    }
  }

  async function copy(text) {
    try {
      await navigator.clipboard.writeText(text);
      setNotice("Copied to clipboard.");
    } catch {
      setError("Copy unavailable. Select the digits and copy them manually.");
    }
  }

  const disabled = busy || issued.length > 0;
  return (
    <section className="beta">
      <div className="title">
        <div><h1>Beta keys</h1><p>{active} active · {rows.length - active} revoked</p></div>
      </div>
      <form className="panel beta-controls" onSubmit={event => { event.preventDefault(); update({ labels: names }); }}>
        <label>Tester names
          <textarea rows="2" placeholder="Up to 100 names, one per line or separated by commas" value={labels}
            disabled={disabled} onChange={event => setLabels(event.target.value)} />
        </label>
        <button className="primary" disabled={disabled || !names.length || names.length > 100}>
          {names.length > 1 ? "Create " + names.length + " beta keys" : "Create beta key"}
        </button>
      </form>
      {issued.length > 0 && (
        <section className="panel beta-issued">
          <h2>Save these beta keys now</h2>
          <p>Each key appears only once. Share it privately with its tester.</p>
          {issued.map(([name, key]) => <div key={name}>
            <strong>{name}</strong><code>{key}</code>
            <button onClick={() => copy(key)} aria-label={"Copy key for " + name}>Copy</button>
          </div>)}
          <div>
            <button onClick={() => copy(issued.map(pair => pair.join(" ")).join("\n"))}>Copy list</button>
            <button className="primary" onClick={() => { setIssued([]); setNotice(""); setError(""); }}>Done</button>
          </div>
        </section>
      )}
      <div role="status">{busy ? "Updating…" : notice}</div>
      {error && <div role="alert">{error}</div>}
      <section className="panel">
        <div className="beta-controls">
          <label>Find a tester or hero
            <input type="search" value={query} onChange={event => setQuery(event.target.value)} />
          </label>
          <button disabled={disabled} onClick={() => update()}>Refresh</button>
        </div>
        <div className="beta-row label" aria-hidden="true">
          <span>Tester</span><span>Last sign-in</span><span>Heroes</span><span>Access</span>
        </div>
        {visible.map(row => (
          <div className="beta-row" key={row.label}>
            <strong>{row.label}{row.revoked_at && <small>Revoked</small>}</strong>
            <span>{row.last_used ? new Date(row.last_used).toLocaleString() : "Never signed in"}</span>
            <span>{row.heroes.join(", ") || "No heroes"}</span>
            <div>
              <button disabled={disabled} onClick={() => change(row, "regenerate")}>Regenerate</button>
              {!row.revoked_at && <button disabled={disabled} className="danger" onClick={() => change(row, "revoke")}>Revoke</button>}
            </div>
          </div>
        ))}
        {!visible.length && <p className="panelhead">{rows.length ? "No matching testers." : "No beta keys issued yet."}</p>}
      </section>
    </section>
  );
}
