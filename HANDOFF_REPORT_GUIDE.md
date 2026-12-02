# Reviewing a conversion hand-off report

This guide is for the people who review courses after they're converted from the Original course view
to the Ultra course view, and who make the manual fixes. It explains what a hand-off report tells you,
how to work through one, and what to do about each kind of finding. You don't need to run convscan or
know the database to use it.

To see a report before you read on, open the sample in
[examples/sample_reports/post/](examples/sample_reports/post/): `DEMO101_handoff.md` has typical losses
and `DEMO102_handoff.md` is clean.

## Contents

1. [How the hand-off report works](#how-the-hand-off-report-works): what it compares, and what its results mean.
2. [Review a course](#review-a-course): the steps, from the status line to release.
3. [Fix common findings](#fix-common-findings): what to do about each finding you can fix by hand.
4. [Check what the report can't see](#check-what-the-report-cant-see): what to look at in the Ultra course itself.
5. [Report sections](#report-sections): what each part of the report holds.
6. [Results](#results): the six results a check can have.
7. [Checks](#checks): every check, what it compares, and what to do when it isn't Same.
8. [Terms](#terms)

## How the hand-off report works

**It compares the Ultra copy with the Original.** Each course is copied and the copy converted to
Ultra. Before the copy, the Original is scanned and the result saved as the *baseline*. After the copy,
the Ultra course is scanned and compared with the baseline, check by check: members, content, grade
columns, groups, release conditions, tests, and the grades, attempts and SCORM progress of learners in
progress. Each check gets a result, such as Same, Expected or Needs action.

**It reads data, not the screen.** The report proves that items, settings and learner records carried
over. It can't show what a learner sees on the page, so some checks stay with you (see
[Check what the report can't see](#check-what-the-report-cant-see)).

**It knows what conversion always changes.** Conversion adds folders, strips formatting from titles,
drops the Weighted Total column and so on. Changes like these are marked Expected, so the report only
asks you to look at what's left.

**One report per course, plus two batch files.** Each course has its own hand-off report. The batch
also has a summary with one line per course (`batch_summary.md`), and an ID map of old and new IDs
(`idmap.csv`) for systems outside the LMS.

## Review a course

Work through each report in this order. Most courses need only the first two steps.

1. **Read the Status line** in the Summary table at the top. It says one of three things:

   | Status | What it means |
   |---|---|
   | Ready to verify and release | Nothing blocks release. Do steps 4 and 5 |
   | Review N difference(s) before release | Some checks changed in a way that needs a look. Start at step 3 |
   | N item(s) need action before release | Known losses to fix. Start at step 2 |

   It may add "N item(s) to fix after release": those don't hold the course up (step 5).

2. **Fix each item under "Needs action before release".** Each one names what was lost and what to do.
   [Fix common findings](#fix-common-findings) covers the usual ones. Some, such as restoring groups or
   answer values, may be done by script by your project team: check with them before fixing by hand.
3. **Look into each "Different" row** in the Checks table. Find out why it changed: a change made to
   the Original after it was scanned, a conversion behavior not yet allowed for, or a real loss. Fix
   it, or record why it's acceptable.
4. **Check what the report can't see,** in the Ultra course itself, as a learner would (see
   [Check what the report can't see](#check-what-the-report-cant-see)).
5. **Plan the fixes under "Expected, should fix: not blockers".** Learners lose nothing through
   these, so they can be done after the course opens. They make the Ultra course read the way the
   Original did.
6. **Tell the person who runs the scans when you're done.** They scan the course again, and fixed
   items should then read Same. A course is ready for learners when it has no Needs action rows, its
   Different rows are explained, and your checks in the Ultra course are done.

## Fix common findings

What to do about the findings you're most likely to see. The note in each report row names the items,
groups or columns involved.

| Finding (check) | What happened | What to do |
|---|---|---|
| Groups in use | Groups aren't carried over, so the copy has none of the Original's groups with members | Recreate the groups and add their members. Then put each group back into the release conditions and test exceptions that used it (next row) |
| Conditions carried over exactly ("lost only their group(s)") | The release condition carried over, but the group it named didn't exist in the copy | After restoring the groups, add each group back to the item's release condition |
| Questions with partial-credit answer values | Conversion set the partial credit on wrong answers to 0%, which lowers some scores | Re-enter the answer values on each question named |
| Hidden items now visible to learners | An item hidden in the Original shows in the copy | Hide it again, unless it should now be visible |
| Hidden columns now visible | A grade column hidden in the Original shows to learners in the copy | Hide it again, or decide that learners may see it |
| Hidden columns that learners see with their item | In Ultra a grade column shows whenever its item does, so these scores become visible | Nothing to fix without hiding the item. Decide whether learners seeing these scores is acceptable |
| Items wrapped in a folder by conversion | Each item now sits inside an ordinary folder of its own name, so learners open the folder, then the item. Ultra documents aren't counted: they're stored as a folder holding their body, but learners see one item | After the course opens: move the item out and delete the empty folder |
| Folders moved up by conversion | A folder nested deeper than the site allows was moved up into its learning module | After the course opens: restructure if it matters. The report's "Folders moved up" section lists where each landed |
| Undeployed tests in a hidden folder | Tests never deployed in the Original sit in a hidden folder at the top of the course, each with a grade column | Leave the folder hidden, or delete it. Deleting it removes those grade columns too |
| Blogs, group journals and wikis | Conversion removes blogs, group journals and wikis. Only individual journals survive | Nothing can bring them back. If learners need what was in them, rebuild it another way (for example as a discussion) |
| Language pack | The Original used a custom language pack; the copy shows the site's default | Nothing to fix. Let the course team know |
| Content types carried over ("Known loss: conversion drops course links and tool links") | Course links and tool links don't convert | Recreate the links learners need, or point to the item directly |
| Test settings (not a check) | Every test's deployment and result-release settings change in conversion | Review each test's settings in Ultra: availability, attempts, and when learners see results and feedback |

## Check what the report can't see

The report proves the data carried over. Look at these in the Ultra course, ideally in a learner
view:

- **Gated paths.** Open each item that has a release condition as a learner who meets it and one who
  doesn't. Ultra may apply the same condition differently (learning-module sequencing, folders moved up).
- **SCORM resume.** Open a SCORM package as a learner in progress and check it resumes where they left
  off.
- **Links and files.** Links inside SCORM packages and Content Collection pages that point back to the
  Original course, and files linked from the Content Collection.
- **Embedded content.** Images, links and media embedded in item text. The conversion log (next item)
  names any it couldn't convert.
- **The conversion log.** The Summary table gives the path of the log that the conversion wrote for
  this course: every item, what conversion did to it, and any failures. An administrator can open it by
  adding `/bbcswebdav` before the path, after the site's address. It names failed embedded links and
  images, questions with attachments, and items that converted with problems. It doesn't flag hidden
  items that became visible, and its own High, Medium and Low labels don't match what matters to
  learners, so use it for detail alongside this report, not in place of it.
- **Calculated columns.** Totals and calculated columns are worked out when shown, so check a few
  learners' values.

## Report sections

Each hand-off report reads top to bottom, from verdict to detail.

| Section | What it holds |
|---|---|
| Summary | The Original and Ultra course IDs, external IDs and database keys; learner counts; the conversion log's path; the count of each result; and the Status line |
| Needs action before release | Each known loss to fix before learners use the course, with what to do |
| Expected, should fix: not blockers | Changes conversion always makes, with nothing lost for learners, to tidy after the course opens |
| Checks | Every check in one table: area, check, the Original's value, the copy's value, the result and a note |
| Folders moved up by conversion | Where each too-deep folder landed (only when there are any) |
| ID map | Old and new IDs of the course and its grade columns, and how each column was matched. If your project tracks only some columns (the ones an outside system uses), only those are listed |
| Site conversion settings at the post-scan | Site-wide settings that shaped how every course converted |
| Not checked by this scan | What to check another way |

## Results

| Result | Meaning | What to do |
|---|---|---|
| Same | Matches the Original | Nothing |
| Expected | Changed the way conversion always changes it (extra folders, titles without formatting, the Weighted Total dropped) | Nothing |
| Expected, should fix | Changed the way conversion always changes it, with nothing lost for learners, but the course reads better once it's put back | Fix after the course opens |
| Different | Changed in a way that needs a look | Find out why before release |
| Needs action | A known loss with a known fix | Fix before release, then ask for a new scan |
| Not checked | The data wasn't there to compare | Check another way |

## Checks

What each check compares and what to do when it isn't Same. The Checks table in each report gives the
values and a note naming the items involved.

| Area | Check | Compares | When it isn't Same |
|---|---|---|---|
| Course | Copy exists | That an Ultra copy with the expected ID exists | Needs action: the copy wasn't made. Ask the person who runs the conversions |
| Course | Copy and convert task | That the copy task finished | Needs action if it failed |
| Course | Failed system tasks | Any failed task on the copy | Needs action: ask the person who runs the conversions |
| Course | Language pack | The course's language pack | Expected when a custom pack was dropped (tell the course team). Different if a standard pack was lost |
| Members | Active members, Students, Students in progress, Students completed or expired, Disabled students | Membership counts | Different: check whether people were added or removed after the scan. When the copy was made without learners, student counts of zero are Expected |
| Content | Tests and assignments, SCORM items, Discussion links, LTI tool links, All items | Item counts by type | Different: an item type is missing or extra. Find it in the note or the content types check |
| Content | Content types carried over | Each content type, Original against copy | Different when a type is short. Course and tool links are a known loss |
| Content | Folders moved up by conversion | Folders nested too deep, found again in the copy | Expected, should fix: restructure after the course opens if it matters |
| Content | Empty folders not carried over | Empty folders | Expected: nothing to fix |
| Content | Undeployed tests in a hidden folder | Tests never deployed in the Original | Expected, should fix: keep the folder hidden or delete it |
| Content | Items wrapped in a folder by conversion | Items now inside an ordinary folder of their own name (not Ultra documents) | Expected, should fix: move the item out after the course opens |
| Content | Hidden items still hidden, Hidden items now visible to learners, Visible items now hidden | Each item's availability | Needs action when hidden items became visible (hide them again); Different when visible items became hidden (show them, if learners need them) |
| Content | Items not found by title in Ultra | Items with no match by title in the copy | Different: check whether each was renamed or lost |
| Content | Blogs, group journals and wikis | Blogs, group journals and wikis, which conversion removes | Expected when empty; Needs action when they had entries; Different for a wiki (check its pages in the Original) |
| Grades | Grade columns | Number of grade columns | Expected when only the Weighted Total (or an unused default Total) is gone. Different: see the ID map for columns not found |
| Grades | Hidden columns now visible | Hidden columns that learners can now see | Needs action: hide them again or accept them |
| Grades | Hidden columns that learners see with their item | Hidden columns attached to an item learners can open | Expected: decide whether that's acceptable |
| Groups | Groups, Groups in use | Groups and their members | Needs action: recreate the groups and members |
| Release conditions | Gated items still gated | Items with a release condition | Different: re-create the missing conditions on the items named |
| Release conditions | Conditions carried over exactly | Each condition's item, type, scores, dates, grade column, groups and named learners | Needs action when only groups were lost (put them back); Different when anything else changed |
| Release conditions | Conditions added in Ultra | Conditions in the copy the Original doesn't have, counted per item title, parent folder, rule and condition, so a rule copied onto a second item with the same title counts | Different: check who can now open each item named. Rules on an item are alternatives, so an added rule opens it to more learners |
| Tests | Questions with partial-credit answer values | Partial credit on answers | Needs action: re-enter the answer values |
| Tests | Questions in tests, Questions drawn through random blocks and question sets, Pools and question banks | Question counts and how they're drawn | Different: check the tests named still offer the same questions |
| Tests | Test exceptions | Extra time or attempts given to learners or groups | Different: re-create the exceptions named |
| Grades and attempts | Grade and attempt records matching, Attempts in progress, Submissions waiting for grading | Each learner in progress, grade column by grade column | Needs action when any are missing or fewer: grades and attempts are progress and can gate completion, so find out why for the learners named, checking first that they're still enrolled. Different when they differ with none missing (an extra open attempt on a SCORM column is common): check them. Expected when the copy was made without learners |
| Grades and attempts | Unavailable students' grades and attempts, Disabled students' grades and attempts | Totals for students who can't resume | Needs action when the copy has fewer; Different when it has more. Ask for the Original to be scanned learner by learner |
| SCORM | SCORM resume state, SCORM records with the same resume state | Each learner's place in each SCORM package (their learner records) | Expected: conversion doesn't carry every one and there is no fix, so they are logged. A missing learner record isn't a missing enrollment; a learner still enrolled keeps their grades and attempts and restarts the package |
| SCORM | Unavailable students' SCORM learner records, Disabled students' SCORM learner records | Totals for students who can't resume | Expected: logged, no fix |
| SCORM | SCORM learner records kept through Remediation (`post --after` only) | Each learner record in the copy as converted, still there and unchanged | Different: not expected, so investigate against the Remediation log. There is no fix; they are logged |

## Terms

| Term | Meaning |
|---|---|
| Original, Ultra | The two course views in Blackboard LMS. Conversion moves a course from Original to Ultra |
| Baseline | The scan of the Original made before the copy, which the hand-off report compares against |
| Copy | The Ultra course made from the Original. Its ID is the Original's with a prefix or suffix |
| In progress | A student who can still open the course and resume |
| Enrollment | A student's membership of the course (`course_users`), counted under Members. Student Preview accounts aren't counted (from 0.10.1): the LMS deletes their enrollments when someone exits Student Preview |
| Grades and attempts | A student's grade rows and attempts (`gradebook_grade`, `attempt`): their progress, which can gate completion. One missing needs action; one that differs is checked |
| Learner record | One learner's SCORM progress in one package (`scormregistration` and its activity rows). Not an enrollment, and not a grade. Lost in conversion: expected and logged. Lost during Remediation: not expected, investigated and logged. Neither has a fix |
| Release condition | A rule that controls when learners see an item (for example, after a score on a test) |
| Wrapped item | An item that conversion put inside an ordinary folder of its own name. An Ultra document, stored as a folder holding its body, isn't one |
| ID map | The list of old and new course and grade column IDs, for systems outside the LMS |
| Conversion log | The record the conversion writes for each copy: every item and what happened to it |
