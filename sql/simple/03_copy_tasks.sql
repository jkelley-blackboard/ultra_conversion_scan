-- 03. During the copy: where each course's copy task stands
--
-- Answers: for each Original course in the wave, has its copy (copy and convert) task finished?
-- One row per Original course, unfinished and failed ones first. When a course was copied more than once,
-- the row shows the latest task and copy_tasks says how many are still on record (deleting a copy
-- removes its task, so a course copied again after its first copy was deleted shows 1).
--
-- Settings: wave_key and copy_prefix, as in 01.
--
-- Read the task_status column:
--   complete                   finished (task status C). Check 04 next: a copy can report success
--                              and still have skipped SCORM packages.
--   running                    still running (R)
--   MARKED INCOMPLETE          status I. On a long copy this is usually wrong: an hourly check marks a
--                              copy it can't resume "incomplete" while it is still running. Wait for
--                              complete before judging the copy; treat it as stuck only if it stays I
--                              with no new content appearing for hours.
--   ERROR                      the task failed (E). results_text has the message.
--   NO COPY TASK               no copy task names this course and its copy ID
--
-- hours is the time from start to end, or to now while the task is running.
-- Read-only; reads queued_tasks, the site's task list.

with params as (select 'Wave 1'::text as wave_key, 'ULTRA-'::text as copy_prefix),
orig as (
  select cm.course_id, p.copy_prefix || cm.course_id as copy_course_id
  from params p
  join data_source ds on ds.batch_uid = p.wave_key
  join course_main cm on cm.data_src_pk1 = ds.pk1),
copy_tasks as (       -- title: 'copy|course.copy.queue.task.label|<copy course ID>,<source course ID>'
  select t.pk1, t.status, t.start_date, t.end_date, t.results,
         split_part(regexp_replace(t.title, '^[^|]*\|[^|]*\|', ''), ',', 1) as copy_id,
         split_part(regexp_replace(t.title, '^[^|]*\|[^|]*\|', ''), ',', 2) as source_id
  from queued_tasks t
  where t.title like 'copy|%'),
latest as (
  select o.course_id, o.copy_course_id, ct.pk1 as task_pk1, ct.status, ct.start_date, ct.end_date, ct.results,
         count(ct.pk1) over (partition by o.course_id)                                 as copy_tasks,
         row_number() over (partition by o.course_id order by ct.pk1 desc nulls last)  as n
  from orig o
  left join copy_tasks ct on ct.source_id = o.course_id and ct.copy_id = o.copy_course_id)
select course_id, copy_course_id,
  case coalesce(status, '-') when 'C' then 'complete' when 'R' then 'running' when 'I' then 'MARKED INCOMPLETE'
              when 'E' then 'ERROR' when '-' then 'NO COPY TASK' else status end as task_status,
  task_pk1, copy_tasks, start_date, end_date,
  round(extract(epoch from (coalesce(end_date, now()) - start_date)) / 3600.0, 1) as hours,
  left(results, 200) as results_text
from latest
where n = 1
order by case coalesce(status, '-') when 'I' then 1 when 'R' then 2 when 'C' then 4 else 0 end, course_id;
