import { useEffect, useRef, useState } from "react";
import { Icon } from "../graph/Icon";
import { Picker } from "../graph/Picker";
import {
  citedHypothesis,
  displayEvidence,
  searchModes,
  type SearchMode,
  investigate,
  sourceUrl,
  type Mode,
  type Result,
  type Observation,
  type Soc,
} from "../investigation";
import "./investigation.css";
import { actions } from "../review";
import ReviewPanel from "./ReviewPanel";

const steps = [
  ["knowledge_graph", "Knowledge Graph"],
  ["threat_intelligence", "Threat Intelligence"],
  ["timeline", "Chronologie"],
  ["investigate", "Investigation"],
];
const agents = [
  ["triage_incident", "Triage"],
  ["knowledge_graph", "Knowledge Graph"],
  ["threat_intelligence", "Threat Intelligence"],
  ["rag", "RAG"],
  ["investigate", "Investigation"],
  ["respond", "Response"],
];
const stepNames = new Map(
  [
    ...agents,
    ["timeline", "Chronologie"],
    ["read_entities", "Entités partagées"],
  ].map(([k, v]) => [k, v] as const),
);
const priority = { low: "basse", medium: "moyenne", high: "haute" };

function Plan({ soc, facts }: { soc: Soc; facts: Observation[] }) {
  const { response } = soc;
  return (
    <section className="inv-panel soc-plan">
      <h2>
        Plan de réponse <small>Validation humaine requise</small>
      </h2>
      <ul>
        {response.recommendations.map((item, i) => (
          <li key={i}>
            {item.text} <Citations facts={facts} ids={item.evidence_ids} />
          </li>
        ))}
      </ul>
      <p>
        {response.pending_actions.length} proposition(s) à la fin de l’analyse.
        Consultez le journal pour les décisions.
      </p>
      {[...response.pending_actions, ...response.refused_actions].map(
        (item, i) => (
          <div className="proposal" key={i}>
            <strong>
              {actions[item.action] || item.action} ·{" "}
              {Object.values(item.parameters).join(", ")}
            </strong>
            <small>
              {i < response.pending_actions.length
                ? "Proposée · #" +
                  response.pending_actions[i].request_id.slice(0, 8)
                : "Refusée"}
            </small>
            <p>
              {item.reason} <Citations facts={facts} ids={item.evidence_ids} />
            </p>
          </div>
        ),
      )}
    </section>
  );
}
const labels = {
  before: "Avant",
  after: "Après",
  overlap: "Chevauchement",
  unknown: "Intervalle inconnu",
};
const entities = { ip: "IP", user: "Compte", host: "Machine" };
const messages = {
  not_requested:
    "Qwen peut proposer une hypothèse à partir des faits sourcés de cette alerte.",
  no_evidence: "Aucune preuve disponible pour formuler une hypothèse.",
  refused:
    "Le contrôle A8 a refusé le format ou les citations de la réponse. Les faits restent disponibles.",
  timeout:
    "Qwen a dépassé le délai de génération. Les faits restent disponibles.",
  unavailable: "Qwen est indisponible ou sa réponse est incomplète.",
  accepted: "Les citations de cette hypothèse ne peuvent pas être vérifiées.",
};
const utc = new Intl.DateTimeFormat("fr-FR", {
  dateStyle: "medium",
  timeStyle: "medium",
  timeZone: "UTC",
});

function Citations({ ids, facts }: { ids: string[]; facts: Observation[] }) {
  return (
    <span className="citations">
      {Array.from(new Set(ids)).map((id) => {
        const index = facts.findIndex((f) => f.evidence_ids.includes(id));
        if (index < 0) return <span key={id}>Source absente</span>;
        return (
          <button
            key={id}
            title={id}
            aria-label={"Afficher la preuve " + (index + 1)}
            onClick={() => {
              const target = document.getElementById("proof-" + index);
              target?.focus({ preventScroll: true });
              target?.scrollIntoView({ block: "center" });
            }}
          >
            [{index + 1}]
          </button>
        );
      })}
    </span>
  );
}

