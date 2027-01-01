import type { grades, modes, priorities } from "./triage";

export type Report = {
  grade: keyof typeof grades | null;
  priority: keyof typeof priorities;
  mode: keyof typeof modes;
  disagreement: boolean;
  partial: boolean;
  sources: number;
  duration_ms: number;
  actions: string[];
};
export type Row = {
  alert: { id: string; source: string; title: string; observed_at: string };
  report: Report | null;
};
export type Snapshot = { rows: Row[]; model: "none" | "simulated" | "local" };
export type Filter = "all" | "open" | "high" | "pending" | "disagreement" | "done";

/** Count actions individually even when an incident has several proposals. */
export function pending(row: Row): number {
  return row.report?.actions.filter((status) => status === "pending").length ?? 0;
}

export function matches(row: Row, filter: Filter): boolean {
  switch (filter) {
    case "open": return !row.report;
    case "done": return !!row.report;
    case "high": return row.report?.priority === "high";
    case "pending": return pending(row) > 0;
    case "disagreement": return !!row.report?.disagreement;
    case "all": return true;
  }
}

/** Compute the median of the entire workflow duration for each latest report. */
export function metrics(reports: Report[], mode: Report["mode"]) {
  const runs = reports.filter((report) => report.mode === mode);
  const times = runs.map((report) => report.duration_ms).sort((a, b) => a - b);
  const middle = Math.floor(times.length / 2);
  const median = times.length ? (times[middle] + times[Math.floor((times.length - 1) / 2)]) / 2 : null;
  return { count: runs.length, median, sources: runs.reduce((sum, run) => sum + run.sources, 0) };
}
