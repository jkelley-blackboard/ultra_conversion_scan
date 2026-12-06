-- 09. After the copy: does each SCORM item in the copy launch from the same address as the Original?
--
-- Answers: which SCORM items saved a different launch address in the copy from the one the Original uses.
-- When a package is added, the LMS saves the address to launch and never reads the package's manifest
-- again, so an Original can work with a wrong manifest. Conversion rebuilds the package from the manifest,
-- so the copy saves whatever the manifest says. If that's wrong, the item won't open in the copy. One row
-- per item whose address differs; no rows means every copied item launches from its Original's address.
--
-- Settings: wave_key and copy_prefix, as in 01.
--
-- Columns:
--   item_title, copy_item_title  the SCORM item in each course. Items are paired by the lesson file at the
--                              end of the launch address (for example lesson_1.html), which a wrong folder
--                              in the address doesn't change and conversion doesn't rename
--   original_launch            the address the Original's package launches (scormobject.href)
--   copy_launch                the address the copy's package launches
--   matches                    how many items in the course launch the same lesson file. More than 1 means
--                              they were paired by title, then creation order: check those by hand
--
-- Relative addresses (a file inside the package) are normally the same on both sides, so they don't show.
-- The rows that matter are full web addresses that differ: correct the manifest in the Original before the
-- copy, or upload a corrected package into the copy after it. Items with no package in the copy are
-- reported by 04, not here. This compares the two sides and doesn't test any address: an Original that
-- already launches from a wrong address copies it unchanged, and doesn't show.
--
-- Read-only and light: content items and the SCORM package tables only.

with params as (select 'Wave 1'::text as wave_key, 'ULTRA-'::text as copy_prefix),
pairs as (
  select o.course_id, o.pk1 as orig_pk, c.course_id as copy_course_id, c.pk1 as copy_pk
  from params p
  join data_source ds on ds.batch_uid = p.wave_key
  join course_main o  on o.data_src_pk1 = ds.pk1
  join course_main c  on c.course_id = p.copy_prefix || o.course_id),
items as (   -- each SCORM item's launch addresses, and the lesson file names at the end of them
  select cc.crsmain_pk1 as crs_pk, cc.pk1 as item_pk1, cc.title,
         string_agg(distinct so.href, ' | ' order by so.href)                                as launch,
         string_agg(distinct regexp_replace(split_part(so.href, '?', 1), '^.*/', ''), ' | '
                    order by regexp_replace(split_part(so.href, '?', 1), '^.*/', ''))         as files
  from course_contents cc
  join scormpackage sp on sp.api_course_id = '_' || cc.pk1 || '_1'
  join scormobject so  on so.engine_tenant_id = sp.engine_tenant_id and so.scorm_package_id = sp.scorm_package_id
                      and so.href is not null and so.href <> ''
  where cc.cnthndlr_handle = 'resource/x-plugin-scormengine'
    and cc.crsmain_pk1 in (select orig_pk from pairs union select copy_pk from pairs)
  group by cc.crsmain_pk1, cc.pk1, cc.title),
numbered as (   -- items with the same lesson files are paired by title, then in creation order
  select i.*, row_number() over (partition by i.crs_pk, i.files order by i.title, i.item_pk1) as n,
         count(*) over (partition by i.crs_pk, i.files) as same_files
  from items i)
select p.course_id, p.copy_course_id, o.title as item_title, c.title as copy_item_title,
  o.item_pk1 as original_item_pk1, c.item_pk1 as copy_item_pk1,
  o.launch as original_launch, c.launch as copy_launch,
  greatest(o.same_files, c.same_files) as matches
from pairs p
join numbered o on o.crs_pk = p.orig_pk
join numbered c on c.crs_pk = p.copy_pk and c.files = o.files and c.n = o.n
where o.launch is distinct from c.launch
order by p.course_id, o.title, o.n;
