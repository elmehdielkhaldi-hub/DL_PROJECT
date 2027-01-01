import { useEffect, useState } from "react";
import { alertHref, isGuideAlert } from "./alertNavigation";
import { sourceUrl } from "./investigation";
import { describeEvidence, evidenceExcerpt, type Evidence } from "./triageEvidence";
import "./triage.css";

type Model = "none" | "simulated" | "local";
export const modes = {
  graph: "Graph RAG",
  vector: "Vector RAG",
  hybrid: "Hybrid RAG",
  no_rag: "Sans RAG",
};
type Mode = keyof typeof modes;
type Grade = "TruePositive" | "BenignPositive" | "FalsePositive";
type Alert = { id: string; title: string; source: string; observed_at: string };
type Queue = { model: Model; alerts: Alert[] };
type Action = {
  request_id: string;
  action: string;
  parameters: Record<string, string>;
  reason: string;
  evidence_ids: string[];
  status: "pending" | "approved" | "simulated" | "rejected" | "cancelled";
  analyst: string | null;
};
type Run = {
  alert: Alert;
  model: Model;
  requested_rag: Mode;
  rag_mode: Mode | null;
  rag_sources: string[];
  duration_ms: number;
  triage: {
    grade: Grade | null;
    model_grade: Grade | null;
    rule_grade: Grade | null;
    priority: "low" | "medium" | "high";
    reason: string;
  };
  assessment: { summary: string; recommendation: string };
  evidence: Evidence[];
  recommendations: { text: string; evidence_ids: string[] }[];
  actions: Action[];
  failures: { step: string; reason: string }[];
};
type Audit = {
  lines: number;
  entries: { at: string; event: string; actor: string; result: string | null }[];
};

export const grades: Record<Grade, string> = {
  TruePositive: "Attaque réelle",
  BenignPositive: "Activité réelle mais légitime",
  FalsePositive: "Fausse alerte",
};
export const priorities = { low: "Faible", medium: "Moyenne", high: "Haute" };
const actions: Record<string, string> = {
  open_ticket: "Ouvrir un ticket",
  disable_account: "Désactiver le compte",
  isolate_host: "Isoler le poste",
  block_ip: "Bloquer l’adresse IP",
};
const steps: Record<string, string> = {
  knowledge_graph: "graphe de connaissances",
  threat_intelligence: "renseignement sur les menaces",
  rag: "recherche de preuves",
  timeline: "chronologie",
  investigate: "investigation",
  read_entities: "entités partagées",
};
export const events: Record<string, string> = {
  action_proposed: "Action proposée",
  action_refused: "Action refusée par le contrôle",
  action_approved: "Action approuvée",
  action_rejected: "Action rejetée",
  execution_requested: "Exécution demandée",
  action_executed: "Exécution simulée",
};
const models: Record<Model, string> = {
  none: "Aucun modèle n’est branché : le triage utilise seulement la règle du détecteur.",
  simulated: "Avis du modèle simulé pour la démonstration : il répond toujours « attaque réelle ».",
  local: "Avis donné par le modèle local.",
};

