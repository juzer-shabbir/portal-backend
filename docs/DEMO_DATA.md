# Demo Data

## Running it

```bash
uv add faker          # one-time, adds the Faker library as a dependency
uv run manage.py seed_demo_data
```

Re-running it is safe — each tenant is skipped if it already has data.
To wipe and regenerate from scratch:

```bash
uv run manage.py seed_demo_data --reset
```

## What it creates

Two new tenants, deliberately separate from anything created manually
(e.g. `acme`), so this can be run alongside real test data without
touching it:

| Tenant | Slug | Domain |
|--------|------|--------|
| Globex Industries | `globex-demo` | `globex-demo.localhost` |
| Initech Solutions | `initech-demo` | `initech-demo.localhost` |

For **each** tenant:

- 1 Tenant Admin, 2 Instructors, 2 Managers, 15 Students
  (all passwords: `demopass123`; Tenant Admin email is
  `admin@<slug>.demo`, everyone else is `firstname.lastname@<slug>.demo`)
- 3 programs (randomly chosen from a small library of realistic titles —
  onboarding, compliance, leadership, communication topics), each with
  2 modules and 3 lessons, some with an attached quiz and/or assignment
- 2 batches per program (one already completed, one currently active)
- Students enrolled across 1–3 batches each, with a realistic mix of
  enrolment statuses (roughly 15% just enrolled, 35% in progress, 40%
  completed, 10% dropped)
- For in-progress/completed enrolments: partial or full lesson progress,
  quiz attempts with a realistic pass/fail mix, and assignment
  submissions in a mix of pending/graded states

## What it does NOT do

- Doesn't touch the `public` schema's Provider Admin account or any
  manually-created tenant (like `acme`)
- Doesn't generate notifications or audit log entries — the seed script
  writes directly via the ORM rather than going through the API views
  where `notify()`/`log_action()` are hooked in, so seeded activity
  won't appear in those two systems. Manually enrolling/grading through
  the UI or API still will.
- Doesn't assign a `graded_by` user to auto-graded assignment submissions
  (left blank) — a minor realism gap, not a functional issue