function Timeline({ data }: { data: Result }) {
  const { timeline, correlations, facts } = data.report;
  const events = [
    ...timeline,
    ...correlations
      .filter((c) => !timeline.some((e) => e.alert_id === c.related_id))
      .map((c) => ({
        alert_id: c.related_id,
        observed_at: null,
        last_seen: null,
      })),
  ];
  return (
    <section className="inv-panel">
      <h2>
        Chronologie <small>{timeline.length} événements · UTC</small>
      </h2>
      <ol className="events">
        {events.map((event) => {
          const main = event.alert_id === data.alert.id;
          const link = correlations.find(
            (c) => c.related_id === event.alert_id,
          );
          return (
            <li key={event.alert_id} className={main ? "anchor" : ""}>
              <div className="stamp">
                {event.observed_at ? (
                  <time dateTime={event.observed_at}>
                    {utc.format(new Date(event.observed_at))}
                  </time>
                ) : (
                  "Date inconnue"
                )}
                <span>
                  {main ? "Alerte centrale" : link && labels[link.relation]}
                </span>
              </div>
              <div className="event-id">
                {main ? (
                  event.alert_id
                ) : (
                  <a href={"#investigation/" + event.alert_id}>
                    {event.alert_id} ↗
                  </a>
                )}
                {link && <Citations facts={facts} ids={link.evidence_ids} />}
              </div>
              {event.last_seen && event.last_seen !== event.observed_at && (
                <small>Fin · {utc.format(new Date(event.last_seen))}</small>
              )}
              {link && (
                <div className="entity-tags">
                  {link.links.map((item) => (
                    <span key={item.kind}>
                      {entities[item.kind]} {item.example_id}
                      {item.shared_count > 1 && " +" + (item.shared_count - 1)}
                    </span>
                  ))}
                </div>
              )}
            </li>
          );
        })}
      </ol>
      <p className="inv-note">
        {correlations.length
          ? "Les entités partagées indiquent une corrélation. Elles ne prouvent pas une compromission."
          : "Aucune alerte corrélée parmi les preuves retenues."}
      </p>
    </section>
  );
}

function Proofs({ data, facts }: { data: Result; facts: Observation[] }) {
  return (
    <section className="inv-panel proofs">
      <h2>
        Faits et preuves{" "}
        <small>
          {data.report.facts.length} faits{" "}
          {facts.length > data.report.facts.length &&
            "· " +
              (facts.length - data.report.facts.length) +
              " résultats supplémentaires"}
        </small>
      </h2>
      {facts.length === 0 && (
        <p className="inv-note">Aucun fait sourcé pour cette alerte.</p>
      )}
      {facts.map((fact, i) => (
        <article key={i} id={"proof-" + i} tabIndex={-1}>
          <b>[{i + 1}]</b>
          <div>
            <div className="sources">
              {fact.evidence_ids.map((id) => {
                const url = sourceUrl(data.source_urls[id]);
                return url ? (
                  <a
                    href={url}
                    key={id}
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    {id} ↗
                  </a>
                ) : (
                  <code key={id}>{id}</code>
                );
              })}
            </div>
            {i >= data.report.facts.length && (
              <small>
                Recherche uniquement · hors du contexte de l’hypothèse
              </small>
            )}
            <p>{fact.text}</p>
          </div>
        </article>
      ))}
      {data.unknown_indicators.length > 0 && (
        <p className="inv-note">
          Indicateurs non documentés · {data.unknown_indicators.join(", ")}
        </p>
      )}
    </section>
  );
}

