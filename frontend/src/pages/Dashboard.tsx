import { useEffect, useState } from "react";
import { alertHref } from "../alertNavigation";
import { matches, metrics, pending, type Filter, type Report, type Row, type Snapshot } from "../dashboard";
import { Icon } from "../graph/Icon";
import { events, grades, modes, priorities } from "../triage";
import { DemoAlerts } from "./DemoAlerts";
import "./dashboard.css";

const filters: Record<Filter, string> = {
  all: "Toutes les alertes", open: "À analyser", high: "Priorité haute",
  pending: "Actions en attente", disagreement: "Désaccords", done: "Analysées",
};
const modelNames = { local: "Modèle local", simulated: "Modèle simulé", none: "Règle seule" };
const time = new Intl.DateTimeFormat("fr-FR", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
const date = new Intl.DateTimeFormat("fr-FR", { dateStyle: "short", timeStyle: "short" });
type Services = Record<string, boolean | null>;

async function read<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await fetch("/api/triage/" + path, { signal, cache: "no-store" });
  if (!response.ok) throw new Error("Données indisponibles");
  return response.json();
}

function QueueRow({ row }: { row: Row }) {
  const { alert, report } = row;
  return (
    <tr>
      <td>
        <a className="case-title" href={alertHref("triage", alert.id)}>{alert.title}</a>
        <small>{alert.source === "GUIDE" ? "GUIDE" : "Synthétique"} · {alert.id}</small>
      </td>
      <td><time dateTime={alert.observed_at}>{date.format(new Date(alert.observed_at))}</time></td>
      <td>{report ? <span className={"tag " + report.priority}>{priorities[report.priority]}</span> : "—"}</td>
      <td>
        {report ? report.grade ? grades[report.grade] : "À classer" : "À analyser"}
        {report?.partial && <small className="amber">Analyse partielle</small>}
        {report?.disagreement && <small className="amber">Avis divergents</small>}
        {pending(row) > 0 && <small className="amber">À valider · {pending(row)}</small>}
      </td>
      <td><div className="case-links">
        {alert.source === "GUIDE" && <>
          <a href={alertHref("graphe", alert.id)} aria-label={"Graphe de " + alert.id} title="Graphe"><Icon name="network" /></a>
          <a href={alertHref("investigation", alert.id)} aria-label={"Investigation de " + alert.id} title="Investigation"><Icon name="search" /></a>
        </>}
        <a href={alertHref("triage", alert.id)} aria-label={"Triage de " + alert.id} title="Triage"><Icon name="right" /></a>
      </div></td>
    </tr>
  );
}

function Distribution({ rows, reports }: { rows: Row[]; reports: Report[] }) {
  const parts: [string, number, string][] = [
    ["Attaque proposée", reports.filter((r) => r.grade === "TruePositive").length, "#ff827f"],
    ["Activité légitime", reports.filter((r) => r.grade === "BenignPositive").length, "#54dfc5"],
    ["Fausse alerte", reports.filter((r) => r.grade === "FalsePositive").length, "#81aaff"],
    ["Sans avis", reports.filter((r) => !r.grade).length, "#ffc36b"],
    ["À analyser", rows.length - reports.length, "#42536c"],
  ];
  let end = 0;
  const stops = parts.map(([, count, color]) => {
    const start = end;
    end += count * 100 / (rows.length || 1);
    return `${color} ${start}% ${end}%`;
  });
  return <section className="panel">
    <h2>Classes proposées</h2>
    <div className="distribution">
      <div className="ring" style={{ background: rows.length ? `conic-gradient(${stops.join(",")})` : "#334155" }}>
        <div><strong>{reports.length}/{rows.length}</strong><span>analysées</span></div>
      </div>
      <ul>{parts.map(([label, count, color]) => <li key={label}>
        <i style={{ background: color }} />{label}<b>{count}</b>
      </li>)}</ul>
    </div>
  </section>;
}

