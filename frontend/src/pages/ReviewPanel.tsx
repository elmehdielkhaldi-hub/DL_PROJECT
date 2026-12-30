import { useEffect, useRef, useState } from "react";
import {
  actions,
  journal,
  type Choice,
  type Entry,
  type Decision,
} from "../review";
import type { Soc } from "../investigation";
import "./review.css";

const labels = {
  action_proposed: "Proposition",
  action_approved: "Approuvée",
  action_rejected: "Rejetée",
  action_refused: "Refus automatique",
};
const stamp = new Intl.DateTimeFormat("fr-FR", {
  dateStyle: "short",
  timeStyle: "medium",
  timeZone: "UTC",
});
const title = (item: Entry) =>
  item.action
    ? (actions[item.action] ?? item.action) + " · " + item.target
    : "Action";
type Selection = { item: Entry; choice: Choice };

export default function ReviewPanel({
  id,
  soc,
  busy,
}: {
  id: string;
  soc?: Soc | null;
  busy: boolean;
}) {
  const [events, setEvents] = useState<Entry[]>([]);
  const [selection, setSelection] = useState<Selection>();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const current = useRef<AbortController | null>(null);
  async function refresh(decision?: Decision) {
    current.current?.abort();
    const controller = new AbortController();
    current.current = controller;
    setLoading(true);
    setSelection(undefined);
    setError("");
    setNotice("");
    try {
      const entries = await journal(id, controller.signal, decision);
      if (controller.signal.aborted) return;
      setEvents(entries);
      if (decision)
        setNotice(
          decision.choice === "approve"
            ? "Approbation enregistrée. Aucune exécution."
            : "Rejet enregistré.",
        );
    } catch (e) {
      if (!controller.signal.aborted) {
        setEvents([]);
        setError(e instanceof Error ? e.message : "Journal indisponible.");
      }
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  }
  useEffect(() => {
    void refresh();
    return () => current.current?.abort();
  }, [id, soc]);
  useEffect(() => {
    if (busy) setSelection(undefined);
  }, [busy]);
  const pending = events.filter((item) => item.pending && item.request_id);
  const latest = new Set(
    soc?.response.pending_actions.map((p) => p.request_id),
  );
  const decisions = new Map(
    events
      .filter(
        (item) =>
          item.event === "action_approved" || item.event === "action_rejected",
      )
      .map((item) => [item.request_id, labels[item.event]]),
  );
  return (
    <section className="inv-panel review-panel">
      <h2>
        Validation humaine{" "}
        <button
          type="button"
          disabled={loading || busy}
          onClick={() => refresh()}
        >
          Actualiser
        </button>
      </h2>
      <div className="review-body">
        <p>Seule la décision est enregistrée. Aucune action n’est exécutée.</p>
        {loading ? (
          <p role="status">Vérification du journal…</p>
        ) : error ? (
          <p role="alert">{error}</p>
        ) : (
          <>
            {notice && (
              <p className="review-ok" role="status">
                {notice}
              </p>
            )}
            {!pending.length && (
              <p>Aucune demande en attente pour cette alerte.</p>
            )}
            {pending.map((item) => {
              const active = selection?.item === item;
              return (
                <article key={item.request_id}>
                  <strong>{title(item)}</strong>
                  <small>
                    {latest.has(item.request_id!)
                      ? "Analyse affichée"
                      : "Autre analyse de cette alerte"}{" "}
                    · {stamp.format(new Date(item.at))} UTC · #
                    {item.request_id!.slice(0, 8)}
                  </small>
                  {active ? (
                    <form
                      onSubmit={(e) => {
                        e.preventDefault();
                        const field = e.currentTarget.elements.namedItem(
                          "key",
                        ) as HTMLInputElement;
                        if (!busy && !loading && field.value.trim())
                          void refresh({
                            id: item.request_id!,
                            choice: selection.choice,
                            key: field.value,
                          });
                      }}
                    >
                      <p>
                        {selection.choice === "approve"
                          ? "Approuver"
                          : "Rejeter"}{" "}
                        cette demande pour l’alerte {id} ? Cette décision est
                        définitive.
                      </p>
                      <label>
                        Clé analyste locale
                        <input
                          type="password"
                          name="key"
                          autoComplete="off"
                          required
                          autoFocus
                        />
                      </label>
                      <div>
                        <button
                          type="button"
                          onClick={() => setSelection(undefined)}
                        >
                          Annuler
                        </button>
                        <button
                          className={selection.choice}
                          disabled={busy}
                          type="submit"
                        >
                          {selection.choice === "approve"
                            ? "Confirmer l’approbation"
                            : "Confirmer le rejet"}
                        </button>
                      </div>
                    </form>
                  ) : (
                    <div>
                      <button
                        className="approve"
                        disabled={busy}
                        onClick={() =>
                          setSelection({ item, choice: "approve" })
                        }
                      >
                        Approuver
                      </button>
                      <button
                        className="reject"
                        disabled={busy}
                        onClick={() => setSelection({ item, choice: "reject" })}
                      >
                        Rejeter
                      </button>
                    </div>
                  )}
                </article>
              );
            })}
            <details open>
              <summary>Journal d’audit · {events.length} événements</summary>
              <small>Chaîne vérifiée à la dernière lecture · UTC</small>
              {!events.length && <p>Aucun événement pour cette alerte.</p>}
              <ol>
                {events.map((item, i) => (
                  <li key={i}>
                    <b>{labels[item.event]}</b> · {title(item)}
                    <small>
                      {stamp.format(new Date(item.at))} · {item.actor}{" "}
                      {item.request_id && "· #" + item.request_id.slice(0, 8)}
                    </small>
                    {item.event === "action_proposed" &&
                      !item.pending &&
                      !decisions.has(item.request_id) && (
                        <small>Expirée après redémarrage · lecture seule</small>
                      )}
                  </li>
                ))}
              </ol>
            </details>
          </>
        )}
      </div>
    </section>
  );
}
