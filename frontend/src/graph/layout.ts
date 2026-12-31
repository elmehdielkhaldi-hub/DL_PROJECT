import type { Network, Vertex } from "./guide";

export type Point = { x: number; y: number };
export const center = { x: 460, y: 264 };

// Place GUIDE entities to the left of the focus and ATT&CK to the right.
// Keep the same positions on successive renders and reserve room for labels.
export function layout(graph: Network) {
  const positions: Record<string, Point> = { [graph.root]: center };
  const groups: Vertex[][] = [[], [], [], []];
  for (const n of graph.nodes) {
    if (n.id === graph.root) continue;
    if (n.kind === "Incident") positions[n.id] = { x: center.x, y: 72 };
    else if (n.kind === "Alert") groups[0].push(n);
    else if (n.kind === "Technique") groups[2].push(n);
    else if (n.kind === "Tactic" || n.kind === "Mitigation") groups[3].push(n);
    else groups[1].push(n);
  }
  groups.forEach((nodes, index) => {
    const side = index < 2 ? -1 : 1;
    const outer = index === 0 || index === 3;
    const direct = groups[side === -1 ? 1 : 2];
    const leaves = groups[side === -1 ? 0 : 3];
    const grid = direct.length > 6 || leaves.length > 15;
    // At most 48 nodes remain after the alert and its parent incident.
    // Increase row density only when both groups need more than four columns.
    let capacity = 13;
    while (
      Math.ceil(direct.length / capacity) +
        Math.ceil(leaves.length / capacity) >
      4
    ) {
      capacity++;
    }
    const columns = grid ? Math.ceil(nodes.length / capacity) : 1;
    const rows = Math.ceil(nodes.length / columns);
    nodes.forEach((n, i) => {
      const column = Math.floor(i / rows);
      const count = Math.min(rows, nodes.length - column * rows);
      const ratio = count === 1 ? 0 : (i % rows) / (count - 1) - 0.5;
      // Linear vertical spacing keeps the labels apart near both ends of the arc.
      const angle = Math.asin(
        ratio * Math.min(outer ? 1.9 : 1.6, (count - 1) * (outer ? 0.34 : 1.1)),
      );
      const reach = outer ? 374 : 155;
      positions[n.id] = !grid
        ? {
            x: center.x + side * reach * Math.cos(angle),
            y: center.y + (outer ? 227 : 156) * Math.sin(angle),
          }
        : {
            x: center.x + side * (outer ? 380 - column * 95 : 95 + column * 95),
            y: center.y + ratio * 480,
          };
    });
  });
  return positions;
}
