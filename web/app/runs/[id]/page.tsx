import Link from "next/link";
import MetricDiffTable from "../../../components/MetricDiffTable";
import { getDiff, getRun, listRuns } from "../../../lib/api";
// Thresholds are read from ../../config/thresholds.yaml, the same file the
// gate uses; the UI never invents scores, deltas or allowed drops.
import { loadThresholds } from "../../../lib/thresholds";

export const dynamic = "force-dynamic";

interface RunPageProps {
  params: Promise<{ id: string }>;
  searchParams: Promise<{ baseline?: string | string[] }>;
}

export default async function RunPage({ params, searchParams }: RunPageProps) {
  const { id } = await params;
  const { baseline: requested } = await searchParams;
  const suppliedBaseline = Array.isArray(requested) ? requested[0] : requested;

  try {
    const runs = await listRuns();
    // GET /runs is newest-first; fall back to the preceding run as baseline.
    const index = runs.findIndex((run) => run.id === id);
    const baselineId = suppliedBaseline || runs[index + 1]?.id || id;

    const [candidate, baseline, diffResponse, thresholds] = await Promise.all([
      getRun(id),
      getRun(baselineId),
      getDiff(id, baselineId),
      loadThresholds(),
    ]);
    const { diff, decision } = diffResponse;

    return (
      <>
        <Link className="back-link" href="/">
          ← All runs
        </Link>
        <h1>Run {id}</h1>
        <p className="subtitle">
          Candidate git sha <code>{candidate.git_sha}</code> · baseline{" "}
          <code>{baseline.git_sha}</code>
        </p>
        {decision.passed ? (
          <p className="banner banner--pass" role="status">
            <strong>PASS</strong> — the gate accepted this candidate.
          </p>
        ) : (
          <div className="banner banner--fail" role="alert">
            <strong>BLOCKED</strong> — the gate rejected this candidate.
            <ul>
              {decision.reasons.map((reason, reasonIndex) => (
                <li key={`${reasonIndex}-${reason}`}>{reason}</li>
              ))}
            </ul>
          </div>
        )}
        <MetricDiffTable
          diff={diff}
          decision={decision}
          thresholds={thresholds}
          baselineMetrics={baseline.metrics}
          candidateMetrics={candidate.metrics}
        />
      </>
    );
  } catch (error) {
    const message = error instanceof Error ? error.message : "unknown error";
    return (
      <>
        <Link className="back-link" href="/">
          ← All runs
        </Link>
        <h1>Run {id}</h1>
        <p className="notice" role="alert">
          Could not render this scorecard from the API: {message}
        </p>
      </>
    );
  }
}
