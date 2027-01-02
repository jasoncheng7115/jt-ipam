import { describe, expect, it } from "vitest";
import { aggregateCounts, finishedWithErrors, formatSummary, summaryChips } from "./taskSummary";

const t = (k: string) => k;

describe("taskSummary", () => {
  it("a report that could not be stored is not shown as nothing failed", () => {
    const s = { summary_unavailable: true };
    expect(formatSummary("device.import", s, t)).toBe("tasks.summary.unavailable");
    expect(summaryChips("device.import", s, t)).toEqual([{ label: "tasks.chip.no_report", type: "warning" }]);
    expect(summaryChips("device.import", { inserted: 1 }, t)).toBeNull();
  });
  it("a CSV import whose rows were refused says so", () => {
    expect(formatSummary("ip.csv_import", { inserted: 0, skipped: 0, errored: 1, errors: [] }, t)).toBe("common.failed_n");
    expect(formatSummary("device.csv_import", { created: 2, updated: 1, errored: 0, fatal: null }, t)).toBe("common.added_n；common.updated_n");
    expect(aggregateCounts({ inserted: 0, skipped: 0, errored: 1, errors: [] })).toMatchObject({ total: 1, err: 1 });
    expect(aggregateCounts({ inserted: 2, skipped: 3, errored: 1, errors: [] }).total).toBe(6);
    expect(finishedWithErrors({ status: "succeeded", summary: { inserted: 3, errored: 1 } })).toBe(true);
    expect(finishedWithErrors({ status: "succeeded", summary: { inserted: 3, errored: 0 } })).toBe(false);
    expect(finishedWithErrors({ status: "succeeded", summary: { summary_unavailable: true } })).toBe(true);
  });
});
