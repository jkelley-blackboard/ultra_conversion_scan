# Report Key: sample_pre

**Where each value comes from.** This key goes with the pre-conversion reports in this folder. It gives the database table and field behind each value, written as `table.field`.

The tables are in the Blackboard LMS reporting database, read through Direct Data Access (DDA). Each value comes from one query in the SQL kit (`conversion_scan.template.sql`), named by its label (S1, S2 and so on), so you can run the same query yourself. Every query is read-only.

## IDs

**Primary keys.** Every table has a numeric primary key, its `pk1` field. The reports and `idmap.csv` give every ID as that number, exactly as the database stores it and as DDA returns it (for example `1002`), so it can be joined straight to the tables.

There are three kinds of primary key in these reports. Each belongs to a different table, and the same number in two tables means two different things:

| ID | Field | What it identifies | Where it appears |
|---|---|---|---|
| **Course primary key** | `course_main.pk1` | The course | The top of each report, and the course row of the ID map (`table` = `course_main`) |
| **Grade column ID** | `gradebook_main.pk1` | A column in the Grade Center or gradebook: what scores are recorded against (`gradebook_grade.gradebook_main_pk1`), and what an outside system reads grades from | Grade column rows of the ID map (`table` = `gradebook_main`, `orig_pk1`, `new_pk1`) |
| **Content ID** | `course_contents.pk1` | An item in the course: a test link, SCORM package, assignment, folder or document | The ID map's `orig_course_contents_pk1` and `new_course_contents_pk1`, and `content_pk` in the data files |

A grade column and its item are linked by `gradebook_main.course_contents_pk1`, which holds the item's content ID. Columns with no item (totals, calculated columns, columns made by hand) have no content ID. A test has a third ID of its own, `qti_asi_data.pk1` (`gradebook_main.qti_asi_data_pk1`), which the reports don't show.

Conversion gives every course, grade column and item a new primary key, so each Original ID has a different Ultra ID.

**Course ID.** The readable ID, such as `DEMO101`, is `course_main.course_id`. The copy's course ID is the prefix, the Original's course ID, then the suffix (for example `DEMO101-7777`), as set in the run's configuration.

**External ID.** `course_main.batch_uid` is the ID that integrations, SIS feeds and the REST API's `externalId:` lookups use. Both reports show it. After copy and convert, the copy's external ID is the same as its new course ID, until an integration changes it.

**Learners.** Learners appear only as `users_pk1` (`users.pk1`, the same in the Original and the copy) or `course_users.pk1` (the enrollment), never by name, username or email.

**In the REST API.** The Blackboard LMS REST API names the same values differently, and writes a primary key as text: an underscore, the number, then `_1` (`pk1` 1002 is `_1002_1`). The reports don't use that form. A course has three IDs:

