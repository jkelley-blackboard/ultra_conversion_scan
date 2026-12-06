-- 07. Any time: how many removal-target enrollments are left in the wave's Original courses?
--
-- Answers: per Original course in the wave, how many student enrollments still meet the removal rule,
-- before, during and after a removal run. Removing them before the copy keeps finished learners' old
-- records out of the copy and makes the copy faster. One row per course with any left, most first.
--
-- The removal rule: a student enrollment (role S) that is unavailable (available_ind N: the learner has
-- completed or their access has ended) and hasn't been into the course since the cutoff date, or never.
-- Disabled enrollments that meet it are included and counted separately.
--
-- Settings: wave_key, and cutoff, the last-access date the removal list was built with.
--
-- Columns:
--   students            all student enrollments in the course, Student Preview accounts left out
--   targets_left        enrollments that still meet the removal rule
--   of_which_disabled   targets_left that are disabled
--   changed_since       targets_left whose enrollment record changed on or after the cutoff (for example
--                       made unavailable recently); a removal list may have treated these separately
--   data_source_keys    the data source keys targets_left are on, with counts
--
-- The total over all rows is the number to compare with the removal list. A count that doesn't fall
-- between two runs a few minutes apart means the removal has stopped. New targets appear when learners'
-- access ends, so the count can rise slightly between list and recount.
--
-- Read-only and light: enrollment records only.

with params as (select 'Wave 1'::text as wave_key, date '2026-01-01' as cutoff),
orig as (
  select cm.pk1, cm.course_id, p.cutoff
  from params p
  join data_source ds on ds.batch_uid = p.wave_key
  join course_main cm on cm.data_src_pk1 = ds.pk1),
mem as (
  select o.course_id, cu.row_status, cu.dtmodified >= o.cutoff as changed, ds.batch_uid as dsk,
         cu.available_ind = 'N' and (cu.last_access_date < o.cutoff or cu.last_access_date is null) as target
  from orig o
  join course_users cu on cu.crsmain_pk1 = o.pk1 and cu.role = 'S'
  join data_source ds  on ds.pk1 = cu.data_src_pk1 and ds.batch_uid <> 'BB_STUDENT_PREVIEW'),
keys as (
  select course_id, string_agg(dsk || ' ' || n, ', ' order by n desc) as data_source_keys
  from (select course_id, dsk, count(*) as n from mem where target group by course_id, dsk) k
  group by course_id)
select m.course_id,
  count(*)                                           as students,
  count(*) filter (where target)                     as targets_left,
  count(*) filter (where target and row_status <> 0) as of_which_disabled,
  count(*) filter (where target and changed)         as changed_since,
  k.data_source_keys
from mem m
left join keys k on k.course_id = m.course_id
group by m.course_id, k.data_source_keys
having count(*) filter (where target) > 0
order by targets_left desc, m.course_id;
