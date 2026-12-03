import Link from "next/link";

export type RunStatus = "PASS" | "FAIL" | "UNKNOWN";

export interface ScoreCardRun {
  id: string;
  git_sha: string;
  status: RunStatus;
  baselineId: string | null;
  href: string;
}

export default function ScoreCard({ runs }: { runs: ScoreCardRun[] }) {
  if (runs.length === 0) {
    return <p className="notice">No runs returned by the API.</p>;
  }

  return (
    <ul className="run-list">
      {runs.map((run) => (
          <li className="run-card" key={run.id}>
            <div className="run-card__heading">
              <Link href={run.href}>{run.id}</Link>
              <span className={`badge badge--${run.status.toLowerCase()}`}>
                {run.status}
              </span>
            </div>
            <dl>
              <dt>git sha</dt>
              <dd>
                <code>{run.git_sha}</code>
              </dd>
              <dt>baseline</dt>
              <dd>{run.baselineId ?? "first run (compared with itself)"}</dd>
            </dl>
          </li>
      ))}
    </ul>
  );
}
