# ultra_conversion_scan (`convscan`)

`convscan` is a Python command-line tool for checking Blackboard LMS courses before and after they're
converted from the Original course view to the Ultra course view. It's designed to read the Blackboard
LMS database through the Direct Data Access (DDA) service, and it writes plain-language reports about
what it finds.

It connects to the site's DDA database (a read-only PostgreSQL replica of production) with a read-only
session, runs a fixed set of `SELECT` queries, saves the results, applies a table of rules, and writes
Markdown reports. There's no AI and no analyst in the loop: the same data always gives the same report.

**You need:** Python 3.10 or later, and DDA credentials for the site (a read-only DDA user).

**About DDA:** the [DDA Resource Guide](https://jkelley-blackboard.github.io/DDA/) covers the service and
its schema, and the [DDA repository](https://github.com/jkelley-blackboard/DDA) has a SQL library, a
machine-readable schema (`schema.json`) and tools. Check a table or column there before adding it to a
query.

**Before each LMS release,** check the schema changes against the tables and columns the queries use (the
S0 list in the SQL file). Blackboard publishes the database documentation for every build, released or
not, to [bbprepo](https://bbprepo.blackboard.com/#browse/browse:releases:bbdn%2Fschema). The DDA
repository tracks Test/Stage releases and records each delta on its
[Schema Changes](https://jkelley-blackboard.github.io/DDA/schema-changes.html) page (`tools/diff_schema.py`).
If the next release isn't published yet, diff against the latest build on bbprepo for an interim list.
After the release, run `convscan check` on the site.

**Status (2026-11-20):** version 0.6.0. Tested on real copy-and-convert runs on a demo site, then run
read-only on a production site: a batch of about 100 courses with tens of thousands of learners in
progress, pre-scan and post-scan in under 15 minutes. What changed in each version is under
[Versions](#versions).

**See it first:** [examples/sample_reports/](examples/sample_reports/) has a pre-conversion report,
a hand-off report and an ID map for two invented courses, one with typical losses and one clean.

**Maintainer:** Jeff Kelley, Blackboard (built November 2026). A public repository, shared with
institutions converting courses and with Blackboard teams. No client data is stored here: runs and
reports stay on the machine that runs them.

## Using it

**[HANDOFF_REPORT_GUIDE.md](HANDOFF_REPORT_GUIDE.md)** is for the people who review converted courses
and make the manual fixes: how to work through a hand-off report, and what to do about each finding.
Written to share with institution teams.

**[USER_GUIDE.md](USER_GUIDE.md)** is for the people who run batches and read the reports: install
and connect, choosing courses, the five steps of a batch, reading each report, looking after the data,
and what to do when something goes wrong. This README is for maintaining the tool.

**[sql/simple/](sql/simple/README.md)** is for people who can query DDA but don't run convscan: plain
`SELECT` checks for each stage of a wave (Originals ready, copy tasks, SCORM packages, record counts, ID
map, removal recount), set by the wave's data source key.

The five steps, in short, after `convscan init` writes a config: `convscan check` once per site; `convscan pre` before the batch (its data is
the baseline); `convscan tasks --wait` during the copy; `convscan post` against the baseline after it;
`convscan post` again after repairs.

## Development setup

Python 3.10 or later. From the repo folder:

```
pip install -e ".[dev]"      # pip3 on macOS and Linux
python -m pytest             # python3 on macOS and Linux
```

This installs `psycopg2-binary`, `PyYAML`, `Jinja2` and pytest. None of the tests need a database. The
connection comes from the config's `db:` block, overridden by any `DDA_HOST`, `DDA_PORT`, `DDA_DBNAME`
or `DDA_USER` variable; the password from `DDA_PASSWORD` or a hidden prompt, never from a file
(`config.load` rejects one). See USER_GUIDE.md, "Connect".

Severity in the rule table is a number: 1 blocks learners, 2 needs fixing, 3 improves the experience,
4 makes the most of Ultra, 0 to check by hand. Hand-off results are `same`, `expected`, `different`,
`action` (shown as "Needs action") and `not checked`. [RULES.md](RULES.md) lists every rule in plain
language: what it looks for, why it matters and what the report recommends.

## How it works

```
courses (manifest or node)
  -> the queries, filled in for those courses     src/convscan/sql/conversion_scan.template.sql
  -> run against the database, read-only          -> runs/<name>/data/*.csv
  -> the rule table                               src/convscan/rules/default.yaml  -> findings
  -> the compare (post-scan only)                 baseline against copies           -> checks, idmap.csv
  -> the report templates                         src/convscan/templates/           -> runs/<name>/reports/
```

Three design choices:

- **Judgment lives in the rule table, not the code.** To change what a report flags, or how it says it,
  edit the YAML (see "Writing rules").
- **The database connection is swappable.** `runner.py` needs only one method, `query(sql)`, returning
  columns and rows. A Reporting Framework runner could replace the direct connection without touching
  the rules, compare or templates.
- **The post-scan re-reads the Originals.** Learners may keep working after the pre-scan, so a copy that
  matches either the baseline or the Original as it is now counts as a match.

## The queries

Each query has a label, used in rules, run folders and these notes. Those marked "per learner" return
a row per learner and are the large ones. S7, S8b and S10 read only students in progress by default
(see "Which learners are read one by one" below).

| Label | What it reads |
|---|---|
| S0 | Every table and column the queries use (`convscan check`) |
| S1 | Course identity (course ID, primary key, external ID `batch_uid`), availability, language pack, and whether the new ID is free |
| S2 | Members: staff, students in progress, completed and disabled, recent access |
| S2b | Totals for unavailable and disabled students: learners, grade records, attempts, SCORM records |
| S2c | The site's Student Preview accounts (`users_pk1` only), whose rows every compare drops |
| S3 | Content counts: tests, assignments, SCORM, discussions, LTI, hidden and dated items, Content Collection links |
| S3c | Every content type in the course, with how many items of each are hidden |
| S3b | Every item with its folder path, availability and depth |
| S3d | Folders and learning modules deeper than the site's nesting limit in Ultra (Original courses only) |
| S3e | Folder and learning module descriptions (Original courses only): text length, formatting, links, media, attached files, and what the site's descriptions setting does with them |
| S4 | Grade columns: type, attached item and whether learners can open it, visibility, calculated or not |
| S5b | Questions with partial credit per course, by how their tests are used (route learners, open the next step, or just graded) |
| S5c | Each partial-credit question's answer values: the repair list and its baseline |
| S5d | Question types in every test, including those Ultra removes |
| S5e | Pools, question banks, and questions drawn into tests by random blocks |
| S5f | Undeployed tests, how many questions other tests draw from each, and whether the site turns them into question banks |
| S6 | SCORM package settings |
| S7 | Per learner in progress: grades and attempts on every column (open, submitted, waiting for grading) |
| S8, S8b | Groups and what uses them; per learner: group membership |
| S9 | Every release condition, with its groups and named learners |
| S10 | Per learner in progress: SCORM attempts and a fingerprint of the saved resume state |
| S11 | Discussion volume |
| S11b | Blogs, journals and wikis, for the course and its groups (individual journals marked as surviving) |
| S12 | Test settings (time limit, auto-submit, attempts, passwords, proctoring) and open attempts |
| S12b | Per learner or group: test exceptions (extra time or attempts) |
| S13 | System tasks for each course (copy and convert, restore, follow-on tasks), with the path of each copy's conversion log, predicted from the task |
| S14 | The site's conversion settings, its LMS version and the release-condition inheritance flag |
| M2 | The column map, Original to copy (post-scan only) |

The header of the SQL file lists the code values these queries rely on, confirmed on a demo site.

## What conversion changes, and how the compare allows for it

Learned from real conversions on demo (2026-11-14) and Blackboard's help. The compare treats these as
expected, not as differences:

- **Titles** lose HTML (`<u>Chapter 1</u>` becomes `Chapter 1`), and dashes and curly quotes become plain
  text. Titles are compared without either.
- **Discussion links** take the forum's own name and gain a course link beside them, so they're counted
  rather than matched by title. A forum the Original didn't link from content gains a discussion link
  in the course's hidden discussions folder (`INTERACTIVE`), so extra links there are expected.
- **Default grade columns titled with a language key** (`OutcomeDefinition.Total.title`) are renamed to
  their English titles ("Total"), so titles are compared that way.
- **Every deployed test's deployment and result-release settings change** (when and what learners see
  after submitting). The conversion log reports this once per test, for every test, so it isn't a
  per-course finding: check test settings in the Ultra copy as part of every review.
- **A custom course language pack is dropped** (the copy uses the site default; Blackboard's own packs
  are kept): a known loss, reported as Expected. **Blogs, group journals and wikis are removed** (only
  individual journals survive): reported as losses.
- **A blank page** becomes a folder plus a document. **An assignment** becomes an Ultra assessment.
  **Multiple Choice** questions are stored as Multiple Answer. **Tests with instructions** gain a
  "Presentation Only" text block.
- **Conversion adds folders**, and repeats some release conditions on them.
- **Calculated columns** all become one calculated type in Ultra; the **Weighted Total** is dropped.
- **Grade columns with the same title** (four "Total" columns, say) are paired by their visibility, then
  by their order in the Grade Center, which the copy keeps. The copy doesn't keep creation order: it
  creates columns attached to items first.
- **Empty, unused groups** disappear without consequence. Groups in use are a loss to repair.
- **Undeployed tests** become hidden tests or question banks, depending on a site setting (S14).
- **SCORM resume state** may sit only in the engine's runtime record (`scormregistration.runtime_data`,
  a length plus zlib-compressed XML), not in its tables. `scorm.py` decodes it while reading and keeps
  only a fingerprint and the bookmarks, never the learner's raw state.

Known losses, which the reports flag for action: groups, release conditions on discussions,
partial-credit answer values, grade columns that were hidden becoming visible, and content and
question types Ultra doesn't support (wikis, blogs, achievements, module pages, syllabus, self and
peer assessments; File Upload, Opinion Scale, Ordering and Quiz Bowl questions).

**Student Preview accounts are left out everywhere.** An instructor's Student Preview account is enrolled
as a student (its enrollment's data source is `BB_STUDENT_PREVIEW`), and the LMS deletes that enrollment
when someone exits or resets Student Preview. Counted as a learner, it made copies look as if they had
lost a student and that student's grades. S2, S2b, S4, S7, S8, S8b, S10, S12 and S12b skip these
enrollments (`kit.NO_PREVIEW`), and S2c lists the site's preview accounts so the compare drops their
rows from older runs too (`compare.drop_preview`).

## Writing rules

Rules live in [src/convscan/rules/default.yaml](src/convscan/rules/default.yaml). One rule:

```yaml
- id: open_attempts_at_freeze
  title: Test attempts open now
  source: S12                      # the query it reads
  where: {open_attempts__gt: 0}    # which rows count (optional; conditions combine with AND)
  measure: sum(open_attempts)      # count | sum(col) | max(col) | min(col) | any(col) | distinct(col)
  threshold: 0                     # the rule fires when the measure is above this
  severity: 1
  known: true                      # a known conversion behavior with a known fix
  examples: test_title             # a column to list in the finding (first five values)
  says: "{value} attempt(s) are open in {n} test(s): {examples}."
  action: Ask learners to submit before the freeze. Re-run this scan at the freeze.
  decision: false                  # true lists it under "Decisions needed"
```

**Conditions in `where`:** `col: value` (equals; a list means any of), or a suffix on the column name:
`__ne` (not equal; a list means none of), `__gt`, `__gte`, `__lt`, `__notnull: true`, `__null: true`
(an empty value counts as null), `__contains`, `__startswith`. Values compare as numbers or true/false
where they look like them.

**Wording:** `says` and `action` can use `{value}` (the measure), `{n}` (rows that matched),
`{examples}`, `{first[col]}` (a column from the first matching row) and `{sums[col]}` (a column's
total over the matching rows). They appear in reports for the institution, so keep them plain, and
don't use em-dashes.

**Thresholds from config:** `threshold: {config: max_course_id_length}` takes the value from the config
file; 0 there switches the rule off.

**Text that a config setting switches:** an `extra` block (`config`, and any of `says`, `action`,
`decision`) adds its text to the finding, and its decision flag, only while that config setting is
true (true when the setting isn't in the config). The nesting rule's what-if uses `nesting_what_if`.

A rule whose query wasn't run (for example with `--no-learner`) appears under "Not checked" in the
report instead of passing silently.

## Data handling

convscan saves no names, usernames, email addresses or student IDs. Learners appear in the saved
data only as internal database keys (`users_pk1`, a sequential number), and the reports contain
counts only.

| What | Saved where | About learners |
|---|---|---|
| Reports, batch summary | `reports/` | Counts only. Titles of courses, items, columns and groups appear; group names are whatever the course author typed |
| `idmap.csv` | `reports/` | Nothing: course and grade column IDs as numeric `pk1` values with their table, the items' `course_contents_pk1` and the courses' `batch_uid`, all under their database names |
| `REPORT_KEY.md` | `reports/` | Nothing: where each value in that batch's reports comes from, as `table.field`, with the sections for the run type (pre or post). Share it with the reports. Template: [report_key.md.j2](src/convscan/templates/report_key.md.j2) |
| `run.json` | Run folder | Nothing: courses, settings, row counts, timings, replica lag |
| S7, S8b, S10, S12b, and S9's named users | `data/*.csv` | One row per learner by internal key: grades, attempts, group, test exceptions, SCORM location. S7, S8b and S10 cover students in progress only, unless `--all-learners` |
| S2b | `data/*.csv` | Totals per course for unavailable and disabled students: no one's records |
| SCORM runtime state | Not saved | Decoded while reading and replaced by a fingerprint |
| `diff_learner_records.csv` | `data/` | Internal key, column and the two values, for each mismatch |

No query selects a name, username or email (the SQL header says so, and `convscan sql` prints exactly
what runs). `--no-learner` leaves out the per-learner queries altogether.

**Which learners are read one by one** (since 2026-11-15). The `{LEARNERS}` placeholder in S7, S8b and
S10 is filled in by `kit.py`:

- **`pre` (default):** `and cu.available_ind = 'Y'`, students in progress only. Unavailable and disabled
  students can't resume, so S2b totals their records instead, and `check_inactive_records` compares the
  totals. `run.json` records `"learners": "active"`.
- **`pre --all-learners`:** empty, every enabled student, as before. Recorded as `"all"`.
- **`post`:** the learners its baseline read, course by course, on both the copy and the `_now`
  re-read (`kit.learner_filter`). Matching on the baseline's learners, not their state now, means a
  learner whose access ends or is extended between the scans is still compared. Per course, so a
  learner in progress in one course isn't read in another where they're inactive. A baseline without
  `learners` in its `run.json` predates the change and read everyone, so its post-scan does too.

The post filter is a `VALUES` list of (course, learner) pairs, two per learner (Original and copy).
At a large site's scale (200,000 learners in progress, say) a 100-course batch could make that list a few
megabytes per query. That's fine for PostgreSQL, but if it's slow, load the pairs into a temporary table instead.

A run has two folders (`paths.py`): its data folder, `data_dir/<name>`, holds `run.json` and
`data/*.csv` (one per query; post-scans add `S2_now`, `S2b_now`, `S7_now` and `S10_now`, the Originals re-read);
its reports folder, `reports_dir/<name>`, holds the reports, `idmap.csv` and a copy of `run.json`.
`run.json` records the reports folder, so `render` writes back to it. A path given as `--out` keeps
the older single-folder layout. Git ignores `runs/`. What the scan can't check is
listed in USER_GUIDE.md and in each report's "Not checked" section.

## Planned work

**Before production:** done on one production site (2026-11-19 and 20): `check`, `pre` and `post`
on about 100 courses, the replica lag read, the conversion settings read. Still to do with each new
site: agree the new course ID format, and read its conversion settings (S14) before the first batch.

**Refactors suggested by the 0.5.0 code review** (not done; each is sound but touches many checks):

- One model of what conversion adds or drops (the undeployed-tests folder and its grade columns,
  wrapper folders, dropped link types), worked out once per course from S5f, S14 and S3b, which every
  count check then subtracts. Today several checks each allow for part of it, and "All items" accepts
  any increase.
- One projection of what a copy made without students should hold (members, learner rows, named
  learners in conditions), applied once, instead of a "copied without students" branch in each check.
- One table of content types (containers, renamed, dropped, the Ultra equivalent) shared by
  compare.py, the rules and the SQL (through a placeholder like `{PAIRS}`).
- One definition of title normalization: generate the M2 SQL expression from `norm()`'s steps, or
  match columns in Python from S4.
- Match undeployed tests to their questions by content ID rather than by title (S5d has no content
  ID today).

**Gaps found in the demo test:**

- Submitted files, feedback and rubrics aren't compared.
- Test settings are scanned but not compared; assignment settings aren't scanned.
- Group membership after a repair (S8b) and discussion post counts (S11) aren't compared.
- After the partial-credit repair, compare each question's answer values with the baseline, not just
  the count. The repair has to handle Multiple Choice stored as Multiple Answer.
- Calculated column values could be compared through the REST gradebook API.
- The nesting rule (S3d, added 2026-11-15) counts an Original content area as level 1 in Ultra, read
  from how demo stores Ultra courses. Confirm it on a conversion: `FL3906_orig` on demo has two folders
  at level 4. The site's limit is 4 whenever `course.structure.max_level_of_nesting` has a row: turning
  the additional level on writes the row, with the value 3 on both sites checked (2026-12-01; until 0.8.2
  convscan read that value as the limit).
- The undeployed-test rule (S5f, added 2026-11-15) relies on Blackboard's help for what the question
  bank loses. A test conversion of a course where a test draws from an undeployed test (on demo:
  `CBU_BUS_535`) would show whether the draws survive.
- Not scanned yet: text grade schemas (Ultra converts them to points) and course menu items (Ultra
  has no course menu).
- Rules that haven't yet fired on real data: test exceptions, open assignment drafts, timed attempts
  open at conversion, learner activity after the pre-scan.

**Scale** (held until production runs are closer). Most courses are small, but a course with
thousands of learners and dozens of graded items (one test course had 8,500 learners and 37 items,
about 315,000 learner rows) is read three times by a post-scan and held in memory. Reading only
students in progress (2026-11-15) already cuts this wherever most learners have completed or expired.
Next, in order of payoff:

1. Compare one fingerprint per course and column (and per SCORM package), computed in the database;
   fetch learner rows only where fingerprints differ.
2. Re-read the Originals only for columns that differ.
3. Scan the largest courses on their own, one at a time. (Time of day doesn't matter: DDA is a read
   replica, so scans don't load the production database.)
4. Stream results instead of loading them whole, and compress the CSVs.

Done 2026-11-15: S7 and S10 apply the learner filter before counting attempts or reading SCORM
records (S10 no longer reads other learners' `runtime_data`); S8 and S9 count with joins, not a
lookup per row; S13 matches copy tasks with hashable joins. Every query returned identical results
before and after on 13 demo courses, in all three learner modes.

**Other:**

- A Reporting Framework runner (does it accept the recursive S3b, `md5` and `string_agg`, and results
  this large?).
- Item matching by folder path (M1). Today items match by normalized title and type, and conditions by
  their content.
- Word output with the Blackboard brand template.

## Code layout

```
src/convscan/
  cli.py          the commands
  config.py       defaults, the YAML config, finding it, and the starter config for init
  paths.py        where a run's data and reports go; the synced-folder warning
  scope.py        which courses: manifest or hierarchy node
  kit.py          loads the SQL file, fills in the courses, splits it into labeled queries
  runner.py       the database connection, running the queries, saving and loading runs
  scorm.py        decodes SCORM runtime records into fingerprints
  rules.py        applies the rule table
  compare.py      the post-scan compare and the ID map
  report.py       course facts and rendering the reports
  sql/            conversion_scan.template.sql: every query
  rules/          default.yaml: the rule table
  templates/      preflight.md.j2, handoff.md.j2, batch_summary.md.j2, report_key.md.j2
tests/
  test_core.py        the pieces: splitting the SQL, choosing courses, rules, SCORM decoding
  test_end_to_end.py  renders pre and post reports from invented runs and checks what they say
  test_connection.py  connection settings, and the password never in a file
  test_paths.py       data and reports folders, the synced-folder warning, finding the config, init
  test_replica.py     reading the replica lag
  sample_data.py      those invented runs (two courses, no real data)
examples/
  manifest.csv        a manifest to copy
  sample_reports/     the reports test_end_to_end checks, rendered for reading
  build_examples.py   rebuilds sample_reports/
```

Run `python -m pytest` after any change. None of the tests need a database.

## Common changes

| To | Do this |
|---|---|
| Mark a content type as tested (after a test conversion shows it works) | Add it to the `cnthndlr_handle__ne` list in the `content_type_untested` rule, and give it a plain name under `labels` in the same file |
| Add or reword a finding | Edit [rules/default.yaml](src/convscan/rules/default.yaml) (see "Writing rules"), then `convscan render` a saved run to see the result |
| Teach the compare a new expected conversion behavior | Find the area's `check_*` function in [compare.py](src/convscan/compare.py) (the `CHECKS` list at the bottom gives the order). Title and type rules are near the top (`norm`, `_HANDLER`, `_RENAMED_BY_CONVERSION`); the column map's matching is in the M2 query |
| Add a check to the hand-off | Write a `check_*` function that takes a `Pair` and calls `pair.add(...)`, and add it to `CHECKS` |
| Add a query | Add it to the SQL file with a header line `-- S<n>. What it reads`, add its tables and columns to S0, add the label to `EXPECTED` in `tests/test_core.py`, and to the query table in this README. If it returns a row per learner, add it to `LEARNER` in `kit.py`, and put `{LEARNERS}` on its `course_users cu` join so it reads the same learners as S7 |
| Change what a report looks like | Edit the template in [templates/](src/convscan/templates/), then `convscan render` a saved run |
| Refresh the examples | `python examples/build_examples.py`, and commit the result |

**Editing the SQL:** queries are separated by a semicolon at the end of a line, so a comment line must
never end in one (a test checks this). Never write a placeholder with its braces in a comment.

Terms (Original, Ultra, DDA, baseline, freeze and the rest) are defined at the end of USER_GUIDE.md.
The **Reporting Framework** is Blackboard's way to run custom SQL over REST, an alternative runner to
DDA.

## Versions

The version is set in two places, `pyproject.toml` and `src/convscan/__init__.py`, and every report
prints it, so a report can be traced to the code that made it. Each release is tagged (`v0.4.0`).

| Change | Bump |
|---|---|
| A fix or wording change that doesn't change what the reports find, or their files and columns (a typo in a note, a faster query) | Patch: 0.4.0 to 0.4.1 |
| New checks or rules, new report content, changed results, or a changed output format (files, CSV columns, query output) | Minor: 0.4.0 to 0.5.0 |
| The reports and `idmap.csv` are stable enough for others to build on | 1.0.0 |

Bump the version in the commit that makes the change, rebuild the sample reports, and add a line below.

### 0.11.0 (2026-12-02)

Fixes from a review of 0.8.0 to 0.10.1, for accuracy and speed:

- **S5e no longer reads the whole site's tests.** The deployed-test filter added in 0.9.1 joined a
  distinct list of every deployed test on the site, on every run; it's now an `exists` per test.
- **Learner activity after the pre-scan isn't lost progress.** Fewer attempts in progress or waiting for
  grading than at the pre-scan is Expected when the copy matches the Original as re-read now (an
  instructor graded them), and Needs action only when the copy has fewer than both.
- **A learner who left the Original isn't lost progress.** Their records, gone from the Original and the
  copy alike, count as an enrollment change (Expected), not as missing grades.
- **Runs from different versions are flagged.** `kit.QUERY_CHANGES` lists the query changes that change
  results; each report names those between the baseline or `--after` run and this one.
- **Student Preview rows are dropped from older runs.** S2c lists the site's preview accounts (24 on a
  large production site, 60 ms); S8 group members and S12b exceptions leave them out too.
- **`post --after` checks its run covers the same copies,** and refuses if not. It warns when
  `--baseline` differs from the baseline that run used.
- **Columns made in Remediation are in `idmap.csv`,** marked added; one replacing a deleted column of the
  same title carries the Original ID.
- **A moved item's release conditions aren't "added in Ultra".** A condition missing under one parent and
  extra under another pairs off, as "Conditions carried over exactly" already treated it.
- **A copy still being made isn't a loss.** A copy and convert task still running (status `R`, or `I`)
  is Not checked, with a note to scan again when it completes, instead of Needs action with a blank note.
- **A copy made again isn't compared record by record.** Its grade, attempt and SCORM records can't be
  matched to the old copy's, so they're no longer counted as gone in Remediation, and its ID map comes
  from the copy now.
- **Smaller fixes:** an unquoted `Yes` or `No` in `expected_settings` is no longer read as a boolean, and
  unknown setting names stop the run when the config loads; an empty nesting setting row shows 4 levels,
  as S3d counts it; the SCORM Remediation check no longer shows "new" as converted.

### 0.10.1 (2026-12-02)

Student Preview enrollments (data source `BB_STUDENT_PREVIEW`) are left out of every count and
per-learner read. On production, exiting Student Preview deleted the preview account's enrollment in two
copies overnight, which `post --after` reported as a student, and their grades and attempts, lost in
Remediation. A run made before 0.10.1 still counts the preview account, so comparing with one can show it
as one student fewer: check the enrollment's data source before treating that as a loss.

### 0.10.0 (2026-12-01)

Enrollments, grades and attempts, and SCORM learner records are reported apart and never added
together. Missing grades and attempts (or fewer in a total) need action, since they are progress and
can gate completion; ones that differ with none missing are Different. SCORM learner records that conversion didn't carry are Expected and logged (no fix); any
lost or changed during Remediation are Different, to investigate, and logged in
`data/remediation_scorm_log.csv`. `post --after` counts students enrolled before and after, and says when
the copy was made again.

### 0.8.0 (2026-11-22)

- **New setting `tracked_columns`:** a CSV of the Original grade columns an outside system tracks (header
  `orig_pk1`; optional `orig_course_id`, `title`). The hand-off report's ID map then lists only those
  columns (or says the course has none), the batch summary counts them per course, and tracked columns
  the Original no longer has get a row, `not in the Original`. `idmap.csv` gains a `tracked` column
  (`Y`, `N`, or blank with no list) and keeps every column. On a production site, 383 tracked columns in
  164 courses across three batches all matched.
- **Blogs, group journals and wikis:** S11b marks individual (course) journals as surviving, and the
  rule and check leave them out. 0.7.0 said Ultra has none of these tools, which is wrong for individual
  journals.
- **Custom language pack:** a known loss to report, not fix. The rule moves to tier 3 with no fix to
  make, and the hand-off check marks a lost custom pack Expected (a lost Blackboard pack is Different).
- **New guide, [HANDOFF_REPORT_GUIDE.md](HANDOFF_REPORT_GUIDE.md):** for the teams who review converted
  courses and fix them by hand. The user guide is brought up to date (available Originals do get copied,
  `--no-students`, Different rows before release, the conversion log, test settings) and points to it.

### 0.7.0 (2026-11-22)

From reading the conversion logs that bulk copy and convert writes, compared with the hand-off reports
and the reporting database on three production batches (332 courses). Results change where noted.

- **Conversion log path in the hand-off report.** S13 gains `conversion_log` and
  `conversion_log_summary`: where the copy and convert task writes its log in the Content Collection,
  predicted from the task's `pk1` and the copy's course ID
  (`/internal/courses/<copy>/report/ReportFile__<pk1>_1convert.json` and `..._Summary.json`). The
  Summary table lists both. convscan doesn't read the files: they're not in the reporting database.
  The predicted paths matched the Content Collection for every copy in the batch.
- **ID map: default Totals titled with a language key now match.** Conversion renames
  `OutcomeDefinition.Total.title` to "Total", so title matching (M2 and `norm()`) now reads the two
  default columns' language keys as their English titles. On the batch, all 8 `not found` columns were
  this case, and each now matches the column the conversion log names. This also applies to release
  conditions gated on such a column.
- **ID map: the order tie-break pairs columns in Grade Center order** (`gradebook_main.position`), then
  creation order, instead of creation order alone. The copy keeps the Grade Center order but not the
  creation order. Checked against other column properties on three production batches: creation order
  had paired 22 columns in 10 of 94 tied groups the wrong way round. With Grade Center order, the
  columns' attempts settings (21 of 21 groups where they differ) and their items' positions (47 of 47)
  agree with every pairing.
- **Discussion links added by conversion are expected.** A forum the Original didn't link from content
  gains a discussion link in the course's hidden discussions folder (`INTERACTIVE`). Extra links all in
  that folder are now Expected, not Different (6 courses across three batches).
- **New: blogs, journals and wikis.** S11b reads them for the course and its groups (`blogs`,
  `blog_entry`, `wiki`). A pre-conversion rule (tier 2) and a hand-off check: Expected when empty, Needs
  action with blog or journal entries, Different with a wiki, whose pages the scan can't count. Found
  in 4 of 332 courses, all group tools; the conversion log missed the journals and one wiki.
- **New: course language pack.** S1 reads `course_main.locale` and `is_locale_enforced`, and whether
  the pack is custom (`locales.is_editable`). A pre-conversion rule (tier 2) for custom packs, and a
  hand-off check, Needs action when the copy has lost its pack. Across 143 courses with a pack, all 6
  custom packs were dropped and all 137 Blackboard packs kept.
- Checked across 360 conversion logs and three production batches (332 courses): the changes above are
  the only differences from 0.6.0 in the reports.

### 0.6.0 (2026-11-20)

- **ID map: no copy column given to two Original columns.** When more Original columns share the
  candidates than the copy has (for example two "Course Home" columns with no item, and one in the
  copy), M2 now marks them all `ambiguous` with no `new_pk1`, instead of matching each to the same copy
  column. Their candidates aren't listed again as new in Ultra. Found on a production batch: 21 columns
  in 5 of 101 courses had been reported as matched.

### 0.5.0 (2026-11-20)

From a code review of everything since 0.3.0. Results change where noted.

- **Grade column count:** a lost column is no longer explained away by a Total the copy kept. The
  count now uses the column map, and "Expected, should fix" needs the undeployed tests to explain every
  extra column. The ID map's "default total, nothing graded" label follows the same rule.
- **Hidden grade columns that learners will see:** an item inside a hidden folder isn't counted as
  visible. S4 has `item_reachable` (the item and every folder above it available); the rule and the
  hand-off check use it.
- **`batch_uid`** keeps leading zeros when a run is loaded again.
- **Older runs:** a rule whose input lacks a column it needs (`requires:` in the rule file) shows as not
  checked, with the reason, instead of silently finding nothing.
- **Custom templates folder:** templates it lacks (such as the key) come from the packaged set.
- **Release conditions** that lost both their groups and their named learners, in a copy made without
  students, go to the group repair instead of Different.
- **Title matching:** Python and the M2 SQL normalize titles by the same steps; text between French
  guillemets is kept; entities are decoded in M2 too.
- **Speed:** each batch's rows are indexed by course once, content trees by parent once, and the
  undeployed-tests folder is worked out once per course. Re-rendering 4 runs (about 220 reports) takes
  about 30 seconds, with identical output. M2 normalizes titles once for both sides, S4 walks each
  content tree once, and S3e computes its description tests once.

### 0.4.1 (2026-11-20)

The pre-conversion report's findings table is headed "What to watch" (was "What could go wrong").

### 0.4.0 (2026-11-20)

- **`idmap.csv` columns changed (breaking):** database names and numeric primary keys only: `table`,
  `orig_pk1`, `new_pk1`, `orig_course_contents_pk1`, `new_course_contents_pk1`, `orig_batch_uid`,
  `new_batch_uid`. The `_nnn_1` text form (`orig_id`, `new_id`) is gone. The hand-off report's ID map
  uses the same columns.
- **Report key:** every reports folder has a `REPORT_KEY.md` giving the `table.field` behind each value,
  for the run type, with the REST API's names for the same IDs.
- **External ID and primary key:** S1 reads `course_main.batch_uid`; both reports show it and
  `course_main.pk1`.
- **Hidden grade columns:** S4 reads the attached item's availability. The rule is split in two
  (attached to an item learners can open, or attached to none), and the hand-off report has a check for
  columns that learners see with their item.
- **Matching, from a production run:** folders and learning modules count as one type; titles are
  decoded and French guillemets handled (also in M2); empty folders, dropped links, undeployed tests and,
  in copies without students, named-learner conditions read Expected instead of Different. The French
  weighted total is recognized.
- **Scan times:** reports show the scan and baseline time to the minute, with the UTC offset
  (`2026-11-19 10:35 (UTC-05:00)`); `run.json` records the offset. Older runs show the time without it.

### 0.3.0 (2026-11-18)

New-ID prefix (`new_id_prefix`, `--prefix`), TCP keepalives on the DDA connection, `post --no-reread`.

### 0.2.0 (2026-11-15)

Learner records read one by one only for students in progress (totals for the rest), schema checks,
rules for over-deep folders and draws from undeployed tests.

## Where it came from

The queries and severity tiers came out of a 2026 Original-to-Ultra conversion engagement and were made
client-neutral for this repo. Run `convscan check` first on any new site.
