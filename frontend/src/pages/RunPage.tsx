import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, Run, SubSummary } from "../api";

type Tab = "students" | "triage" | "criterion" | "intake";

export function markClass(profileLevels: string[], mark?: string) {
  if (!mark) return "";
  const i = profileLevels.indexOf(mark);
  return i === 0 ? "m-top" : i === profileLevels.length - 1 ? "m-low" : "m-mid";
}

export default function RunPage() {
  const { id } = useParams();
  const runId = Number(id);
  const nav = useNavigate();
  const [run, setRun] = useState<Run | null>(null);
  const [err, setErr] = useState("");
  const [msg, setMsg] = useState("");
  const [tab, setTab] = useState<Tab>("students");

  const load = useCallback(() => api.run(runId).then(setRun).catch((e) => setErr(e.message)), [runId]);
  useEffect(() => {
    load();
  }, [load]);
  useEffect(() => {
    if (run?.status !== "grading") return;
    const t = setInterval(load, 2500);
    return () => clearInterval(t);
  }, [run?.status, load]);

  if (err) return <p className="error">{err}</p>;
  if (!run) return <p className="muted">Loading…</p>;
  const subs = run.submissions || [];
  const p = run.profile;
  const graded = subs.filter((s) => s.status === "graded").length;
  const errors = subs.filter((s) => s.status === "error").length;
  const gradable = subs.filter((s) => s.status !== "skipped").length;
  const approved = subs.filter((s) => s.approved).length;

  async function grade(onlyUngraded = true, ids?: number[]) {
    setMsg("");
    try {
      const r = await api.grade(runId, { only_ungraded: onlyUngraded, submission_ids: ids });
      setMsg(`${r.queued} queued for grading.`);
      load();
    } catch (e) {
      setMsg((e as Error).message);
    }
  }

  return (
    <section>
      <div className="row between">
        <div>
          <h1>{run.assignment_name || `Run ${run.id}`} {run.section && <span className="muted">· {run.section}</span>}</h1>
          <p className="muted small">
            {p.name} · due {run.due || "not set"} · {run.word_target} words · {run.round_name === "resubmit" ? "resubmissions" : "first grading"}
            {run.entities?.length ? ` · companies: ${run.entities.join(", ")}` : ""}
          </p>
        </div>
        <div className="row gap">
          <button className="primary" onClick={() => grade(true)} disabled={run.status === "grading"}>
            {graded === 0 ? "Grade all" : "Grade remaining"}
          </button>
          {errors > 0 && <button onClick={() => grade(false, subs.filter((s) => s.status === "error").map((s) => s.id))}>Retry errors</button>}
          <a className={`button ${approved ? "" : "disabled"}`} href={approved ? `/api/runs/${run.id}/export.zip?approved_only=true` : undefined}>
            Export approved ({approved})
          </a>
        </div>
      </div>

      <div className="progress">
        <div style={{ width: `${gradable ? (100 * graded) / gradable : 0}%` }} />
      </div>
      <p className="small muted">
        {graded} of {gradable} graded · {approved} approved{errors ? ` · ${errors} errors` : ""}
        {run.status === "grading" && " · grading…"} {msg && <strong> {msg}</strong>}
      </p>
      {run.missing?.length > 0 && (
        <div className="banner warn">On the roster with no submission: {run.missing.join("; ")}</div>
      )}

      <div className="tabs">
        {(["students", "triage", "criterion", "intake"] as Tab[]).map((t) => (
          <button key={t} className={tab === t ? "active" : ""} onClick={() => setTab(t)}>
            {{ students: "Students", triage: "Review first", criterion: "By criterion", intake: "Intake report" }[t]}
          </button>
        ))}
      </div>

      {tab === "students" && <StudentsTable run={run} subs={subs} />}
      {tab === "triage" && <Triage run={run} subs={subs} />}
      {tab === "criterion" && <ByCriterion run={run} subs={subs} onChange={load} />}
      {tab === "intake" && (
        <div className="card">
          <pre className="report">{run.intake_report}</pre>
          <button
            className="danger"
            onClick={async () => {
              if (window.confirm("Delete this run and all its grades? This cannot be undone.")) {
                await api.deleteRun(run.id);
                nav("/");
              }
            }}
          >
            Delete run
          </button>
        </div>
      )}
    </section>
  );
}

