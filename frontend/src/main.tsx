import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import Graph from "./pages/Graph";
import Investigation from "./pages/Investigation";
import { TriagePage } from "./triage";
import { Icon } from "./graph/Icon";
import { alertHref, DEFAULT_GRAPH_ALERT, DEFAULT_INVESTIGATION_ALERT } from "./alertNavigation";
import "./style.css";
import { Dashboard } from "./pages/Dashboard";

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
            href="#dashboard"
            aria-current={
              !graph && !investigating && !triage ? "page" : undefined
            }
          >
            <Icon name="dashboard" />
            Tableau de bord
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
          <Dashboard />
        )}
      </main>
    </>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
