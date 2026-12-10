import assert from "node:assert/strict";
import test from "node:test";
import { layoutAtlas } from "../src/atlas-layout.mjs";

const map = Array(11).fill(".".repeat(20));

test("north gates place rooms above and the forest's east gate places the lake to its right", () => {
  const village = { id: 3, map, exits: [{ x: 9, y: 0, to: 4 }] };
  const forest = { id: 4, map, exits: [{ x: 9, y: 10, to: 3 }, { x: 19, y: 6, to: 5 }] };
  const lake = { id: 5, map, exits: [{ x: 0, y: 6, to: 4 }] };
  for (const areas of [[village, forest, lake], [lake, village, forest]]) {
    const groups = layoutAtlas(areas);
    assert.equal(groups.length, 1);
    const { rooms, left, top, rows, columns } = groups[0];
    assert.deepEqual([columns, rows], [2, 2]);
    assert.deepEqual(Object.fromEntries(rooms.map(r => [r.area.id, [r.x - left, r.y - top]])),
      { 3: [0, 1], 4: [0, 0], 5: [1, 0] });
  }
});

test("one-way gates work from either endpoint and an unconnected room stays visible", () => {
  const target = { id: 1, map, exits: [] };
  const source = { id: 2, map, exits: [{ x: 0, y: 5, to: 1 }] };
  const island = { id: 3, map, exits: [] };
  const [connected, isolated] = layoutAtlas([target, island, source]);
  assert.deepEqual(connected.rooms.map(r => [r.area.id, r.x, r.y]), [[1, 0, 0], [2, 1, 0]]);
  assert.deepEqual(isolated.rooms.map(r => r.area.id), [3]);
});
