import React, { useEffect, useRef, useState } from "react";
import warrior from "../../../world/assets/sprites/classes/warrior.png";
import priest from "../../../world/assets/sprites/classes/priest.png";
import mage from "../../../world/assets/sprites/classes/mage.png";
import { colors } from "./map";

const sprites = { Warrior: warrior, Priest: priest, Mage: mage };
const attributes = [
  ["strength", "Strength"], ["agility", "Agility"], ["intelligence", "Intelligence"],
  ["will", "Will"], ["stamina", "Stamina"], ["luck", "Luck"],
];
const combat = [
  ["damage_rate", "Damage rate"], ["hit_rate", "Hit rate", "%"],
  ["critical_strike", "Critical strike", "%"], ["dodge", "Dodge", "%"],
  ["resist_magic", "Magic resistance", "%"], ["skill_chance", "Skill chance", "%"],
];
const number = new Intl.NumberFormat();

// Keep the current sheet on a failed refresh. A different name or search always
// starts with a fresh loading state, even if its predecessor replies late.
function useArmoryData(url, { refresh = false, delay = 0 } = {}) {
  const [state, setState] = useState(null);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (!url) return;
    let active = true;
    let controller;
    let timer;
    async function load() {
      controller = new AbortController();
      const timeout = setTimeout(() => controller.abort(), 8000);
      try {
        const res = await fetch(url, { signal: controller.signal, cache: "no-store" });
        if (!res.ok) throw new Error(String(res.status));
        const data = await res.json();
        if (active) setState({ url, attempt, data });
      } catch (err) {
        if (active) setState(last => ({
          url, attempt, error: err.message, data: last?.url === url && err.message !== "404" ? last.data : null,
        }));
      } finally {
        clearTimeout(timeout);
        if (active && refresh) timer = setTimeout(load, 15000);
      }
    }
    timer = setTimeout(load, delay);
    return () => { active = false; clearTimeout(timer); controller?.abort(); };
  }, [url, attempt, refresh, delay]);
  const result = state?.url === url && state.attempt === attempt ? state : {};
  return { ...result, retry: () => setAttempt(value => value + 1) };
}

function RequestMessage({ error, retry, children }) {
  return <div className="armory-message" role={error ? "alert" : "status"}>
    {children}{error && <button type="button" onClick={retry}>Try again</button>}
  </div>;
}

function CharacterPicker({ close, currentName }) {
  const dialog = useRef(null);
  const [query, setQuery] = useState("");
  const [cursors, setCursors] = useState([""]);
  const params = new URLSearchParams({ search: query.trim(), after: cursors.at(-1) });
  const { data, error, retry } = useArmoryData("/v1/armory?" + params, { delay: query ? 150 : 0 });
  useEffect(() => {
    const element = dialog.current;
    element.showModal();
    return () => element.close();
  }, []);
  return <dialog className="armory-picker" ref={dialog} aria-labelledby="find-title"
    onClose={close}>
    <div className="picker-heading">
      <h2 id="find-title">Find character</h2>
      <button type="button" onClick={() => dialog.current.close()} aria-label="Close character finder">×</button>
    </div>
    <input type="search" aria-label="Search by character name" placeholder="Search by name"
      autoFocus maxLength={8} value={query} onChange={e => { setQuery(e.target.value); setCursors([""]); }} />
    {error ? <RequestMessage error={error} retry={retry}>Couldn’t load characters.</RequestMessage>
      : !data ? <RequestMessage>Searching…</RequestMessage>
      : <>
        {data.characters.length ? <ul>{data.characters.map(hero =>
          <li key={hero.name}><a href={"#armory/" + hero.name} onClick={() => dialog.current.close()}
            aria-current={hero.name === currentName ? "page" : undefined}>
            <strong>{hero.name}</strong><span>Lv. {hero.level} · {hero.hero_class}</span>
          </a></li>
        )}</ul> : <RequestMessage>{query ? "No matching characters." : "No characters in the realm yet."}</RequestMessage>}
        {(cursors.length > 1 || data.next_after) && <div className="picker-pages">
          <button disabled={cursors.length === 1} onClick={() => setCursors(cursors.slice(0, -1))}>Previous</button>
          <span>Page {cursors.length}</span>
          <button disabled={!data.next_after} onClick={() => setCursors([...cursors, data.next_after])}>Next</button>
        </div>}
      </>}
  </dialog>;
}

function FirstCharacter() {
  const { data, error, retry } = useArmoryData("/v1/armory", { refresh: true });
  const name = data?.characters[0]?.name;
  useEffect(() => {
    if (name) window.location.replace("#armory/" + name);
  }, [name]);
  return <RequestMessage error={error} retry={retry}>
    {error ? "Couldn’t open the Armory." : data && !name ? "No characters in the realm yet." : "Opening character sheet…"}
  </RequestMessage>;
}