async function call<T>(path: string, body?: object, signal?: AbortSignal): Promise<T> {
  const response = await fetch(`/api/triage/${path}`, {
    signal,
    ...(body && {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  });
  if (response.ok) return response.json();
  const detail = (await response.json().catch(() => null))?.detail;
  throw new Error(typeof detail === "string" ? detail : "Demande refusée. Vérifiez le nom saisi.");
}

const message = (error: unknown) =>
  error instanceof TypeError ? "L’API locale est indisponible." : (error as Error).message;

const grade = (value: Grade | null) => (value ? grades[value] : "Pas d’avis");

function Sources({ ids }: { ids: string[] }) {
  return ids.length > 0 && (
    <span className="sources">Sources : {ids.map((id, index) => (
      <span key={id}>{index > 0 && ", "}<a href={`#source-${id}`} onClick={(event) => {
        // The hash selects the page, so the link scrolls without changing it.
        event.preventDefault();
        const target = document.getElementById(`source-${id}`);
        target?.closest("details")?.setAttribute("open", "");
        target?.querySelector("details")?.setAttribute("open", "");
        target?.scrollIntoView({ block: "center" });
      }}>{id}</a></span>
    ))}</span>
  );
}

function Report({ run, audit, busy, onDecide, onRestart }: {
  run: Run;
  audit: Audit | null;
  busy: boolean;
  onDecide: (action: Action, decision: "approve" | "reject", analyst: string) => void;
  onRestart: () => void;
}) {
  const [analyst, setAnalyst] = useState("");
  const { triage } = run;
  const pending = run.actions.some((item) => item.status === "pending");
  const undecided = run.actions.every((item) => ["pending", "cancelled"].includes(item.status));
  const ready = !busy && analyst.trim() !== "";

  return (
    <>
      <h3>{run.alert.title}</h3>
      <p>
        {run.rag_mode ? modes[run.rag_mode] : `${modes[run.requested_rag]} indisponible`}
        {" · "}{(run.duration_ms / 1000).toLocaleString("fr")} s
      </p>
      <p className="muted">{run.alert.id}, observée le {new Date(run.alert.observed_at).toLocaleString("fr")}</p>
      {run.alert.source === "GUIDE" && isGuideAlert(run.alert.id) && (
        <div className="report-links" aria-label="Explorer cette alerte">
          <a href={alertHref("graphe", run.alert.id)}>Voir le graphe</a>
          <a href={alertHref("investigation", run.alert.id)}>Ouvrir l’investigation</a>
        </div>
      )}
      {run.failures.length > 0 && (
        <div className="notice" role="status">
          <p>
            Analyse incomplète. Étapes en échec : {
              [...new Set(run.failures.map((item) => steps[item.step] ?? item.step))].join(", ")
            }. Les autres résultats restent valables.
          </p>
        </div>
      )}
      {undecided && (
        <button disabled={busy} onClick={onRestart}>
          {pending ? "Annuler les propositions en attente et relancer" : "Relancer l’analyse"}
        </button>
      )}
      <dl className="facts">
        <div><dt>Classe proposée</dt><dd>{grade(triage.grade)}</dd></div>
        <div><dt>Priorité</dt><dd className={`priority-${triage.priority}`}>{priorities[triage.priority]}</dd></div>
        <div><dt>Règle du détecteur</dt><dd>{grade(triage.rule_grade)}</dd></div>
        <div>
          <dt>{run.model === "simulated" ? "Modèle (simulé)" : "Modèle"}</dt>
          <dd>{grade(triage.model_grade)}</dd>
        </div>
      </dl>
      <p className={triage.model_grade && triage.rule_grade && triage.model_grade !== triage.rule_grade
        ? "notice" : undefined}>{triage.reason}</p>

      <h4>Synthèse des preuves RAG</h4>
      {run.rag_mode === "no_rag" && <p>Recherche RAG désactivée pour cette analyse.</p>}
      {run.rag_mode && run.rag_mode !== "no_rag" && run.rag_sources.length === 0 && (
        <p>Aucune preuve retrouvée pour cette alerte.</p>
      )}
      <ul className="evidence-list">
        {run.rag_sources.map((id) => {
          const item = run.evidence.find((source) => source.source_id === id);
          if (!item) return null;
          const source = describeEvidence(item);
          return (
            <li key={id}>
              <strong>{source.title}</strong>
              <p>« {evidenceExcerpt(source.text, run.alert.title)} »</p>
              <Sources ids={[id]} />
            </li>
          );
        })}
      </ul>

      <h4>Actions à valider</h4>
      {run.actions.length === 0 && <p>Aucune action proposée.</p>}
      {pending && (
        <label className="analyst">
          Votre nom, écrit dans le journal
          <input value={analyst} maxLength={64} autoComplete="name"
            onChange={(event) => setAnalyst(event.target.value)} />
        </label>
      )}
      <ul className="actions">
        {run.actions.map((item) => (
          <li key={item.request_id}>
            <div>
              <strong>{actions[item.action] ?? item.action}</strong>{" "}
              <code>{Object.values(item.parameters).join(", ")}</code>
              <p>
                {/* The policy writes this priority in English. */}
                {item.action === "open_ticket"
                  ? `Priorité ${priorities[triage.priority].toLowerCase()}.`
                  : item.reason}{" "}
                <Sources ids={item.evidence_ids} />
              </p>
              <p className={`status-${item.status}`}>
                {item.status === "pending" && "En attente de votre décision"}
                {item.status === "approved" && `Approuvée par ${item.analyst}. Le journal est indisponible : l’exécution simulée n’est pas terminée.`}
                {item.status === "cancelled" && "Annulée par une relance de l’analyse"}
                {item.status === "simulated" && `Approuvée par ${item.analyst}, exécution simulée`}
                {item.status === "rejected" && `Rejetée par ${item.analyst}`}
              </p>
            </div>
            {item.status === "pending" && (
              <div className="buttons">
                <button disabled={!ready} onClick={() => onDecide(item, "approve", analyst)}>Approuver</button>
                <button className="secondary" disabled={!ready}
                  onClick={() => onDecide(item, "reject", analyst)}>Rejeter</button>
              </div>
            )}
            {item.status === "approved" && (
              <div className="buttons">
                <button disabled={busy}
                  onClick={() => onDecide(item, "approve", item.analyst ?? "")}>Terminer l’exécution</button>
              </div>
            )}
          </li>
        ))}
      </ul>

      <h4>Recommandations</h4>
      <ul>
        {run.recommendations.map((item) => (
          <li key={item.text}>{item.text} <Sources ids={item.evidence_ids} /></li>
        ))}
      </ul>

      <details>
        <summary>Preuves ({run.evidence.length})</summary>
        <ul className="evidence-list">
          {run.evidence.map((item) => {
            const source = describeEvidence(item);
            const url = sourceUrl(source.address ?? undefined);
            return (
              <li key={item.source_id} id={`source-${item.source_id}`}>
                <details>
                  <summary>{item.kind === "vector" && "Document · "}{source.title}</summary>
                  <code>{item.source_id}</code>
                  <p className="content">{source.text}</p>
                  {url
                    ? <a href={url} target="_blank" rel="noreferrer">Ouvrir la source</a>
                    : source.citation && <p>{source.citation}</p>}
                </details>
              </li>
            );
          })}
        </ul>
      </details>
      {audit && (
        <details>
          <summary>Journal de cette alerte ({audit.entries.length})</summary>
          <p className="muted">Journal complet vérifié : {audit.lines} lignes, aucune modification détectée.</p>
          <ol>
            {audit.entries.map((item, index) => (
              <li key={index}>
                {new Date(item.at).toLocaleTimeString("fr")} : {events[item.event] ?? item.event} ({item.actor})
              </li>
            ))}
          </ol>
        </details>
      )}
    </>
  );
}

export function TriagePage({ alertId }: { alertId?: string }) {
  const [mode, setMode] = useState<Mode>("graph");
  const [queue, setQueue] = useState<Queue | null>(null);
  const [selected, setSelected] = useState<string | null>(alertId ?? null);
  const [runs, setRuns] = useState<Record<string, Run>>({});
  const [audits, setAudits] = useState<Record<string, Audit>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [loadAttempt, setLoadAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    async function restore() {
      setError(null);
      setBusy(true);
      try {
        const available = await call<Queue>("queue", undefined, signal);
        setQueue(available);
        if (!alertId || !available.alerts.some((item) => item.id === alertId)) return;

        // Opening a link only reads a previous run. An explicit click starts analysis.
        const existing = await call<Run | null>(
          `runs/${encodeURIComponent(alertId)}`, undefined, signal,
        );
        if (!existing) return;
        setRuns({ [alertId]: existing });
        setMode(existing.requested_rag);
        const audit = await call<Audit>(
          `audit?alert_id=${encodeURIComponent(alertId)}`, undefined, signal,
        );
        setAudits({ [alertId]: audit });
      } catch (cause) {
        if (!signal.aborted) setError(message(cause));
      } finally {
        if (!signal.aborted) setBusy(false);
      }
    }
    void restore();
    return () => controller.abort();
  }, [alertId, loadAttempt]);

  async function update(id: string, request: () => Promise<Run>) {
    setBusy(true);
    setError(null);
    try {
      const run = await request();
      setRuns((known) => ({ ...known, [id]: run }));
      const audit = await call<Audit>(`audit?alert_id=${encodeURIComponent(id)}`);
      setAudits((known) => ({ ...known, [id]: audit }));
    } catch (cause) {
      setError(message(cause));
    } finally {
      setBusy(false);
    }
  }

  function open(id: string, restart = false) {
    setSelected(id);
    const currentHash = location.hash;
    void update(id, async () => {
      const result = await call<Run>("runs", { alert_id: id, restart, rag_mode: mode });
      if (location.hash === currentHash && alertId !== id) {
        location.hash = alertHref("triage", id);
      }
      return result;
    });
  }

  const run = selected ? runs[selected] : undefined;
  return (
    <section className="triage-page" aria-labelledby="triage-title">
      <h2 id="triage-title">Triage et approbation</h2>
      <p>Les agents analysent l’alerte et proposent des actions. Rien n’est exécuté sans votre accord, et l’exécution est toujours simulée.</p>
      {queue && <p className="notice">{models[queue.model]}</p>}
      <label className="analyst">
        Recherche pour la prochaine analyse
        <select disabled={busy} value={mode} onChange={(event) => setMode(event.target.value as Mode)}>
          {Object.entries(modes).map(([value, label]) => (
            <option key={value} value={value}>{label}</option>
          ))}
        </select>
      </label>
      {run && run.requested_rag !== mode && (
        <p role="status">Résultat existant en mode {modes[run.requested_rag]}. Le choix s’applique aux nouvelles analyses.</p>
      )}
      {error && (
        <div className="notice error" role="alert">
          <p>{error}</p>
          {(!queue || (alertId && !run)) && (
            <button disabled={busy} onClick={() => setLoadAttempt((attempt) => attempt + 1)}>
              Réessayer
            </button>
          )}
        </div>
      )}
      {!queue && !error && <p role="status">Chargement des alertes…</p>}
      {queue && (
        <div className="triage">
          <ul className="queue" aria-label="Alertes à trier">
            {queue.alerts.map((alert) => (
              <li key={alert.id}>
                <button className="alert" aria-pressed={alert.id === selected}
                  disabled={busy} onClick={() => open(alert.id)}>
                  <strong>{alert.title}</strong>
                  <span>{alert.source === "GUIDE" ? alert.id : "Exemple synthétique"}</span>
                </button>
              </li>
            ))}
          </ul>
          <div className="report" aria-live="polite">
            {!selected && <p>Choisissez une alerte pour lancer l’analyse.</p>}
            {selected && !run && busy && <p>Chargement du triage…</p>}
            {selected && !run && !busy && !error && (
              queue.alerts.some((item) => item.id === selected) ? (
                <>
                  <p>Aucune analyse enregistrée pour {selected}.</p>
                  <button onClick={() => open(selected)}>Lancer l’analyse</button>
                </>
              ) : (
                <p role="status">L’alerte {selected} ne figure pas dans la file de triage.</p>
              )
            )}
            {selected && run && (
              <Report key={selected} run={run} audit={audits[selected] ?? null} busy={busy}
                onDecide={(item, decision, analyst) => void update(selected, () =>
                  call<Run>(`actions/${item.request_id}`, { decision, analyst }))}
                onRestart={() => open(selected, true)} />
            )}
          </div>
        </div>
      )}
    </section>
  );
}
