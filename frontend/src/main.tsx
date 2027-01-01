import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import Graph from "./pages/Graph";
import Investigation from "./pages/Investigation";
import { TriagePage } from "./triage";
import { Icon } from "./graph/Icon";
import { alertHref, DEFAULT_GRAPH_ALERT, DEFAULT_INVESTIGATION_ALERT } from "./alertNavigation";
import "./style.css";

type Alert = {
  id: string;
  title: string;
  asset: string;
  severity: "low" | "medium" | "high" | "critical";
  observed_at: string;
};

type LoadState =
  | { status: "loading" | "error" }
  | { status: "ready"; alerts: Alert[] };

const severityLabels = {
  low: "Faible",
  medium: "Moyenne",
  high: "Élevée",
  critical: "Critique",
};

function DemoAlerts() {
  const [state, setState] = useState<LoadState>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();

    async function load() {
      try {
        const response = await fetch("/api/alerts", {
          signal: controller.signal,
        });
        if (!response.ok) throw new Error("API indisponible");
        const alerts: Alert[] = await response.json();
        setState({ status: "ready", alerts });
      } catch {
        if (!controller.signal.aborted) setState({ status: "error" });
      }
    }

    void load();
    return () => controller.abort();
  }, [attempt]);

  return (
    <section id="alertes" aria-labelledby="alertes-title">
      <h2 id="alertes-title">Alertes de démonstration</h2>
      {state.status === "loading" && (
        <p role="status">Chargement des alertes…</p>
      )}
      {state.status === "error" && (
        <div role="alert">
          <p>L’API locale est indisponible.</p>
          <button
            onClick={() => {
              setState({ status: "loading" });
              setAttempt(attempt + 1);
            }}
          >
            Réessayer
          </button>
        </div>
      )}
      {state.status === "ready" &&
        (state.alerts.length === 0 ? (
          <p>
            Aucune alerte. Exécutez <code>make seed-demo</code> pour charger les
            exemples.
          </p>
        ) : (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Alerte</th>
                  <th>Poste</th>
                  <th>Gravité</th>
                  <th>Observée le</th>
                </tr>
              </thead>
              <tbody>
                {state.alerts.map((alert) => (
                  <tr key={alert.id}>
                    <th scope="row">{alert.title}</th>
                    <td>{alert.asset}</td>
                    <td>{severityLabels[alert.severity]}</td>
                    <td>
                      <time dateTime={alert.observed_at}>
                        {new Date(alert.observed_at).toLocaleString("fr")}
                      </time>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ))}
    </section>
  );
}

function App() {
  const [hash, setHash] = useState(location.hash);
  useEffect(() => {
    const update = () => setHash(location.hash);
    window.addEventListener("hashchange", update);
    return () => window.removeEventListener("hashchange", update);
  }, []);
  const [page, id] = hash.split("/");
  const graph = page === "#graphe";
  const investigating = page === "#investigation";
  const triage = page === "#triage";
  const activeId = graph ? id || DEFAULT_GRAPH_ALERT
    : investigating ? id || DEFAULT_INVESTIGATION_ALERT
      : triage ? id : undefined;
  return (
    <>
      <header className="topbar">
        <div className="brand">
          <Icon name="shield" size={28} />
          CyberSOC <span>AI</span>
        </div>
        <nav>
          <a
            href="#alertes"
            aria-current={
              !graph && !investigating && !triage ? "page" : undefined
            }
          >
            <Icon name="Alert" />
            Alertes
          </a>
          <a href={alertHref("triage", activeId)} aria-current={triage ? "page" : undefined}>
            <Icon name="shield" />
            Triage
          </a>
          <a
            href={alertHref("graphe", activeId)}
            aria-current={graph ? "page" : undefined}
          >
            <Icon name="network" />
            Graphe
          </a>
          <a
            href={alertHref("investigation", activeId)}
            aria-current={investigating ? "page" : undefined}
          >
            <Icon name="search" /> Investigation
          </a>
        </nav>
        <span className="environment">
          <Icon name="db" size={15} />
          {graph || investigating ? "GUIDE / train" : "Démonstration"}
        </span>
      </header>
      <main>
        {investigating ? (
          <Investigation key={activeId} id={activeId ?? DEFAULT_INVESTIGATION_ALERT} />
        ) : graph ? (
          <Graph hash={hash} />
        ) : triage ? (
          <TriagePage key={id} alertId={id} />
        ) : (
          <DemoAlerts />
        )}
      </main>
    </>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
