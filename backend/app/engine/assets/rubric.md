# Rubric, decision rule, and criterion diagnostics

## 1. The six criteria (verbatim from Rubric Master)

Marks are **Excellent**, **Good**, or **Resubmit**. Excellent and Good both pass.

| Criterion | Excellent (Pass) | Good (Pass) | Resubmit |
|---|---|---|---|
| **Subject Line** | Subject line clearly and concisely explains content of email | Subject line clearly explains content of email | Subject line is missing, is too wordy, or ambiguous |
| **Introduction with Main Idea** | A fully formed, significant, and clear main idea is given in introduction; a clear roadmap for the email is given | A main idea is provided in the first paragraph | Missing main idea in the first paragraph |
| **Headlines** | Content-rich headlines clearly and fully synthesize the content of each section, including the why and/or the how | Headlines express the "so what" of each section | Labels, e.g. "Product" or "Marketing"; headlines are not parallel in structure |
| **Inductive structure** | 3–5 independent, high-impact categories that cover a broad set of findings | 3–5 independent categories | Overlapping categories; not in inductive structure |
| **Evidence** | 4–5 pieces of specific evidence to support each category; several high-quality sources | 3 pieces of sufficiently specific evidence to support each category; a few high-quality sources | Only 1–2 pieces of evidence to support each category; missing high-quality sources; evidence is general |
| **Writing style** | Well-written: clear, concise, compelling; action-oriented executive tone; clear introduction and conclusion; easy to follow format | Well-written; has introduction and conclusion; easy to follow format | Excessive bulleting (outline without transitions); missing conclusion (abrupt end); wordy, unclear, passive |

If the workbook's Rubric Master tab has been edited, that tab wins. Read it and use it.

## 2. Overall grade decision rule

This rule was reverse-engineered from 22 memos the instructor graded by hand and
reproduces **all 22** of his overall grades exactly. Apply it mechanically.

1. **Any criterion marked Resubmit → Overall = Resubmit.** No exceptions.
2. Otherwise, count Excellents across the six criteria:
   - **5 or 6 Excellent → High Pass**
   - **exactly 4 Excellent, AND both Inductive structure and Evidence are Excellent → High Pass**
   - **anything else → Pass**

The asymmetry in step 2 is the point: Inductive structure and Evidence are the
two criteria the instructor weights most. Four Excellents carry a memo to High
Pass only when those two are among them.

If the rule produces a grade that feels wrong for a particular memo, do not
override it silently. Mark confidence **Low**, keep the rule's answer, and say
in the flags column why it feels off. The instructor decides.

## 3. Calibration — how often each mark is actually given

Measured on 23 memos the instructor graded by hand (S26 X1, Johnsonville memo).
Check your own distribution against this after every batch. A first pass by Claude
on the same 23 produced 95 Excellents against his 66; if yours skews that way, you
are reading "well done" as Excellent when he reads it as Good.

| Criterion | Excellent | Good | Resubmit |
|---|---|---|---|
| Subject Line | 4 | 19 | 0 |
| Introduction with Main Idea | 16 | 7 | 0 |
| Headlines | 14 | 8 | 1 |
| Inductive structure | 11 | 8 | 4 |
| Evidence | 10 | 10 | 3 |
| Writing style | 11 | 7 | 5 |

Three things fall out of this and should govern your marking:

1. **Introduction is the generous criterion; Evidence and Writing style are the
   strict ones.** A memo that states its main idea and previews its categories gets
   Excellent on the introduction almost automatically. Evidence splits evenly
   between Excellent and Good, so "has citations and numbers" is not enough — ask
   whether 4–5 specific pieces support *each* category.
2. **Writing style carries the most Resubmits of any criterion.** Visible
   mechanical failure is a Resubmit here, not a lenient Good: leftover markdown or
   formatting artifacts, run-on sentences missing punctuation, words fused together,
   block-quoted source text dropped in without transitions, template scaffolding
   ("Findings:" / "Suggested Actions:" under every headline), or a memo at roughly
   double the target length. Do not round these up.
3. **Inductive structure is stricter than a headline count suggests.** Four
   well-written section headings can still be Resubmit if the sections are four
   recommendations rather than four synthesized findings, or if two of them are the
   same idea split in half.

## 4. Criterion diagnostics — how to actually mark each one

Work criterion by criterion. For each, cite a specific line from the memo. If
you cannot point to a line, you are not marking, you are guessing.

