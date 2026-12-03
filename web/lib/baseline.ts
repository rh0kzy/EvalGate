/**
 * Baseline selection shared by the run list and the detail page. A missing or
 * self-referential baseline is reported as unavailable rather than diffed:
 * a diff against the candidate itself would fabricate a zero-delta PASS.
 */

export interface RunLike {
  id: string;
}

export function chooseBaselineId(
  runs: RunLike[],
  candidateId: string,
  suppliedBaseline?: string | null,
): string | null {
  if (suppliedBaseline) {
    return suppliedBaseline === candidateId ? null : suppliedBaseline;
  }

  // GET /runs is newest-first and capped at 20 items. findIndex -1 means the
  // candidate is outside that window: there is no known preceding run.
  const index = runs.findIndex((run) => run.id === candidateId);
  if (index < 0) return null;

  const previous = runs[index + 1];
  return previous && previous.id !== candidateId ? previous.id : null;
}
