-- 04b. After the copy: the SCORM items in the copies that have no package
--
-- Answers: which SCORM items, in which copies, have no SCORM package (they show in the course but don't
-- open). One row per item; no rows means none are missing. Run it when 04 shows COPY MISSING PACKAGES.
--
-- Settings: wave_key and copy_prefix, as in 01.
--
-- Columns:
--   item_pk1                the copy's content item (course_contents.pk1)
--   title, parent_title     the item and the folder or learning module it sits in
--   original_has_package    Y if the Original course has an item with the same title and a package
--
-- Read-only and light.

with params as (select 'Wave 1'::text as wave_key, 'ULTRA-'::text as copy_prefix),
pairs as (
  select o.course_id, o.pk1 as orig_pk, c.course_id as copy_course_id, c.pk1 as copy_pk
  from params p
  join data_source ds on ds.batch_uid = p.wave_key
  join course_main o  on o.data_src_pk1 = ds.pk1
  join course_main c  on c.course_id = p.copy_prefix || o.course_id)
select p.course_id, p.copy_course_id, cc.pk1 as item_pk1, cc.title, par.title as parent_title,
  case when exists (select 1 from course_contents oc
                    join scormpackage sp on sp.api_course_id = '_' || oc.pk1 || '_1'
                    where oc.crsmain_pk1 = p.orig_pk and oc.cnthndlr_handle = 'resource/x-plugin-scormengine'
                      and oc.title = cc.title) then 'Y' else 'N' end as original_has_package
from pairs p
join course_contents cc on cc.crsmain_pk1 = p.copy_pk and cc.cnthndlr_handle = 'resource/x-plugin-scormengine'
left join course_contents par on par.pk1 = cc.parent_pk1
where not exists (select 1 from scormpackage sp where sp.api_course_id = '_' || cc.pk1 || '_1')
order by p.course_id, cc.pk1;
