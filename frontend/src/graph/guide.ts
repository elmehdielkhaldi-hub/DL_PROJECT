import { useEffect, useState } from "react";

export const kinds = {
  Alert: ["Alerte", "#ff807a"],
  Incident: ["Incident", "#ffc465"],
  User: ["Compte", "#5cc2ff"],
  IP: ["IP", "#4ce2d4"],
  Host: ["Machine", "#91e56e"],
  Technique: ["Technique", "#b49aff"],
  Tactic: ["Tactique", "#f08cd4"],
  Mitigation: ["Protection", "#56dc9e"],
} as const;
export type Kind = keyof typeof kinds;
export type Vertex = { id: string; kind: Kind; label: string };
export type Edge = { source: string; target: string; kind: string };
export type Network = {
  root: string;
  nodes: Vertex[];
  edges: Edge[];
  truncated: boolean;
};
export type GuideAlert = {
  id: string;
  incident_id: string;
  org_id: string;
  first_seen: string;
  last_seen: string;
  technique_ids: string[];
};

export const alerts = (prefix: string, offset = 0, limit = 10) =>
  "/api/guide/alerts?" +
  new URLSearchParams({ prefix, offset: String(offset), limit: String(limit) });
export const network = (id: string, limit: number) =>
  "/api/guide/alerts/" + encodeURIComponent(id) + "/graph?max_nodes=" + limit;

type Result<T> = { url: string; data?: T; error?: string };
export function useGuide<T>(url: string, debounce = 0) {
  const [result, set] = useState<Result<T>>({ url: "" });
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (!url) return;
    const controller = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const response = await fetch(url, { signal: controller.signal });
        if (!response.ok) {
          set({
            url,
            error:
              response.status === 404
                ? "Alerte GUIDE introuvable."
                : response.status === 422
                  ? "Identifiant ou limite invalide."
                  : "Graphe GUIDE indisponible.",
          });
          return;
        }
        const data: T = await response.json();
        if (!controller.signal.aborted) set({ url, data });
      } catch {
        if (!controller.signal.aborted)
          set({ url, error: "Connexion à l’API impossible." });
      }
    }, debounce);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [url, debounce, attempt]);
  return {
    ...(url === result.url ? result : {}),
    retry: () => {
      set({ url: "" });
      setAttempt((i) => i + 1);
    },
  };
}
