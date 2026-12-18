import React, { useEffect, useRef } from "react";

export const colors = [
  "#f5d14a",
  "#55e0dd",
  "#ed675b",
  "#75ce65",
  "#fbf8e2",
  "#ff984d",
  "#ff91bd",
  "#85caff",
  "#af8bdb",
  "#8ca455",
  "#bfa78e",
  "#5269cf",
  "#54865a",
  "#999fb5",
  "#cd9878",
];
const tile = 16;

// A 56 x 32 pixel facade, anchored on the same card as the atlas door line.
// Each map card spans eight pixels of the building.
function copperBell(ctx, door) {
  ctx.save();
  ctx.translate((door.x - 3) * tile, (door.y - 2) * tile);
  ctx.scale(tile / 8, tile / 8);
  function box(x, y, w, h, color) {
    ctx.fillStyle = color;
    ctx.fillRect(x, y, w, h);
  }
  const trim = "#422124", wood = "#864127", brass = "#ffbe43";
  // Fieldstone base, plaster and cross-braced timber bays.
  box(8, 14, 40, 18, trim);
  box(9, 17, 38, 9, "#e8b878");
  for (const x of [9, 17, 31, 39]) {
    box(x, 26, 7, 2, "#aba389");
    box(x, 29, 7, 2, "#827e71");
  }
  for (const x of [16, 34]) {
    box(x, 17, 1, 9, trim);
    box(x + 5, 17, 1, 9, trim);
    for (let i = 0; i < 6; i++) {
      box(x + i, 19 + i, 1, 2, wood);
      box(x + i, 24 - i, 1, 2, wood);
    }
  }
  for (const x of [9, 40]) {
    box(x, 17, 7, 8, trim);
    box(x + 1, 18, 5, 6, brass);
    box(x + 1, 18, 5, 3, "#fff3a2");
    box(x + 3, 18, 1, 6, wood);
    box(x + 1, 21, 5, 1, wood);
    box(x, 25, 7, 1, "#b46835");
  }
  // Arched door, lit threshold and steps.
  box(23, 18, 10, 9, trim);
  box(25, 16, 6, 10, trim);
  box(25, 19, 6, 8, "#a5592e");
  box(26, 18, 4, 1, "#d48645");
  box(29, 22, 1, 1, "#ffec85");
  for (let i = 0; i < 3; i++) box(24 - i, 26 + i * 2, 8 + 2 * i, 1, "#dac79a");

  // A stepped copper roof, with a short chimney above the ridge.
  box(35, 1, 4, 6, trim);
  box(34, 0, 6, 2, "#a95b3a");
  box(36, 2, 2, 4, "#dc8b48");
  for (let y = 3; y < 16; y++) {
    const inset = Math.floor((15 - y) * 1.25);
    box(inset, y, 56 - 2 * inset, 1, trim);
    box(inset + 2, y, 52 - 2 * inset, 1, ["#ad4428", "#f29250", "#d36333"][y % 3]);
  }
  box(15, 3, 26, 1, "#ffc16a");
  box(0, 16, 56, 1, trim);
  for (const x of [2, 50]) {
    box(x, 17, 4, 5, "#932d26");
    box(x + 1, 22, 2, 1, "#932d26");
    box(x, 18, 4, 1, brass);
  }
  // The bell sits in a recessed gable directly over the door.
  for (let y = 0; y < 6; y++) box(27 - y, 7 + y, 2 + y * 2, 1, trim);
  box(22, 13, 12, 4, trim);
  box(27, 9, 2, 7, brass);
  box(26, 10, 4, 4, brass);
  box(25, 14, 6, 1, "#fff09b");
  box(26, 11, 1, 2, "#ffec85");
  ctx.restore();
}

function steps(box, down) {
  box(0, 0, 16, 16, "#291d20");
  for (let n = 0; n < 4; n++) {
    const y = (down ? n : 3 - n) * 4;
    box(n, y, 16 - n * 2, 3, ["#eedcac", "#c0a682", "#988364", "#75604d"][n]);
    box(n, y, 16 - n * 2, 1, "#ffe8ae");
  }
}

function hearth(box, frame) {
  box(0, 0, 16, 16, "#351e1b");
  box(0, 13, 16, 3, "#856453");
  box(2, 9, 12, 4, "#f44d1e");
  for (let n = 0; n < 3; n++) {
    const height = [8, 10, 7, 11, 6, 9][(frame + n * 2) % 6];
    box(2 + 4 * n, 13 - height, 2, height, "#ff752e");
    box(4 + 4 * n, 16 - height, 2, height - 3, "#ffad26");
  }
  box(5, 9 - frame % 3, 5, 4 + frame % 3, "#fff271");
}

