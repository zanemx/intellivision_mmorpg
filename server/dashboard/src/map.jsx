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

function paint(ctx, rows, innkeeper) {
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
      if (innkeeper) {
        box(0, 0, 16, 16, "#69412c");
        for (let n = 0; n < 3; n++) {
          box(0, n * 5, 16, 4, ["#98603b", "#a16a44", "#955837"][rnd(3)]);
          box((i + n + j) % 2 * 8, n * 5, 1, 4, "#774626");
        }
        if (i === innkeeper.x && j === innkeeper.y) {
          box(4, 2, 8, 5, "#f5c38b");
          box(2, 7, 12, 7, "#582c24");
          box(5, 7, 6, 7, "#fff4d2");
        }
        if (kind === "#" && i && i < row.length - 1 && j && j < rows.length - 1) {
          box(0, 5, 16, 10, "#52281c");
          box(0, 2, 16, 9, "#de9c54");
          box(0, 3, 16, 2, "#ffca75");
          if (j === 1 && row[i-1] === "#" && row[i+1] === "#") {
            box(0, 0, 16, 14, "#3a1f17");
            box(2, 6, 12, 7, "#ff632e");
            box(6, 3, 4, 9, "#ffe256");
          }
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
}

export function RealmMap({ area, players, selected }) {
  const canvas = useRef(null);
  useEffect(() => {
    paint(canvas.current.getContext("2d"), area.map, area.innkeeper);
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
