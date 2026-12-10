import React, { useMemo } from "react";
import { layoutAtlas } from "./atlas-layout.mjs";
import { AtlasViewport } from "./atlas-viewport";
import { RealmMap } from "./map";

export function RealmAtlas({ areas, players, selected }) {
  const groups = useMemo(() => layoutAtlas(areas), [areas]);
  return (
    <AtlasViewport>
      {groups.map(({ rooms, left, top, columns, rows }) => (
        <div key={rooms[0].area.id} className="atlas-group" role="group" aria-label="Connected rooms"
          style={{ "--columns": columns, "--rows": rows }}>
          {rooms.map(({ area, x, y }) => {
            const occupants = players.filter((player) => player.area_id === area.id);
            const highlighted = occupants.some((player) => player.name === selected);
            return (
              <figure key={area.id} className={"atlas-room" + (highlighted ? " highlighted" : "")}
                style={{ gridColumn: x - left + 1, gridRow: y - top + 1 }}>
                <RealmMap area={area} players={occupants} selected={selected} />
                <figcaption title={area.name}>{area.name}</figcaption>
              </figure>
            );
          })}
        </div>
      ))}
    </AtlasViewport>
  );
}
