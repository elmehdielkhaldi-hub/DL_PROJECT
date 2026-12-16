import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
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

function App() {
  const [state, setState] = useState<LoadState>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();

    async function load() {
      try {
        const response = await fetch("/api/alerts", { signal: controller.signal });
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
    <main>
      <header>
        <h1>CyberSOC AI</h1>
        <a href="#alertes">Alertes</a>
      </header>
      <section id="alertes" aria-labelledby="alertes-title">
        <h2 id="alertes-title">Alertes de démonstration</h2>
        {state.status === "loading" && <p role="status">Chargement des alertes…</p>}
        {state.status === "error" && (
          <div role="alert">
            <p>L’API locale est indisponible.</p>
            <button onClick={() => {
              setState({ status: "loading" });
              setAttempt(attempt + 1);
            }}>Réessayer</button>
          </div>
        )}
        {state.status === "ready" && (state.alerts.length === 0 ? (
          <p>Aucune alerte. Exécutez <code>make seed-demo</code> pour charger les exemples.</p>
        ) : (
          <div className="table-scroll">
            <table>
              <thead><tr><th>Alerte</th><th>Poste</th><th>Gravité</th><th>Observée le</th></tr></thead>
              <tbody>
                {state.alerts.map((alert) => (
                  <tr key={alert.id}>
                    <th scope="row">{alert.title}</th>
                    <td>{alert.asset}</td>
                    <td>{severityLabels[alert.severity]}</td>
                    <td><time dateTime={alert.observed_at}>{new Date(alert.observed_at).toLocaleString("fr")}</time></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ))}
      </section>
    </main>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
