import test from "node:test";
import assert from "node:assert/strict";
import {
  investigate,
  citedHypothesis,
  displayEvidence,
  sourceUrl,
} from "../src/investigation.ts";

const id = "14-21517:670874";
const signal = new AbortController().signal;
const hypothesis = { text: "À confirmer", evidence_ids: ["a", "b"] };

test("le parcours SOC exige un plan complet et des citations valides", async (t) => {
  const data = { ...result, mode: "soc" };
  t.mock.method(globalThis, "fetch", async () => Response.json(data));
  await assert.rejects(investigate(id, "soc", signal), /invalide/);
  data.soc = {
    triage: { priority: "medium" },
    failures: {},
    rag_sources: [],
    requested_rag: "graph",
    rag_mode: "graph",
    rag_evidence: [],
    response: { pending_actions: [], refused_actions: [], recommendations: [] },
  };
  assert.deepEqual(
    citedHypothesis(await investigate(id, "soc", signal)),
    hypothesis,
  );
  data.soc.failures.investigate = "refused";
  assert.equal(citedHypothesis(data), undefined);
});
test("le mode choisi est transmis au SOC et ne remplace pas le mode reçu", async (t) => {
  const soc = {
    triage: {},
    failures: {},
    rag_sources: [],
    rag_evidence: [],
    requested_rag: "hybrid",
    rag_mode: "hybrid",
    response: { pending_actions: [], refused_actions: [], recommendations: [] },
  };
  const request = t.mock.method(globalThis, "fetch", async () =>
    Response.json({ ...result, mode: "soc", soc }),
  );
  await investigate(id, "soc", signal, "hybrid");
  assert.match(request.mock.calls[0].arguments[0], /mode=soc&rag_mode=hybrid$/);
  soc.rag_mode = "graph";
  await assert.rejects(investigate(id, "soc", signal, "hybrid"), /invalide/);
  soc.rag_mode = null;
  soc.failures.rag = "failed";
  assert.equal(
    (await investigate(id, "soc", signal, "hybrid")).soc.rag_mode,
    null,
  );
});
test("les passages hors contexte restent consultables sans valider une citation IA", () => {
  const doc = { source_id: "c", kind: "vector", content: "NIST" };
  const data = {
    ...result,
    soc: { rag_evidence: [doc, { ...doc, source_id: "a" }], failures: {} },
    report: {
      ...result.report,
      hypotheses: [{ text: "x", evidence_ids: ["c"] }],
    },
  };
  assert.equal(displayEvidence(data).length, 2);
  assert.equal(citedHypothesis(data), undefined);
  const link = "https://nvlpubs.nist.gov/example.pdf#page=10";
  assert.equal(sourceUrl(link), link);
});
const result = {
  alert: { id, technique_ids: [] },
  mode: "qwen",
  hypothesis_status: "accepted",
  report: {
    timeline: [],
    correlations: [],
    facts: [{ text: "fait", evidence_ids: ["a", "b"] }],
    hypotheses: [hypothesis],
  },
  completed_steps: [],
  unknown_indicators: [],
  source_urls: {},
};

test("la lecture des faits ne demande aucune génération", async (t) => {
  const facts = { ...result, mode: "facts" };
  const request = t.mock.method(globalThis, "fetch", async () =>
    Response.json(facts),
  );
  assert.deepEqual(await investigate(id, "facts", signal), facts);
  const [url, options] = request.mock.calls[0].arguments;
  assert.equal(
    url,
    "/api/guide/alerts/14-21517%3A670874/investigation?mode=facts",
  );
  assert.equal(options.method, "POST");
  assert.equal(options.signal, signal);
  assert.equal(citedHypothesis(facts), undefined);
});

test("rejette les identifiants et réponses incohérents", async (t) => {
  const request = t.mock.method(globalThis, "fetch", async () =>
    Response.json(result),
  );
  await assert.rejects(investigate("../", "facts", signal), /Identifiant/);
  assert.equal(request.mock.callCount(), 0);
  await assert.rejects(investigate(id, "facts", signal), /invalide/);
  await assert.rejects(investigate("0-1:2", "qwen", signal), /invalide/);
});

test("une hypothèse acceptée doit citer uniquement des preuves présentes", () => {
  assert.equal(citedHypothesis(result), hypothesis);
  for (const evidence_ids of [[], ["a", "inconnue"]]) {
    const report = {
      ...result.report,
      hypotheses: [{ ...hypothesis, evidence_ids }],
    };
    assert.equal(citedHypothesis({ ...result, report }), undefined);
  }
  for (const hypothesis_status of [
    "refused",
    "unavailable",
    "timeout",
    "no_evidence",
  ]) {
    assert.equal(citedHypothesis({ ...result, hypothesis_status }), undefined);
  }
});

test("les liens externes restent limités aux sources prévues", () => {
  for (const host of ["attack.mitre.org", "www.cisa.gov"]) {
    const url = "https://" + host + "/";
    assert.equal(sourceUrl(url), url);
  }
  for (const url of [
    "http://attack.mitre.org",
    "https://www.cisa.gov.example.org",
    "javascript:void(0)",
  ]) {
    assert.equal(sourceUrl(url), undefined);
  }
});

test("les erreurs API ne révèlent pas les détails internes", async (t) => {
  let status = 429;
  t.mock.method(
    globalThis,
    "fetch",
    async () => new Response("secret", { status }),
  );
  await assert.rejects(investigate(id, "qwen", signal), /déjà une demande/);
  status = 503;
  await assert.rejects(
    investigate(id, "facts", signal),
    /sources sont indisponibles/,
  );
});
