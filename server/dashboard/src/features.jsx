import React, { memo, useEffect, useState } from "react";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";

const headingLevels = { h1: "h2", h2: "h3", h3: "h4" };

function FeatureDocument({ filename }) {
  const [markdown, setMarkdown] = useState(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const response = await fetch(`/dashboard/assets/${filename}`, {
          signal: controller.signal,
          cache: "no-cache",
        });
        if (!response.ok) throw Error();
        const body = await response.text();
        if (!controller.signal.aborted) setMarkdown(body);
      } catch {
        if (!controller.signal.aborted) setFailed(true);
      }
    }
    load();
    return () => controller.abort();
  }, [filename]);

  return (
    <article className="panel feature-document">
      {failed ? (
        <p role="alert">Could not load {filename}. Refresh to try again.</p>
      ) : markdown === null ? (
        <p role="status">Loading {filename}…</p>
      ) : (
        <Markdown remarkPlugins={[remarkGfm]} components={headingLevels} skipHtml>
          {markdown}
        </Markdown>
      )}
    </article>
  );
}

export const Features = memo(function Features() {
  return (
    <>
      <div className="title"><h1>Features</h1></div>
      <div className="feature-documents">
        <FeatureDocument filename="backlog.md" />
        <FeatureDocument filename="techdebt.md" />
      </div>
    </>
  );
});
