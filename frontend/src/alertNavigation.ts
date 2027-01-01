export const DEFAULT_GRAPH_ALERT = "0-130:1001559";
export const DEFAULT_INVESTIGATION_ALERT = "14-21517:670874";

/** Build fragment links using the same GUIDE identifier in each workspace. */
export function alertHref(page: "triage" | "graphe" | "investigation", id?: string) {
  return id && (isGuideAlert(id) || (page === "triage" && /^demo-\d+$/.test(id)))
    ? `#${page}/${id}`
    : `#${page}`;
}

/** GUIDE links apply only to alerts backed by the GUIDE dataset. */
export function isGuideAlert(id: string): boolean {
  return /^\d+-\d+:\d+$/.test(id);
}
