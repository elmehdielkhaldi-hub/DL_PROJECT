import assert from "node:assert/strict";
import test from "node:test";
import { alertHref } from "../src/alertNavigation.ts";

test("all three tabs keep the GUIDE alert identifier in the URL", () => {
  const id = "507-58263:599600";
  for (const tab of ["triage", "graphe", "investigation"]) {
    assert.equal(alertHref(tab, id), `#${tab}/${id}`);
  }
});

test("synthetic alerts stay in triage and malformed identifiers are ignored", () => {
  assert.equal(alertHref("triage", "demo-001"), "#triage/demo-001");
  assert.equal(alertHref("graphe", "demo-001"), "#graphe");
  assert.equal(alertHref("investigation", "demo-001"), "#investigation");
  assert.equal(alertHref("triage", "507-58263:599600/extra"), "#triage");
});
