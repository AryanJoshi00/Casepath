import { useState } from "react";
import { Table } from "./Map";
import { count, percent, type Results } from "./types";

const [w, h, left, top] = [860, 340, 48, 16];
const x = (day: number) => left + (day / 40) * (w - left - 130);
const y = (share: number) => top + (1 - share / 0.8) * (h - top - 40);

export function Silence({ process }: { process: Results["process"] }) {
  const [day, setDay] = useState(14);
  const { curve, ...totals } = process.silence;
  const at = curve[day]!;
  const line = (key: "replied" | "cancelled") => curve.map((p, i) => `${i ? "L" : "M"}${x(p.day)},${y(p[key])}`).join("");
  const last = curve.at(-1)!;
  const { called, not_called } = process.follow_up;
  return (
    <>
      <h1>{percent(totals.share_of_all_cancellations)} of cancellations come while the bank waits for a reply to its offer</h1>
      <p className="lead">
        {count(totals.cancelled_on_day_30)} of {count(process.overview.cancelled)} cancellations land 30 days after the offer is sent,
        which looks like an automatic time limit after silence. The others may include customers who said no. Most replies come in the first two weeks.
      </p>
      <figure>
        <figcaption>What had happened by each day after the offer</figcaption>
        <svg viewBox={`0 0 ${w} ${h}`} className="chart" role="img" aria-label="Share of customers who replied and share cancelled, by day. A table follows."
          onPointerMove={(e) => {
            const box = e.currentTarget.getBoundingClientRect();
            const spot = ((e.clientX - box.left) / box.width) * w;
            setDay(Math.max(0, Math.min(40, Math.round(((spot - left) / (w - left - 130)) * 40))));
          }}>
          {[0, 0.2, 0.4, 0.6, 0.8].map((v) => (
            <g key={v}><line x1={left} x2={x(40)} y1={y(v)} y2={y(v)} className="grid" /><text x={left - 8} y={y(v) + 4} textAnchor="end">{percent(v)}</text></g>
          ))}
          {[0, 7, 14, 21, 30, 40].map((d) => <text key={d} x={x(d)} y={h - 16} textAnchor="middle">{d === 0 ? "Sent" : `Day ${d}`}</text>)}
          <line x1={x(day)} x2={x(day)} y1={top} y2={y(0)} className="cross" />
          <path d={line("replied")} className="line replied" /><path d={line("cancelled")} className="line lost" />
          <circle cx={x(day)} cy={y(at.replied)} r="5" className="dot replied" /><circle cx={x(day)} cy={y(at.cancelled)} r="5" className="dot lost" />
          <text x={x(40) + 10} y={y(last.replied) + 4} className="name">Replied {percent(last.replied)}</text>
          <text x={x(40) + 10} y={y(last.cancelled) + 4} className="name">Cancelled {percent(last.cancelled)}</text>
        </svg>
        <label className="slider">Day {day}: {percent(at.replied, 1)} had replied, {percent(at.cancelled, 1)} were cancelled, {count(at.waiting)} were still waiting
          <input type="range" min="0" max="40" value={day} onChange={(e) => setDay(Number(e.target.value))} />
        </label>
      </figure>
      <h2>Did another call help?</h2>
      <p>
        This data cannot show that it did. Among customers silent for 7 days, {percent(called.cancelled_share, 1)} of the {count(called.applications)} who
        were called again were later cancelled, against {percent(not_called.cancelled_share, 1)} of the {count(not_called.applications)} who
        were not. Nobody chose at random who to call, so only a trial would settle it.
      </p>
      <h2>What goes with being cancelled</h2>
      <p>Odds compared with similar applications in the same month. Above 1 means cancelled more often. These are links, not causes.</p>
      <Table head={["Factor", "Odds ratio", "95% range", "Clear signal?"]}
        rows={process.follow_up.odds_of_cancelling.map((o) => [o.factor, o.odds_ratio.toFixed(2), `${o.low.toFixed(2)} to ${o.high.toFixed(2)}`, o.adjusted_p < 0.05 ? "Yes" : "No"])} />
    </>
  );
}
