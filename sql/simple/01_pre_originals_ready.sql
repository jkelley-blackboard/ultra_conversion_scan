-- 01. Before the copy: are the wave's Original courses ready to copy?
--
-- Answers: is every Original course in the wave unavailable to students, and is each copy's course ID
-- still free? Run it before starting the copy. One row per Original course, problems first.
--
-- Settings: edit the two values in the params line.
--   wave_key     the data source key that marks the wave's Original courses
--   copy_prefix  what goes in front of the Original's course ID to make the copy's course ID
--
-- Read the status column:
--   ready                      nothing to do
--   ORIGINAL AVAILABLE         students can still work in the Original. Work done after the copy starts
--                              isn't in the copy. Make the Original unavailable before copying.
--   COPY ID IN USE             a course with the copy's course ID already exists, so the copy can't use it.
--                              Expected after the copy has run; before it, delete or rename the old course.
--   ORIGINAL DISABLED          the Original course is disabled (row_status not 0)
--
-- Read-only and light: a few hundred rows from course_main.

with params as (select 'Wave 1'::text as wave_key, 'ULTRA-'::text as copy_prefix),
orig as (
  select cm.pk1, cm.course_id, cm.course_name, cm.available_ind, cm.row_status, p.copy_prefix
  from params p
  join data_source ds on ds.batch_uid = p.wave_key
  join course_main cm on cm.data_src_pk1 = ds.pk1),
checked as (
  select o.course_id, o.course_name, o.available_ind as original_available,
    o.copy_prefix || o.course_id as copy_course_id,
    c.pk1 is not null as copy_id_in_use,
    c.available_ind as copy_available,
    case when o.row_status <> 0    then 'ORIGINAL DISABLED'
         when o.available_ind = 'Y' then 'ORIGINAL AVAILABLE'
         when c.pk1 is not null     then 'COPY ID IN USE'
         else 'ready' end as status
  from orig o
  left join course_main c on c.course_id = o.copy_prefix || o.course_id)
select *
from checked
order by status = 'ready', status, course_id;
