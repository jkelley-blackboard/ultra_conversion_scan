# Simple SQL checks

This folder is for people who run a conversion wave and can query the site's Direct Data Access (DDA)
database, but don't run the `convscan` tool. Each file is one plain `SELECT` you paste into your own SQL
client (DBeaver, psql or similar). You need no Python, no setup and no course list.

The checks answer the questions that decide whether a wave can go ahead and whether its copies are
complete. They count records and don't compare learners one by one, so they don't replace convscan's
hand-off reports, which do.

## How the checks work

- **A wave is a data source key.** Each wave's Original courses are on their own data source key (for
  example `Wave 2`), and every query finds the wave's courses through it. Set the keys before the wave.
  The copies don't need one.
- **A copy is found by its course ID.** The copy's course ID is a prefix plus the Original's course ID
  (for example `ULTRA-` and `1234` give `ULTRA-1234`). Every query that looks at copies uses the prefix.
- **Settings sit in one line at the top.** Each query starts with a `params` line holding the wave key
  and, where needed, the prefix or a date. Edit that line and nothing else.
- **Problems sort first.** Every query puts the rows that need attention at the top and has one status
  column to read.
- **Read-only, and gentle on the replica.** The queries only read. Most finish in seconds. Check 05
  reads every grade record in the wave, so run it on its own and not alongside other heavy work.

## Run the checks for a wave

Run them in this order, because each stage depends on the one before.

1. In each file you'll use, set the wave key and the copy prefix in the `params` line.
2. Before the copy, run `01_pre_originals_ready.sql`. Go ahead only when every row says `ready`.
3. Before the copy, run `02_pre_open_attempts.sql` to list learners with tests still open, in case you
   want to tell them before the courses close.
4. While the copy runs, run `03_copy_tasks.sql` as often as you like. Wait until every row says
   `complete`.
5. After the copy, run `04_post_scorm_packages.sql`. If any row says `COPY MISSING PACKAGES`, run
   `04b_post_scorm_items_missing_package.sql` to see which items.
6. After the copy, run `05_post_counts.sql`, on its own. Look into every `COPY LOWER` row before
   learners are released into that course.
7. Run `06a_idmap_courses.sql` and `06b_idmap_grade_columns.sql`, and export the results for whoever
   updates the systems that store course and grade column IDs.

Run `07_removal_recount.sql` whenever you need it: before, during and after a removal run.

## The checks

| File | When | Answers | Status values |
|---|---|---|---|
| `01_pre_originals_ready.sql` | Before the copy | Are the Originals unavailable, and is each copy's course ID free? | `ready`, `ORIGINAL AVAILABLE`, `COPY ID IN USE`, `ORIGINAL DISABLED` |
| `02_pre_open_attempts.sql` | Before the copy | Which courses have test attempts open now, and how many are on timed tests? | No status column: every row has open attempts |
| `03_copy_tasks.sql` | During the copy | Has each course's copy task finished? | `complete`, `running`, `MARKED INCOMPLETE`, `ERROR`, `NO COPY TASK` |
| `04_post_scorm_packages.sql` | After the copy | Does every SCORM item in the copy have its package? | `ok`, `COPY MISSING PACKAGES`, `ORIGINAL MISSING TOO`, `ITEM COUNT DIFFERS`, `NO COPY` |
| `04b_post_scorm_items_missing_package.sql` | After 04 | Which SCORM items in the copies have no package? | No status column: no rows means none are missing |
| `05_post_counts.sql` | After the copy | Did enrollments, grades and attempts come across? | `same`, `COPY LOWER: ...`, `copy higher: ...` |
| `06a_idmap_courses.sql` | After the copy | Course IDs, internal keys and external IDs, Original to copy | None |
| `06b_idmap_grade_columns.sql` | After the copy | Grade column IDs, Original to copy | `matched` (and two tie-break forms), `ambiguous`, `not found` |
| `07_removal_recount.sql` | Any time | How many removal-target enrollments are left in each Original? | None: the total is the number to compare |

Each file's header explains its columns and what each status means.

## Settings

| Setting | In | Example | Meaning |
|---|---|---|---|
| `wave_key` | Every file | `'Wave 2'` | The data source key that marks the wave's Original courses |
| `copy_prefix` | 01, 03 to 06b | `'ULTRA-'` | What goes in front of the Original's course ID to make the copy's |
| `cutoff` | 07 | `date '2026-01-01'` | The last-access date the removal list was built with |

## Results that need a second look

| You see | What it usually means | What to do |
|---|---|---|
| `MARKED INCOMPLETE` in 03 on a long copy | An hourly check marks copies it can't resume as incomplete while they're still running | Wait for `complete`. Treat it as stuck only if it stays that way for hours with no new content in the copy |
| `complete` in 03, but `COPY MISSING PACKAGES` in 04 | The copy skipped SCORM packages and still reported success | Delete the copy and copy the course again, then rerun 04 |
| `COPY ID IN USE` in 01 before the copy | An earlier test copy or a failed copy holds the course ID | Delete or rename that course |
| `COPY LOWER` in 05 when the Originals were left available | Learners kept working in the Original after the copy started | Compare against the time each copy started. Make the Originals unavailable before the next wave |
| SCORM attempts higher and SCORM registrations lower in the copy (05) | How conversion carries SCORM records across | Expected; 05 shows them for reference and leaves them out of its check |
| `copy_tasks` of 1 in 03 for a course copied twice | Deleting a copy removes its task | Nothing to do |

## How these relate to convscan

The column map in `06b` is convscan's M2 query unchanged, so its results match convscan's `idmap.csv`.
The other checks are simplified versions of convscan's queries (01 from S1, 02 from S12, 03 from S13,
05 from S2, S2b and S7), plus the SCORM package check (04), which convscan doesn't make yet. They were tested read-only against a production
wave of about 100 courses, where they agreed with that wave's convscan reports.
