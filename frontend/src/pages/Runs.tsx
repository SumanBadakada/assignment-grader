import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, Run } from "../api";

export default function Runs() {
  const [runs, setRuns] = useState<Run[] | null>(null);
  const [err, setErr] = useState("");
  useEffect(() => {
    api.runs().then(setRuns).catch((e) => setErr(e.message));
  }, []);

  if (err) return <p className="error">{err}</p>;
  if (!runs) return <p className="muted">Loading…</p>;

  return (
    <section>
      <div className="row between">
        <h1>Grading runs</h1>
        <Link className="button primary" to="/new">New run</Link>
      </div>
      {runs.length === 0 ? (
        <div className="card empty">
          <p>No runs yet. Start one by uploading a Blackboard assignment export.</p>
          <Link className="button primary" to="/new">Upload an export</Link>
        </div>
      ) : (
        <table className="grid">
          <thead>
            <tr>
              <th>Assignment</th>
              <th>Section</th>
              <th>Rubric</th>
              <th>Students</th>
              <th>Graded</th>
              <th>Approved</th>
              <th>Status</th>
              <th>Created</th>
            </tr>
          </thead>
          <tbody>
            {runs.map((r) => (
              <tr key={r.id}>
                <td><Link to={`/runs/${r.id}`}>{r.assignment_name || `Run ${r.id}`}</Link></td>
                <td>{r.section}</td>
                <td className="small">{r.profile.name}</td>
                <td>{r.counts?.total}</td>
                <td>{r.counts?.graded}{r.counts?.errors ? <span className="pill bad"> {r.counts.errors} errors</span> : null}</td>
                <td>{r.counts?.approved}</td>
                <td><span className={`pill ${r.status}`}>{r.status.replace("_", " ")}</span></td>
                <td className="small muted">{new Date(r.created_at).toLocaleString()}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