### Subject Line
**Never a gate.** Across 23 hand-graded memos the instructor marked this Good 19
times, Excellent 4 times, and Resubmit zero times — including for memos with no
subject line at all, and for one running 17 words. Treating a missing subject line
as a failing mark was the single largest source of error in the validation run.

- Default to **Good**. That is the answer roughly four times in five.
- **Excellent** only when the line carries the actual takeaway or the number of
  actions, not just the topic: "Market Research Findings: Three Priority Actions to
  Defend Market Share" and "Insights from consumer research and actions to
  strengthen Johnsonville's competitiveness" both earned it.
- A merely competent subject line — "Strategic Priorities to Strengthen
  Johnsonville's Sausage Leadership", "Four Actions to Defend Johnsonville's Market
  Leadership" — is **Good**, not Excellent. Being clear and well-formed is the
  baseline here, not the top band.
- **Resubmit** essentially never. Note a missing or bloated subject line in the
  feedback instead.

### Introduction with Main Idea
- No main idea in paragraph one → Resubmit.
- A main idea is stated → Good.
- A significant main idea **plus** a roadmap that previews the categories → Excellent.
- Common near-miss worth a Good, not an Excellent: the intro describes the task
  ("I reviewed X and Y") instead of asserting a position.

### Headlines
- Topic labels ("Product", "Marketing", "Gemini") → Resubmit.
- Non-parallel construction → Resubmit territory; note the specific mismatch.
- Each headline states the section's "so what" → Good.
- Headlines carry the why or the how and could be read alone as the argument → Excellent.
- No headline is needed on the conclusion of a short memo. Do not penalise its absence.

### Inductive structure
**This is failure mode #1.** The most common miss is a memo with one section per
competitor. That is a *catalogue*, not a synthesis.

- Sections named after companies, or categories that overlap, or a
  findings-then-recommendations split → Resubmit.
- 3–5 genuinely independent categories → Good.
- 3–5 categories that are independent *and* high-impact — each one a claim bigger
  than any single competitor → Excellent.
- The shape the instructor wants: **claim → evidence → evidence → implication**,
  repeated per category. For example: "GPT-5 is at competitive risk because rivals
  are shipping more usable interfaces. Claude does X… Gemini does Y… This matters
  because…"
- Fewer than 3 or more than 5 categories is a structural problem; say so.
- The intake packet flags headlines containing competitor names. Treat that flag
  as a prompt to check, not as proof — a memo can name a company in a headline
  and still be synthesised.

### Evidence
**This is failure mode #2.** Two distinct problems, and they need different comments:

- **Missing** — claims float with nothing behind them. Count the specific
  datapoints per section (numbers, quotes, named sources). 1–2 per category → Resubmit.
- **Present but not applied** — the student has the evidence but parks it in a
  parenthesis or a bullet instead of using it to push the argument. This is the
  subtler failure and the instructor cares about it a lot. It caps a memo at Good
  even when the sourcing is dense; if it is severe enough that no section actually
  argues from evidence, it is a Resubmit.
- 3 solid datapoints per category, a few good sources → Good.
- 4–5 per category, woven into the prose, several high-quality sources → Excellent.
- Judge sourcing quality: named publications and primary research beat unattributed
  assertions.

### Writing style
- Wordy, passive, unclear enough that ideas get lost → Resubmit.
- Bulleted to the point that it reads as an outline with no transitions → Resubmit.
- Abrupt ending with no conclusion → Resubmit.
- Clear, has intro and conclusion, easy to follow → Good.
- Concise, compelling, executive in tone → Excellent.
- When marking Resubmit here, quote the offending sentence. Always. A student
  cannot fix "wordy" but can fix a sentence you put in front of them.

## 5. Length and lateness

- Target is set per assignment (500 words ±10% for the Company C memo).
- Length is **not** a rubric criterion and never moves a mark on its own. But when
  a memo runs to roughly double the target, that nearly always shows up as a real
  Writing style problem, and the instructor marks it there. Say it as a writing
  problem, not a word count.
- For scale: on the 23-memo set every single submission was over the 500-word
  target, with a median around 700. Being over is the norm, not a finding.
- Lateness is recorded, not graded. Anything within 60 minutes of the deadline is
  On-time. Beyond that, record the amount in the Late Status column and mention it
  in one short line at the end of the feedback. The instructor decides consequences.
