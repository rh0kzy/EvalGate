import type { GateDecision, RunDiff } from "../lib/api";
import { GATE_METRICS, type Thresholds } from "../lib/thresholds";
import { classifyMetric } from "../lib/verdict";

interface MetricDiffTableProps {
  diff: RunDiff;
  decision: GateDecision;
  thresholds: Thresholds;
  baselineMetrics: Record<string, number>;
  candidateMetrics: Record<string, number>;
  synthetic: boolean;
}

function display(value: number | undefined): string {
  return typeof value === "number" && Number.isFinite(value)
    ? value.toFixed(4)
    : "—";
}

export default function MetricDiffTable({
  diff,
  decision,
  thresholds,
  baselineMetrics,
  candidateMetrics,
  synthetic,
}: MetricDiffTableProps) {
  const rows = GATE_METRICS.map((metric) => {
    const threshold = thresholds[metric];
    const delta = diff.deltas[metric];
    const baseline = baselineMetrics[metric];
    const candidate = candidateMetrics[metric];
    // The decision payload is authoritative; the tolerance check only guards
    // against float noise and against a payload that contradicts the gate.
    const verdict = classifyMetric({
      metric,
      delta,
      threshold,
      baselineValue: baseline,
      candidateValue: candidate,
      reasons: decision.reasons,
      decisionPassed: decision.passed,
    });
    const rowClass =
      verdict === "REGRESSION"
        ? "row--regressed"
        : verdict === "PASS"
          ? "row--pass"
          : "row--missing";
    return {
      metric,
      baseline,
      candidate,
      delta,
      threshold,
      verdict,
      rowClass,
    };
  });

  // decision.reasons already includes diff.reasons; de-duplicate for display.
  const reasons = [...new Set([...decision.reasons, ...diff.reasons])];

  return (
    <>
      {synthetic && (
        <p className="notice" role="status">
          <span className="badge badge--synthetic">SYNTHETIC</span> This run
          is not a measured LLM quality result.
        </p>
      )}
      <div className="table-scroll">
        <table>
          <caption>
            Baseline {diff.baseline_id} → candidate {diff.candidate_id}
          </caption>
          <thead>
            <tr>
              <th scope="col">metric</th>
              <th scope="col">baseline</th>
              <th scope="col">candidate</th>
              <th scope="col">delta</th>
              <th scope="col">threshold</th>
              <th scope="col">verdict</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr className={row.rowClass} key={row.metric}>
                <th scope="row">{row.metric}</th>
                <td>{display(row.baseline)}</td>
                <td>{display(row.candidate)}</td>
                <td>{display(row.delta)}</td>
                <td>{display(row.threshold)}</td>
                <td>{row.verdict}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <section className="reasons" aria-labelledby="gate-reasons-heading">
        <h2 id="gate-reasons-heading">Gate reasons</h2>
        {reasons.length === 0 ? (
          <p>No blocking reasons reported by the gate.</p>
        ) : (
          <ul>
            {reasons.map((reason, index) => (
              <li key={`${index}-${reason}`}>{reason}</li>
            ))}
          </ul>
        )}
      </section>
    </>
  );
}
