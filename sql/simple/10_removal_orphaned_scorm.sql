-- 10. Any time: SCORM records left behind by learners no longer enrolled
--
-- Answers: per Original course in the wave, how many SCORM registrations (learners' SCORM progress records)
-- belong to someone with no enrollment in the course. Removing an enrollment in bulk can leave the
-- learner's SCORM records in place. They're invisible in the course, but the copy step still reads them,
-- which slows long copies. One row per course that has any, most first. This only counts: it changes
-- nothing. Clean-up, if wanted, is a support task.
--
-- Settings: wave_key, as in 01.
--
-- Columns:
--   registrations             SCORM registrations on the course's SCORM items, found by two routes:
--                             through the package, and through the attempt map (which also finds
--                             registrations whose package record is gone)
--   orphaned                  of those, registrations whose learner has no enrollment in the course (any
--                             role, enabled or not)
--   orphaned_learners         how many different learners those belong to
--
-- Registrations whose content item was deleted can't be traced to any course and aren't counted. They
-- can't affect a copy either, since a copy starts from the course's content items.
--
-- Read-only. Reads the wave's SCORM registrations through their indexes; on a large wave expect up to a
-- few minutes, and run it on its own.

with params as (select 'Wave 1'::text as wave_key),
crs as materialized (
  select cm.pk1, cm.course_id
  from params p
  join data_source ds on ds.batch_uid = p.wave_key
  join course_main cm on cm.data_src_pk1 = ds.pk1),
cc as materialized (
  select crs.course_id, crs.pk1 as crs_pk, '_' || c.pk1 || '_1' as content_id
  from crs join course_contents c on c.crsmain_pk1 = crs.pk1
  where c.cnthndlr_handle = 'resource/x-plugin-scormengine'),
reg as materialized (
  select cc.course_id, cc.crs_pk, r.engine_tenant_id, r.scorm_registration_id, r.api_registration_id   -- package
  from cc
  join scormpackage sp     on sp.api_course_id = cc.content_id
  join scormregistration r on r.engine_tenant_id = sp.engine_tenant_id and r.scorm_package_id = sp.scorm_package_id
  union
  select cc.course_id, cc.crs_pk, r.engine_tenant_id, r.scorm_registration_id, r.api_registration_id   -- attempt map
  from cc
  join scormbbattempttoinstance am on am.content_id = cc.content_id
  join scormregistration r on r.instance_id = am.instance_id
                          and r.api_registration_id in (
                                am.content_id || '-' || am.user_id,
                                am.content_id || '-' || nullif(substring(am.user_id from '^_?([0-9]+)'), ''))),
owner as (   -- the learner's users.pk1, from the registration ID ('_<item>_1-_<user>_1' or '_<item>_1-<user>')
  select reg.*, substring(split_part(reg.api_registration_id, '-', 2) from '^_?([0-9]+)')::bigint as users_pk1
  from reg
  where reg.api_registration_id ~ '^_[0-9]+_1-_?[0-9]+(_1)?$')
select o.course_id,
  (select count(*) from reg where reg.crs_pk = o.crs_pk)  as registrations,
  count(*)                                               as orphaned,
  count(distinct o.users_pk1)                            as orphaned_learners
from owner o
where not exists (select 1 from course_users cu where cu.crsmain_pk1 = o.crs_pk and cu.users_pk1 = o.users_pk1)
group by o.course_id, o.crs_pk
order by orphaned desc, o.course_id;