function Portrait({ hero, color }) {
  const canvas = useRef(null);
  useEffect(() => {
    const ctx = canvas.current.getContext("2d");
    const mask = new Image();
    mask.onload = () => {
      ctx.clearRect(0, 0, 8, 8);
      ctx.drawImage(mask, 0, 0);
      ctx.globalCompositeOperation = "source-in";
      ctx.fillStyle = color;
      ctx.fillRect(0, 0, 8, 8);
      ctx.globalCompositeOperation = "source-over";
    };
    mask.src = sprites[hero.hero_class];
    return () => { mask.onload = null; };
  }, [hero.hero_class, color]);
  return <div className="armory-portrait" role="img" aria-label={hero.name + " in the " + hero.hero_class + " cartridge sprite"}>
    <canvas ref={canvas} width="8" height="8" aria-hidden="true" />
  </div>;
}

function StatList({ title, fields, hero }) {
  return <section className="armory-section"><h3>{title}</h3>
    <dl>{fields.map(([key, label, unit]) =>
      <div key={key}><dt>{label}</dt><dd>{number.format(hero[key])}{unit}</dd></div>
    )}</dl>
  </section>;
}

function CharacterSheet({ name, realm, presenceAvailable }) {
  const { data: hero, error, retry } = useArmoryData("/v1/armory/" + encodeURIComponent(name), { refresh: true });
  if (!hero) {
    if (error === "404") return <RequestMessage>Character not found. Choose another hero with Find character.</RequestMessage>;
    return <RequestMessage error={error} retry={retry}>{error ? "Couldn’t load this character." : "Loading character sheet…"}</RequestMessage>;
  }
  const online = realm?.players.find(p => p.name === hero.name);
  const area = online && realm.areas.find(a => a.id === online.area_id);
  const color = colors[online?.slot ?? hero.color_slot] ?? "#e7bf75";
  return <article className="armory-sheet" aria-label={hero.name + " character sheet"}>
    {error && <RequestMessage error={error} retry={retry}>Showing the last saved sheet. Refresh failed.</RequestMessage>}
    <div className="armory-hero">
      <Portrait hero={hero} color={color} />
      <div className="armory-identity">
        <div className="armory-origin"><span>{realm?.realm}</span>
          {presenceAvailable && <span className={"armory-presence" + (online ? " online" : "")}>{online ? "Online" : "Offline"}</span>}
        </div>
        <h2>{hero.name}</h2>
        <p className="armory-class">Level {hero.level} {hero.race} {hero.hero_class}</p>
        <p className="armory-spec">{hero.gender} · {hero.specialization} specialization{presenceAvailable && area ? " · " + area.name : ""}</p>
        <div className="armory-xp">
          <div><span>Experience</span><b>{hero.experience_needed ? number.format(hero.level_experience) + " / " + number.format(hero.experience_needed) + " XP" : "Max level"}</b></div>
          <progress aria-label="Level experience" value={hero.experience_needed ? hero.level_experience : 1}
            max={hero.experience_needed || 1} />
        </div>
        <dl className="armory-vitals">
          <div><dt>Health</dt><dd>{hero.health} <small>HP</small></dd></div>
          <div><dt>Armor</dt><dd>{hero.armor}</dd></div>
          <div><dt>Lifetime XP</dt><dd>{number.format(hero.experience)}</dd></div>
        </dl>
      </div>
    </div>
    <div className="armory-details">
      <StatList title="Attributes" fields={attributes} hero={hero} />
      <StatList title="Combat" fields={combat} hero={hero} />
      <section className="armory-section armory-bag"><h3>Inventory</h3>
        {hero.inventory.length ? <ul>{hero.inventory.map((item, i) =>
          <li key={i}><span>{item.name}{item.rarity && <small>{item.rarity}</small>}</span>
            <b aria-label={item.quantity + " carried"}>×{number.format(item.quantity)}</b></li>
        )}</ul> : <p>Bag is empty.</p>}
      </section>
    </div>
  </article>;
}

export function Armory({ name, realm, presenceAvailable }) {
  const [picking, setPicking] = useState(false);
  return <div className="armory">
    <div className="title armory-heading">
      <h1>Armory</h1>
      <button type="button" className="armory-find" onClick={() => setPicking(true)} aria-haspopup="dialog">
        <span aria-hidden="true" className="armory-glass" />Find character
      </button>
    </div>
    {name ? <CharacterSheet name={name} realm={realm} presenceAvailable={presenceAvailable} /> : <FirstCharacter />}
    {picking && <CharacterPicker currentName={name} close={() => setPicking(false)} />}
  </div>;
}
