import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, Run, Submission } from "../api";
import { markClass } from "./RunPage";

export default function StudentPage() {
  const { id, sid } = useParams();
  const runId = Number(id);
  const subId = Number(sid);
  const nav = useNavigate();
  const [run, setRun] = useState<Run | null>(null);
  const [sub, setSub] = useState<Submission | null>(null);
  const [feedback, setFeedback] = useState("");
  const [saved, setSaved] = useState("");
  const [err, setErr] = useState("");

  const load = useCallback(async () => {
    try {
      const [r, s] = await Promise.all([api.run(runId), api.submission(subId)]);
      setRun(r);
      setSub(s);
      setFeedback(s.feedback || "");
    } catch (e) {
      setErr((e as Error).message);
    }
  }, [runId, subId]);
  useEffect(() => {
    load();
  }, [load]);
  useEffect(() => {
    if (sub?.status !== "grading" && sub?.status !== "pending") return;
    const t = setInterval(load, 2500);
    return () => clearInterval(t);
  }, [sub?.status, load]);

  if (err) return <p className="error">{err}</p>;
  if (!run || !sub) return <p className="muted">Loading…</p>;
  const p = run.profile;
  const subs = run.submissions || [];
  const idx = subs.findIndex((s) => s.id === sub.id);
  const next = subs[idx + 1];
  const prev = subs[idx - 1];
  const m = sub.metrics || {};
  const sig = sub.signals || {};
  const aiByKey = Object.fromEntries((sub.ai_result?.criteria || []).map((c) => [c.key, c]));

  async function setMark(key: string, mark: string) {
    await api.patch(sub!.id, { marks: { [key]: mark } });
    load();
  }
  async function saveFeedback() {
    await api.patch(sub!.id, { feedback });
    setSaved("Saved");
    setTimeout(() => setSaved(""), 1500);
    load();
  }
  async function approve(v: boolean) {
    if (feedback !== sub!.feedback) await api.patch(sub!.id, { feedback });
    await api.patch(sub!.id, { approved: v });
    if (v && next) nav(`/runs/${run!.id}/students/${next.id}`);
    else load();
  }

  return (
    <section>
      <div className="row between">
        <div>
          <Link to={`/runs/${run.id}`} className="small">← {run.assignment_name || "Run"}</Link>
          <h1>{sub.full_name}</h1>
          <p className="muted small">
            {sub.submitted ? `Submitted ${sub.submitted.slice(0, 16)}` : "No timestamp"} ·{" "}
            {sub.late_status !== "On-time" ? <span className="pill bad">{sub.late_status}</span> : "On time"} ·{" "}
            {sig.word_count ?? "?"} words (target {run.word_target}) {sub.attempt_note && `· ${sub.attempt_note}`}
          </p>
        </div>
        <div className="row gap">
          {prev && <Link className="button" to={`/runs/${run.id}/students/${prev.id}`}>Previous</Link>}
          {next && <Link className="button" to={`/runs/${run.id}/students/${next.id}`}>Next</Link>}
        </div>
      </div>

      {sub.status !== "graded" ? (
        <div className="card">
          <p>
            Status: <strong>{sub.status}</strong> {sub.error && <span className="error">{sub.error}</span>}
          </p>
          {sub.status !== "skipped" && (
            <button className="primary" onClick={async () => { await api.grade(run.id, { submission_ids: [sub.id], only_ungraded: false }); load(); }}>
              Grade this student
            </button>
          )}
        </div>
      ) : null}

      <div className="split">
        <div className="card memo">
          <h3>Memo</h3>
          {sig.subject_line && <p><strong>Subject:</strong> {sig.subject_line}</p>}
          <div className="memo-text">
            {(sig.full_text || "").split("\n").map((line: string, i: number) => (
              <p key={i} className={(sig.headlines || []).includes(line) ? "headline" : ""}>{line}</p>
            ))}
          </div>
        </div>

        <div className="stack">
          {sub.status === "graded" && (
            <>
              <div className="card">
                <div className="row between">
                  <h3>Overall: {sub.overall}</h3>
                  <span className="small muted">{sub.confidence} confidence</span>
                </div>
                <p className="small muted">{sub.overall_detail}</p>
                {sub.flags?.length > 0 && (
                  <div className="banner warn small">
                    <ul>{sub.flags.map((f, i) => <li key={i}>{f}</li>)}</ul>
                  </div>
                )}
                <table className="grid compact">
                  <tbody>
                    {p.criteria.map((c) => {
                      const ai = aiByKey[c.key];
                      const changed = sub.ai_marks?.[c.key] && sub.ai_marks[c.key] !== sub.marks[c.key];
                      return (
                        <tr key={c.key}>
                          <td>
                            <strong>{c.label}</strong>
                            {ai && <div className="quote">“{ai.evidence_quote}”</div>}
                            {ai && <div className="small muted">{ai.rationale}</div>}
                          </td>
                          <td>
                            <select className={markClass(p.levels, sub.marks[c.key])} value={sub.marks[c.key] || ""} onChange={(e) => setMark(c.key, e.target.value)}>
                              {p.levels.map((l) => <option key={l}>{l}</option>)}
                            </select>
                            {changed && <div className="small muted">AI: {sub.ai_marks[c.key]}</div>}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>

              <div className="card">
                <div className="row between">
                  <h3>Feedback</h3>
                  <span className="small muted">{saved}</span>
                </div>
                <textarea rows={12} value={feedback} onChange={(e) => setFeedback(e.target.value)} />
                <div className="row gap wrap">
                  <button onClick={saveFeedback} disabled={feedback === sub.feedback}>Save</button>
                  {sub.approved ? (
                    <button onClick={() => approve(false)}>Unapprove</button>
                  ) : (
                    <button className="primary" onClick={() => approve(true)}>Approve{next ? " and next" : ""}</button>
                  )}
                  <a className="button" href={`/api/submissions/${sub.id}/feedback.docx`}>Download .docx</a>
                  {sub.feedback !== sub.ai_feedback && (
                    <button className="link" onClick={() => setFeedback(sub.ai_feedback)}>Restore AI draft</button>
                  )}
                  <button
                    className="link"
                    onClick={async () => {
                      if (window.confirm("Regrade this student? Your edits to marks and feedback will be replaced.")) {
                        await api.grade(run.id, { submission_ids: [sub.id], only_ungraded: false });
                        load();
                      }
                    }}
                  >
                    Regrade
                  </button>
                </div>
              </div>
            </>
          )}

          <div className="card">
            <h3>Writing metrics</h3>
            <p className="small muted">Computed by code, citations excluded.</p>
            <div className="metrics">
              <Metric label="Words" value={sig.word_count} />
              <Metric label="Avg words / sentence" value={m.avg_words_per_sentence} />
              <Metric label="Passive sentences" value={m.passive_pct != null ? `${m.passive_pct}%` : undefined} />
              <Metric label="Grade level" value={m.grade_level} />
              <Metric label="Footnotes" value={m.footnotes ?? sig.footnote_count} />
              <Metric label="In-text citations" value={m.intext_citations} />
            </div>
            {m.passive_examples?.length > 0 && (
              <details>
                <summary className="small">Passive sentences</summary>
                <ul className="small">{m.passive_examples.map((s: string, i: number) => <li key={i}>{s}</li>)}</ul>
              </details>
            )}
          </div>

          {(sub.ai_result?.categories?.length ?? 0) > 0 && (
            <div className="card">
              <h3>Evidence by category</h3>
              {sub.ai_result.main_idea && <p className="small"><strong>Main idea:</strong> {sub.ai_result.main_idea}</p>}
              <table className="grid compact">
                <thead><tr><th>Category</th><th>Evidence</th><th>Sources</th><th>Supports headline</th></tr></thead>
                <tbody>
                  {sub.ai_result.categories!.map((c, i) => (
                    <tr key={i}>
                      <td className="small">{c.headline}{c.note && <div className="muted">{c.note}</div>}</td>
                      <td>{c.evidence_count}</td>
                      <td>{c.unique_sources}</td>
                      <td className={c.relevance === "weak" ? "m-low" : c.relevance === "partial" ? "m-mid" : "m-top"}>{c.relevance}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {sub.ai_result.structure_overlap && <p className="small"><strong>Overlap:</strong> {sub.ai_result.structure_overlap}</p>}
            </div>
          )}
        </div>
      </div>
    </section>
  );
}

function Metric({ label, value }: { label: string; value: unknown }) {
  return (
    <div className="metric">
      <div className="v">{value === undefined || value === null ? "–" : String(value)}</div>
      <div className="l">{label}</div>
    </div>
  );
}