export default function Investigation({ id }: { id: string }) {
  const [search, setSearch] = useState<SearchMode>("graph");
  const [data, setData] = useState<Result>();
  const [busy, setBusy] = useState<Mode | null>("facts");
  const [error, setError] = useState("");
  const current = useRef<AbortController | null>(null);
  async function run(mode: Mode) {
    current.current?.abort();
    const controller = new AbortController();
    current.current = controller;
    setBusy(mode);
    setError("");
    try {
      const result = await investigate(id, mode, controller.signal, search);
      if (!controller.signal.aborted) setData(result);
    } catch (err) {
      if (!controller.signal.aborted)
        setError(err instanceof Error ? err.message : "Erreur de lecture.");
    } finally {
      if (!controller.signal.aborted) setBusy(null);
    }
  }
  useEffect(() => {
    void run("facts");
    return () => current.current?.abort();
  }, [id]);
  const hypothesis = data && citedHypothesis(data);
  const hypothesisFailed = data && ["unavailable", "timeout", "refused"].includes(data.hypothesis_status);
  const soc = data?.soc;
  const evidence = data ? displayEvidence(data) : [];
  return (
    <section className="graph-page investigation">
      <div className="graph-header">
        <h1>Investigation</h1>
        <div className="controls">
          <Picker id={id} pageName="investigation" />
          <a className="graph-link" href={"#graphe/" + id}>
            <Icon name="network" />
            Voir le graphe
          </a>
        </div>
      </div>
      {!data &&
        (busy ? (
          <div className="message" role="status">
            Collecte des preuves et des événements…
          </div>
        ) : (
          <div className="message" role="alert">
            {error}
            <button onClick={() => run("facts")}>Réessayer</button>
          </div>
        ))}
      {data && (
        <>
          <div className="case-meta">
            <span>
              Incident <b>{data.alert.incident_id}</b>
            </span>
            <span>
              Organisation <b>{data.alert.org_id}</b>
            </span>
            <span>
              Corrélations <b>{data.report.correlations.length}</b>
            </span>
            {data.alert.technique_ids.map((t) => (
              <code key={t}>{t}</code>
            ))}
          </div>
          <div className="soc-launch generate">
            <div>
              <strong>Analyse SOC · six agents</strong>
              <p role="status">
                {busy === "soc"
                  ? "Analyse en cours… Les deux appels à Qwen peuvent prendre jusqu’à 5 min chacun. Le dernier résultat reste visible."
                  : {
                      graph:
                        "Relations entre alertes, entités et techniques dans Neo4j.",
                      hybrid:
                        "Fusion des résultats de Neo4j et des documents classés par ChromaDB et BM25.",
                      vector:
                        "Recherche documentaire dans MITRE, NIST et CISA avec ChromaDB et BM25.",
                      no_rag:
                        "L’agent RAG ne recherche rien. Knowledge Graph et Threat Intelligence restent actifs.",
                    }[search]}
              </p>
              {soc && search !== soc.requested_rag && !busy && (
                <small>
                  Relancez pour appliquer ce choix. Le résultat précédent reste
                  affiché.
                </small>
              )}
            </div>
            <label className="rag-select">
              Mode de recherche
              <select
                value={search}
                disabled={!!busy}
                onChange={(e) => setSearch(e.target.value as SearchMode)}
              >
                {Object.entries(searchModes).map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
            <button disabled={!!busy} onClick={() => run("soc")}>
              {busy === "soc"
                ? "Analyse en cours…"
                : soc
                  ? "Relancer les six agents"
                  : "Lancer les six agents"}
            </button>
          </div>
          <ol
            className={soc ? "steps six" : "steps"}
            aria-label="Étapes du dernier parcours reçu"
          >
            {(soc ? agents : steps).map(([key, name]) => {
              const done = data.completed_steps.includes(key);
              const limited =
                key === "triage_incident" &&
                (soc?.triage.model_error ||
                  soc?.triage.status === "summary_refused");
              return (
                <li key={key} className={done && !limited ? "done" : ""}>
                  <span aria-hidden="true">{done && !limited ? "✓" : "!"}</span>
                  {name}
                  <small>
                    {limited ? "Avis limité" : done ? "Terminée" : "Incomplète"}
                  </small>
                </li>
              );
            })}
          </ol>
          {soc && (
            <>
              {Object.keys(soc.failures).length > 0 && (
                <p role="alert" className="soc-warning">
                  Analyse partielle ·{" "}
                  {Object.entries(soc.failures)
                    .map(
                      ([k, v]) =>
                        (stepNames.get(k) || k) +
                        " (" +
                        (v === "timeout"
                          ? "délai dépassé"
                          : v === "refused"
                            ? "refus A8"
                            : "échec") +
                        ")",
                    )
                    .join(", ")}
                </p>
              )}
              <section className="inv-panel soc-summary">
                <h2>
                  Triage <small>Priorité {priority[soc.triage.priority]}</small>
                </h2>
                <p>
                  <strong>{soc.triage.grade || "À classer"}</strong> ·{" "}
                  {soc.triage.reason}
                </p>
                <div className="rag-results">
                  <strong>
                    Dernière recherche · {searchModes[soc.requested_rag]}
                  </strong>
                  {soc.document_query && (
                    <p>
                      Requête documentaire · <code>{soc.document_query}</code>
                    </p>
                  )}
                  {!soc.rag_mode ? (
                    <p role="alert">
                      Recherche incomplète.{" "}
                      {["vector", "hybrid"].includes(soc.requested_rag)
                        ? "Vérifiez ChromaDB, BGE et les index locaux."
                        : "Vérifiez les sources locales."}{" "}
                      Aucun autre mode n’a été substitué.
                    </p>
                  ) : soc.rag_mode === "no_rag" ? (
                    <p>Recherche RAG désactivée pour ce parcours.</p>
                  ) : !soc.rag_evidence.length ? (
                    <p>Aucun résultat pour cette recherche.</p>
                  ) : (
                    <>
                      <p>
                        Par ordre de pertinence · Au maximum deux passages
                        documentaires servent à l’investigation.
                      </p>
                      <ol>
                        {soc.rag_evidence.map((item) => (
                          <li key={item.source_id}>
                            <span>
                              {item.kind === "vector" ? "Document" : "Graphe"}
                            </span>
                            <Citations
                              ids={[item.source_id]}
                              facts={evidence}
                            />
                            {item.content.split("\n")[0]}
                          </li>
                        ))}
                      </ol>
                    </>
                  )}
                </div>
              </section>
            </>
          )}
          <div className="inv-columns">
            <Timeline data={data} />
            <div className="findings">
              <section className="inv-panel hypothesis">
                <h2>
                  <Icon name="shield" /> Hypothèse IA{" "}
                  <small>Qwen 2.5 · 3B</small>
                </h2>
                <div aria-live="polite">
                  {busy === "qwen" ? (
                    <p role="status">
                      Génération en cours… Jusqu’à 5 minutes sur CPU. Les faits
                      restent consultables.
                    </p>
                  ) : error ? (
                    <p role="alert">
                      {error} Le dernier relevé des faits reste affiché.
                    </p>
                  ) : hypothesis ? (
                    <>
                      <p>
                        {hypothesis.text}{" "}
                        <Citations
                          facts={data.report.facts}
                          ids={hypothesis.evidence_ids}
                        />
                      </p>
                      <p className="inv-note">
                        Format et citations acceptés par A8. Interprétation à
                        vérifier par un analyste.
                      </p>
                    </>
                  ) : (
                    <p role={hypothesisFailed ? "alert" : undefined}>{messages[data.hypothesis_status]}</p>
                  )}
                </div>
                <div className="generate">
                  {!soc && (
                    <button
                      disabled={!!busy || !data.report.facts.length}
                      onClick={() => run("qwen")}
                    >
                      {busy === "qwen"
                        ? "Génération…"
                        : error || hypothesisFailed
                          ? "Réessayer avec Qwen"
                          : hypothesis
                            ? "Régénérer l’hypothèse"
                            : "Générer une hypothèse"}
                    </button>
                  )}
                  {data.prompt_version && !busy && !error && (
                    <code title={data.model || ""}>{data.prompt_version}</code>
                  )}
                  {!data.report.facts.length && (
                    <small>Aucune preuve disponible</small>
                  )}
                </div>
              </section>
              {soc && <Plan soc={soc} facts={evidence} />}
              <ReviewPanel id={id} soc={soc} busy={!!busy} />
              <Proofs data={data} facts={evidence} />
            </div>
          </div>
        </>
      )}
    </section>
  );
}
