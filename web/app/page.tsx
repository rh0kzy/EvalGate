import ScoreCard, { type ScoreCardRun } from "../components/ScoreCard";
import { chooseBaselineId } from "../lib/baseline";
import { getDiff, listRuns, type EvalRun } from "../lib/api";

export const dynamic = "force-dynamic";

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : "unknown error";
}

export default async function HomePage() {
  let runs: EvalRun[] = [];
  let loadError: string | null = null;
  try {
    runs = await listRuns();
  } catch (error) {
    loadError = errorMessage(error);
  }

  // GET /runs is newest-first. Each run is compared with the next (older) run,
  // so every badge comes from a real GET /runs/{id}/diff response. A run with
  // no known older baseline is reported as such, never diffed against itself.
  const cards = await Promise.all(
    runs.map(async (run, index): Promise<ScoreCardRun> => {
      const baselineId = chooseBaselineId(runs, run.id);
      const card = {
        id: run.id,
        git_sha: run.git_sha,
        baselineId,
        synthetic: run.synthetic === true,
        href: `/runs/${encodeURIComponent(run.id)}${
          baselineId ? `?baseline=${encodeURIComponent(baselineId)}` : ""
        }`,
      };
      if (!baselineId) {
        return { ...card, status: "NO BASELINE" };
      }
      try {
        const { decision } = await getDiff(run.id, baselineId);
        return { ...card, status: decision.passed ? "PASS" : "FAIL" };
      } catch {
        return { ...card, status: "UNKNOWN" };
      }
    }),
  );

  return (
    <>
      <h1>EvalGate scorecard</h1>
      <p className="subtitle">
        Latest evaluation runs from the API, with the gate verdict against the
        preceding run.
      </p>
      {loadError && (
        <p className="notice" role="alert">
          Could not load runs from the API: {loadError}
        </p>
      )}
      <ScoreCard runs={cards} />
    </>
  );
}
