export type Evidence = { source_id: string; kind: string; content: string };

const stopWords = new Set(["avec", "dans", "exécution", "poste", "pour", "sur", "une"]);

/** Parse the final citation written by the retrieval engine. Keep source text as data. */
export function describeEvidence(item: Evidence) {
  if (item.kind !== "vector") {
    const title = item.source_id.startsWith("ti:") ? "Renseignement sur les menaces" : "Graphe";
    return { title, text: item.content, address: null, citation: null };
  }

  const [title, ...lines] = item.content.split("\n");
  const footer = lines.at(-1);
  const citation = footer?.startsWith("Source: ") ? lines.pop()!.slice(8) : null;
  const address = citation?.split(/\s+/)[0] ?? null;
  return { title, text: lines.join("\n") || title, address, citation };
}

/** Select a short, verbatim excerpt from a ranked passage using the alert title. */
export function evidenceExcerpt(text: string, alertTitle: string): string {
  const words = (value: string) => value.toLowerCase().match(/[\p{L}\p{N}]+/gu) ?? [];
  const terms = new Set(words(alertTitle).filter((word) => word.length >= 4 && !stopWords.has(word)));
  const snippets = text.trim().split(/(?<=[.!?])\s+|\s+[•]\s*|\n+/).filter(Boolean);
  let best = snippets[0] ?? "";
  let bestScore = -1;
  for (const snippet of snippets) {
    const score = [...new Set(words(snippet))].filter((word) => terms.has(word)).length;
    if (score > bestScore && snippet.length >= 35) {
      best = snippet;
      bestScore = score;
    }
  }
  if (best.length <= 280) return best;
  const prefix = best.slice(0, 280);
  const end = prefix.lastIndexOf(" ");
  return `${prefix.slice(0, end > 0 ? end : 280)}…`;
}
