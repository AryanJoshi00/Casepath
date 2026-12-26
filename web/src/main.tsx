import "@fontsource-variable/figtree";
import { StrictMode, useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { ProcessMap, Table } from "./Map";
import { Silence } from "./Silence";
import "./style.css";
import { count, days, percent, side, type Application, type Final, type Results, type WhatIf } from "./types";

async function get<T>(url: string): Promise<T> {
  const answer = await fetch(url);
  if (!answer.ok) throw new Error(answer.status === 404 ? "No application has that number." : "The server could not answer. Try again.");
  return answer.json() as Promise<T>;
}

function Overview({ process }: Results) {
  const o = process.overview;
  const share = (n: number) => percent(n / o.applications);
  return (
    <>
      <h1>Most of the wait is for the customer, and {share(process.silence.cancelled_on_day_30)} of applications end in silence</h1>
      <p className="lead">
        {count(o.applications)} applications made in one year: {share(o.approved)} approved, {share(o.cancelled)} cancelled, {share(o.denied)} denied.
        Half of the approved ones took more than {days(o.approved_median_days)}.
      </p>
      <ProcessMap process={process} />
      <h2>Most common routes</h2>
      <p>There are {process.variants.different_paths} different routes. These ten cover {percent(process.variants.top_share)} of applications.</p>
      <Table head={["Route", "Applications", "Median time"]} rows={process.variants.top.map((v) => [v.path.replaceAll(" > ", " → "), count(v.applications), days(v.median_days)])} />
    </>
  );
}

function Time({ process }: Results) {
  const [status, setStatus] = useState("Documents being checked");
  const [limit, setLimit] = useState(2);
  const [answer, setAnswer] = useState<WhatIf>();
  const [problem, setProblem] = useState("");
  useEffect(() => {
    let current = true;
    const wait = setTimeout(() => {
      get<WhatIf>(`/api/what-if?${new URLSearchParams({ status, limit_days: String(limit) })}`)
        .then((a) => { if (current) { setAnswer(a); setProblem(""); } })
        .catch((e: Error) => { if (current) setProblem(e.message); });
    }, 120);
    return () => { current = false; clearTimeout(wait); };
  }, [status, limit]);
  const parts = process.waiting.approved_mean_days;
  const total = parts.reduce((sum, p) => sum + p.mean_days, 0);
  const docs = process.documents;
  return (
    <>
      <h1>An approved loan spends {percent(parts.find((p) => p.waits_on === "customer")!.mean_days / total)} of its time waiting for the customer</h1>
      <figure>
        <figcaption>Average days per approved application, {total.toFixed(1)} in all</figcaption>
        <div className="stack">
          {parts.map((p) => <div key={p.waits_on} className={p.waits_on} style={{ flexGrow: p.mean_days }} />)}
        </div>
        <ul className="legend">{parts.map((p) => <li key={p.waits_on}><i className={p.waits_on} />{side[p.waits_on]}: {p.mean_days.toFixed(1)} days</li>)}</ul>
      </figure>
      <h2>What if one wait were shorter?</h2>
      <p>This replays every approved application with waits in one status cut to a limit. It assumes nothing else changes, so treat it as the most you could gain.</p>
      <div className="ask">
        <label>Status
          <select value={status} onChange={(e) => setStatus(e.target.value)}>
            {["Being completed", "Offer sent", "Documents being checked", "Documents missing"].map((s) => <option key={s}>{s}</option>)}
          </select>
        </label>
        <label>Never longer than {days(limit)}
          <input type="range" min="0.5" max="14" step="0.5" value={limit} onChange={(e) => setLimit(Number(e.target.value))} />
        </label>
      </div>
      {problem && <p role="alert" className="problem">{problem}</p>}
      {answer && (
        <dl className="answer" aria-live="polite">
          <div><dt>Median</dt><dd>{answer.median_before.toFixed(1)} → <b>{answer.median_after.toFixed(1)} days</b></dd></div>
          <div><dt>Slowest tenth take over</dt><dd>{answer.p90_before.toFixed(1)} → <b>{answer.p90_after.toFixed(1)} days</b></dd></div>
          <div><dt>Applications that change</dt><dd>{count(answer.changed)} of {count(answer.applications)}</dd></div>
        </dl>
      )}
      <h2>Time in each status</h2>
      <Table head={["Status", "Waiting for", "Visits", "Median", "Slowest tenth wait over"]}
        rows={process.waiting.by_status.map((w) => [w.status, side[w.waits_on], count(w.visits), days(w.median_days), days(w.p90_days)])} />
      <h2>Asking again for documents costs days</h2>
      <p>
        It is tempting to say that asking again helps, because {percent(docs.all_applications.find((a) => a.asked_again)?.approved_share ?? 0)} of those applications are approved
        against {percent(docs.all_applications.find((a) => !a.asked_again)?.approved_share ?? 0)} of the rest. That is a trap: customers who never replied were never asked.
        The table only compares applications whose documents arrived. Even here, staying long enough to be asked twice is itself a sign of an interested customer.
      </p>
      <Table head={["Times asked again", "Applications", "Approved", "Median time from first check to approval"]}
        rows={docs.after_documents_arrive.map((d) => [d.requests === 4 ? "4 or more" : d.requests, count(d.applications), percent(d.approved_share), days(d.median_days_to_approval)])} />
      <h2>Checks against a written process</h2>
      <p>The bank’s own rules are not public. These are questions to ask, not proof that anything went wrong.</p>
      <Table head={["Check", "Found", "Out of", "What it may mean"]} rows={process.rules.map((r) => [r.rule, count(r.applications), count(r.of), r.note])} />
    </>
  );
}

function Warning({ early_warning: e }: Results) {
  const final = e.final?.[e.chosen] as Final | undefined;
  if (!final || !e.final) return <h1>The final test has not been scored</h1>;
  const [w, h] = [420, 360];
  const at = (v: number) => 45 + (v / 0.8) * (w - 65);
  const up = (v: number) => h - 40 - (v / 0.8) * (h - 60);
  return (
    <>
      <h1>Who will stay silent is hard to predict from this data</h1>
      <p className="lead">
        One week after the offer, the best method scored {final.auc.toFixed(2)} on a scale where 0.50 is guessing and 1.00 is perfect
        (95% range {final.auc_range[0].toFixed(2)} to {final.auc_range[1].toFixed(2)}). That is a weak signal: enough to order a call list, not to decide about a customer.
      </p>
      <dl className="answer">
        <div><dt>Cancelled among everyone</dt><dd><b>{percent(e.final.cancelled_share)}</b></dd></div>
        <div><dt>Cancelled among the riskiest fifth</dt><dd><b>{percent(final.riskiest_fifth.cancelled_share)}</b></dd></div>
        <div><dt>Applications tested, once</dt><dd><b>{count(e.final.applications)}</b></dd></div>
      </dl>
      <div className="split">
        <figure>
          <figcaption>Predicted against actual cancellations, by tenth</figcaption>
          <svg viewBox={`0 0 ${w} ${h}`} className="chart" role="img" aria-label="Predicted and actual cancellation rates. The table has the same numbers.">
            {[0, 0.2, 0.4, 0.6, 0.8].map((v) => (
              <g key={v}><line x1={at(0)} x2={at(0.8)} y1={up(v)} y2={up(v)} className="grid" /><text x={at(0) - 8} y={up(v) + 4} textAnchor="end">{percent(v)}</text><text x={at(v)} y={h - 20} textAnchor="middle">{percent(v)}</text></g>
            ))}
            <line x1={at(0)} y1={up(0)} x2={at(0.8)} y2={up(0.8)} className="cross" />
            <text x={at(0.68)} y={up(0.74)} textAnchor="end">Perfect</text>
            <text x={at(0.4)} y={h - 3} textAnchor="middle">Predicted</text>
            {final.calibration.map((c) => <circle key={c.predicted} cx={at(c.predicted)} cy={up(c.actual)} r="6" className="dot replied"><title>{`Predicted ${percent(c.predicted)}, actual ${percent(c.actual)}`}</title></circle>)}
          </svg>
        </figure>
        <Table head={["Predicted", "Actual", "Applications"]} rows={final.calibration.map((c) => [percent(c.predicted, 1), percent(c.actual, 1), count(c.applications)])} />
      </div>
      <h2>Methods compared before the final test</h2>
      <Table head={["Method", "Log loss (lower is better)", "AUC"]} rows={Object.entries(e.scores).map(([name, s]) => [name + (name === e.chosen ? " (chosen)" : ""), s.log_loss.toFixed(4), s.auc.toFixed(3)])} />
      <h2>The result that was too good</h2>
      <p>
        On the real log, the first version scored 0.84. The credit score was giving away the answer: the bank’s system fills it in after an offer is accepted, but stores it on the
        earlier “offer created” event. It is now banned as an input, along with two fields like it.
      </p>
    </>
  );
}

function Cases() {
  const [examples, setExamples] = useState<{ outcome: string; case_id: string }[]>([]);
  const [text, setText] = useState("");
  const [found, setFound] = useState<Application>();
  const [problem, setProblem] = useState("");
  const latest = useRef("");
  const open = (id: string) => {
    latest.current = id;
    setText(id);
    get<Application>(`/api/applications/${encodeURIComponent(id)}`).then(
      (a) => { if (latest.current === id) { setFound(a); setProblem(""); } },
      (e: Error) => { if (latest.current === id) { setFound(undefined); setProblem(e.message); } },
    );
  };
  useEffect(() => {
    get<typeof examples>("/api/examples").then((list) => { setExamples(list); if (list[0]) open(list[0].case_id); }, (e: Error) => setProblem(e.message));
  }, []);
  return (
    <>
      <h1>Follow one application</h1>
      <form onSubmit={(e) => { e.preventDefault(); if (text.trim()) open(text.trim()); }}>
        <label>Application number <input value={text} onChange={(e) => setText(e.target.value)} /></label>
        <button>Open</button>
      </form>
      <p className="row">Typical examples: {examples.map((x) => <button key={x.outcome} type="button" onClick={() => open(x.case_id)}>{x.outcome}</button>)}</p>
      {problem && <p role="alert" className="problem">{problem}</p>}
      {found && (
        <section aria-label="Application">
          <h2>{found.outcome} after {days(found.days)}</h2>
          <p>{found.application_type}, {found.loan_goal.toLowerCase()}, €{count(found.requested_amount)} requested</p>
          <ol className="steps">
            {found.steps.map((s, i) => (
              <li key={i} className={s.waits_on ?? "end"}>
                <time>{s.at}</time><b>{s.status}</b>
                {s.days !== null && s.waits_on && <span>{days(s.days)}{s.waits_on !== "both" && `, waiting for the ${s.waits_on}`}</span>}
              </li>
            ))}
          </ol>
        </section>
      )}
    </>
  );
}

const pages = { map: ["Map", Overview], time: ["Time", Time], silence: ["Silence", Silence], warning: ["Early warning", Warning], cases: ["Applications", Cases] } as const;
type Page = keyof typeof pages;
const here = (): Page => { const name = location.hash.slice(1); return name in pages ? (name as Page) : "map"; };

function App() {
  const [page, setPage] = useState(here);
  const [results, setResults] = useState<Results>();
  const [problem, setProblem] = useState("");
  const main = useRef<HTMLElement>(null);
  useEffect(() => {
    const move = () => { setPage(here()); scrollTo(0, 0); main.current?.focus({ preventScroll: true }); };
    addEventListener("hashchange", move);
    get<Results>("/api/results").then(setResults, (e: Error) => setProblem(e.message));
    return () => removeEventListener("hashchange", move);
  }, []);
  const View = pages[page][1] as (props: Results) => React.ReactNode;
  return (
    <>
      <header>
        <strong>Casepath</strong>
        <nav aria-label="Pages">{(Object.keys(pages) as Page[]).map((k) => <a key={k} href={`#${k}`} aria-current={k === page ? "page" : undefined}>{pages[k][0]}</a>)}</nav>
      </header>
      {results?.invented && <aside className="banner" aria-label="Notice">This is an invented log for testing, not bank data.</aside>}
      <main ref={main} tabIndex={-1}>
        {problem ? <p role="alert" className="problem">{problem}</p> : results ? <View {...results} /> : <p>Loading…</p>}
      </main>
      <footer>Data: van Dongen, B. (2017). BPI Challenge 2017. 4TU.ResearchData. <a href="https://doi.org/10.4121/uuid:5f3067df-f10b-45da-b98b-86ae4c7a310b">doi.org/10.4121/uuid:5f3067df</a>. For non-commercial use.</footer>
    </>
  );
}

createRoot(document.getElementById("root")!).render(<StrictMode><App /></StrictMode>);
