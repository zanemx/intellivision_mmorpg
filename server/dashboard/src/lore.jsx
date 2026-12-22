import React, { useEffect, useRef } from "react";
import { tales } from "./lore.mjs";

const href = tale => "#lore/" + tale.id;
const number = value => String(value).padStart(2, "0");

// Finkeep at twilight. The square steps echo the cartridge's tile silhouettes.
export function Finkeep({ className = "lore-art" }) {
  return <svg className={className} viewBox="0 0 300 100" aria-hidden="true" shapeRendering="crispEdges">
    <defs>
      <linearGradient id="dusk" x2="0" y2="1">
        <stop stopColor="#152838" /><stop offset=".48" stopColor="#71465a" />
        <stop offset=".76" stopColor="#ec905c" /><stop offset="1" stopColor="#eaac65" />
      </linearGradient>
      <g id="pine">
        <path d="M-1 0h2v4h2v4h2v3H3v2h3v3h2v3H5v2h3v3h2v3H1v5h-2v-5h-9v-3h2v-3h3v-2h-3v-3h2v-3h3v-2h-2V8h2V4h2z"/>
      </g>
      <g id="keep">
        <path fill="#202436" d="M-6 0h12v34H-6zM-8 0v-3h2v-4h2v-4h2v-4h1v-5h2v5h1v4h2v4h2v4h2v3z"/>
        <path fill="#bc5b49" d="M1-15h1v4h2v4h2v4h2v2H3v-4H1z"/>
        <path fill="#453247" d="M2 0h4v34H2z"/>
        <path fill="#ffcc79" d="M-3 4h2v4h-2zM2 4h2v4H2zM2 14h2v4H2z"/>
      </g>
    </defs>
    <path fill="url(#dusk)" d="M0 0h300v100H0z"/>
    {Array.from({length: 42}, (_,i) => <rect key={i} x={(i*79)%300} y={(i*i*7+9)%42}
      width="1" height="1" fill={i%2 ? "#fff2b7" : "#c09383"} />)}
    <path fill="#ffdc91" d="M219 13h14v2h5v3h3v5h2v14h-2v5h-3v3h-5v2h-14v-2h-5v-3h-3v-5h-2V23h2v-5h3v-3h5z"/>
    <path fill="#ef996a" opacity=".66" d="M191 36h36v2h-36zM233 30h41v1h-41zM220 41h38v2h-38zM116 48h58v1h-58z"/>
    <path fill="#60384b" d="M0 67h90V49h17v-6h13v5h10v6h12v5h9v5h65v-6h13v-4h10v-6h7v-5h9v4h9v6h14v-7h22v54H0z"/>
    <path fill="#30243a" d="M104 87h20v-8h19v-7h15v-6h15v-6h30v6h12v5h8v3h16v4h10v22H104z"/>
    <use href="#keep" x="181" y="32"/>
    <path fill="#ef7852" d="M182 12V6h8v2h8v2h-5v2z"/>
    <use href="#keep" x="196" y="40"/>
    <use href="#keep" x="166" y="47"/>
    <path fill="#1a2031" d="M160 69V54h13v-9h4v3h4v-3h4v3h4v-3h4v9h16v15z"/>
    <path fill="#ffb563" d="M180 67v-9h2v-2h4v2h2v9z"/>
    <use href="#keep" x="206" y="52"/>
    <path fill="#e28b56" d="M181 67h7v2h-7v3h-8v3h10v3h10v4h-33v-4h11v-2h-7v-5h10v-2h7z"/>
    {[["#933946",49,1],["#612737",55,1.3],["#301f31",62,1.5],["#131e27",72,1.7]].map(([color,y,size],layer) =>
      <g key={color} fill={color}>
        {Array.from({length:30},(_,i) => {
          const x = i*11+(layer%2)*6;
          const top = y + Math.round(34-Math.min(44,Math.abs(x-184)*.44)) + ((i*7+layer*5)%13);
          return <use key={i} href="#pine" transform={`translate(${x} ${top}) scale(${size} 2)`}/>;
        })}
      </g>)}
    <path fill="#111d23" d="M0 91h126v4h27v3h60v-4h50v-3h37v9H0z"/>
  </svg>;
}

export function Lore({ route }) {
  const index = Math.max(0, tales.findIndex(t => t.id === route));
  const tale = tales[index];
  const page = useRef(null);
  const previous = useRef(index);
  useEffect(() => {
    if (previous.current === index) return;
    previous.current = index;
    page.current.focus({ preventScroll: true });
    if (page.current.getBoundingClientRect().top < 0) page.current.scrollIntoView({ block: "start" });
  }, [index]);

  return <section className="lore">
    <div className="lore-cover">
      <Finkeep />
      <div>
        <span className="label">Kingdom of the Crimson Forest</span>
        <h1>Chronicles of Lelia</h1>
        <p>From the flight of the lorefolk to the last stand at Finkeep.</p>
      </div>
    </div>
    <div className="lore-layout">
      <nav aria-label="Lore chapters">
        <span className="label">Contents</span>
        {tales.map((entry, i) => <a key={entry.id} href={href(entry)} aria-current={i === index ? "page" : undefined}>
          <span>{number(i + 1)}</span>{entry.title}
        </a>)}
      </nav>
      <select aria-label="Choose a lore chapter" value={tale.id}
        onChange={e => { location.hash = "#lore/" + e.target.value; }}>
        {tales.map((entry,i) => <option value={entry.id} key={entry.id}>{number(i + 1)} · {entry.title}</option>)}
      </select>
      <article>
        <div ref={page} tabIndex={-1} className="lore-heading">
          <span className="label">{number(index + 1)} / {number(tales.length)} · {tale.place}</span>
          <h2>{tale.title}</h2>
        </div>
        <p>{tale.paragraphs[0]}</p>
        <blockquote>“{tale.quote}”<cite>{tale.voice}</cite></blockquote>
        {tale.paragraphs.slice(1).map(text => <p key={text}>{text}</p>)}
        <div className="lore-turn">
          {index > 0 && <a href={href(tales[index-1])}>← Previous</a>}
          {index < tales.length - 1 ? <a href={href(tales[index+1])}>{tales[index+1].title} →</a>
            : <a href="#armory">Meet the heroes →</a>}
        </div>
      </article>
    </div>
  </section>;
}
