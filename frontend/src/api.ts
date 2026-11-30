export type Criterion = {
  key: string;
  label: string;
  weight?: number;
  descriptors?: Record<string, string>;
  guidance?: string;
};

export type Profile = {
  id: string;
  name: string;
  course?: string;
  levels: string[];
  failing_level: string;
  criteria: Criterion[];
  overall: { type: string; [k: string]: unknown };
  rules?: { canaries?: { word: string; where?: string }[]; [k: string]: unknown };
  word_target?: number;
  tolerance?: number;
  [k: string]: unknown;
};

export type SubSummary = {
  id: number;
  full_name: string;
  first_name: string;
  submitted: string;
  late_status: string;
  attempts: number;
  attempt_note: string;
  word_count: number | null;
  readable: boolean;
  status: string;
  error: string;
  marks: Record<string, string>;
  overall: string;
  confidence: string;
  flags: string[];
  approved: boolean;
  edited: boolean;
};

export type Run = {
  id: number;
  owner: string;
  profile_id: string;
  profile: Profile;
  assignment_name: string;
  section: string;
  due: string;
  word_target: number;
  entities: string[];
  round_name: string;
  status: string;
  intake_report: string;
  missing: string[];
  notes: string[];
  error: string;
  created_at: string;
  submissions?: SubSummary[];
  counts?: { total: number; graded: number; approved: number; errors: number };
};

export type AiCriterion = { key: string; mark: string; evidence_quote: string; rationale: string };
export type Category = { headline: string; evidence_count: number; unique_sources: number; relevance: string; note?: string };

export type Submission = SubSummary & {
  run_id: number;
  signals: Record<string, any>;
  metrics: Record<string, any>;
  ai_result: {
    criteria?: AiCriterion[];
    categories?: Category[];
    main_idea?: string;
    structure_overlap?: string;
  };
  ai_marks: Record<string, string>;
  ai_feedback: string;
  feedback: string;
  overall_detail: string;
  model: string;
};

export type Me = { email: string; admin: boolean; api_key_configured: boolean; model: string };

async function req<T>(path: string, opts: RequestInit = {}): Promise<T> {
  const r = await fetch(path, { credentials: "same-origin", ...opts });
  if (!r.ok) {
    let msg = r.statusText;
    try {
      const j = await r.json();
      msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
    } catch {
      /* not json */
    }
    const err = new Error(msg) as Error & { status?: number };
    err.status = r.status;
    throw err;
  }
  return r.json() as Promise<T>;
}

const json = (method: string, body: unknown): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export const api = {
  me: () => req<Me>("/api/me"),
  login: (email: string, password: string) => req<Me>("/api/login", json("POST", { email, password })),
  logout: () => req("/api/logout", { method: "POST" }),
  profiles: () => req<Profile[]>("/api/profiles"),
  saveProfile: (p: Profile) => req<Profile>(`/api/profiles/${encodeURIComponent(p.id)}`, json("PUT", p)),
  runs: () => req<Run[]>("/api/runs"),
  run: (id: number) => req<Run>(`/api/runs/${id}`),
  createRun: (form: FormData) => req<Run>("/api/runs", { method: "POST", body: form }),
  deleteRun: (id: number) => req(`/api/runs/${id}`, { method: "DELETE" }),
  grade: (id: number, body: { submission_ids?: number[]; only_ungraded?: boolean }) =>
    req<{ queued: number }>(`/api/runs/${id}/grade`, json("POST", body)),
  submission: (id: number) => req<Submission>(`/api/submissions/${id}`),
  patch: (id: number, body: { marks?: Record<string, string>; feedback?: string; approved?: boolean }) =>
    req<SubSummary>(`/api/submissions/${id}`, json("PATCH", body)),
};
