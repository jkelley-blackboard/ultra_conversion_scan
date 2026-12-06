-- 06b. After the copy: grade column ID map, Original to copy
--
-- Answers: for each grade column in each Original course in the wave, the matching column in the copy.
-- One row per Original column. This is convscan's M2 query unchanged, except that the course pairs come
-- from the wave's data source key instead of a list; its results match convscan's idmap.csv.
--
-- Settings: wave_key and copy_prefix, as in 01.
--
-- How columns are matched: by the content item they're attached to (title, type, and the folder it sits
-- in), not by the column's own name, because conversion renames things. Titles are compared after
-- removing HTML and plain-texting typography, as conversion does. Columns with no item are matched by
-- title.
--
-- Read the match_status column:
--   matched                         one candidate; new_col_pk is the copy's column
--   matched (visibility tie-break)  several candidates; the one with the same visibility was chosen
--   matched (order tie-break)       several Original columns share several candidates; paired off in
--                                   Grade Center order
--   ambiguous                       can't tell which copy column is the match; new_col_pk is blank and
--                                   candidates lists the possibilities
--   not found                       no matching column in the copy. Expected for the Weighted Total,
--                                   which Ultra removes
--
-- The REST API's column ID is '_' || new_col_pk || '_1'. Read-only; reads the wave's grade columns.

with params as (select 'Wave 1'::text as wave_key, 'ULTRA-'::text as copy_prefix),
pairs as (
  select o.course_id as orig_course_id, p.copy_prefix || o.course_id as new_course_id
  from params p
  join data_source ds on ds.batch_uid = p.wave_key
  join course_main o  on o.data_src_pk1 = ds.pk1),
cols as (                                    -- every column on both sides: 'o' the Original, 'n' the copy
  select 'o' as side, p.orig_course_id, p.new_course_id, gm.pk1 as col_pk, gm.title, gm.score_provider_handle,
         gm.calculated_ind, gm.visible_ind, gm.visible_in_book_ind, gm.course_contents_pk1, gm.position as gb_position
  from pairs p
  join course_main cm on cm.course_id = p.orig_course_id
  join gradebook_main gm on gm.crsmain_pk1 = cm.pk1 and coalesce(gm.deleted_ind, 'N') = 'N'
  union all
  select 'n', p.orig_course_id, p.new_course_id, gm.pk1, gm.title, gm.score_provider_handle,
         gm.calculated_ind, gm.visible_ind, gm.visible_in_book_ind, gm.course_contents_pk1, gm.position
  from pairs p
  join course_main cm on cm.course_id = p.new_course_id
  join gradebook_main gm on gm.crsmain_pk1 = cm.pk1 and coalesce(gm.deleted_ind, 'N') = 'N'),
normed as (
  select c.*, cc.title as content_title, cc.cnthndlr_handle, par.title as parent_title,
         nm.c_norm, nm.p_norm, nm.t_norm,
         replace(coalesce(c.score_provider_handle, ''), 'resource/x-bb-assignment', 'resource/x-bb-assessment') as h_norm,
         coalesce(c.calculated_ind, 'N') <> 'N' as is_calc
  from cols c
  left join course_contents cc  on cc.pk1 = c.course_contents_pk1
  left join course_contents par on par.pk1 = cc.parent_pk1
  cross join lateral (
    select max(y.v) filter (where x.k = 'c') as c_norm, max(y.v) filter (where x.k = 'p') as p_norm,
           max(y.v) filter (where x.k = 't') as t_norm
    from (values ('c', cc.title), ('p', par.title), ('t', c.title)) as x(k, raw)
    cross join lateral (select lower(trim(regexp_replace(translate(
        replace(replace(replace(replace(replace(replace(
          regexp_replace(case x.raw when 'OutcomeDefinition.Total.title' then 'Total'
                                    when 'OutcomeDefinition.WeightedTotal.title' then 'Weighted Total'
                                    else x.raw end, '<[A-Za-z/!][^>]*>', '', 'g'),
          '&nbsp;', ' '), '&quot;', '"'), '&#39;', ''''), '&lt;', '<'), '&gt;', '>'), '&amp;', '&'),
        '–—‘’“”«»' || chr(160), '--''''""<> '), '\s+', ' ', 'g'))) as v) y) nm),
o as (select * from normed where side = 'o'),
n as (select * from normed where side = 'n'),
cand as (
  select o.*, n.col_pk as new_col_pk, n.visible_ind as new_visible_ind, n.visible_in_book_ind as new_in_book_ind,
         n.gb_position as new_gb_position,
    case
      when o.c_norm is not null and n.c_norm = o.c_norm and n.h_norm = o.h_norm
           and n.p_norm is not distinct from o.p_norm                 then 1  -- item, type, parent
      when o.c_norm is not null and n.c_norm = o.c_norm and n.h_norm = o.h_norm then 2  -- item and type
      when o.c_norm is null and n.c_norm is null                              -- unattached to unattached:
           and n.t_norm = o.t_norm and n.is_calc = o.is_calc then 3              -- title
    end as match_level
  from o join n on n.new_course_id = o.new_course_id),
best as (
  select c.*,
         (c.new_visible_ind is not distinct from c.visible_ind
          and c.new_in_book_ind is not distinct from c.visible_in_book_ind) as same_vis
  from (select c.*, min(match_level) over (partition by c.col_pk) as best_level
        from cand c where match_level is not null) c
  where c.match_level = c.best_level),
vis as (
  select b.*, bool_or(b.same_vis) over (partition by b.col_pk) as any_same_vis
  from best b),
grp as (
  select v.col_pk, v.new_course_id, v.best_level, max(v.gb_position) as o_position,
         count(*)                                                        as n_all,
         count(*) filter (where v.same_vis or not v.any_same_vis)        as n_cand,
         string_agg(v.new_col_pk::text, ',' order by v.new_gb_position nulls last, v.new_col_pk)
           filter (where v.same_vis or not v.any_same_vis)               as cand_set,
         string_agg(v.new_col_pk::text, ', ' order by v.new_col_pk)      as candidates
  from vis v group by v.col_pk, v.new_course_id, v.best_level),
ranked as (
  select g.*,
         row_number() over (partition by g.new_course_id, g.cand_set
                            order by g.o_position nulls last, g.col_pk) as o_rank,
         count(*) over (partition by g.new_course_id, g.cand_set)                     as n_orig
  from grp g)
select o.orig_course_id, o.new_course_id, o.col_pk as orig_col_pk, o.title, o.content_title,
  o.score_provider_handle, o.calculated_ind, o.visible_ind,
  case when r.col_pk is null              then 'not found'
       when r.n_orig > r.n_cand           then 'ambiguous'
       when r.n_all = 1                   then 'matched'
       when r.n_cand = 1                  then 'matched (visibility tie-break)'
       when r.n_cand = r.n_orig           then 'matched (order tie-break)'
       else 'ambiguous' end                                                   as match_status,
  case when r.n_orig > r.n_cand           then null
       when r.n_cand = 1                  then split_part(r.cand_set, ',', 1)::bigint
       when r.n_cand = r.n_orig           then split_part(r.cand_set, ',', r.o_rank::int)::bigint
  end                                                                         as new_col_pk,
  r.best_level                                                                as match_level,
  r.candidates
from o
left join ranked r on r.col_pk = o.col_pk
order by o.orig_course_id, o.col_pk;
