function gateDirection(area, { x, y }) {
  if (x === 0) return [-1, 0];
  if (x === area.map[0].length - 1) return [1, 0];
  if (y === 0) return [0, -1];
  if (y === area.map.length - 1) return [0, 1];
  return null;
}

// Leave a visible gutter around interiors. Grid cells and SVG endpoints use
// the same tile coordinates so both follow the viewport transform exactly.
export const interiorScale = 0.82;

function placeInterior(rooms, occupied, parent, door) {
  const xs = rooms.map(r => r.x), ys = rooms.map(r => r.y);
  const left = Math.min(...xs), right = Math.max(...xs);
  const top = Math.min(...ys), bottom = Math.max(...ys);
  const w = parent.area.map[0].length, h = parent.area.map.length;
  let best, score = Infinity;
  for (let y = top - 1; y <= bottom + 1; y++) {
    for (let x = left - 1; x <= right + 1; x++) {
      if (occupied.has(`${x},${y}`)) continue;
      const dx = (x - parent.x + 0.5) * w - door.x - 0.5;
      const dy = (y - parent.y + 0.5) * h - door.y - 0.5;
      // Prefer a nearby hole over enlarging the whole atlas.
      const outside = x < left || x > right || y < top || y > bottom;
      const cost = dx * dx + dy * dy + (outside ? w * w : 0);
      if (cost < score) {
        best = { x, y };
        score = cost;
      }
    }
  }
  return best;
}

export function layoutAtlas(areas) {
  const remaining = new Map(areas.map((area) => [area.id, area]));
  const neighbors = new Map(areas.map((area) => [area.id, []]));
  const interiors = new Map();
  // Discover both ends first. A south door inside a building must never
  // force the building into the cell north of its village.
  for (const area of areas) {
    for (const door of area.exits ?? []) {
      if (!gateDirection(area, door) && remaining.has(door.to)) {
        interiors.set(door.to, { parentId: area.id, door });
      }
    }
  }
  for (const area of areas) {
    for (const exit of area.exits ?? []) {
      const step = gateDirection(area, exit);
      if (!step || !neighbors.has(exit.to) || interiors.get(area.id)?.parentId === exit.to) continue;
      const [dx, dy] = step;
      neighbors.get(area.id).push({ id: exit.to, dx, dy });
      // Even a one-way gate fixes the relative position from either side.
      neighbors.get(exit.to).push({ id: area.id, dx: -dx, dy: -dy });
    }
  }

  const groups = [];
  const exteriors = areas.filter(area => !interiors.has(area.id));
  for (const area of [...exteriors, ...areas]) {
    if (!remaining.delete(area.id)) continue;
    const rooms = [{ area, x: 0, y: 0 }];
    const occupied = new Set(["0,0"]);
    for (const room of rooms) {
      for (const { id, dx, dy } of neighbors.get(room.area.id)) {
        const neighbor = remaining.get(id);
        const x = room.x + dx, y = room.y + dy;
        const cell = `${x},${y}`;
        if (!neighbor || occupied.has(cell)) continue;
        rooms.push({ area: neighbor, x, y });
        occupied.add(cell);
        remaining.delete(id);
      }
    }
    const portals = [];
    for (const parent of rooms) {
      for (const [id, { parentId, door }] of interiors) {
        if (parent.area.id !== parentId || !remaining.has(id)) continue;
        const target = remaining.get(id);
        const cell = placeInterior(rooms, occupied, parent, door);
        const child = { area: target, ...cell, interior: true };
        rooms.push(child);
        occupied.add(`${cell.x},${cell.y}`);
        remaining.delete(id);
        const back = target.exits?.find(exit => exit.to === parentId);
        portals.push({ parent, door, child, back });
      }
    }
    const xs = rooms.map((room) => room.x), ys = rooms.map((room) => room.y);
    const left = Math.min(...xs), top = Math.min(...ys);
    groups.push({ rooms, portals, left, top, columns: Math.max(...xs) - left + 1, rows: Math.max(...ys) - top + 1 });
  }
  return groups;
}

// Trace the line around the inset room, keeping it clear of guests and labels.
export function portalPoints({ parent, door, child, back }, left, top) {
  const w = parent.area.map[0].length, h = parent.area.map.length;
  const scale = parent.interior ? interiorScale : 1;
  const start = [(parent.x - left + 0.5) * w + (door.x + 0.5 - w/2) * scale,
                 (parent.y - top + 0.5) * h + (door.y + 0.5 - h/2) * scale];
  const x = (child.x - left) * w, y = (child.y - top) * h;
  const pad = (1 - interiorScale) / 2;
  const end = back ? [x + w/2 + (back.x + 0.5 - w/2)*interiorScale, y + h/2 + (back.y + 0.5 - h/2)*interiorScale]
                   : [x + w/2, y + (1 - pad)*h];
  // Stairs connecting stacked interiors turn in the gap between floors.
  if (parent.interior && parent.x === child.x && parent.y + 1 === child.y && back?.y === 0) {
    return [start, [start[0], y], [end[0], y], end];
  }
  const side = x + w * (start[0] < x + w/2 ? pad/2 : 1 - pad/2);
  const edge = y + h * (end[1] < y + h/2 ? pad/2 : 1 - pad/2);
  const near = y + h * (start[1] < y + h/2 ? pad/2 : 1 - pad/2);
  const path = [start];
  if (parent.x !== child.x && parent.y !== child.y) {
    // Cut through the shared corner instead of across a neighboring map.
    path.push([x + (parent.x > child.x ? w : 0), y + (parent.y > child.y ? h : 0)]);
  }
  path.push([side, near], [side, edge], [end[0], edge], end);
  return path;
}
