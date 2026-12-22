import React, { useMemo } from "react";
import { interiorScale, layoutAtlas, portalPoints } from "./atlas-layout.mjs";
import { AtlasViewport } from "./atlas-viewport";
import { RealmMap } from "./map";

function DoorLines({ rooms, portals, left, top, columns, rows }) {
  if (!portals.length) return null;
  const map = rooms[0].area.map;
  return (
    <svg className="atlas-portals" viewBox={`0 0 ${columns * map[0].length} ${rows * map.length}`}
      preserveAspectRatio="none">
      {portals.map(portal => {
        const points = portalPoints(portal, left, top);
        const path = points.map(p => p.join(",")).join(" ");
        return (
          <g key={portal.child.area.id}>
            <title>{portal.parent.area.name} {portal.parent.interior ? "stairs" : "door"} to {portal.child.area.name}</title>
            <polyline points={path} className="portal-shadow" />
            <polyline points={path} />
            {[points[0], points.at(-1)].map(([x, y], i) =>
              <circle key={i} cx={x} cy={y} r=".38" />)}
          </g>
        );
      })}
    </svg>
  );
}

export function RealmAtlas({ areas, players, selected }) {
  const groups = useMemo(() => layoutAtlas(areas), [areas]);
  return (
    <AtlasViewport>
      {groups.map(group => (
        <div key={group.rooms[0].area.id} className="atlas-group" role="group" aria-label="Connected rooms"
          style={{ "--columns": group.columns, "--rows": group.rows, "--interior-scale": interiorScale }}>
          {group.rooms.map(({ area, x, y, interior }) => {
            const occupants = players.filter((player) => player.area_id === area.id);
            const highlighted = occupants.some((player) => player.name === selected);
            return (
              <figure key={area.id} className={"atlas-room" + (interior ? " interior" : "") + (highlighted ? " highlighted" : "")}
                style={{ gridColumn: x - group.left + 1, gridRow: y - group.top + 1 }}>
                <RealmMap area={area} players={occupants} selected={selected} />
                <figcaption title={area.name} data-short={area.innkeeper ? area.name.replace(/^The /, "") : undefined}>
                  {area.name === "Village Exterior" ? <>Village<span className="village-suffix"> Exterior</span></> :
                    area.name === "Copper Bell Basement" ? <><span className="basement-prefix">Copper Bell </span>Basement</> :
                    area.name}
                </figcaption>
              </figure>
            );
          })}
          <DoorLines {...group} />
        </div>
      ))}
    </AtlasViewport>
  );
}
