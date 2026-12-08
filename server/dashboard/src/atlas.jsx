import React, { useMemo } from "react";
import dagre from "@dagrejs/dagre";
import { AtlasViewport } from "./atlas-viewport";
import { RealmMap } from "./map";

const width = 152, height = 112;

function layoutAtlas(areas) {
  const routes = new dagre.graphlib.Graph();
  areas.forEach((area) => routes.setNode(String(area.id)));
  for (const area of areas) {
    for (const target of area.connections ?? [])
      routes.setEdge(String(area.id), String(target));
  }

  // Lay out each connected group independently so islands can wrap on narrow screens.
  return dagre.graphlib.alg.components(routes).map((ids) => {
    const graph = new dagre.graphlib.Graph()
      .setGraph({ rankdir: "BT", nodesep: 26, ranksep: 32, marginx: 6, marginy: 6 });
    ids.forEach((id) => graph.setNode(id, { width, height }));
    for (const id of ids) {
      for (const target of routes.successors(id)) {
        if (!graph.hasEdge(target, id))
          graph.setEdge(id, target, { twoWay: routes.hasEdge(target, id) });
      }
    }
    dagre.layout(graph);
    return graph;
  });
}

export function RealmAtlas({ areas, players, selected }) {
  const groups = useMemo(() => layoutAtlas(areas), [areas]);
  const catalog = new Map(areas.map((area) => [String(area.id), area]));
  return (
    <AtlasViewport>
      {groups.map((graph) => {
        const size = graph.graph();
        return (
          <svg key={graph.nodes()[0]} className="atlas-group" role="group"
            aria-label="Connected rooms" width={size.width}
            viewBox={`0 0 ${size.width} ${size.height}`}>
            <defs>
              <marker id={`arrow-${graph.nodes()[0]}`} viewBox="0 0 6 6" refX="5" refY="3"
                markerWidth="5" markerHeight="5" orient="auto-start-reverse">
                <path d="M0 0 L6 3 L0 6 Z" fill="var(--gold)" />
              </marker>
            </defs>
            {graph.edges().map(({ v, w }) => {
              const { points, twoWay } = graph.edge(v, w);
              const arrow = `url(#arrow-${graph.nodes()[0]})`;
              const label = `${catalog.get(v).name} ${twoWay ? "↔" : "→"} ${catalog.get(w).name}`;
              return (
                <polyline key={v + "-" + w} points={points.map((p) => `${p.x},${p.y}`).join(" ")}
                  fill="none" stroke="var(--gold)" strokeWidth="1.5"
                  markerStart={twoWay ? arrow : undefined} markerEnd={arrow}
                  role="img" aria-label={label}><title>{label}</title></polyline>
              );
            })}
            {graph.nodes().map((id) => {
              const { x, y } = graph.node(id);
              const area = catalog.get(id);
              const occupants = players.filter((p) => p.area_id === area.id);
              const highlighted = occupants.some((p) => p.name === selected);
              return (
                <foreignObject key={id} x={x - width / 2} y={y - height / 2} width={width} height={height}>
                  <figure className={"atlas-room" + (highlighted ? " highlighted" : "")}>
                    <RealmMap area={area} players={occupants} selected={selected} />
                    <figcaption title={area.name}>{area.name}</figcaption>
                  </figure>
                </foreignObject>
              );
            })}
          </svg>
        );
      })}
    </AtlasViewport>
  );
}
