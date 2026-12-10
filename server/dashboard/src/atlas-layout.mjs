function gateDirection(area, { x, y }) {
  if (x === 0) return [-1, 0];
  if (x === area.map[0].length - 1) return [1, 0];
  if (y === 0) return [0, -1];
  if (y === area.map.length - 1) return [0, 1];
  return null;
}

export function layoutAtlas(areas) {
  const remaining = new Map(areas.map((area) => [area.id, area]));
  const neighbors = new Map(areas.map((area) => [area.id, []]));
  for (const area of areas) {
    for (const exit of area.exits ?? []) {
      const step = gateDirection(area, exit);
      if (!step || !neighbors.has(exit.to)) continue;
      const [dx, dy] = step;
      neighbors.get(area.id).push({ id: exit.to, dx, dy });
      // Even a one-way gate fixes the relative position from either side.
      neighbors.get(exit.to).push({ id: area.id, dx: -dx, dy: -dy });
    }
  }

  const groups = [];
  for (const area of areas) {
    if (!remaining.delete(area.id)) continue;
    const rooms = [{ area, x: 0, y: 0 }];
    const occupied = new Set(["0,0"]);
    for (const room of rooms) {
      for (const { id, dx, dy } of neighbors.get(room.area.id)) {
        const neighbor = remaining.get(id);
        const x = room.x + dx, y = room.y + dy;
        const cell = `${x},${y}`;
        // Interior portals and conflicting gates can leave a room on its own island.
        if (!neighbor || occupied.has(cell)) continue;
        rooms.push({ area: neighbor, x, y });
        occupied.add(cell);
        remaining.delete(id);
      }
    }
    const xs = rooms.map((room) => room.x), ys = rooms.map((room) => room.y);
    const left = Math.min(...xs), top = Math.min(...ys);
    groups.push({ rooms, left, top, columns: Math.max(...xs) - left + 1, rows: Math.max(...ys) - top + 1 });
  }
  return groups;
}
