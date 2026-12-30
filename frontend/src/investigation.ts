import type { GuideAlert } from "./graph/guide";

export type Mode = "facts" | "qwen" | "soc";
export const searchModes = {
  graph: "Graph RAG",
  hybrid: "Hybrid RAG",
  vector: "Vector RAG",
  no_rag: "Sans RAG",
} as const;
export type SearchMode = keyof typeof searchModes;
type Proposal = {
  action: string;
  parameters: Record<string, string>;
  reason: string;
  evidence_ids: string[];
};
export type Soc = {
  triage: {
    priority: "high" | "medium" | "low";
    grade: string | null;
    rule_grade: string | null;
    model_grade: string | null;
    reason: string;
    status: string;
    model_error: string | null;
  };
  requested_rag: SearchMode;
  document_query: string | null;
  rag_mode: SearchMode | null;
  rag_evidence: {
    source_id: string;
    content: string;
    kind: "graph" | "vector";
  }[];
  rag_sources: string[];
  failures: Record<string, string>;
  recommendation: string;
  response: {
    recommendations: Observation[];
    pending_actions: (Proposal & { request_id: string })[];
    refused_actions: Proposal[];
  };
};
export type Observation = { text: string; evidence_ids: string[] };
export type Event = {
  alert_id: string;
  observed_at: string;
  last_seen: string | null;
};
export type Correlation = {
  related_id: string;
  evidence_ids: string[];
  relation: "before" | "after" | "overlap" | "unknown";
  links: {
    kind: "user" | "ip" | "host";
    shared_count: number;
    example_id: string;
  }[];
};
export type Result = {
  soc?: Soc | null;
  alert: GuideAlert;
  mode: Mode;
  completed_steps: string[];
  report: {
    timeline: Event[];
    correlations: Correlation[];
    facts: Observation[];
    hypotheses: Observation[];
  };
  unknown_indicators: string[];
  source_urls: Record<string, string>;
  hypothesis_status:
    | "not_requested"
    | "no_evidence"
    | "accepted"
    | "refused"
    | "timeout"
    | "unavailable";
  model: string | null;
  prompt_version: string | null;
};

const errors: Record<number, string> = {
  404: "Alerte GUIDE introuvable. Sélectionnez une autre alerte.",
  422: "Identifiant GUIDE invalide.",
  429: "Qwen traite déjà une demande. Réessayez dans un instant.",
  503: "Les sources sont indisponibles ou incohérentes.",
  504: "Le délai de lecture des sources est dépassé.",
};

export async function investigate(
  id: string,
  mode: Mode,
  signal: AbortSignal,
  search: SearchMode = "graph",
): Promise<Result> {
  if (!/^[0-9]+-[0-9]+:[0-9]+$/.test(id) || id.length > 64)
    throw new Error(errors[422]);
  const url =
    "/api/guide/alerts/" +
    encodeURIComponent(id) +
    "/investigation?mode=" +
    mode +
    (mode === "soc" ? "&rag_mode=" + search : "");
  const response = await fetch(url, {
    method: "POST",
    signal,
    cache: "no-store",
  }).catch(() => {
    throw new Error("Connexion à l’API impossible.");
  });
  if (!response.ok)
    throw new Error(errors[response.status] || "Investigation indisponible.");
  const data: Result = await response.json().catch(() => null);
  if (
    data?.alert?.id !== id ||
    data.mode !== mode ||
    !Array.isArray(data.report?.facts) ||
    !Array.isArray(data.report.timeline) ||
    !Array.isArray(data.report.correlations) ||
    !Array.isArray(data.report.hypotheses) ||
    !Array.isArray(data.completed_steps) ||
    !Array.isArray(data.unknown_indicators) ||
    !data.source_urls ||
    (mode === "soc" &&
      (!data.soc?.triage ||
        !data.soc.failures ||
        data.soc.requested_rag !== search ||
        data.soc.rag_mode !== (data.soc.failures.rag ? null : search) ||
        !Array.isArray(data.soc.rag_evidence) ||
        !Array.isArray(data.soc.rag_sources) ||
        data.soc.rag_evidence.length !== data.soc.rag_sources.length ||
        data.soc.rag_evidence.some(
          (item, i) =>
            !item?.source_id ||
            typeof item.content !== "string" ||
            item.source_id !== data.soc?.rag_sources[i],
        ) ||
        !Array.isArray(data.soc.response?.pending_actions) ||
        !Array.isArray(data.soc.response.refused_actions) ||
        !Array.isArray(data.soc.response.recommendations)))
  )
    throw new Error("Réponse d’investigation invalide.");
  return data;
}

// Response can cite more passages than the Investigation prompt contains.
// Never use the extra passages to validate an AI hypothesis.
export function displayEvidence(data: Result): Observation[] {
  const seen = new Set(data.report.facts.flatMap((item) => item.evidence_ids));
  const extras = (data.soc?.rag_evidence ?? [])
    .filter((item) => !seen.has(item.source_id))
    .map((item) => ({ text: item.content, evidence_ids: [item.source_id] }));
  return [...data.report.facts, ...extras];
}

export function citedHypothesis(data: Result) {
  if (
    data.mode === "facts" ||
    data.hypothesis_status !== "accepted" ||
    data.soc?.failures.investigate
  )
    return;
  const hypothesis = data.report.hypotheses[0];
  const ids = new Set(data.report.facts.flatMap((f) => f.evidence_ids));
  if (
    hypothesis?.evidence_ids.length &&
    hypothesis.evidence_ids.every((id) => ids.has(id))
  )
    return hypothesis;
}

export function sourceUrl(url?: string) {
  if (!url) return;
  try {
    const link = new URL(url);
    if (
      link.protocol === "https:" &&
      !link.username &&
      !link.password &&
      ["attack.mitre.org", "www.cisa.gov", "nvlpubs.nist.gov"].includes(
        link.hostname,
      )
    )
      return link.href;
  } catch {
    return;
  }
}
