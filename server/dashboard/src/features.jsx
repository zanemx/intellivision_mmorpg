import { adminFetch } from "./access";
import React, { memo, useEffect, useRef, useState } from "react";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";

// Each level-two backlog heading starts a section. Keep its nested Markdown together.
function readSections(markdown) {
  const sections = [];
  const text = markdown.replace(/^# [^\n]*\n?/, "");
  for (const part of text.split(/^(?=##[ \t]+)/m)) {
    if (!part.trim()) continue;
    const heading = /^##[ \t]+(.+)/.exec(part);
    sections.push({
      title: heading ? heading[1].trim().replace(/^\d+\.\s+/, "") : "Feature backlog",
      body: (heading ? part.slice(heading[0].length) : part).trim(),
    });
  }
  return sections;
}

export const Features = memo(function Features() {
  const [sections, setSections] = useState(null);
  const [failed, setFailed] = useState(false);
  const [selected, setSelected] = useState(null);
  const [query, setQuery] = useState("");
  const search = useRef(null);
  const detail = useRef(null);
  const restoreFocus = useRef(false);

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const response = await adminFetch("/dashboard/assets/backlog.md", {
          signal: controller.signal, cache: "no-cache",
        });
        if (!response.ok) throw Error();
        const body = await response.text();
        if (!controller.signal.aborted) setSections(readSections(body));
      } catch {
        if (!controller.signal.aborted) setFailed(true);
      }
    }
    load();
    return () => controller.abort();
  }, []);

  useEffect(() => {
    if (selected === null && !restoreFocus.current) return;
    const target = selected === null ? search.current : detail.current;
    if (restoreFocus.current) target.focus({ preventScroll: true });
    restoreFocus.current = false;
    target.scrollIntoView({ block: "nearest" });
  }, [selected]);

  function selectSection(index) {
    restoreFocus.current = true;
    setSelected(index);
  }

  const term = query.trim().toLowerCase();
  const section = sections?.[selected];
  const matches = (sections ?? []).flatMap(({ title, body }, index) => {
    if (title.toLowerCase().includes(term)) return [{ title, index }];
    const line = body.split("\n").find((line) => line.toLowerCase().includes(term));
    if (!line) return [];
    const preview = line.replace(/^[-#|]+\s*|\[[ x]\]\s*|~~|`|\s*\|$/g, "");
    return [{ title, index, preview }];
  });
  return (
    <>
      <div className="title"><h1>Features</h1></div>
      {failed ? <p role="alert">Could not load the feature backlog. Refresh to try again.</p>
        : !sections ? <p role="status">Loading features…</p>
        : section ? (
          <section className="panel feature-reader">
            <div className="feature-tools">
              <button type="button" onClick={() => selectSection(null)}>← All sections</button>
              <select aria-label="Jump to section" value={selected}
                onChange={(event) => setSelected(Number(event.target.value))}>
                {sections.map(({ title }, index) => <option key={index} value={index}>{title}</option>)}
              </select>
            </div>
            <article className="feature-document">
              <h2 ref={detail} tabIndex={-1}>{section.title}</h2>
              <Markdown remarkPlugins={[remarkGfm]} skipHtml>{section.body}</Markdown>
            </article>
          </section>
        ) : (
          <section className="panel feature-directory" aria-labelledby="backlog-title">
            <div className="feature-directory-head">
              <h2 id="backlog-title">Feature backlog</h2>
              <input type="search" ref={search} aria-label="Search features"
                placeholder="Search features…" value={query} onChange={(event) => setQuery(event.target.value)} />
            </div>
            <ul>
              {matches.map(({ title, index, preview }) => (
                  <li key={index}>
                    <button type="button" onClick={() => selectSection(index)}>
                      <span>{title}</span><span aria-hidden="true">→</span>
                      {preview && <small>{preview}</small>}
                    </button>
                  </li>
              ))}
            </ul>
            {!matches.length &&
              <p role="status">{sections.length ? "No matching features." : "The backlog is empty."}</p>}
          </section>
        )}
    </>
  );
});
