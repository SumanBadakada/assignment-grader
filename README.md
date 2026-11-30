# Assignment Grader

A web app that drafts rubric marks and feedback for Questrom communications course memos (ES729, ES730, SM275). An instructor uploads a Blackboard assignment export, the app grades each memo with the Anthropic API, and the instructor reviews, edits and approves before anything is exported.

**The instructor grades. The app drafts.** Nothing is sent to students, and only approved students are exported.

## What it does

1. **Intake.** Reads the Blackboard export zip. For each student it picks the right attempt (the last one before the due date, or the resubmission), records lateness with a 60-minute grace period, counts words with a parser that leaves out footnotes, the To/From block and the reference list, and lists roster students with no submission. A file it cannot read is kept on the list with the reason. It is never dropped.
2. **Metrics in code.** Passive sentences, words per sentence, Flesch-Kincaid grade level (citations removed first), footnotes and in-text citations, headlines named after competitors, and planted prompt-injection words.
3. **Grading.** One Anthropic API call per memo, so one memo's feedback can never mention another student. The model returns a mark per criterion with a line quoted from the memo, an evidence count and source count per category, any overlap between categories, and draft feedback in the instructor's voice. The app checks that each quoted line really appears in that student's memo.
4. **Rules in code.** The model never decides the overall grade:
   - ES729: any Resubmit gives a Resubmit overall. Five or six Excellents give a High Pass. Four Excellents give a High Pass only when they include Inductive structure and Evidence. Anything else is a Pass.
   - Late work cannot get a High Pass.
   - A memo with no citations fails the citation criterion.
   - Planted prompt-injection words are flagged for the instructor's letter-grade deduction.
   - Every change a rule makes is shown as a flag.
5. **Review.** The app has four views:
   - **Students:** one row per student with every mark.
   - **Review first:** Resubmits, flags and low-confidence grades at the top.
   - **By criterion:** one criterion across the whole class, with the line each mark rests on (vertical grading).
   - **Student page:** the memo beside its marks, with editable feedback, metrics, evidence by category, Approve, and a .docx download.
6. **Export.** A zip holding one feedback .docx per student, `grades.csv`, the ES729 Master Sheet rows (`master_sheet_paste.csv`) and a Blackboard Grade Center upload file.

## Rubrics

Rubrics are JSON profiles that admins edit on the **Rubrics** page, so a new assignment needs no code change. Two profiles are seeded:

- `es729-email-memo`: Subject Line, Introduction, Headlines, Inductive structure, Evidence and Writing style, marked Excellent, Good or Resubmit. It uses the instructor's calibration notes, voice guide and comment snippets.
- `inductive-memo`: the SM275/ES730 rubric with seven weighted criteria, marked Exceeds, Meets or Below. Set `overall.level_points` to get a numeric grade.

To catch prompt injections, add canaries to a profile, for example:

```json
"rules": {
  "canaries": [
    {"word": "lighthouse", "where": "last_paragraph"},
    {"word": "pebble", "where": "paragraph:3"}
  ]
}
```

A run keeps a snapshot of its rubric, so editing a profile does not change runs that have already started.

## Configuration

Everything is set through environment variables. Nothing secret lives in the repo.

| Variable | Purpose |
| --- | --- |
| `ANTHROPIC_API_KEY` | API key. Without it, you can still upload and check submissions, and grading starts once the key is set. |
| `GRADER_MODEL` | Model id. Default `claude-sonnet-5-5`. |
| `APP_USERS` | Sign-in accounts, as `email:password,email:password`. |
| `ADMIN_EMAILS` | Comma-separated accounts that can edit rubrics and see every run. |
| `SECRET_KEY` | Session signing key. Use a long random value. |
| `DATA_DIR` | Where the SQLite database lives. Default `./data`. |
| `DATABASE_URL` | Postgres URL instead of SQLite. Needed on hosts without a persistent disk, such as Render's free plan. |
| `GRADER_CONCURRENCY` | Number of memos graded in parallel. Default 4. |

## Privacy

- Uploaded files are deleted once their text has been extracted. Only the extracted text, the marks and the feedback are stored.
- Deleting a run removes all of its data.
- Each instructor sees only their own runs. Admins see all of them.
- Student text is sent only to the Anthropic API.
- Keep this repository free of student data. The test fixtures are synthetic.

## Run locally

```bash
# back end
cd backend
pip install -r requirements-dev.txt
python -m pytest -q
APP_USERS=you@bu.edu:pass ADMIN_EMAILS=you@bu.edu ANTHROPIC_API_KEY=... uvicorn app.main:app --reload

# front end (second terminal)
cd frontend
npm install
npm run dev   # http://localhost:5173, proxies /api to :8000
```

To try the interface without an API key, run `python backend/scripts/demo_server.py` after building the front end. It produces **placeholder** marks only.

## Deploy (Render)

`render.yaml` defines a Docker web service on Render's **free** plan. The free plan has no persistent disk, so the app keeps its data in an external Postgres database. To deploy at no cost:

1. Create a free Postgres database (for example at neon.tech or supabase.com) and copy its connection string (`postgresql://...`).
2. In Render, choose **New → Blueprint** and connect this repository.
3. Set `DATABASE_URL` to that connection string, plus `APP_USERS` and `ADMIN_EMAILS`. Leave `ANTHROPIC_API_KEY` blank until you have a key. Render generates `SECRET_KEY` itself.
4. Deploy. Health check: `/api/health`.

A free service sleeps after 15 minutes without visits and takes about a minute to wake. Grading that was in progress resumes when it wakes. For an always-on service, switch to `plan: starter` (paid) and either keep `DATABASE_URL` or add a disk at `/data` and drop it.

The same Dockerfile runs on any host that runs containers.

## Layout

```
backend/app/engine/vendor/   intake, word count, roster and publish scripts from the ES729 grading skill
backend/app/engine/          profiles, metrics, prompts, grader (one call per memo), rules, export
backend/app/                 FastAPI app, database models, background grading jobs
frontend/src/                React + Vite interface
```
