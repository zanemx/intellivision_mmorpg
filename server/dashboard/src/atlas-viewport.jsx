import React, { useEffect, useRef, useState } from "react";

const overview = { x: 0, y: 0, scale: 1 };
const minZoom = 0.5, maxZoom = 6, zoomStep = 1.25;

// Keep the same map point under the cursor or between the user's fingers.
function moveView(view, from, to, factor) {
  const scale = Math.max(minZoom, Math.min(maxZoom, view.scale * factor));
  return {
    x: to.x - (from.x - view.x) * scale / view.scale,
    y: to.y - (from.y - view.y) * scale / view.scale,
    scale,
  };
}

function localPoint(element, event) {
  const bounds = element.getBoundingClientRect();
  return {
    x: event.clientX - bounds.left - element.clientLeft,
    y: event.clientY - bounds.top - element.clientTop,
  };
}

function gesture(points) {
  const [first, second] = points.values();
  if (!second) return { center: first, distance: 0 };
  return {
    center: { x: (first.x + second.x) / 2, y: (first.y + second.y) / 2 },
    distance: Math.hypot(second.x - first.x, second.y - first.y),
  };
}

export function AtlasViewport({ children }) {
  const viewport = useRef(null);
  const pointers = useRef(new Map());
  const [view, setView] = useState(overview);

  useEffect(() => {
    const element = viewport.current;
    function wheel(event) {
      event.preventDefault();
      const unit = event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? element.clientHeight : 1;
      const factor = Math.exp(-event.deltaY * unit * 0.002);
      const point = localPoint(element, event);
      setView((current) => moveView(current, point, point, factor));
    }
    element.addEventListener("wheel", wheel, { passive: false });
    return () => element.removeEventListener("wheel", wheel);
  }, []);

  function zoom(factor) {
    const element = viewport.current;
    const center = { x: element.clientWidth / 2, y: element.clientHeight / 2 };
    setView((current) => moveView(current, center, center, factor));
  }

  function start(event) {
    if (event.button !== 0 || pointers.current.size >= 2) return;
    event.currentTarget.setPointerCapture(event.pointerId);
    pointers.current.set(event.pointerId, localPoint(event.currentTarget, event));
  }

  function move(event) {
    const points = pointers.current;
    if (!points.has(event.pointerId)) return;
    const before = gesture(points);
    points.set(event.pointerId, localPoint(event.currentTarget, event));
    const after = gesture(points);
    const factor = before.distance && after.distance ? after.distance / before.distance : 1;
    setView((current) => moveView(current, before.center, after.center, factor));
  }

  function end(event) {
    pointers.current.delete(event.pointerId);
  }

  function navigate(event) {
    if (event.ctrlKey || event.metaKey || event.altKey) return;
    const arrows = { ArrowLeft: [40, 0], ArrowRight: [-40, 0], ArrowUp: [0, 40], ArrowDown: [0, -40] };
    if (arrows[event.key]) {
      const [dx, dy] = arrows[event.key];
      setView((current) => ({ ...current, x: current.x + dx, y: current.y + dy }));
    } else if (event.key === "+" || event.key === "=") zoom(zoomStep);
    else if (event.key === "-") zoom(1 / zoomStep);
    else if (event.key === "Home") setView(overview);
    else return;
    event.preventDefault();
  }

  return (
    <div className="realm-atlas">
      <div className="atlas-controls">
        <small id="atlas-help">Drag to pan · Scroll or pinch to zoom</small>
        <div className="atlas-buttons">
          <button type="button" aria-label="Zoom out" disabled={view.scale <= minZoom}
            onClick={() => zoom(1 / zoomStep)}>−</button>
          <span className="atlas-zoom">{Math.round(view.scale * 100)}%</span>
          <button type="button" aria-label="Zoom in" disabled={view.scale >= maxZoom}
            onClick={() => zoom(zoomStep)}>+</button>
          <button type="button" onClick={() => setView(overview)}>Reset view</button>
        </div>
      </div>
      <div className="atlas-viewport" ref={viewport} tabIndex={0} role="region"
        aria-label="Realm atlas map" aria-describedby="atlas-help"
        title="Arrow keys to pan, + and − to zoom, Home to reset"
        onKeyDown={navigate} onPointerDown={start} onPointerMove={move}
        onPointerUp={end} onPointerCancel={end} onLostPointerCapture={end}>
        <div className="atlas-scene" style={{
          transform: `translate(${view.x}px, ${view.y}px) scale(${view.scale})`,
        }}>
          {children}
        </div>
      </div>
    </div>
  );
}
