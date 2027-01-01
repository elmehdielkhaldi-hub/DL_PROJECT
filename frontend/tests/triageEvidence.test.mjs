import assert from "node:assert/strict";
import test from "node:test";
import { describeEvidence, evidenceExcerpt } from "../src/triageEvidence.ts";
import { sourceUrl } from "../src/investigation.ts";

test("keeps the approved PDF page in the link and separates the title and body", () => {
  const content = "Guide CISA\nRestrict usage of PowerShell to specific users.\nSource: https://www.cisa.gov/guide.pdf#page=18 (PDF page 18)";
  assert.deepEqual(describeEvidence({ source_id: "vector:cisa", kind: "vector", content }), {
    title: "Guide CISA",
    text: "Restrict usage of PowerShell to specific users.",
    address: "https://www.cisa.gov/guide.pdf#page=18",
    citation: "https://www.cisa.gov/guide.pdf#page=18 (PDF page 18)",
  });
});

test("selects a relevant complete excerpt without rewriting the source", () => {
  const control = "Restrict usage of PowerShell to specific users.";
  assert.equal(evidenceExcerpt(`Document d'information sur la sécurité. ${control}`, "Exécution PowerShell sur un poste"), control);
});

test("does not create executable links or external links from graph content", () => {
  const content = "Guide\nUntrusted text\nSource: javascript:alert(1)";
  const document = describeEvidence({ source_id: "vector:1", kind: "vector", content });
  assert.equal(sourceUrl(document.address), undefined);
  const graph = describeEvidence({ source_id: "guide:alert:1", kind: "graph", content });
  assert.equal(graph.text, content);
  assert.equal(graph.address, null);
});
