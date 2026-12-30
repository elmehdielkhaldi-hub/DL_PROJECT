import { useEffect, useMemo, useRef, useState } from "react";
import { Icon } from "./Icon";
import { center, layout, type Point } from "./layout";
import { kinds, type Network } from "./guide";

type Props = { graph: Network; selected: string; select: (id: string) => void };
const initial = { ...center, scale: 1 };

export function Canvas({ graph, selected, select }: Props) {
  const [view, setView] = useState(initial);
  const [positions, move] = useState(() => layout(graph));
  const svg = useRef<SVGSVGElement>(null);
  const drag = useRef<{
    start: Point;
    id?: string;
    origin: Point;
    moved: boolean;
  } | null>(null);
  const active = useMemo(() => {
    const set = new Set([selected]);
    for (const e of graph.edges) {
      if (e.source === selected) set.add(e.target);
      if (e.target === selected) set.add(e.source);
    }
    return set;
  }, [graph, selected]);

  function zoom(factor: number, anchor?: Point) {
    setView((v) => {
      const scale = Math.min(4, Math.max(0.5, v.scale * factor));
      const p = anchor ?? v;
      return {
        scale,
        x: p.x + ((v.x - p.x) * v.scale) / scale,
        y: p.y + ((v.y - p.y) * v.scale) / scale,
      };
    });
  }
  useEffect(() => {
    const el = svg.current!;
    function wheel(event: WheelEvent) {
      event.preventDefault();
      const point = new DOMPoint(event.clientX, event.clientY).matrixTransform(
        el.getScreenCTM()!.inverse(),
      );
      zoom(event.deltaY < 0 ? 1.15 : 1 / 1.15, point);
    }
    el.addEventListener("wheel", wheel, { passive: false });
    return () => el.removeEventListener("wheel", wheel);
  }, []);

  return (
    <div className="canvas">
      <svg
        ref={svg}
        className="network"
        aria-label="Relations autour de l’alerte"
        viewBox={[
          view.x - center.x / view.scale,
          view.y - center.y / view.scale,
          920 / view.scale,
          528 / view.scale,
        ].join(" ")}
        onPointerDown={(e) => {
          if (!e.isPrimary || e.button !== 0) return;
          const id =
            (e.target as Element)
              .closest("[data-node]")
              ?.getAttribute("data-node") ?? undefined;
          drag.current = {
            start: { x: e.clientX, y: e.clientY },
            origin: id ? positions[id] : view,
            id,
            moved: false,
          };
          e.currentTarget.setPointerCapture(e.pointerId);
        }}
        onPointerMove={(e) => {
          const d = drag.current;
          if (!d || !e.isPrimary) return;
          const dx = e.clientX - d.start.x,
            dy = e.clientY - d.start.y;
          if (!d.moved && Math.hypot(dx, dy) < 4) return;
          d.moved = true;
          const scale = e.currentTarget.getScreenCTM()!.a;
          const id = d.id;
          if (id)
            move((old) => ({
              ...old,
              [id]: { x: d.origin.x + dx / scale, y: d.origin.y + dy / scale },
            }));
          else
            setView({
              ...view,
              x: d.origin.x - dx / scale,
              y: d.origin.y - dy / scale,
            });
        }}
        onPointerUp={(e) => {
          if (!e.isPrimary) return;
          const d = drag.current;
          if (d?.id && !d.moved) select(d.id);
          drag.current = null;
        }}
        onPointerCancel={() => {
          drag.current = null;
        }}
      >
        <defs>
          <marker
            id="arrow"
            orient="auto"
            markerWidth="7"
            markerHeight="7"
            refX="6"
            refY="3"
            markerUnits="userSpaceOnUse"
          >
            <path d="M0 0L6 3 0 6Z" fill="#8ca5bc" />
          </marker>
        </defs>
        {graph.edges.map((e) => {
          const a = positions[e.source],
            b = positions[e.target];
          const length = Math.hypot(b.x - a.x, b.y - a.y) || 1;
          const inset = (e.target === graph.root ? 31 : 20) / length;
          const lit = e.source === selected || e.target === selected;
          return (
            <line
              key={e.source + e.kind + e.target}
              x1={a.x}
              y1={a.y}
              x2={b.x - (b.x - a.x) * inset}
              y2={b.y - (b.y - a.y) * inset}
              stroke={lit ? "#73bcb9" : "#415875"}
              strokeWidth={lit ? 1.8 : 1.2}
              opacity={lit || selected === graph.root ? 1 : 0.32}
              markerEnd="url(#arrow)"
            >
              <title>
                {e.source} → {e.kind} → {e.target}
              </title>
            </line>
          );
        })}
        {graph.nodes.map((n) => {
          const { x, y } = positions[n.id];
          const root = n.id === graph.root;
          const chosen = n.id === selected;
          const [name, color] = kinds[n.kind];
          const label =
            n.kind === "Alert" && !root
              ? n.label.split(":").pop()
              : n.id.slice(n.kind.length + 1);
          const radius = root ? 26 : 16;
          const side =
            root || n.kind === "Incident" ? 0 : Math.sign(x - center.x);
          return (
            <g
              key={n.id}
              transform={`translate(${x} ${y})`}
              data-node={n.id}
              role="button"
              aria-pressed={chosen}
              aria-label={name + " " + n.label}
              tabIndex={0}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  select(n.id);
                }
              }}
              opacity={selected === graph.root || active.has(n.id) ? 1 : 0.45}
              color={color}
            >
              <title>
                {name} · {n.label}
              </title>
              {side !== 0 && (
                <rect
                  x={side < 0 ? -26 : 0}
                  y={-10}
                  width={26}
                  height={20}
                  fill="transparent"
                />
              )}
              {chosen && (
                <circle
                  r={radius + 7}
                  stroke={color}
                  strokeOpacity=".7"
                  fill={color}
                  fillOpacity=".14"
                />
              )}
              <circle
                className="disc"
                r={radius}
                fill="#101d30"
                stroke={color}
                strokeWidth="1.5"
              />
              <circle
                r={radius}
                fill={color}
                fillOpacity={root ? 0.28 : 0.12}
              />
              <g transform={root ? "translate(-13 -13)" : "translate(-9 -9)"}>
                <Icon name={n.kind} size={root ? 26 : 18} />
              </g>
              <text
                textAnchor={
                  side === 0 ? "middle" : side === 1 ? "start" : "end"
                }
                x={side * 22}
                y={side ? 4 : radius + 18}
                fontSize={root ? 16 : 13}
              >
                {label}
              </text>
            </g>
          );
        })}
      </svg>
      <div className="tools">
        <div className="zoom">
          <button aria-label="Zoom arrière" onClick={() => zoom(0.8)}>
            −
          </button>
          <span>{Math.round(view.scale * 100)} %</span>
          <button aria-label="Zoom avant" onClick={() => zoom(1.25)}>
            +
          </button>
          <button
            title="Réinitialiser la vue"
            aria-label="Réinitialiser la vue"
            onClick={() => {
              setView(initial);
              move(layout(graph));
            }}
          >
            <Icon name="fit" />
          </button>
        </div>
        <span>Glisser pour déplacer · Cliquer pour inspecter</span>
      </div>
    </div>
  );
}
