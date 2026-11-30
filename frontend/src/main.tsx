import React, { useEffect, useState } from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter, Link, Navigate, Route, Routes } from "react-router-dom";
import { api, Me } from "./api";
import "./styles.css";
import Login from "./pages/Login";
import Runs from "./pages/Runs";
import NewRun from "./pages/NewRun";
import RunPage from "./pages/RunPage";
import StudentPage from "./pages/StudentPage";
import Profiles from "./pages/Profiles";

function App() {
  const [me, setMe] = useState<Me | null | undefined>(undefined);
  useEffect(() => {
    api.me().then(setMe).catch(() => setMe(null));
  }, []);

  if (me === undefined) return <div className="center muted">Loading…</div>;
  if (me === null) return <Login onLogin={setMe} />;

  return (
    <>
      <header className="topbar">
        <Link to="/" className="brand">Assignment Grader</Link>
        <nav>
          <Link to="/">Runs</Link>
          <Link to="/new">New run</Link>
          {me.admin && <Link to="/profiles">Rubrics</Link>}
        </nav>
        <span className="spacer" />
        <span className="muted small">{me.email}</span>
        <button
          className="link"
          onClick={async () => {
            await api.logout();
            setMe(null);
          }}
        >
          Sign out
        </button>
      </header>
      {!me.api_key_configured && (
        <div className="banner warn">
          No Anthropic API key is set on the server yet. You can upload and check submissions, but grading
          will start once the key is added.
        </div>
      )}
      <main>
        <Routes>
          <Route path="/" element={<Runs />} />
          <Route path="/new" element={<NewRun />} />
          <Route path="/runs/:id" element={<RunPage />} />
          <Route path="/runs/:id/students/:sid" element={<StudentPage />} />
          <Route path="/profiles" element={me.admin ? <Profiles /> : <Navigate to="/" />} />
          <Route path="*" element={<Navigate to="/" />} />
        </Routes>
      </main>
    </>
  );
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </React.StrictMode>
);
