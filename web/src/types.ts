export type Flow = { source: string; target: string; times: number; median_days: number; p90_days: number };
export type Wait = { status: string; waits_on: "bank" | "customer" | "both"; visits: number; applications: number; median_days: number; p90_days: number; total_days: number };
export type Point = { day: number; waiting: number; replied: number; cancelled: number };
export type Score = { log_loss: number; brier: number; auc: number };
export type Final = Score & {
  auc_range: [number, number];
  riskiest_fifth: { applications: number; cancelled_share: number; share_of_all_cancellations: number };
  calibration: { predicted: number; actual: number; applications: number }[];
};
export type WhatIf = { status: string; limit_days: number; applications: number; changed: number; median_before: number; median_after: number; p90_before: number; p90_after: number };
export type Group = { applications: number; cancelled_share: number };
export type Results = {
  invented: boolean;
  process: {
    overview: { applications: number; events: number; approved: number; denied: number; cancelled: number; still_open: number; approved_median_days: number; approved_p90_days: number; offers_sent: number; documents_returned: number };
    flow: Flow[];
    variants: { different_paths: number; top_share: number; top: { path: string; applications: number; median_days: number }[] };
    waiting: { by_status: Wait[]; approved_mean_days: { waits_on: Wait["waits_on"]; mean_days: number }[] };
    documents: {
      all_applications: { asked_again: boolean; applications: number; approved_share: number }[];
      after_documents_arrive: { requests: number; applications: number; approved_share: number; median_days_to_approval: number }[];
    };
    silence: { offers: number; cancelled_while_waiting: number; share_of_all_cancellations: number; cancelled_on_day_30: number; curve: Point[] };
    rules: { rule: string; note: string; applications: number; of: number }[];
    follow_up: { silent_after_7_days: number; called: Group; not_called: Group; odds_of_cancelling: { factor: string; odds_ratio: number; low: number; high: number; adjusted_p: number }[] };
  };
  early_warning: { chosen: string; scores: Record<string, Score>; final?: { applications: number; cancelled_share: number } & Record<string, unknown> };
};
export type Application = { case_id: string; application_type: string; loan_goal: string; requested_amount: number; outcome: string; days: number; steps: { status: string; at: string; days: number | null; waits_on: Wait["waits_on"] | null }[] };

export const count = (n: number) => n.toLocaleString("en-GB");
export const percent = (n: number, digits = 0) => `${(n * 100).toFixed(digits)}%`;
export const days = (n: number) => {
  const [value, unit] = n < 1 / 24 ? [Math.round(n * 1440), "minute"] : n < 1 ? [Math.round(n * 24), "hour"] : [Number(n.toFixed(1)), "day"];
  return value === 0 ? "under a minute" : `${value} ${unit}${value === 1 ? "" : "s"}`;
};
export const side = { bank: "Bank", customer: "Customer", both: "Both" } as const;
