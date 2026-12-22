import assert from "node:assert/strict";
import test from "node:test";
import { interiorScale, layoutAtlas, portalPoints } from "../src/atlas-layout.mjs";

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

test("front doors place interiors in the nearest gap and never shift the forest", () => {
  const village = { id: 3, map, exits: [
    { x: 14, y: 3, to: 12 }, { x: 9, y: 0, to: 4 }, { x: 19, y: 5, to: 10 },
    { x: 9, y: 10, to: 2 }, { x: 0, y: 5, to: 6 }
  ] };
  const inn = { id: 12, map, exits: [{ x: 9, y: 10, to: 3 }] };
  const forest = { id: 4, map, exits: [{ x: 19, y: 5, to: 5 }] };
  const rest = [2,5,6,10].map(id => ({ id, map, exits: [] }));
  for (const areas of [[village, forest, ...rest, inn], [inn, ...rest, forest, village]]) {
    const result = layoutAtlas(areas);
    assert.equal(result.length, 1);
    const { rooms, portals, left, top, columns, rows } = result[0];
    assert.deepEqual([columns, rows], [3,3]);
    const coords = Object.fromEntries(rooms.map(r => [r.area.id, [r.x - left, r.y - top]]));
    assert.deepEqual(coords, { 3: [1,1], 4: [1,0], 5: [2,0], 6: [0,1], 2: [1,2], 10: [2,1], 12: [2,2] });
    assert.equal(portals.length, 1);
    assert.ok(portals[0].child.interior);
    const path = portalPoints(portals[0], left, top);
    assert.deepEqual(path[0], [34.5,14.5]);
    assert.deepEqual(path.at(-1), [50 - interiorScale / 2, 27.5 + 5*interiorScale]);
  }
});

test("two interiors of one village get separate slots even in a full grid", () => {
  const village = { id: 3, map, exits: [{ x: 14, y: 3, to: 12 }, { x: 4, y: 3, to: 13 }] };
  const inn = { id: 12, map, exits: [{ x: 9, y: 10, to: 3 }] };
  const hall = { id: 13, map, exits: [] };
  const [group] = layoutAtlas([inn, hall, village]);
  assert.equal(group.portals.length, 2);
  assert.equal(new Set(group.rooms.map(r => [r.x,r.y].join(","))).size, 3);
});

test("basement stairs connect two inset rooms without changing the outdoor grid", () => {
  const village = { id: 3, map, exits: [
    { x: 14, y: 3, to: 12 }, { x: 9, y: 0, to: 4 }, { x: 19, y: 5, to: 10 },
    { x: 9, y: 10, to: 2 }, { x: 0, y: 5, to: 6 }
  ] };
  const inn = { id: 12, map, exits: [{ x: 9, y: 10, to: 3 }, { x: 17, y: 9, to: 13 }] };
  const cellar = { id: 13, map, exits: [{ x: 14, y: 0, to: 12 }] };
  const forest = { id: 4, map, exits: [{ x: 19, y: 5, to: 5 }] };
  const court = { id: 2, map, exits: [{ x: 9, y: 10, to: 1 }] };
  const rest = [1,5,6,10].map(id => ({ id, map, exits: [] }));
  const rooms = [village, forest, court, ...rest, inn, cellar];
  for (const areas of [rooms, [...rooms].reverse()]) {
    const groups = layoutAtlas(areas);
    assert.equal(groups.length, 1);
    const { portals, left, top, columns, rows } = groups[0];
    assert.deepEqual([columns, rows], [3,4]);
    assert.deepEqual(portals.map(p => [p.parent.area.id, p.child.area.id]), [[3,12], [12,13]]);
    const stairs = portals[1];
    assert.ok(stairs.parent.interior && stairs.child.interior);
    const x1 = 50 + 7.5 * interiorScale, x2 = 50 + 4.5 * interiorScale;
    assert.deepEqual(portalPoints(stairs, left, top), [
      [x1, 27.5 + 4 * interiorScale], [x1, 33], [x2, 33], [x2, 38.5 - 5 * interiorScale],
    ]);
  }
});
