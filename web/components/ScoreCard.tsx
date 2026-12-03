import Link from "next/link";

export type RunStatus = "PASS" | "FAIL" | "UNKNOWN" | "NO BASELINE";

export interface ScoreCardRun {
  id: string;
  git_sha: string;
  status: RunStatus;
  baselineId: string | null;
  href: string;
  synthetic: boolean;
}

export default function ScoreCard({ runs }: { runs: ScoreCardRun[] }) {
  if (runs.length === 0) {
    return <p className="notice">No runs returned by the API.</p>;
  }

  const statusClass = (status: RunStatus): string =>
    `badge--${status.toLowerCase().replace(/\s+/g, "-")}`;

  return (
    <ul className="run-list">
      {runs.map((run) => (
        <li className="run-card" key={run.id}>
          <div className="run-card__heading">
            <Link href={run.href}>{run.id}</Link>
            <span className={`badge ${statusClass(run.status)}`}>
              {run.status}
            </span>
            {run.synthetic && (
              <span className="badge badge--synthetic" title="Not a measured LLM quality result">
                SYNTHETIC
              </span>
            )}
          </div>
          <dl>
            <dt>git sha</dt>
            <dd>
              <code>{run.git_sha}</code>
            </dd>
            <dt>baseline</dt>
            <dd>{run.baselineId ?? "no baseline available"}</dd>
          </dl>
        </li>
      ))}
    </ul>
  );
}
