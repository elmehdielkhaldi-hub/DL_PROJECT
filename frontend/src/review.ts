export const actions: Record<string, string> = {
  open_ticket: "Ouvrir un ticket",
  disable_account: "Désactiver le compte",
  block_ip: "Bloquer l’IP",
  isolate_host: "Isoler la machine",
};
export type Choice = "approve" | "reject";
export type Entry = {
  at: string;
  actor: string;
  action: string | null;
  target: string | null;
  pending: boolean;
  event:
    | "action_proposed"
    | "action_rejected"
    | "action_approved"
    | "action_refused";
  request_id: string | null;
};
export type Decision = { id: string; choice: Choice; key: string };
export async function journal(
  alert: string,
  signal: AbortSignal,
  decision?: Decision,
): Promise<Entry[]> {
  const base = "/api/guide/alerts/" + encodeURIComponent(alert);
  const url = decision
    ? base + "/actions/" + encodeURIComponent(decision.id) + "/decision"
    : base + "/audit";
  const response = await fetch(url, {
    cache: "no-store",
    signal,
    redirect: "error",
    ...(decision
      ? {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Authorization: "Bearer " + decision.key.trim(),
          },
          body: JSON.stringify({ decision: decision.choice }),
        }
      : {}),
  }).catch(() => {
    throw new Error(
      "Connexion interrompue. Actualisez le journal pour vérifier la décision.",
    );
  });
  if (response.status === 403) throw new Error("Clé analyste incorrecte.");
  if (response.status === 409)
    throw new Error("Demande expirée ou déjà traitée. Actualisez le journal.");
  if (!response.ok)
    throw new Error(
      "Journal ou validation indisponible. Vérifiez le service avant de poursuivre.",
    );
  const data = await response.json().catch(() => null);
  if (data?.alert_id !== alert || !Array.isArray(data.events))
    throw new Error("Journal incohérent.");
  return data.events;
}