function basement(box, i, j, row, rnd) {
  const wall = !i || i === row.length - 1 || !j || j === 10;
  if (row[i] === "d") return steps(box, false);
  if (wall) {
    box(0, 0, 16, 16, "#242831");
    for (let k = 0; k < 3; k++) {
      box(0, k * 5, 16, 4, ["#858071", "#60616a", "#494c57"][k]);
      box(k % 2 ? 10 : 3, k * 5, 1, 4, "#323640");
    }
    if ((i === 0 && j === 4) || (i === 19 && j === 6)) {
      box(4, 1, 8, 10, "#55332a");
      box(5, 2, 6, 7, "#fa7325");
      box(7, 3, 3, 6, "#fff389");
      box(7, 10, 2, 5, "#ad692b");
    }
    return;
  }
  box(0, 0, 16, 16, "#292932");
  for (let k = 0; k < 2; k++) {
    box(0, k * 8, 16, 7, ["#373842", "#42414a", "#393b48"][rnd(3)]);
    box(k ? 12 : 4, k * 8, 1, 7, "#2c2e38");
  }
  if (row[i] !== "#") return;
  box(1, 12, 15, 4, "#23222b");
  if (row[i - 1] !== "#" && row[i + 1] !== "#") {
    // Stone pier.
    box(3, 2, 10, 12, "#706e71");
    box(5, 2, 3, 12, "#9a9893");
    for (const y of [0, 11]) {
      box(1, y, 14, 4, "#858487");
      box(1, y, 14, 1, "#bbb4a2");
    }
  } else if (i > 14 || (j === 1 && i >= 7)) {
    // Cross-braced timber crates.
    box(1, 1, 14, 13, "#a3693e");
    box(3, 3, 10, 9, "#6e412d");
    for (let n = 0; n < 10; n++) {
      box(n + 3, 2 + n, 1, 2, "#c58b53");
      box(n + 3, 11 - n, 1, 2, "#b27e49");
    }
  } else {
    // Iron hoops and staves.
    box(3, 1, 10, 13, "#995334");
    box(2, 3, 12, 9, "#bc7544");
    box(8, 1, 2, 13, "#87482c");
    for (const y of [3, 10]) box(2, y, 12, 2, "#c0b39a");
  }
}

