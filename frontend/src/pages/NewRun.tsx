import { FormEvent, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, Profile } from "../api";

export default function NewRun() {
  const nav = useNavigate();
  const [profiles, setProfiles] = useState<Profile[]>([]);
  const [profileId, setProfileId] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  useEffect(() => {
    api.profiles().then((ps) => {
      setProfiles(ps);
      if (ps.length) setProfileId(ps[0].id);
    });
  }, []);
  const profile = profiles.find((p) => p.id === profileId);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setErr("");
    setBusy(true);
    try {
      const fd = new FormData(e.currentTarget);
      const due = fd.get("due") as string;
      fd.set("due", due ? due.replace("T", " ") : "");
      const run = await api.createRun(fd);
      nav(`/runs/${run.id}`);
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="narrow">
      <h1>New grading run</h1>
      <p className="muted">
        Upload the zip from Blackboard (Grade Center, column menu, Assignment File Download). The tool picks the right
        attempt for each student, checks lateness and counts words before anything is graded.
      </p>
      <form className="card form" onSubmit={submit}>
        <label>
          Rubric
          <select name="profile_id" value={profileId} onChange={(e) => setProfileId(e.target.value)}>
            {profiles.map((p) => (
              <option key={p.id} value={p.id}>{p.name}</option>
            ))}
          </select>
        </label>
        <div className="two">
          <label>
            Assignment name
            <input name="assignment_name" placeholder="Email Memo - Company C" required />
          </label>
          <label>
            Section
            <input name="section" placeholder="B2" />
          </label>
        </div>
        <div className="two">
          <label>
            Due date and time
            <input name="due" type="datetime-local" />
          </label>
          <label>
            Grace period (minutes)
            <input name="grace" type="number" defaultValue={60} min={0} />
          </label>
        </div>
        <div className="two">
          <label>
            Target word count
            <input name="word_target" type="number" defaultValue={profile?.word_target ?? 500} key={profileId} />
          </label>
          <label>
            Tolerance
            <select name="tolerance" defaultValue="0.1">
              <option value="0.1">+/- 10%</option>
              <option value="0.15">+/- 15%</option>
              <option value="0.2">+/- 20%</option>
            </select>
          </label>
        </div>
        <label>
          Companies students analysed <span className="muted small">(comma separated; drives the company-by-company structure check)</span>
          <input name="entities" placeholder="Claude, Gemini, Copilot, Perplexity" />
        </label>
        <label>
          Which attempt to grade
          <select name="round_name" defaultValue="initial">
            <option value="initial">First grading: last attempt on or before the due date</option>
            <option value="resubmit">Resubmissions: latest attempt after the graded one</option>
          </select>
        </label>
        <label>
          Notes for the grader <span className="muted small">(optional; e.g. the audience, special instructions)</span>
          <textarea name="instructions" rows={3} />
        </label>
        <label>
          Blackboard export (.zip)
          <input name="submissions" type="file" accept=".zip,.docx,.pdf" required />
        </label>
        <label>
          Roster <span className="muted small">(optional: CSV, or the Blackboard roster pasted into .docx/.txt; used to spell names and find who did not submit)</span>
          <input name="roster" type="file" accept=".csv,.docx,.txt" />
        </label>
        {err && <p className="error">{err}</p>}
        <button className="primary" disabled={busy}>{busy ? "Reading submissions…" : "Upload and check"}</button>
        <p className="muted small">
          Uploaded files are deleted once their text is extracted. Only the extracted text and the grades are stored.
        </p>
      </form>
    </section>
  );
}
