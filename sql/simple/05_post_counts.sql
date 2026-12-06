-- 05. After the copy: did enrollments, grades and attempts come across?
--
-- Answers: for each Original course in the wave and its copy, the totals that should carry over. One row
-- per course pair, courses where the copy has fewer first. This counts records; it doesn't compare them
-- learner by learner (convscan's full post-scan does that).
--
-- Settings: wave_key and copy_prefix, as in 01.
--
-- Columns come in pairs, o_ for the Original and c_ for the copy, in three groups. Check them in order:
-- a student who isn't enrolled has no grades either.
--
--   1. Enrollments (should match)
--      students          enabled student enrollments (Student Preview accounts left out)
--      disabled          disabled student enrollments (the copy keeps them)
--   2. Grades and attempts on tests, assignments and other columns that aren't SCORM (should match)
--      grade_rows        students' grade records on columns that aren't calculated (no totals or averages)
--      attempts          students' attempts on those columns
--      needs_grading     of those, attempts submitted and waiting to be graded
--   3. SCORM (expected to differ; shown for reference, not in the check column)
--      scorm_grade_rows  students' grade records on SCORM columns: these should match
--      scorm_attempts    attempts on SCORM columns: usually higher in the copy, which adds an attempt
--      scorm_regs        SCORM registrations (learners' SCORM progress records) on the course's SCORM
--                        items: these differ after conversion. A SCORM item with no package (04) has none.
--
-- Read the check column:
--   same              groups 1 and 2, and SCORM grade rows, match
--   COPY LOWER: ...   the copy has fewer of the named counts. Find out why before learners are released:
--                     missing grades and attempts are learners' progress. If the Original was still
--                     available during the copy, learners may have added work there after it started.
--   copy higher: ...  the copy has more: usually records added in the copy since (validation, test
--                     accounts, learners already working in it)
--
-- Read-only, but this one reads every grade record, attempt and SCORM registration in the wave: run it on
-- its own, not alongside other heavy queries. From under a minute to a few minutes for 100 courses.

with params as (select 'Wave 1'::text as wave_key, 'ULTRA-'::text as copy_prefix),
pairs as (
  select o.course_id, o.pk1 as orig_pk, c.course_id as copy_course_id, c.pk1 as copy_pk
  from params p
  join data_source ds on ds.batch_uid = p.wave_key
  join course_main o  on o.data_src_pk1 = ds.pk1
  join course_main c  on c.course_id = p.copy_prefix || o.course_id),
sides as (
  select orig_pk as crs_pk from pairs union select copy_pk from pairs),
stu as (
  select s.crs_pk,
    count(*) filter (where cu.row_status = 0)  as students,
    count(*) filter (where cu.row_status <> 0) as disabled
  from sides s
  join course_users cu on cu.crsmain_pk1 = s.crs_pk and cu.role = 'S'
                      and not exists (select 1 from data_source pv where pv.pk1 = cu.data_src_pk1
                                      and pv.batch_uid = 'BB_STUDENT_PREVIEW')
  group by s.crs_pk),
grd as (
  select s.crs_pk,
    count(distinct gg.pk1) filter (where not g.is_scorm)                    as grade_rows,
    count(a.pk1)           filter (where not g.is_scorm)                    as attempts,
    count(a.pk1)           filter (where not g.is_scorm and a.status in (6, 9)) as needs_grading,
    count(distinct gg.pk1) filter (where g.is_scorm)                        as scorm_grade_rows,
    count(a.pk1)           filter (where g.is_scorm)                        as scorm_attempts
  from sides s
  join gradebook_main gm  on gm.crsmain_pk1 = s.crs_pk and coalesce(gm.calculated_ind, 'N') = 'N'
                         and coalesce(gm.deleted_ind, 'N') = 'N'
  cross join lateral (select gm.score_provider_handle is not distinct from 'resource/x-plugin-scormengine' as is_scorm) g
  join gradebook_grade gg on gg.gradebook_main_pk1 = gm.pk1
  join course_users cu    on cu.pk1 = gg.course_users_pk1 and cu.role = 'S'
                         and not exists (select 1 from data_source pv where pv.pk1 = cu.data_src_pk1
                                         and pv.batch_uid = 'BB_STUDENT_PREVIEW')
  left join attempt a     on a.gradebook_grade_pk1 = gg.pk1
  group by s.crs_pk),
scm as (   -- package by package, so the registration table is read through its package index
  select s.crs_pk, count(r.scorm_package_id) as scorm_regs
  from sides s
  join course_contents cc  on cc.crsmain_pk1 = s.crs_pk and cc.cnthndlr_handle = 'resource/x-plugin-scormengine'
  join scormpackage sp     on sp.api_course_id = '_' || cc.pk1 || '_1'
  join scormregistration r on r.scorm_package_id = sp.scorm_package_id and r.engine_tenant_id = sp.engine_tenant_id
  group by s.crs_pk),
tot as (
  select p.course_id, p.copy_course_id,
    coalesce(os.students, 0)         as o_students,         coalesce(cs.students, 0)         as c_students,
    coalesce(os.disabled, 0)         as o_disabled,         coalesce(cs.disabled, 0)         as c_disabled,
    coalesce(og.grade_rows, 0)       as o_grade_rows,       coalesce(cg.grade_rows, 0)       as c_grade_rows,
    coalesce(og.attempts, 0)         as o_attempts,         coalesce(cg.attempts, 0)         as c_attempts,
    coalesce(og.needs_grading, 0)    as o_needs_grading,    coalesce(cg.needs_grading, 0)    as c_needs_grading,
    coalesce(og.scorm_grade_rows, 0) as o_scorm_grade_rows, coalesce(cg.scorm_grade_rows, 0) as c_scorm_grade_rows,
    coalesce(og.scorm_attempts, 0)   as o_scorm_attempts,   coalesce(cg.scorm_attempts, 0)   as c_scorm_attempts,
    coalesce(osc.scorm_regs, 0)      as o_scorm_regs,       coalesce(csc.scorm_regs, 0)      as c_scorm_regs
  from pairs p
  left join stu os  on os.crs_pk  = p.orig_pk  left join stu cs  on cs.crs_pk  = p.copy_pk
  left join grd og  on og.crs_pk  = p.orig_pk  left join grd cg  on cg.crs_pk  = p.copy_pk
  left join scm osc on osc.crs_pk = p.orig_pk  left join scm csc on csc.crs_pk = p.copy_pk),
chk as (
  select t.*,
    concat_ws(', ',
      case when c_students < o_students                 then 'students' end,
      case when c_disabled < o_disabled                 then 'disabled' end,
      case when c_grade_rows < o_grade_rows             then 'grade_rows' end,
      case when c_attempts < o_attempts                 then 'attempts' end,
      case when c_needs_grading < o_needs_grading       then 'needs_grading' end,
      case when c_scorm_grade_rows < o_scorm_grade_rows then 'scorm_grade_rows' end) as lower,
    concat_ws(', ',
      case when c_students > o_students                 then 'students' end,
      case when c_disabled > o_disabled                 then 'disabled' end,
      case when c_grade_rows > o_grade_rows             then 'grade_rows' end,
      case when c_attempts > o_attempts                 then 'attempts' end,
      case when c_needs_grading > o_needs_grading       then 'needs_grading' end,
      case when c_scorm_grade_rows > o_scorm_grade_rows then 'scorm_grade_rows' end) as higher
  from tot t)
select course_id, copy_course_id,
  concat_ws('; ', case when lower <> '' then 'COPY LOWER: ' || lower end,
                  case when higher <> '' then 'copy higher: ' || higher end,
                  case when lower = '' and higher = '' then 'same' end) as check_result,
  o_students, c_students, o_disabled, c_disabled,
  o_grade_rows, c_grade_rows, o_attempts, c_attempts, o_needs_grading, c_needs_grading,
  o_scorm_grade_rows, c_scorm_grade_rows, o_scorm_attempts, c_scorm_attempts, o_scorm_regs, c_scorm_regs
from chk
order by lower = '', higher = '', course_id;
