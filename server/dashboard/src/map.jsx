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

function paint(ctx, rows, players, selected) {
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
      box(0, 0, 16, 16, ["#637c47", "#657e49", "#69814a"][rnd(3)]);
      for (let k = 0; k < 13; k++)
        box(
          rnd(15),
          rnd(16),
          1 + rnd(2),
          1,
          ["#799151", "#536e44", "#8e9b54"][rnd(3)],
        );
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
      } else if (kind === "X" || kind === "d") {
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
  for (const p of players) {
    const x = p.x * 2 + 5,
      y = p.y * 2 + 7;
    if (p.name === selected) {
      ctx.strokeStyle = "#fff5bf";
      ctx.lineWidth = 1;
      ctx.strokeRect(x - 6.5, y - 6.5, 13, 13);
    }
    rect(x - 3, y - 4, 6, 8, "#203031");
    rect(x - 4, y - 2, 8, 4, "#203031");
    rect(x - 2, y - 3, 4, 6, colors[p.slot]);
    rect(x - 3, y - 1, 6, 2, colors[p.slot]);
    rect(x - 1, y - 2, 2, 2, "#fff8d7");
  }
}

export function RealmMap({ area, players, selected }) {
  const canvas = useRef(null);
  useEffect(() => {
    paint(canvas.current.getContext("2d"), area.map, players, selected);
  }, [area, players, selected]);
  return (
    <canvas
      ref={canvas}
      width="320"
      height="176"
      role="img"
      aria-label={`${area.name} map, ${players.length} ${players.length === 1 ? "player" : "players"} here`}
    />
  );
}
