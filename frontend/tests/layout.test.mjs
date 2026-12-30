import assert from "node:assert/strict";
import test from "node:test";
import { center, layout } from "../src/graph/layout.ts";

const root = "Alert:0-130:1001559";
function fixture(direct, leaves) {
  const nodes = [
    { id: root, kind: "Alert" },
    { id: "Incident:0-130", kind: "Incident" },
  ];
  for (let i = 0; i < direct; i++)
    nodes.push({ id: "User:" + i, kind: "User" });
  for (let i = 0; i < leaves; i++)
    nodes.push({ id: "Alert:" + i, kind: "Alert" });
  return { root, nodes };
}

test("The focused alert stays central and GUIDE and ATT&CK occupy opposite sides", () => {
  const graph = fixture(2, 15);
  graph.nodes.push({ id: "Technique:T1078", kind: "Technique" });
  const points = layout(graph);
  assert.deepEqual(points[root], center);
  assert.ok(points["User:1"].x < center.x);
  assert.ok(points["Technique:T1078"].x > center.x);
  assert.deepEqual(points, layout(graph));
});

test("Small and dense neighborhoods fit the initial view without coincident nodes", () => {
  for (let total = 0; total <= 48; total++) {
    for (let direct = 0; direct <= total; direct++) {
      const points = Object.values(layout(fixture(direct, total - direct)));
      assert.equal(points.length, total + 2);
      for (const [i, p] of points.entries()) {
        assert.ok(p.x >= 16 && p.x <= 904 && p.y >= 16 && p.y <= 512);
        for (const q of points.slice(i + 1)) {
          assert.ok(Math.hypot(p.x - q.x, p.y - q.y) >= 31);
        }
      }
    }
  }
});
