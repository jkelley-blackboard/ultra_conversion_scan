-- 08. After the copy: did learners work in the Original after its copy started?
--
-- Answers: for each Original course in the wave, whether students went into it, started or changed attempts,
-- or made SCORM progress after the copy began. Anything done in the Original after that moment isn't in the
-- copy. Make the Originals unavailable before the copy (check 01) and this should show nothing. One row per
-- Original course, courses with activity first.
--
-- Settings: wave_key and copy_prefix as in 01, and site_time_zone, the site's time zone. The LMS stores
-- course access and attempt times in the site's local time and the SCORM engine stores UTC, so the copy's
-- start is converted for the SCORM comparison.
--
-- Columns:
--   copy_started              when the copy began: its copy task's start, or the copy course's creation time
--                             when no task is on record (site local time)
--   students_in_after         students whose last access to the Original is after copy_started
--   attempts_after            students' attempts started or changed after copy_started (tests, assignments
--                             and SCORM columns)
--   scorm_regs_updated_after  SCORM registrations in the Original updated after copy_started
--   last_activity             the latest of those times (site local time)
--
-- Read the status column:
--   none after copy           nothing in the Original changed after the copy began
--   ACTIVITY AFTER COPY       some work is in the Original only. Last access alone isn't proof of new work
--                             (a learner may only have looked); attempts or SCORM updates are
--   NO COPY                   no course with the copy's course ID
--
-- Read-only. Reads the wave's enrollments, attempts and SCORM registrations through their indexes: a
-- few seconds to a minute for 100 courses.

with params as (select 'Wave 1'::text as wave_key, 'ULTRA-'::text as copy_prefix,
                       'America/New_York'::text as site_time_zone),
pairs as (
  select o.pk1 as orig_pk, o.course_id, c.course_id as copy_course_id, c.pk1 as copy_pk, p.site_time_zone,
         coalesce((select max(t.start_date) from queued_tasks t
                   where t.title = 'copy|course.copy.queue.task.label|' || c.course_id || ',' || o.course_id),
                  c.dtcreated) as copy_started
  from params p
  join data_source ds on ds.batch_uid = p.wave_key
  join course_main o  on o.data_src_pk1 = ds.pk1
  left join course_main c on c.course_id = p.copy_prefix || o.course_id),
acc as (
  select p.orig_pk, count(*) as students_in_after, max(cu.last_access_date) as last_access
  from pairs p
  join course_users cu on cu.crsmain_pk1 = p.orig_pk and cu.role = 'S' and cu.last_access_date > p.copy_started
                      and not exists (select 1 from data_source pv where pv.pk1 = cu.data_src_pk1
                                      and pv.batch_uid = 'BB_STUDENT_PREVIEW')
  group by p.orig_pk),
att as (
  select p.orig_pk, count(*) as attempts_after,
         max(greatest(a.attempt_date, a.date_modified)) as last_attempt
  from pairs p
  join gradebook_main gm  on gm.crsmain_pk1 = p.orig_pk
  join gradebook_grade gg on gg.gradebook_main_pk1 = gm.pk1
  join course_users cu    on cu.pk1 = gg.course_users_pk1 and cu.role = 'S'
                         and not exists (select 1 from data_source pv where pv.pk1 = cu.data_src_pk1
                                         and pv.batch_uid = 'BB_STUDENT_PREVIEW')
  join attempt a          on a.gradebook_grade_pk1 = gg.pk1
                         and (a.attempt_date > p.copy_started or a.date_modified > p.copy_started)
  group by p.orig_pk),
scm as (   -- SCORM engine times are UTC: compare with the copy's start converted to UTC
  select p.orig_pk, count(*) as scorm_regs_updated_after,
         max(r.update_dt_utc) as last_scorm_utc
  from pairs p
  join course_contents cc  on cc.crsmain_pk1 = p.orig_pk and cc.cnthndlr_handle = 'resource/x-plugin-scormengine'
  join scormpackage sp     on sp.api_course_id = '_' || cc.pk1 || '_1'
  join scormregistration r on r.engine_tenant_id = sp.engine_tenant_id and r.scorm_package_id = sp.scorm_package_id
                          and r.update_dt_utc > (p.copy_started at time zone p.site_time_zone) at time zone 'UTC'
  group by p.orig_pk)
select p.course_id, p.copy_course_id, p.copy_started,
  case when p.copy_pk is null then 'NO COPY'
       when coalesce(acc.students_in_after, 0) + coalesce(att.attempts_after, 0)
            + coalesce(scm.scorm_regs_updated_after, 0) > 0 then 'ACTIVITY AFTER COPY'
       else 'none after copy' end                       as status,
  coalesce(acc.students_in_after, 0)                    as students_in_after,
  coalesce(att.attempts_after, 0)                       as attempts_after,
  coalesce(scm.scorm_regs_updated_after, 0)             as scorm_regs_updated_after,
  greatest(acc.last_access, att.last_attempt,
           (scm.last_scorm_utc at time zone 'UTC') at time zone p.site_time_zone) as last_activity
from pairs p
left join acc on acc.orig_pk = p.orig_pk
left join att on att.orig_pk = p.orig_pk
left join scm on scm.orig_pk = p.orig_pk
order by coalesce(acc.students_in_after, 0) + coalesce(att.attempts_after, 0)
         + coalesce(scm.scorm_regs_updated_after, 0) = 0, p.copy_pk is not null, p.course_id;
