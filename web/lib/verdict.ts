/**
 * Row verdicts are derived from the API's gate decision, not invented in the
 * browser. The local tolerance check mirrors evalgate/gate.py so binary-float
 * noise at -threshold cannot contradict a PASS banner.
 */

export const FLOAT_TOLERANCE = 1e-12;

export type MetricVerdict =
  | "PASS"
  | "REGRESSION"
  | "MISSING"
  | "WITHIN LIMIT"
  | "UNVERIFIED";

export interface MetricVerdictInput {
  metric: string;
  delta?: number;
  threshold: number;
  baselineValue?: number;
  candidateValue?: number;
  reasons: string[];
  decisionPassed: boolean;
}

function reasonWords(reason: string): string[] {
  return reason.split(/[^A-Za-z0-9_]+/);
}

/**
 * True when the observed drop is inside the allowed drop. The backend uses
 * `delta < -threshold and not isclose(delta, -threshold, abs_tol=1e-12)`;
 * a delta with float noise at the boundary therefore still passes.
 */
export function withinAllowedDrop(delta: number, threshold: number): boolean {
  return !(delta < -threshold && Math.abs(delta + threshold) > FLOAT_TOLERANCE);
}

export function classifyMetric({
  metric,
  delta,
  threshold,
  baselineValue,
  candidateValue,
  reasons,
  decisionPassed,
}: MetricVerdictInput): MetricVerdict {
  const metricReasons = reasons.filter((reason) =>
    reasonWords(reason).includes(metric),
  );
  // The backend's own reason is authoritative for a real regression.
  if (
    metricReasons.some((reason) => reason.startsWith(`${metric} regressed by`))
  ) {
    return "REGRESSION";
  }
  if (
    metricReasons.length > 0 ||
    typeof delta !== "number" ||
    !Number.isFinite(delta) ||
    typeof baselineValue !== "number" ||
    !Number.isFinite(baselineValue) ||
    typeof candidateValue !== "number" ||
    !Number.isFinite(candidateValue) ||
    !Number.isFinite(threshold)
  ) {
    return "MISSING";
  }
  if (!withinAllowedDrop(delta, threshold)) {
    // A genuine drop beyond the limit must never be shown as a pass, even if
    // an inconsistent payload claims otherwise.
    return decisionPassed ? "UNVERIFIED" : "REGRESSION";
  }
  // A blocked decision can have reasons unrelated to this metric (for example
  // another metric regressed). "WITHIN LIMIT" is not a claim that the gate
  // passed this candidate; the page banner carries the real verdict.
  return decisionPassed ? "PASS" : "WITHIN LIMIT";
}
