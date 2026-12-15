# TPO Job Application Workflow — Feasibility Assessment

Status of each requirement, what is built in this repository, and what depends on third-party platforms.
Verdicts: **Built** (working in the app), **Feasible** (needs credentials or a business step), **Not feasible** (blocked by the platform, with the alternative that is built instead).

| # | Requirement | Verdict | What exists |
|---|---|---|---|
| 1 | AI Job Finder in the TPO login | **Built** | `AI Job Finder` menu (`/job-finder`) for TPA and Admin. |
| 2 | Midnight fetch per programme job target | **Built** | Celery Beat entry `job-finder-nightly`, 12:00 AM IST (`JOB_FINDER_CRON`, editable in `system_config` key `job_finder.cron`). Every programme with job targets is searched; each run is logged in `job_finder_runs`. |
| 3 | Programme-based job search | **Built** | Select programme, then a job target chip; openings are tagged `jobs.job_target`. "Fetch latest openings" runs the same job on demand. |
| 4 | Job-target selection when applying | **Built** | The share dialog's step 1 lists the programme's targets; the server rejects any other value. |
| 5 | Student selection | **Built** | Approved students of the programme, ranked by the existing hybrid match score, with matched/missing skills, priority-target badge and resume status. A student already shared for the job is locked. |
| 6 | Resume sharing / application | **Partly feasible** | E-mail to the employer with PDF resumes attached: built. Submitting on LinkedIn / Naukri / Indeed on a candidate's behalf: not feasible (below). |
| 7 | Application tracking | **Built** | `placement_submissions` + `placement_submission_students`: job, programme, target, channel, submitted-by, submission time (IST), per-student status and employer response. Mirrors into each student's Application History and notifies them. |

## Findings by area

### Job discovery (requirement 2)
| Source | API for job search? | Verdict |
|---|---|---|
| **LinkedIn** | No public search API. Job Posting and Apply Connect are for approved ATS partners and deliver applications *into* an employer's ATS; they do not let a third party fetch listings or submit for candidates. Scraping is against its terms. | Not feasible. Search link only. |
| **Naukri** | No public job-search API or developer portal. Its terms restrict copying and extraction without written consent. A data licence from Info Edge is the only official route. | Not feasible without a commercial agreement. Search link only. |
| **Indeed** | Publisher/search API retired; remaining APIs (Job Sync, Indeed Apply) are partner-gated for employers and ATS vendors. | Not feasible. Search link only. |
| **Adzuna** | Public search API with an India (`in`) endpoint; free key; needs attribution ("Jobs by Adzuna") and commercial use may need an agreement. Free-tier quotas are modest (low hundreds of calls/day) — enough for ~10–20 programmes × 5–10 targets nightly. | Feasible. Implemented; enable with `ADZUNA_APP_ID` / `ADZUNA_APP_KEY`. |
| **Jooble** | Partner API (key on request), POST search by keywords + location. | Feasible. Implemented; enable with `JOOBLE_API_KEY`. |
| JSearch / SerpAPI (Google for Jobs aggregators) | Paid, resell data derived from Google for Jobs (which includes LinkedIn/Indeed/Naukri listings). Legal exposure is the vendor's, but terms of the underlying portals still apply. | Feasible as a paid option; not implemented. |
| Employer career pages / ATS feeds (Greenhouse, Lever, Workable, schema.org `JobPosting`) | Public, intended for syndication. | Feasible. Already supported by the existing *Job Sources* (URL + AI extraction) in Placement CRM. |

**Current behaviour without keys:** each job target gets AI-written entry-level opportunity profiles (DeepSeek) that link to a LinkedIn search for that role. These are clearly labelled "AI-suggested profile" — a language model cannot browse, so no posting or company vacancy is invented. With a key configured, live postings are fetched first and AI is the fallback.

### Applying and sharing resumes (requirement 6)
- **Automated application on LinkedIn, Naukri, Indeed:** not feasible. There is no API that lets an institute submit on behalf of candidates; "Easy Apply" style flows are candidate-initiated, and automating them (bots, headless-browser scripts, shared logins) breaks the portals' terms and risks account bans for both TPO and students.
- **Alternatives built:**
  1. **E-mail resumes to the employer/recruiter** — selected students' latest PDF resumes are attached to one e-mail sent from the portal (SES, Mandrill or Microsoft Graph, whichever `EMAIL_PROVIDER` selects). Needs a recruiter e-mail address, which most listings do not show; TPOs typically hold it from their employer relationships. Nothing is recorded if the e-mail fails.
  2. **Portal application recorded** — the TPO opens the listing, the candidate/TPO applies there, and the TPO records it so it is tracked.
  3. **Shared another way** (referral, WhatsApp, in person) — record only.
- **Employer response:** portals do not expose it. It is captured by the TPO per student (status + note). Reading replies automatically is feasible with a dedicated monitored mailbox (Microsoft Graph or Gmail API), but the sender used now is a no-reply address; this would be a follow-up.

### Operational notes
- Beat and the worker must be running for the midnight job: `celery -A app.workers.celery_app worker` and `celery -A app.workers.celery_app beat --scheduler app.workers.scheduler:DatabaseScheduler`. Time zone is `Asia/Kolkata`.
- E-mail delivery in this environment currently fails: the configured AWS SES user is denied `ses:SendRawEmail` on the sending identity. Fix the IAM policy (or switch `EMAIL_PROVIDER`) before relying on the e-mail channel.
- Data protection: sharing resumes with employers is personal-data disclosure. The TPO's action is logged with user and time, and students are notified, but a consent line in the student declaration is recommended.
- Adzuna requires the "Jobs by Adzuna" attribution, which the card shows for its results.

## Recommended next steps
1. Obtain Adzuna (and optionally Jooble) keys and set them in the backend environment to switch from AI profiles to live postings.
2. Fix the SES permission (or choose Graph/Mandrill) and send a test through the e-mail channel.
3. Optional: monitored mailbox to ingest employer replies; an "employer contact" field on companies so the recruiter e-mail is pre-filled.
