/**
 * Server-only reader for the repository's config/thresholds.yaml.
 * The API does not expose thresholds, so the UI reads the same authoritative
 * file the gate uses instead of inventing numbers in the browser bundle.
 */

import { readFile } from "node:fs/promises";
import path from "node:path";

export const GATE_METRICS = [
  "retrieval_recall_at_5",
  "faithfulness",
  "answer_relevancy",
] as const;

export type GateMetric = (typeof GATE_METRICS)[number];
export type Thresholds = Record<GateMetric, number>;

export const THRESHOLDS_PATH = path.join(
  process.cwd(),
  "..",
  "config",
  "thresholds.yaml",
);

export async function loadThresholds(): Promise<Thresholds> {
  const contents = await readFile(THRESHOLDS_PATH, "utf8");
  const values = new Map<string, number>();
  for (const line of contents.split(/\r?\n/)) {
    const entry = line.split("#", 1)[0].trim();
    if (!entry) continue;
    const match = /^([A-Za-z0-9_]+):\s*(-?\d+(?:\.\d+)?)\s*$/.exec(entry);
    if (!match) {
      throw new Error(`invalid threshold entry in config/thresholds.yaml: ${line}`);
    }
    values.set(match[1], Number(match[2]));
  }

  const thresholds: Partial<Thresholds> = {};
  for (const metric of GATE_METRICS) {
    const value = values.get(metric);
    if (value === undefined || !Number.isFinite(value) || value < 0) {
      throw new Error(`missing or invalid threshold for '${metric}' in config/thresholds.yaml`);
    }
    thresholds[metric] = value;
  }
  return thresholds as Thresholds;
}
