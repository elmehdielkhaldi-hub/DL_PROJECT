import test from "node:test";
import assert from "node:assert/strict";
import {journal} from "../src/review.ts";

const id = "14-21517:670874";
const signal = new AbortController().signal;
const decision = {id:"abc",choice:"reject",key:"test-only"};

test("la clé ne figure ni dans l’URL ni dans le corps de la décision",async t=>{
  const request=t.mock.method(globalThis,"fetch",async()=>Response.json({alert_id:id,events:[]}));
  await journal(id,signal,decision);
  const [url,options]=request.mock.calls[0].arguments;
  assert.equal(url,"/api/guide/alerts/14-21517%3A670874/actions/abc/decision");
  assert.equal(options.method,"POST");
  assert.equal(options.redirect,"error");
  assert.equal(options.headers.Authorization,"Bearer test-only");
  assert.deepEqual(JSON.parse(options.body),{decision:"reject"});
  await journal(id,signal);
  assert.equal(request.mock.calls[1].arguments[1].headers,undefined);
});

test("refuse une réponse hors alerte et ne réessaie pas une décision",async t=>{
  let status=200;
  const request=t.mock.method(globalThis,"fetch",async()=>Response.json({alert_id:"other",events:[]},{status}));
  await assert.rejects(journal(id,signal),/incohérent/);
  status=409;
  await assert.rejects(journal(id,signal,decision),/déjà traitée/);
  assert.equal(request.mock.callCount(),2);
});
