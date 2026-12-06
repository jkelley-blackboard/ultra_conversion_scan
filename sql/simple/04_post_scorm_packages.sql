-- 04. After the copy: does every SCORM item in the copy have its package?
--
-- Answers: for each Original course in the wave and its copy, how many SCORM items each has, and how many
-- of them have a SCORM package behind them. A long copy can skip packages and still report success: the
-- item is there but doesn't open. One row per course pair, problems first.
--
-- Settings: wave_key and copy_prefix, as in 01.
--
-- Read the status column:
--   ok                         every SCORM item in the copy has its package, and the counts match
--   COPY MISSING PACKAGES      some copy items have no package (see 04b for which). If the Original has
--                              them all, the copy is the problem: the usual fix is to delete the copy and
--                              copy the course again.
--   ORIGINAL MISSING TOO       the Original lacks the same packages, so the copy can't be better than it
--   ITEM COUNT DIFFERS         the copy has a different number of SCORM items from the Original
--   NO COPY                    no course with the copy's course ID
--
-- Courses with no SCORM items on either side show as ok with zeros.
-- Read-only and light: content items and the package table only, no learner records.

with params as (select 'Wave 1'::text as wave_key, 'ULTRA-'::text as copy_prefix),
pairs as (
  select o.course_id, o.pk1 as orig_pk, p.copy_prefix || o.course_id as copy_course_id, c.pk1 as copy_pk
  from params p
  join data_source ds on ds.batch_uid = p.wave_key
  join course_main o  on o.data_src_pk1 = ds.pk1
  left join course_main c on c.course_id = p.copy_prefix || o.course_id),
items as (
  select cc.crsmain_pk1 as crs_pk, count(*) as scorm_items,
         count(*) filter (where exists (select 1 from scormpackage sp
                                        where sp.api_course_id = '_' || cc.pk1 || '_1')) as with_package
  from course_contents cc
  where cc.cnthndlr_handle = 'resource/x-plugin-scormengine'
    and cc.crsmain_pk1 in (select orig_pk from pairs union select copy_pk from pairs)
  group by cc.crsmain_pk1),
counted as (
  select p.course_id, p.copy_course_id,
    coalesce(o.scorm_items, 0) as orig_items, coalesce(o.with_package, 0) as orig_with_package,
    coalesce(c.scorm_items, 0) as copy_items, coalesce(c.with_package, 0) as copy_with_package,
    p.copy_pk
  from pairs p
  left join items o on o.crs_pk = p.orig_pk
  left join items c on c.crs_pk = p.copy_pk)
select course_id, copy_course_id, orig_items, orig_with_package, copy_items, copy_with_package,
  copy_items - copy_with_package as copy_missing,
  case when copy_pk is null                                         then 'NO COPY'
       when copy_with_package < copy_items and orig_with_package < orig_items
            and copy_items - copy_with_package <= orig_items - orig_with_package then 'ORIGINAL MISSING TOO'
       when copy_with_package < copy_items                          then 'COPY MISSING PACKAGES'
       when copy_items <> orig_items                                then 'ITEM COUNT DIFFERS'
       else 'ok' end as status
from counted
order by (copy_items - copy_with_package) = 0 and copy_items = orig_items and copy_pk is not null,
         copy_items - copy_with_package desc, course_id;