function paint(ctx, { map: rows, innkeeper, exits, id }) {
  let drawFire;
  const stairs = id === 12 && exits?.find(exit => exit.to === 13);
  const door = id === 3 && exits?.find(exit => exit.to === 12);
  function rect(x, y, w, h, color) {
    ctx.fillStyle = color;
    ctx.fillRect(x, y, w, h);
  }
  rows.forEach((row, j) =>
    [...row].forEach((kind, i) => {
      const x = i * tile,
        y = j * tile;
      const box = (a, b, w, h, c) => rect(x + a, y + b, w, h, c);
      let seed = (i + 1) * 3571 + (j + 1) * 1747;
      const rnd = (n) => {
        seed = (1664525 * seed + 1013904223) >>> 0;
        return Math.floor((seed / 4294967296) * n);
      };
      if (id === 13) return basement(box, i, j, row, rnd);
      if (innkeeper) {
        if (stairs && j === stairs.y && i === stairs.x) return steps(box, true);
        box(0, 0, 16, 16, "#643826");
        for (let n = 0; n < 2; n++) {
          box(0, n * 8, 16, 7, ["#995933", "#a7673c", "#8e5234"][rnd(3)]);
          box(rnd(10), n * 8 + 4, 6, 1, "#80472d");
          if (i % 2 === n) box(0, n * 8, 1, 7, "#683a24");
        }
        if (i === innkeeper.x && j === innkeeper.y) {
          box(4, 1, 8, 6, "#f5c38b");
          box(3, 0, 10, 3, "#542321");
          box(2, 7, 12, 8, "#582c24");
          box(5, 7, 6, 7, "#fff4d2");
        }
        if (kind === "#" && i && i < row.length - 1 && j && j < rows.length - 1 &&
            (!stairs || j !== stairs.y) && j !== 1) {
          box(0, 5, 16, 10, "#52281c");
          box(0, 2, 16, 9, "#de9c54");
          box(0, 3, 16, 2, "#ffca75");
          return;
        }
        if (kind === "#" && j === 1 && row[i-1] === "#" && row[i+1] === "#") {
          drawFire = frame => hearth(box, frame);
          drawFire(0);
          return;
        }
        if (kind !== "#" && kind !== "d") return;
      } else {
        box(0, 0, 16, 16, ["#637c47", "#657e49", "#69814a"][rnd(3)]);
        for (let k = 0; k < 13; k++)
          box(
            rnd(15),
            rnd(16),
            1 + rnd(2),
            1,
            ["#799151", "#536e44", "#8e9b54"][rnd(3)],
          );
      }
      if (door && Math.abs(i - door.x) <= 3 && j >= door.y - 2 && j <= door.y + 1) return;
      if (kind === ":" || kind === "S" || kind === "g") {
        box(0, 0, 16, 16, "#ad986e");
        for (let k = 0; k < 4; k++) {
          const off = (k % 2) * 4;
          for (let n = -1; n < 3; n++) {
            const start = Math.max(0, n * 8 + off),
              end = Math.min(16, n * 8 + off + 7);
            if (end > start)
              box(
                start,
                k * 4,
                end - start,
                3,
                ["#c8b783", "#cfbf90", "#c3af80"][rnd(3)],
              );
          }
        }
      } else if (kind === "#") {
        box(0, 1, 16, 15, "#374a43");
        for (let k = 0; k < 3; k++)
          for (let n = 0; n < 2; n++) {
            const a = (n * 8 + (k % 2) * 4) % 16;
            box(
              a,
              2 + k * 4,
              Math.min(7, 16 - a),
              3,
              k === 0 ? "#a9ad8c" : "#798778",
            );
          }
        for (const a of [0, 9]) {
          box(a, 0, 5, 3, "#d1c69b");
          box(a, 3, 5, 1, "#90967b");
        }
        box(0, 14, 16, 2, "#43573b");
      } else if (kind === "T") {
        const red = (i * 7 + j * 3) % 9 === 1;
        const leaves = red
          ? ["#533f37", "#855344", "#ac694c", "#c48258"]
          : ["#263f39", "#355744", "#486d4d", "#6c8553"];
        box(2, 12, 13, 3, "#465e3d");
        box(7, 10, 3, 6, "#5d5038");
        for (const [a, b, w, h, c] of [
          [4, 6, 9, 7, 0],
          [1, 7, 13, 4, 0],
          [3, 3, 10, 8, 1],
          [5, 1, 6, 10, 1],
          [1, 6, 8, 3, 2],
          [3, 3, 7, 4, 2],
          [5, 1, 4, 3, 3],
          [3, 5, 3, 2, 3],
          [9, 8, 3, 2, 2],
        ])
          box(a, b, w, h, leaves[c]);
      } else if (kind === "~" || kind === "F") {
        box(0, 0, 16, 16, "#527d77");
        box(0, 2, 16, 12, "#5c9aa0");
        for (let k = 0; k < 7; k++)
          box(rnd(13), rnd(12) + 2, 3, 1, k % 2 ? "#8dc4b5" : "#4c9195");
      } else if (kind === "d") {
        box(0, 0, 16, 16, "#adab94");
        box(2, 5, 12, 11, "#482d25");
        box(4, 2, 8, 4, "#482d25");
        box(4, 6, 8, 10, "#a5592e");
        box(10, 10, 2, 2, "#ffdc73");
      } else if (kind === "X") {
        box(3, 12, 11, 2, "#435e3c");
        box(6, 3, 4, 10, "#71604a");
        box(4, 2, 8, 8, "#aa8f63");
        box(5, 3, 6, 6, "#c7ad7f");
        box(7, 5, 2, 2, "#865647");
      } else if (rnd(5) === 1) {
        box(6, 10, 1, 3, "#475e3b");
        box(5, 9, 2, 2, "#dfc979");
      }
    }),
  );
  if (door) copperBell(ctx, door);
  return drawFire;
}

export function RealmMap({ area, players, selected }) {
  const canvas = useRef(null);
  useEffect(() => {
    const drawFire = paint(canvas.current.getContext("2d"), area);
    if (!drawFire || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let frame = 0;
    const timer = setInterval(() => drawFire(++frame), 250);
    return () => clearInterval(timer);
  }, [area]);
  return (
    <div className="atlas-terrain" role="img"
      aria-label={`${area.name} map, ${players.length} ${players.length === 1 ? "player" : "players"} here`}>
      <canvas ref={canvas} width="320" height="176" aria-hidden="true" />
      {players.map((p) => (
        <span key={p.name} title={p.name}
          className={"atlas-hero" + (p.name === selected ? " selected" : "")}
          style={{ left: `${(p.x + 2.5) / 160 * 100}%`, top: `${(p.y + 3.5) / 88 * 100}%`,
                   backgroundColor: colors[p.slot] }} />
      ))}
    </div>
  );
}
