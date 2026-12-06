-- 06a. After the copy: course ID map, Original to copy
--
-- Answers: each Original course's identifiers and its copy's, for systems outside the LMS that store
-- course IDs. One row per Original course in the wave. 06b maps the grade columns.
--
-- Settings: wave_key and copy_prefix, as in 01.
--
-- Columns, for the Original (orig_) and the copy (new_):
--   course_id      the course ID shown in the LMS
--   pk1            the internal key; the REST API's course ID is '_' || pk1 || '_1'
--   batch_uid      the external ID, used by integrations and the REST API's externalId: lookups
-- A blank new_ column means no course with the copy's course ID exists.
--
-- Read-only and light.

with params as (select 'Wave 1'::text as wave_key, 'ULTRA-'::text as copy_prefix)
select o.course_id as orig_course_id, o.pk1 as orig_pk1, o.batch_uid as orig_batch_uid,
       c.course_id as new_course_id,  c.pk1 as new_pk1,  c.batch_uid as new_batch_uid,
       o.course_name
from params p
join data_source ds on ds.batch_uid = p.wave_key
join course_main o  on o.data_src_pk1 = ds.pk1
left join course_main c on c.course_id = p.copy_prefix || o.course_id
order by o.course_id;
