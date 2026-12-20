import { adminFetch } from "./access";
import React, { useState, useEffect } from "react";
import { colors } from "./map";

const collections = {
  characters: {
    label: "Characters",
    columns: [
      ["name", "Character"],
      ["hero_class", "Class"],
      ["level", "Level"],
    ],
  },
  profiles: {
    label: "Player registrations",
    columns: [
      ["ordinal", "Record"],
      ["name", "Character"],
    ],
  },
  positions: {
    label: "Saved positions",
    columns: [
      ["name", "Character"],
      ["x", "X"],
      ["y", "Y"],
    ],
  },
  colors: {
    label: "Color assignments",
    columns: [
      ["name", "Character"],
      ["slot", "Color"],
    ],
  },
  presence: {
    label: "Room presence",
    columns: [
      ["name", "Character"],
      ["last_seen", "Last seen (UTC)"],
    ],
  },
  migrations: {
    label: "Database migrations",
    columns: [["version", "Migration"]],
  },
};
const colorNames = [
  "Yellow",
  "Cyan",
  "Red",
  "Green",
  "White",
  "Orange",
  "Pink",
  "Light blue",
  "Purple",
  "Yellow-green",
  "Tan",
  "Blue",
  "Dark green",
  "Gray",
  "Brown",
];
function Cell({ collection, row, field, ordinal }) {
  if (field === "ordinal") return ordinal;
  if (field === "slot")
    return (
      <>
        <span
          className="slot-swatch"
          style={{ background: colors[row.slot] }}
        />
        {colorNames[row.slot]}
      </>
    );
  if (field === "last_seen")
    return new Date(row.last_seen * 1000)
      .toISOString()
      .slice(0, 19)
      .replace("T", " ");
  if (collection === "characters" && field === "name")
    return (
      <details>
        <summary>{row.name}</summary>
        <dl>
          {Object.entries(row)
            .filter(([k]) => !["name", "level", "hero_class"].includes(k))
            .map(([k, v]) => (
              <div key={k}>
                <dt>{k.replaceAll("_", " ")}</dt>
                <dd>{v}</dd>
              </div>
            ))}
        </dl>
      </details>
    );
  return row[field] ?? "No character";
}
export function Database() {
  const [query, setQuery] = useState({ collection: "characters", page: 1 });
  const [result, setResult] = useState(null);
  const [error, setError] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    const timeout = setTimeout(() => controller.abort(), 8000);
    async function load() {
      try {
        const response = await adminFetch(
          `/v1/dashboard/database/${query.collection}?page=${query.page}`,
          { signal: controller.signal },
        );
        if (!response.ok) throw Error();
        const records = await response.json();
        if (active) setResult(records);
      } catch {
        if (active) setError(true);
      } finally {
        clearTimeout(timeout);
      }
    }
    load();
    return () => {
      active = false;
      clearTimeout(timeout);
      controller.abort();
    };
  }, [query]);
  function navigate(collection, page) {
    setError(false);
    setResult(null);
    setQuery({ collection, page });
  }
  const { columns, label } = collections[query.collection];
  return (
    <>
      <div className="title">
        <div>
          <h1>Realm database</h1>
          <p>Browse the records stored in Finkeep.</p>
        </div>
      </div>
      <section className="panel catalog" aria-label="Realm records">
        <div className="panelhead catalog-head">
          <label htmlFor="collection">Collection</label>
          <select
            id="collection"
            value={query.collection}
            onChange={(e) => navigate(e.target.value, 1)}
          >
            {Object.entries(collections).map(([k, v]) => (
              <option key={k} value={k}>
                {v.label}
              </option>
            ))}
          </select>
        </div>
        {error ? (
          <div className="message" role="alert">
            Couldn’t load these records.{" "}
            <button onClick={() => navigate(query.collection, query.page)}>
              Retry
            </button>
          </div>
        ) : !result ? (
          <div className="message" role="status">
            Loading records…
          </div>
        ) : (
          <>
            {result.total ? (
              <div className="catalog-scroll">
                <table aria-label={label}>
                  <thead>
                    <tr>
                      {columns.map(([field, title]) => (
                        <th key={field} scope="col">
                          {title}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {result.rows.map((row, i) => {
                      const ordinal =
                        (result.page - 1) * result.page_size + i + 1;
                      return (
                        <tr key={ordinal}>
                          {columns.map(([field]) => (
                            <td key={field}>
                              <Cell
                                collection={query.collection}
                                row={row}
                                field={field}
                                ordinal={ordinal}
                              />
                            </td>
                          ))}
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            ) : (
              <div className="message">No records in this collection yet.</div>
            )}
            <footer>
              <span aria-live="polite">
                {result.total
                  ? `${(result.page - 1) * result.page_size + 1}–${(result.page - 1) * result.page_size + result.rows.length} of ${result.total}`
                  : "0 records"}
              </span>
              <div className="controls">
                <button
                  disabled={result.page <= 1}
                  onClick={() => navigate(query.collection, result.page - 1)}
                >
                  Previous
                </button>
                <span>
                  Page {result.page} of {result.pages}
                </span>
                <button
                  disabled={result.page >= result.pages}
                  onClick={() => navigate(query.collection, result.page + 1)}
                >
                  Next
                </button>
              </div>
            </footer>
          </>
        )}
      </section>
    </>
  );
}