function Retrieval({ reports }: { reports: Report[] }) {
  return <section className="panel">
    <h2>Recherche RAG</h2>
    <p>Dernier rapport par alerte · durée médiane du parcours complet</p>
    <div className="table-scroll"><table>
      <thead><tr><th>Mode demandé</th><th>Rapports</th><th>Preuves</th><th>Médiane</th></tr></thead>
      <tbody>{(Object.keys(modes) as Report["mode"][]).map((mode) => {
        const result = metrics(reports, mode);
        return <tr key={mode}><td>{modes[mode]}</td><td>{result.count}</td>
          <td>{result.count ? result.sources : "—"}</td>
          <td>{result.median === null ? "—" : (result.median / 1000).toLocaleString("fr") + " s"}</td></tr>;
      })}</tbody>
    </table></div>
  </section>;
}

type Entry = { at: string; event: string };

/** Read the verified audit only when requested. The journal can span server restarts. */
function RecentActivity({ rows }: { rows: Row[] }) {
  const [items, setItems] = useState<(Entry & { id: string })[]>();
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    Promise.all(rows.map(async ({ alert }) => {
      const audit = await read<{ entries: Entry[] }>(`audit?alert_id=${encodeURIComponent(alert.id)}`, signal);
      return audit.entries.map((entry) => ({ ...entry, id: alert.id }));
    })).then((lists) => {
      if (signal.aborted) return;
      setItems(lists.flat().sort((a, b) => Date.parse(b.at) - Date.parse(a.at)).slice(0, 8));
      setFailed(false);
    }).catch(() => { if (!signal.aborted) setFailed(true); });
    return () => controller.abort();
  }, [rows]);
  if (failed) return <p role="alert">Journal indisponible ou non vérifiable.</p>;
  if (!items) return <p>Vérification du journal…</p>;
  if (!items.length) return <p>Aucun événement enregistré pour cette file.</p>;
  return <ol className="recent">{items.map((entry, index) => (
    <li key={index}>
      <time dateTime={entry.at}>{date.format(new Date(entry.at))}</time>
      <a href={alertHref("triage", entry.id)}>{entry.id}</a>
      {events[entry.event] ?? entry.event}
    </li>
  ))}</ol>;
}

