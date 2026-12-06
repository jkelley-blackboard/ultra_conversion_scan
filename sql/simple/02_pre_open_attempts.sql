-- 02. Before the copy: test attempts that learners have open now
--
-- Answers: which Original courses in the wave have test attempts still open (started, not submitted)?
-- An attempt that is open when the course is frozen arrives in the copy still open. Once the Original is
-- unavailable the learner can't submit it there, so these are the learners worth telling.
-- One row per course that has any; courses with none are left out.
--
-- Settings: wave_key, the data source key that marks the wave's Original courses.
--
-- Columns:
--   open_attempts            attempts in progress, suspended or "in more progress" (status 3, 4, 8)
--   learners                 how many learners hold them
--   on_timed_tests           how many of the open attempts are on a test with a time limit
--   latest_open_attempt      when the most recent of them was started
--
-- Tests only: an attempt on a SCORM item stays open while the learner works through it, so SCORM columns
-- would swamp the count. Students only; Student Preview accounts are left out. Read-only; reads the wave's grade records.

with params as (select 'Wave 1'::text as wave_key),
orig as (
  select cm.pk1, cm.course_id
  from params p
  join data_source ds on ds.batch_uid = p.wave_key
  join course_main cm on cm.data_src_pk1 = ds.pk1)
select o.course_id,
  count(a.pk1)                          as open_attempts,
  count(distinct gg.course_users_pk1)   as learners,
  count(a.pk1) filter (where exists (select 1 from course_assessment ca
                                     where ca.qti_asi_data_pk1 = gm.qti_asi_data_pk1
                                       and ca.time_limit > 0)) as on_timed_tests,
  max(a.attempt_date)                   as latest_open_attempt
from orig o
join gradebook_main gm  on gm.crsmain_pk1 = o.pk1 and coalesce(gm.deleted_ind, 'N') = 'N'
                       and gm.qti_asi_data_pk1 is not null          -- tests only (SCORM attempts stay open by design)
join gradebook_grade gg on gg.gradebook_main_pk1 = gm.pk1
join course_users cu    on cu.pk1 = gg.course_users_pk1 and cu.role = 'S'
                       and not exists (select 1 from data_source pv where pv.pk1 = cu.data_src_pk1
                                       and pv.batch_uid = 'BB_STUDENT_PREVIEW')
join attempt a          on a.gradebook_grade_pk1 = gg.pk1 and a.status in (3, 4, 8)
group by o.course_id
order by open_attempts desc, o.course_id;
