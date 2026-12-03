import Link from "next/link";
import MetricDiffTable from "../../../components/MetricDiffTable";
import { getDiff, getRun, listRuns } from "../../../lib/api";
import { chooseBaselineId } from "../../../lib/baseline";
// Thresholds are read from config/thresholds.yaml, the same file the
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
  const shell = (
    <>
      <Link className="back-link" href="/">
        ← All runs
      </Link>
      <h1>Run {id}</h1>
    </>
  );

  try {
    const runs = await listRuns();
    // GET /runs is newest-first and capped at 20. Never fall back to the
    // candidate itself or to runs[0] when the real baseline is unknown.
    const baselineId = chooseBaselineId(runs, id, suppliedBaseline);
    if (!baselineId) {
      return (
        <>
          {shell}
          <p className="notice" role="status">
            No baseline available for this run. A verdict needs a distinct
            baseline; none was supplied and no older run was found in the API
            listing.
          </p>
        </>
      );
    }

    const [candidate, baseline, diffResponse, thresholds] = await Promise.all([
      getRun(id),
      getRun(baselineId),
      getDiff(id, baselineId),
      loadThresholds(),
    ]);
    const { diff, decision } = diffResponse;

    return (
      <>
        {shell}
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
          synthetic={candidate.synthetic === true || baseline.synthetic === true}
        />
      </>
    );
  } catch (error) {
    const message = error instanceof Error ? error.message : "unknown error";
    return (
      <>
        {shell}
        <p className="notice" role="alert">
          Could not render this scorecard from the API: {message}
        </p>
      </>
    );
  }
}