| REST field | Database field | Form | Example |
|---|---|---|---|
| Course `id` | `course_main.pk1` (the course primary key) | `_1234_1` | `_101_1` |
| Course `courseId` | `course_main.course_id` | As stored | `DEMO101` |
| Course `externalId` | `course_main.batch_uid` | As stored | `DEMO101` |
| Grade column `id` | `gradebook_main.pk1` (the grade column ID) | `_1234_1` | `_1002_1` |
| Grade column `contentId` | `gradebook_main.course_contents_pk1` (the item's content ID) | `_1234_1` | |
| Content `id` | `course_contents.pk1` (the content ID) | `_1234_1` | |
| User `id` | `users.pk1` (`users_pk1` in the data files) | `_1234_1` | |

A course can be looked up by any of its three IDs: `/courses/_101_1`, `/courses/courseId:DEMO101` or `/courses/externalId:DEMO101`. To use a `pk1` from the reports in a REST call, write it as `_<pk1>_1`.

## The course

| Row | Source |
|---|---|
| Course ID | `course_main.course_id` (S1) |
| Course primary key | `course_main.pk1` (S1) |
| External ID | `course_main.batch_uid` (S1) |
| New course ID | The prefix, `course_main.course_id`, then the suffix (S1) |
| Available to learners now | `course_main.available_ind` (S1) |
| Members | `course_users` rows with `row_status` 0; staff have a `role` other than `S`, students have `role` `S` (S2) |
| Students in progress | Students with `course_users.available_ind` = `Y` (S2) |
| Active in the last 30 days, not for 90 days, never accessed | `course_users.last_access_date` of students in progress (S2) |
| Students completed or expired | Students with `course_users.available_ind` = `N` (S2) |
| Disabled students | Students with `course_users.row_status` other than 0 (S2) |
| Content: items, tests, assignments, SCORM, discussion links, LTI links | `course_contents` rows, by `cnthndlr_handle` (S3; values under [Code values](#code-values)) |
| Gated items | Items in `course_contents` with a release rule in `avl_rule` (S9) |
| Grade columns | `gradebook_main` rows, deleted columns left out (S4) |
| Groups | `groups` rows (S8) |
| Partial-credit questions | Questions in tests with `qti_asi_data.bbmd_partialcredit` = `Y` (S5b) |
| Discussion posts | `msg_main` rows in the course's forums (`conference_main`, `forum_main`) (S11) |

## Findings

Each finding in a report's "What to watch" is one rule applied to one query's rows. The fields below are the ones the rule tests.

| Finding | Query | Fields tested |
|---|---|---|
| New course ID already in use | S1 | `course_main.course_id` of the expected new ID already exists |
| New course ID too long | S1 | Length of the expected new course ID |
| Course is available to learners | S1 | `course_main.available_ind` = `Y` |
| Test attempts open now | S12 | `attempt.status` 3, 4 or 8 on a test's grade rows |
| Timed tests with attempts open now | S12 | `course_assessment.time_limit` with open attempts |
| Tests that require a secure browser | S12 | `course_assessment.req_secure_browser_take_ind` = `Y` |
| Tests with a proctoring service | S12 | `course_assessment.proctoring_service_handle` set |
| Test exceptions (extra time or attempts) | S12b | `user_test_option` rows |
| Assignments started but not submitted | S7 | `attempt.status` 3, 4 or 8 on assignment columns (`gradebook_main.score_provider_handle`) |
| SCORM attempts in progress | S7 | `attempt.status` 3, 4 or 8 on SCORM columns |
| Work waiting to be graded | S7 | `attempt.status` 6 or 9 |
| Work waiting to be graded from students who can't open the course | S2b | `attempt.status` 6 or 9, for unavailable or disabled students |
| Partial credit in tests that open the next step | S5b | `qti_asi_data.bbmd_partialcredit` = `Y`, in a test whose column release conditions read with one score range (`avl_crit.gradebook_main_pk1`, `min_score`, `max_score`) |
| Partial credit in tests that route learners by score | S5b | The same, in a test read with two or more score ranges |
| Partial credit in graded tests | S5c | Answer weights between 0% and 100% in the question data (`qti_asi_data.data`) |
| Questions that give partial credit in proportion | S5c | Partial credit on, with no weight per answer |
| Question types that conversion removes | S5d | `qti_asi_data.bbmd_questiontype` 4, 10, 14 or 15 |
| Tests that draw questions from an undeployed test | S5f | Random blocks (`qti_block_mapping`) drawing from a test with no `course_assessment` row |
| Undeployed tests that conversion puts in a hidden folder | S5f | Tests (`qti_asi_data.bbmd_assessmenttype` 1) with no `course_assessment` row |
| Release conditions that depend on groups | S8 | `avl_crit_acl_group` rows naming a group |
| Groups with members | S8 | `group_users` rows |
| Test exceptions given to a group | S8 | `user_test_option.groups_pk1` |
| Release conditions on discussions | S9 | `avl_rule` on items with `cnthndlr_handle` `resource/x-bb-forumlink` |
| Release conditions on calculated columns | S9 | `avl_crit.gradebook_main_pk1` pointing at a column with `gradebook_main.calculated_ind` other than `N` |
| Release conditions that name individual learners | S9 | `avl_crit_acl_user` rows |
| Hidden grade columns that learners will see | S4 | `gradebook_main.visible_ind` = `N`, and the attached item can be reached: `item_reachable` = `Y`, meaning the item and every folder or learning module above it have `course_contents.available_ind` = `Y` |
| Hidden grade columns not attached to an item | S4 | `gradebook_main.visible_ind` = `N`, and `gradebook_main.course_contents_pk1` empty |
| Grade columns not attached to an item | S4 | `gradebook_main.course_contents_pk1` empty, not calculated (`calculated_ind`), not created by hand (`user_created_ind`) |
| Folders nested deeper than Ultra allows | S3d | Depth from the `course_contents.parent_pk1` chain, against `system_registry` key `course.structure.max_level_of_nesting` |
| Folder descriptions that lose links, media or files | S3e | Folder text (`course_contents.main_data`) with links, images or over 750 characters, or files (`course_contents_files`), with descriptions not becoming documents |
| Folder descriptions that lose their formatting | S3e | Formatting tags in `course_contents.main_data`, with descriptions not becoming documents |
| Folder descriptions that become documents | S3e | Any folder description, with descriptions becoming documents |
| Items hidden from learners | S3b | `course_contents.available_ind` = `N` |
| Course links, Tool links | S3c | `cnthndlr_handle` `resource/x-bb-courselink`, `resource/x-bb-toollink` |
| Content that conversion removes | S3c | `cnthndlr_handle` for wikis, blogs, achievements, module pages, syllabi and self and peer assessments |
| Blogs, group journals and wikis | S11b | `blogs` rows (`journal_ind` = `Y` for a journal) and `wiki` rows for the course and its groups, with `blog_entry` counts. Individual (course) journals survive conversion and are left out (`survives`) |
| Custom course language pack | S1 | `course_main.locale` set to a custom pack (`locales.is_editable` = `Y`) |
| Content types not yet covered by conversion testing | S3c | Any other `cnthndlr_handle` |
| Items with display dates | S3 | `course_contents.start_date` or `end_date` set |
| Links to the Content Collection | S3 | `course_contents.main_data` or `web_url` pointing at the Content Collection |
| HTML pages in the Content Collection | S3 | `course_contents.web_url` to an HTML file in the Content Collection |
| LTI tool links | S3 | `cnthndlr_handle` starting `resource/x-bb-blti` |
| SCORM packages with a time limit | S6 | `scormpackageproperties.time_limit` |

## Site conversion settings

The reports list these from `system_registry.registry_value`, by `system_registry.registry_key` (S14). A key with no row means the setting has never been changed, so the default applies.

| Setting | `registry_key` | Default |
|---|---|---|
| Blackboard LMS version | `release_number` | |
| Content takes the release conditions of its folder or learning module | `featureFlags:feature.course.release.condition.inheritance:Tenant` | |
| Levels of nested content | `course.structure.max_level_of_nesting` | 3 (any row means the additional level is on: 4) |
| Content areas become learning modules | `ultraui.converting.content.areas.to.learning.modules` | |
| Folder and learning module descriptions become documents | `ultraui.converting.folder.and.learning.module.descriptions.to.documents` | Yes |
| Undeployed tests become question banks | `ultraui.converting.undeployed.tests.to.question.banks` | No |

## Code values

| Field | Values |
|---|---|
| `course_users.role` | `S` student, `P` instructor, `T` teaching assistant, `B` course builder, `G` grader, or a custom role |
| `course_users.row_status` | 0 enabled, 2 disabled |
| `course_users.available_ind` | `Y` in progress, `N` completed or access expired |
| `course_main.available_ind`, `course_contents.available_ind` | `Y` available to learners, `N` hidden |
| `gradebook_main.visible_ind` | `Y` shown to learners, `N` hidden |
| `gradebook_main.calculated_ind` | `N` not calculated; any other value is a calculated column (total, average, weighted) |
| `attempt.status` | 1 not attempted, 2 abandoned, 3 in progress, 4 suspended, 5 cancelled, 6 needs grading, 7 completed, 8 in more progress, 9 needs more grading. Open: 3, 4, 8. Submitted: 6, 7, 9 |
| `qti_asi_data.bbmd_asi_type` | 1 assessment, 2 section, 3 question |
| `qti_asi_data.bbmd_assessmenttype` | 1 test, 4 pool or question bank |
| `course_assessment.timer_completion` | `H` auto-submit on, `C` auto-submit off |
| `queued_tasks.status` | `C` complete, `E` error, `I` in progress |

**Content types** (`course_contents.cnthndlr_handle`):

| Value | Type |
|---|---|
| `resource/x-bb-folder` | Folder |
| `resource/x-bb-lesson` | Learning module |
| `resource/x-bb-document` | Item or document |
| `resource/x-bb-asmt-test-link` | Test |
| `resource/x-bb-assignment` | Assignment |
| `resource/x-plugin-scormengine` | SCORM package |
| `resource/x-bb-forumlink` | Discussion link |
| `resource/x-bb-courselink` | Course link |
| `resource/x-bb-toollink` | Tool link |
| `resource/x-bb-externallink` | Web link |
| `resource/x-bb-blti...` | LTI tool link |

## The queries

| Query | Reads | Tables |
|---|---|---|
| S1 | Course identity and status | `course_main` |
| S2 | Members by role and state | `course_users` |
| S2b | Totals for unavailable and disabled students | `course_users`, `gradebook_grade`, `gradebook_main`, `attempt`, SCORM engine tables |
| S2c | The site's Student Preview accounts, left out of every compare | `users`, `data_source` |
| S3 | Content counts | `course_contents` |
| S3b | Every item with its path | `course_contents` |
| S3c | Content types | `course_contents` |
| S3d | Folders nested too deep | `course_contents`, `system_registry` |
| S3e | Folder descriptions | `course_contents`, `course_contents_files`, `system_registry` |
| S4 | Grade columns | `gradebook_main`, `gradebook_grade`, `course_contents` |
| S5b, S5c | Partial-credit questions and their answer weights | `gradebook_main`, `qti_asi_data`, `qti_block_mapping`, `avl_crit` |
| S5d | Question types | `qti_asi_data`, `qti_block_mapping` |
| S5e | Question sources | `qti_asi_data`, `qti_block_mapping` |
| S5f | Undeployed tests | `qti_asi_data`, `course_assessment`, `qti_block_mapping`, `system_registry` |
| S6 | SCORM settings | `course_contents`, `scormbbpackageinfo`, `scormbbgradebookinfo`, `scormpackage`, `scormpackageproperties` |
| S7 | Each learner's grades and attempts | `course_users`, `gradebook_main`, `gradebook_grade`, `attempt` |
| S8, S8b | Groups and their members | `groups`, `group_users`, `avl_crit_acl_group`, `user_test_option`, `course_users` |
| S9 | Release conditions | `course_contents`, `avl_rule`, `avl_crit`, `avl_crit_acl_group`, `avl_crit_acl_user`, `gradebook_main`, `groups` |
| S10 | Each learner's SCORM records | `scormpackage`, `scormregistration`, `scormactivity`, `scormactivityrt`, `course_users` |
| S11 | Discussion volume | `conference_main`, `forum_main`, `msg_main` |
| S11b | Blogs, journals and wikis (individual journals marked as surviving) | `blogs`, `blog_entry`, `wiki`, `groups` |
| S12, S12b | Test settings and exceptions | `gradebook_main`, `course_assessment`, `attempt`, `user_test_option`, `groups` |
| S13 | System tasks | `queued_tasks` |
| S14 | Site conversion settings | `system_registry` |
| M2 | Grade column map, Original to copy | `course_main`, `gradebook_main`, `course_contents` |
