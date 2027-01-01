import assert from "node:assert/strict";
import test from "node:test";
import { matches, metrics, pending } from "../src/dashboard.ts";

test("dashboard filters distinguish actions, alerts and missing reports", () => {
  const row = { report: { actions: ["pending", "rejected", "pending"], priority: "high" } };
  assert.equal(pending(row), 2);
  assert.equal(matches(row, "pending"), true);
  assert.equal(matches(row, "high"), true);
  assert.equal(matches({ report: null }, "open"), true);
  assert.equal(matches({ report: null }, "high"), false);
});

test("median and evidence counts use only the selected mode", () => {
  const data = [800, 300, 600, 400].map((duration_ms) => ({ mode: "graph", duration_ms, sources: 2 }));
  data.push({ mode: "hybrid", duration_ms: 1000, sources: 4 });
  assert.deepEqual(metrics(data, "graph"), { count: 4, sources: 8, median: 500 });
  assert.equal(metrics(data, "hybrid").median, 1000);
  assert.equal(metrics(data, "vector").median, null);
});
