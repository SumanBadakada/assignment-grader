import { useEffect, useState } from "react";
import { api, Profile } from "../api";

export default function Profiles() {
  const [profiles, setProfiles] = useState<Profile[]>([]);
  const [sel, setSel] = useState<string>("");
  const [text, setText] = useState("");
  const [msg, setMsg] = useState("");

  const load = () =>
    api.profiles().then((ps) => {
      setProfiles(ps);
      const cur = ps.find((p) => p.id === sel) || ps[0];
      if (cur) {
        setSel(cur.id);
        setText(JSON.stringify(cur, null, 2));
      }
    });
  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function save() {
    setMsg("");
    try {
      const p = JSON.parse(text) as Profile;
      if (!p.id) throw new Error("The profile needs an id");
      await api.saveProfile(p);
      setSel(p.id);
      setMsg("Saved. New runs use it; existing runs keep the rubric they started with.");
      load();
    } catch (e) {
      setMsg((e as Error).message);
    }
  }

  return (
    <section>
      <h1>Rubrics</h1>
      <p className="muted">
        Each rubric is a profile: criteria, mark levels, how the overall grade is worked out, and hard rules. To add a
        new assignment, pick the closest one, change its <code>id</code> and edit. Canaries are planted words from a
        prompt injection, for example <code>{`{"word": "lighthouse", "where": "last_paragraph"}`}</code>.
      </p>
      <div className="row gap wrap">
        {profiles.map((p) => (
          <button key={p.id} className={p.id === sel ? "chip active" : "chip"} onClick={() => { setSel(p.id); setText(JSON.stringify(p, null, 2)); }}>
            {p.name}
          </button>
        ))}
      </div>
      <textarea className="code" rows={30} value={text} onChange={(e) => setText(e.target.value)} spellCheck={false} />
      <div className="row gap">
        <button className="primary" onClick={save}>Save rubric</button>
        {msg && <span className="small">{msg}</span>}
      </div>
    </section>
  );
}