export function Dashboard() {
  const [snapshot, setSnapshot] = useState<Snapshot>();
  const [services, setServices] = useState<Services>();
  const [updated, setUpdated] = useState<Date>();
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const [filter, setFilter] = useState<Filter>("all");
  const [query, setQuery] = useState("");
  const [demo, setDemo] = useState(false);
  const [journal, setJournal] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    async function load() {
      setBusy(true);
      const checks = read<Services>("services", signal).catch(() => undefined);
      try {
        const next = await read<Snapshot>("dashboard", signal);
        if (!signal.aborted) {
          setSnapshot(next);
          setUpdated(new Date());
          setError(false);
        }
      } catch {
        if (!signal.aborted) setError(true);
      }
      const status = await checks;
      if (!signal.aborted) {
        setServices(status);
        setBusy(false);
      }
    }
    void load();
    const timer = window.setInterval(() => {
      if (!document.hidden) setRefresh((n) => n + 1);
    }, 30000);
    return () => { controller.abort(); window.clearInterval(timer); };
  }, [refresh]);

  const rows = snapshot?.rows ?? [];
  const reports = rows.flatMap(({ report }) => report ? [report] : []);
  const count = (key: Filter) => rows.filter((row) => matches(row, key)).length;
  const cards = [
    ["all", "Incident", rows.length, `${rows.filter((row) => row.alert.source === "GUIDE").length} issues de GUIDE`],
    ["open", "clock", count("open"), `${reports.length} déjà analysées`],
    ["high", "Alert", count("high"), "Selon le triage"],
    ["pending", "shield", rows.reduce((n, row) => n + pending(row), 0), `${count("pending")} alerte(s) concernée(s)`],
  ] as const;
  const shown = rows.filter((row) => matches(row, filter) &&
    [row.alert.title, row.alert.id, row.alert.source].join(" ").toLowerCase().includes(query.trim().toLowerCase()));
  const attention = rows.filter((row) => pending(row) || row.report?.disagreement);
  const statuses = reports.flatMap((report) => report.actions);

  return <div className="soc-dashboard">
    <header>
      <div><h1>Tableau de bord SOC</h1>
        <p>Session de triage {snapshot && " · " + modelNames[snapshot.model]}</p>
      </div>
      <div className="refresh">
        {updated && <span>Actualisé à {time.format(updated)}</span>}
        <button disabled={busy} onClick={() => setRefresh((n) => n + 1)}>
          <Icon name="refresh" size={16} />{busy ? "Actualisation…" : "Actualiser"}
        </button>
      </div>
    </header>
    {error && <p role="alert">File indisponible. {snapshot && "Dernières données connues affichées."}</p>}
    {!snapshot && !error && <p role="status">Lecture de la file de triage…</p>}
    {snapshot && <>
      <div className="kpis">
        {cards.map(([key, icon, value, detail]) => <button key={key} className={key}
          aria-pressed={filter === key} onClick={() => { setQuery(""); setFilter(key); }}>
          <Icon name={icon} size={22} /><span>{filters[key]}</span><strong>{value}</strong><small>{detail}</small>
        </button>)}
      </div>
      <div className="dash-grid">
        <section className="panel queue-panel">
          <div className="queue-header">
            <h2>File de triage <small>{shown.length} / {rows.length}</small></h2>
            <div>
              <label><Icon name="search" size={16} /><input type="search" value={query}
                placeholder="Titre, ID, source…" aria-label="Rechercher une alerte" onChange={(e) => setQuery(e.target.value)} /></label>
              <select aria-label="Filtrer les alertes" value={filter} onChange={(e) => setFilter(e.target.value as Filter)}>
                {Object.entries(filters).map(([key, name]) => <option key={key} value={key}>{name}</option>)}
              </select>
            </div>
          </div>
          <div className="table-scroll"><table>
            <thead><tr><th>Alerte</th><th>Observée le</th><th>Priorité</th><th>Triage</th><th>Ouvrir</th></tr></thead>
            <tbody>{shown.map((row) => <QueueRow key={row.alert.id} row={row} />)}</tbody>
          </table></div>
          {!shown.length && <p className="empty">Aucune alerte pour cette sélection.</p>}
        </section>
        <aside>
          <Distribution rows={rows} reports={reports} />
          <section className="panel attention">
            <h2>À examiner <small>{attention.length}</small></h2>
            {!attention.length && <p>Aucun désaccord ni action en attente.</p>}
            {attention.map((row) => <a href={alertHref("triage", row.alert.id)} key={row.alert.id}>
              <b>{row.alert.title}</b>
              <small>{[row.report?.disagreement && "Désaccord modèle / règle", pending(row) > 0 && `À valider · ${pending(row)}`].filter(Boolean).join(" · ")}</small>
            </a>)}
            <p>Actions simulées · {statuses.filter((s) => s === "simulated").length} &nbsp; Rejetées · {statuses.filter((s) => s === "rejected").length}</p>
          </section>
        </aside>
        <Retrieval reports={reports} />
        <section className="panel services">
          <h2>État des services</h2>
          {!services && <p>{busy ? "Vérification…" : "État indisponible"}</p>}
          {services && Object.entries(services).map(([name, ok]) => <div key={name}>{name}
            <span className={ok ? "up" : ok === false ? "down" : ""}>
              {ok ? "Disponible" : ok === false ? "Injoignable" : "Non vérifié"}
            </span></div>)}
        </section>
      </div>
    </>}
    {snapshot && <details className="panel" onToggle={(e) => setJournal(e.currentTarget.open)}>
      <summary>Activité récente · journal des actions de triage</summary>
      {journal && <RecentActivity rows={rows} />}
    </details>}
    <details className="panel">
      <summary>Évaluation expérimentale · résultats de référence</summary>
      <p>Qwen2.5-3B-Instruct sur 500 incidents GUIDE du jeu de test, Tesla T4 en NF4.
        F1 macro de 0,247 avant adaptation et 0,583 après QLoRA.</p>
      <p>Recherche sur 39 questions. Recall@5 de 34,4 % pour Vector, 54,4 % pour Graph et 74,8 % pour Hybrid.</p>
      <p><a href="https://github.com/elmehdielkhaldi-hub/DL_PROJECT/blob/23fe85b/README.md" target="_blank" rel="noreferrer">Consulter les protocoles et les limites ↗</a></p>
    </details>
    <details className="panel" onToggle={(e) => setDemo(e.currentTarget.open)}>
      <summary>Exemples PostgreSQL</summary>{demo && <DemoAlerts />}
    </details>
  </div>;
}