function StudentsTable({ run, subs }: { run: Run; subs: SubSummary[] }) {
  const p = run.profile;
  return (
    <div className="scroll">
      <table className="grid">
        <thead>
          <tr>
            <th>Student</th>
            <th>Words</th>
            <th>Submitted</th>
            {p.criteria.map((c) => (
              <th key={c.key} className="small" title={c.label}>{c.label.split(" (")[0]}</th>
            ))}
            <th>Overall</th>
            <th>Conf.</th>
            <th>Flags</th>
            <th>Approved</th>
          </tr>
        </thead>
        <tbody>
          {subs.map((s) => (
            <tr key={s.id}>
              <td>
                <Link to={`/runs/${run.id}/students/${s.id}`}>{s.full_name}</Link>
                {s.attempts > 1 && <div className="small muted">{s.attempts} attempts</div>}
              </td>
              <td>{s.word_count ?? ""}</td>
              <td className="small">
                {s.late_status !== "On-time" ? <span className="pill bad">{s.late_status}</span> : "On time"}
              </td>
              {s.status === "graded" ? (
                p.criteria.map((c) => (
                  <td key={c.key} className={markClass(p.levels, s.marks[c.key])}>{s.marks[c.key]}</td>
                ))
              ) : (
                <td colSpan={p.criteria.length} className={s.status === "error" || s.status === "skipped" ? "error small" : "muted small"}>
                  {s.status === "skipped" ? `Not readable: ${s.error}` : s.status === "error" ? s.error : s.status}
                </td>
              )}
              <td><strong>{s.overall}</strong></td>
              <td className="small">{s.confidence}</td>
              <td>{s.flags?.length ? <span className="pill warn">{s.flags.length}</span> : ""}</td>
              <td>{s.approved ? "✓" : ""}{s.edited ? <span className="small muted"> edited</span> : ""}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Triage({ run, subs }: { run: Run; subs: SubSummary[] }) {
  const p = run.profile;
  const list = useMemo(() => {
    const score = (s: SubSummary) =>
      (s.status === "error" || s.status === "skipped" ? 0 : 10) +
      (Object.values(s.marks || {}).includes(p.failing_level) ? 0 : 3) +
      (s.confidence === "Low" ? 0 : s.confidence === "Medium" ? 1 : 2) +
      (s.flags?.length ? 0 : 2);
    return subs.filter((s) => !s.approved).sort((a, b) => score(a) - score(b));
  }, [subs, p.failing_level]);

  if (!list.length) return <div className="card empty">Everything is approved.</div>;
  return (
    <div className="stack">
      {list.map((s) => (
        <Link key={s.id} to={`/runs/${run.id}/students/${s.id}`} className="card triage">
          <div className="row between">
            <strong>{s.full_name}</strong>
            <span>{s.overall || s.status} {s.confidence && <span className="muted small">· {s.confidence} confidence</span>}</span>
          </div>
          {s.error && <p className="error small">{s.error}</p>}
          {s.flags?.length > 0 && (
            <ul className="small">{s.flags.map((f, i) => <li key={i}>{f}</li>)}</ul>
          )}
        </Link>
      ))}
    </div>
  );
}

function ByCriterion({ run, subs, onChange }: { run: Run; subs: SubSummary[]; onChange: () => void }) {
  const p = run.profile;
  const [key, setKey] = useState(p.criteria[0]?.key);
  const [details, setDetails] = useState<Record<number, { quote: string; rationale: string }>>({});
  const graded = subs.filter((s) => s.status === "graded");
  const crit = p.criteria.find((c) => c.key === key)!;

  useEffect(() => {
    let alive = true;
    Promise.all(graded.map((s) => api.submission(s.id))).then((full) => {
      if (!alive) return;
      const d: Record<number, { quote: string; rationale: string }> = {};
      for (const f of full) {
        const c = f.ai_result?.criteria?.find((x) => x.key === key);
        d[f.id] = { quote: c?.evidence_quote || "", rationale: c?.rationale || "" };
      }
      setDetails(d);
    });
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, graded.length]);

  const counts = p.levels.map((l) => graded.filter((s) => s.marks[key] === l).length);

  return (
    <div>
      <div className="row gap wrap">
        {p.criteria.map((c) => (
          <button key={c.key} className={c.key === key ? "active chip" : "chip"} onClick={() => setKey(c.key)}>
            {c.label.split(" (")[0]}
          </button>
        ))}
      </div>
      <div className="card small">
        {p.levels.map((l, i) => (
          <div key={l}><strong>{l}</strong> ({counts[i]}): {crit.descriptors?.[l]}</div>
        ))}
      </div>
      <table className="grid">
        <thead>
          <tr><th>Student</th><th>Mark</th><th>Line the mark rests on</th><th>Why</th></tr>
        </thead>
        <tbody>
          {graded.map((s) => (
            <tr key={s.id}>
              <td><Link to={`/runs/${run.id}/students/${s.id}`}>{s.full_name}</Link></td>
              <td>
                <select
                  className={markClass(p.levels, s.marks[key])}
                  value={s.marks[key] || ""}
                  onChange={async (e) => {
                    await api.patch(s.id, { marks: { [key]: e.target.value } });
                    onChange();
                  }}
                >
                  {p.levels.map((l) => <option key={l}>{l}</option>)}
                </select>
              </td>
              <td className="quote">{details[s.id]?.quote}</td>
              <td className="small">{details[s.id]?.rationale}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
