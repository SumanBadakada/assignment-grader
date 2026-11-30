import { FormEvent, useState } from "react";
import { api, Me } from "../api";

export default function Login({ onLogin }: { onLogin: (m: Me) => void }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState("");

  async function submit(e: FormEvent) {
    e.preventDefault();
    setErr("");
    try {
      await api.login(email, password);
      onLogin(await api.me());
    } catch (e) {
      setErr((e as Error).message);
    }
  }

  return (
    <div className="login">
      <form className="card" onSubmit={submit}>
        <h1>Assignment Grader</h1>
        <p className="muted">Questrom communications courses. Sign in with the account your administrator set up.</p>
        <label>
          Email
          <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoFocus required />
        </label>
        <label>
          Password
          <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} required />
        </label>
        {err && <p className="error">{err}</p>}
        <button className="primary" type="submit">Sign in</button>
      </form>
    </div>
  );
}
