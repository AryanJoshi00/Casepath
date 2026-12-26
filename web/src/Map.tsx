import { useState } from "react";
import { count, days, type Results } from "./types";

const W = 148;
const H = 58;
// Laid out by hand: the main road runs left to right, endings sit on the right.
const places: Record<string, [number, number, string]> = {
  Created: [10, 120, "both"],
  "Submitted online": [10, 10, "both"],
  "Being completed": [210, 120, "both"],
  "Ready for an offer": [410, 120, "bank"],
  "Offer sent": [610, 120, "customer"],
  "Documents being checked": [810, 120, "bank"],
  "Documents missing": [810, 270, "customer"],
  Approved: [1030, 120, "end"],
  Denied: [1030, 10, "end"],
  Cancelled: [1030, 380, "end"],
};

function road(from: string, to: string): [string, number, number] {
  const [x1, y1] = places[from]!;
  const [x2, y2] = places[to]!;
  const pair = [from, to].join();
  if (pair === "Documents being checked,Documents missing") return [`M${x1 + 45},${y1 + H} V${y2 - 6}`, x1 + 40, y1 + 110];
  if (pair === "Documents missing,Documents being checked") return [`M${x1 + 103},${y1} V${y2 + H + 6}`, x1 + 108, y1 - 35];
  if (from === "Created" && to === "Submitted online") return [`M${x1 + 74},${y1} V${y2 + H + 6}`, x1 + 80, y1 - 18];
  if (from === "Submitted online") return [`M${x1 + W},${y1 + 29} H${x2 + 74} V${y2 - 6}`, x2 + 80, y2 - 40];
  if (from === "Offer sent" && to === "Cancelled") return [`M${x1 + 74},${y1 + H} V${y2 + 29} H${x2 - 6}`, x1 + 80, y1 + 190];
  if (from === "Documents missing" && to === "Approved") return [`M${x1 + W},${y1 + 20} H${x2 + 74} V${y2 + H + 6}`, x2 + 80, y1 - 40];
  if (from === "Documents missing" && to === "Cancelled") return [`M${x1 + 74},${y1 + H} V${y2 + 15} H${x2 - 6}`, x1 + 80, y2 - 18];
  if (from === "Documents being checked" && to === "Denied") return [`M${x1 + 74},${y1} V${y2 + 29} H${x2 - 6}`, x1 + 80, y1 - 30];
  return [`M${x1 + W},${y1 + 29} H${x2 - 6}`, (x1 + W + x2) / 2, y1 + 20];
}

export function ProcessMap({ process }: { process: Results["process"] }) {
  const [picked, pick] = useState("Offer sent");
  const visits = Object.fromEntries(process.waiting.by_status.map((w) => [w.status, w]));
  const busiest = Math.max(...process.flow.map((f) => f.times));
  const least = process.overview.applications * 0.025;
  const shown = process.flow.filter((f) => f.times >= least && places[f.source] && places[f.target]);
  const straight = (f: { source: string; target: string }) => places[f.source]![1] === places[f.target]![1];
  const next = process.flow.filter((f) => f.source === picked);
  const total = next.reduce((sum, f) => sum + f.times, 0);
  return (
    <>
      <div className="map" role="region" aria-label="Process map" tabIndex={0}>
        <svg viewBox="0 0 1230 450" role="img" aria-label="How applications move between statuses. The table below has the same numbers.">
          <defs>
            <marker id="tip" viewBox="0 0 8 8" refX="5" refY="4" markerWidth="9" markerHeight="9" markerUnits="userSpaceOnUse" orient="auto">
              <path d="M0,0 L8,4 L0,8z" fill="var(--soft)" />
            </marker>
          </defs>
          {shown.map((f) => {
            const [path, x, y] = road(f.source, f.target);
            const on = f.source === picked;
            return (
              <g key={f.source + f.target} className={on ? "road on" : "road"}>
                <path d={path} strokeWidth={1.5 + (f.times / busiest) * 7} markerEnd="url(#tip)" />
                <text x={x} y={y} textAnchor={straight(f) ? "middle" : f.source === "Documents being checked" && f.target === "Documents missing" ? "end" : "start"}>
                  {count(f.times)}
                </text>
              </g>
            );
          })}
          {Object.entries(places).map(([name, [x, y, kind]]) => (
            <g key={name} className={`stop ${kind}${name === picked ? " on" : ""}`} onClick={() => visits[name] && pick(name)}>
              <rect x={x} y={y} width={W} height={H} rx={kind === "end" ? 29 : 5} />
              <text x={x + W / 2} y={y + (visits[name] ? 24 : 34)} textAnchor="middle">{name.replace("Documents being checked", "Being checked")}</text>
              {visits[name] && <text x={x + W / 2} y={y + 43} textAnchor="middle" className="sub">{days(visits[name].median_days)}</text>}
            </g>
          ))}
        </svg>
      </div>
      <ul className="legend">
        <li><i className="customer" />Waiting for the customer</li>
        <li><i className="bank" />Waiting for the bank</li>
        <li><i className="both" />Either</li>
        <li>Thicker lines carry more applications. Routes used by under 2.5% are left out. Times are medians.</li>
      </ul>
      <section aria-labelledby="next">
        <div className="row">
          <h2 id="next">After this status</h2>
          <label>Status{" "}
            <select value={picked} onChange={(e) => pick(e.target.value)}>
              {Object.keys(places).filter((n) => visits[n]).map((n) => <option key={n}>{n}</option>)}
            </select>
          </label>
        </div>
        <Table head={["Next status", "Times", "Share", "Median wait", "Slowest tenth wait over"]}
          rows={next.map((f) => [f.target, count(f.times), `${((f.times / total) * 100).toFixed(1)}%`, days(f.median_days), days(f.p90_days)])} />
      </section>
    </>
  );
}

export function Table({ head, rows }: { head: string[]; rows: (string | number)[][] }) {
  return (
    <div className="scroll" role="region" aria-label={`${head[0]} table`} tabIndex={0}>
      <table>
        <thead><tr>{head.map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead>
        <tbody>{rows.map((r) => <tr key={r.join("|")}>{r.map((c, i) => (i ? <td key={i}>{c}</td> : <th key={i} scope="row">{c}</th>))}</tr>)}</tbody>
      </table>
    </div>
  );
}
