import { Picker } from "../graph/Picker";
import { useState } from "react";
import { DEFAULT_GRAPH_ALERT } from "../alertNavigation";
import { Icon } from "../graph/Icon";
import { Canvas } from "../graph/Canvas";
import {
  alerts,
  network,
  kinds,
  useGuide,
  type GuideAlert,
  type Network,
  type Kind,
} from "../graph/guide";
import "./graph.css";

const href = (id: string) => "#graphe/" + id;

function Details({
  graph,
  selected,
  select,
}: {
  graph: Network;
  selected: string;
  select: (s: string) => void;
}) {
  const node = graph.nodes.find((n) => n.id === selected)!;
  const [name, color] = kinds[node.kind];
  const links = graph.edges.filter(
    (e) => e.source === selected || e.target === selected,
  );
  const isAlert = node.kind === "Alert";
  const info = useGuide<GuideAlert[]>(isAlert ? alerts(node.label, 0, 1) : "");
  const alert = info.data?.find((a) => a.id === node.label);
  return (
    <aside className="details">
      <div className="bar">Détails du nœud</div>
      <div className="identity">
        <span className="symbol" style={{ color }}>
          <Icon name={node.kind} size={24} />
        </span>
        <div>
          <small style={{ color }}>
            {name}
            {selected === graph.root && " centrale"}
          </small>
          <h2>{node.label}</h2>
        </div>
      </div>
      {isAlert ? (
        alert ? (
          <dl>
            <dt>Incident</dt>
            <dd>{alert.incident_id}</dd>
            <dt>Organisation</dt>
            <dd>{alert.org_id}</dd>
            <dt>Première détection</dt>
            <dd>
              {new Date(alert.first_seen).toLocaleString("fr-FR", {
                dateStyle: "short",
                timeStyle: "short",
              })}
            </dd>
            <dt>Techniques</dt>
            <dd>{alert.technique_ids.join(", ") || "Aucune"}</dd>
          </dl>
        ) : info.error ? (
          <button onClick={info.retry}>Réessayer les détails</button>
        ) : (
          <p>{info.data ? "Métadonnées absentes" : "Chargement…"}</p>
        )
      ) : (
        <dl>
          <dt>Identifiant</dt>
          <dd>{node.id.slice(node.kind.length + 1)}</dd>
        </dl>
      )}
      {isAlert && (
        <a className="explore" href={"#investigation/" + node.label}>
          <Icon name="search" /> Ouvrir l’investigation
        </a>
      )}
      {isAlert && selected !== graph.root && (
        <a className="explore" href={href(node.label)}>
          Explorer cette alerte <Icon name="right" />
        </a>
      )}
      <h3>
        Relations directes <span>{links.length}</span>
      </h3>
      <div className="links">
        {links.map((e) => {
          const outgoing = e.source === selected;
          const other = graph.nodes.find(
            (n) => n.id === (outgoing ? e.target : e.source),
          )!;
          return (
            <button
              key={e.source + e.kind + e.target}
              onClick={() => select(other.id)}
            >
              <span style={{ color: kinds[other.kind][1] }}>
                <Icon name={other.kind} />
              </span>
              <span>
                <small>
                  {outgoing ? "→" : "←"} {e.kind}
                </small>
                {other.label}
              </span>
              <Icon name="right" size={14} />
            </button>
          );
        })}
      </div>
      {selected !== graph.root && (
        <button className="back" onClick={() => select(graph.root)}>
          Revenir à l’alerte centrale
        </button>
      )}
    </aside>
  );
}

function Explorer({ graph }: { graph: Network }) {
  const [selected, select] = useState(graph.root);
  return (
    <div className="workspace">
      <section className="map">
        <div className="bar">
          <Icon name="network" /> Vue réseau
          <span className="counts">
            {graph.nodes.length} nœuds · {graph.edges.length} relations
          </span>
          {graph.truncated && <small>Vue partielle</small>}
        </div>
        <Canvas graph={graph} selected={selected} select={select} />
        <div className="legend">
          {(Object.keys(kinds) as Kind[])
            .filter((k) => graph.nodes.some((n) => n.kind === k))
            .map((k) => (
              <span key={k}>
                <i style={{ background: kinds[k][1] }} />
                {kinds[k][0]}
              </span>
            ))}
        </div>
      </section>
      <Details graph={graph} selected={selected} select={select} />
    </div>
  );
}

export default function Graph({ hash }: { hash: string }) {
  const id = hash.slice("#graphe/".length) || DEFAULT_GRAPH_ALERT;
  const [limit, setLimit] = useState(40);
  const { data, error, retry } = useGuide<Network>(network(id, limit));
  return (
    <section className="graph-page">
      <div className="graph-header">
        <h1>Graphe des relations</h1>
        <div className="controls">
          <Picker key={id} id={id} pageName="graphe" />
          <select
            aria-label="Nombre maximal de nœuds"
            value={limit}
            onChange={(e) => setLimit(Number(e.target.value))}
          >
            {[10, 20, 30, 40, 50].map((k) => (
              <option key={k} value={k}>
                {k} nœuds max.
              </option>
            ))}
          </select>
        </div>
      </div>
      {error ? (
        <div className="message" role="alert">
          {error}
          <button onClick={retry}>Réessayer</button>
        </div>
      ) : !data ? (
        <div className="message" role="status">
          Chargement du graphe…
        </div>
      ) : !data.nodes.length ? (
        <div className="message">Aucun nœud pour cette alerte.</div>
      ) : (
        <Explorer key={id + "/" + limit} graph={data} />
      )}
    </section>
  );
}
