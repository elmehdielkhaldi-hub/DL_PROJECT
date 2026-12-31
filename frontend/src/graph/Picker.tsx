import { useState } from "react";
import { Icon } from "./Icon";
import { alerts, useGuide, type GuideAlert } from "./guide";
export function Picker({
  id,
  pageName,
}: {
  id: string;
  pageName: "graphe" | "investigation";
}) {
  const [open, show] = useState(false);
  const [prefix, search] = useState("");
  const [offset, page] = useState(0);
  const { data, error, retry } = useGuide<GuideAlert[]>(
    open ? alerts(prefix, offset, 11) : "",
    180,
  );
  function choose(value: string) {
    show(false);
    location.hash = "#" + pageName + "/" + value;
  }
  return (
    <div
      className="picker"
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget)) show(false);
      }}
      onKeyDown={(e) => {
        if (e.key === "Escape") show(false);
      }}
    >
      <button
        className="trigger"
        aria-expanded={open}
        onClick={() => {
          show(!open);
          search("");
          page(0);
        }}
      >
        <Icon name="search" />
        {id}
        <Icon name="down" />
      </button>
      {open && (
        <div className="results">
          <input
            autoFocus
            aria-label="Rechercher une alerte GUIDE"
            placeholder="Identifiant ou préfixe…"
            maxLength={64}
            value={prefix}
            onChange={(e) => {
              search(e.target.value.trim());
              page(0);
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter" && data?.length) choose(data[0].id);
            }}
          />
          {error ? (
            <button onClick={retry}>{error} Réessayer</button>
          ) : !data ? (
            <p role="status">Recherche…</p>
          ) : !data.length ? (
            <p>Aucune alerte trouvée.</p>
          ) : (
            data.slice(0, 10).map((a) => (
              <button key={a.id} onClick={() => choose(a.id)}>
                {a.id}
                <small>{a.technique_ids[0]}</small>
              </button>
            ))
          )}
          <div className="pages">
            <button disabled={!offset} onClick={() => page(offset - 10)}>
              Précédent
            </button>
            <button
              disabled={!data || data.length <= 10}
              onClick={() => page(offset + 10)}
            >
              Suivant
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
