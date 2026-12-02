"""Before and after Remediation: the copy as converted (an earlier post run) against the copy now.

Remediation (scripted or by hand) renames, moves, hides, adds and deletes items after conversion.
Matching by title, as the Original-to-copy compare does, would read a renamed or moved item as one item
lost and another added. Both runs here read the same Ultra course, and moving or renaming an item keeps
its ID (course_contents.pk1, gradebook_main.pk1), so this module matches by ID:

- items (S3b) and grade columns (S4): what Remediation deleted, added, moved, renamed, hid or showed,
  and reordered;
- grade and attempt records (S7) and SCORM learner records (S10): they should be exactly as they
  were, since Remediation shouldn't change a grade, an attempt or a learner's SCORM progress. A learner
  record is a SCORM record (scormregistration and its activity rows), not an enrollment: enrollments
  (course_users, S2) are reported beside them, because a student no longer enrolled has no records to
  read, which is an enrollment change, not lost progress;
- the course key (S1): a copy deleted and made again has new IDs throughout, so nothing matches;
- the ID map: the IDs the copy had as converted should all still exist;
- the hand-off checks: each check's result as converted and after Remediation.
"""
from __future__ import annotations

from .compare import ACTION, DIFFERENT, EXPECTED, EXPECTED_FIX, SAME, S7_FIELDS, _rows, norm, plain

# Transitions of one hand-off check from the copy as converted to the copy after Remediation.
FIXED, STILL_OPEN, CHANGED, NO_CHANGE, NEW = ("fixed by remediation", "still open", "changed by remediation",
                                               "no change", "new")
_GOOD = {SAME, EXPECTED}
_OPEN = {EXPECTED_FIX, DIFFERENT, ACTION}

S10_FIELDS = ("completed_dt_utc", "suspended", "runtime_md5", "blob_md5")
CHANGE_COLUMNS = ("course_id", "what", "change", "content_pk", "title", "type", "before", "after")


def _by(rows, key):
    return {r.get(key): r for r in rows if r.get(key) not in (None, "")}


def _parent_path(r) -> str:
    """The item's location: its path without its own title."""
    path = str(r.get("path") or "")
    title = str(r.get("title") or "")
    loc = path[: -len(title)].rstrip(" /") if title and path.endswith(title) else path.rsplit(" / ", 1)[0]
    return loc[len("ROOT / "):] if loc.startswith("ROOT / ") else ("" if loc == "ROOT" else loc)


def item_changes(n: str, before: list[dict], after: list[dict]) -> list[dict]:
    """What changed between two reads of one course's items (S3b), matched by content ID."""
    b, a = _by(before, "content_pk"), _by(after, "content_pk")
    out = []

    def row(change, r, was="", now=""):
        out.append({"course_id": n, "what": "item", "change": change, "content_pk": r.get("content_pk"),
                    "title": plain(r.get("title")), "type": r.get("cnthndlr_handle") or "",
                    "before": was, "after": now})

    for pk, r in b.items():
        if pk not in a:
            row("deleted", r, _parent_path(r), "")
    for pk, r in a.items():
        if pk not in b:
            row("added", r, "", _parent_path(r))
    for pk in b.keys() & a.keys():
        x, y = b[pk], a[pk]
        if x.get("parent_pk") != y.get("parent_pk") and "parent_pk" in x and "parent_pk" in y:
            row("moved", y, _parent_path(x), _parent_path(y))
        if plain(x.get("title")) != plain(y.get("title")):
            row("renamed", y, plain(x.get("title")), plain(y.get("title")))
        if (x.get("available_ind") or "") != (y.get("available_ind") or ""):
            row("hidden" if y.get("available_ind") == "N" else "shown", y,
                x.get("available_ind") or "", y.get("available_ind") or "")
    # Order within a folder: only when both reads have positions, and only the items in both.
    if before and after and "position" in before[0] and "position" in after[0]:
        def order(rows, keep):
            kids = {}
            for r in sorted(rows, key=lambda r: (r.get("position") is None, r.get("position") or 0)):
                if r.get("content_pk") in keep:
                    kids.setdefault(r.get("parent_pk"), []).append(r.get("content_pk"))
            return kids
        keep = b.keys() & a.keys()
        ob, oa = order(before, keep), order(after, keep)
        for parent, kids in oa.items():
            was = [k for k in ob.get(parent, []) if k in kids]
            if len(kids) > 1 and sorted(was) == sorted(kids) and was != kids:
                folder = a.get(parent) or {"content_pk": parent, "title": "(top level)", "path": ""}
                titles = lambda ks: "; ".join(plain(a[k].get("title")) for k in ks)
                row("reordered", folder, titles(was), titles(kids))
    rank = {"deleted": 0, "added": 1, "moved": 2, "renamed": 3, "hidden": 4, "shown": 5, "reordered": 6}
    return sorted(out, key=lambda r: (rank[r["change"]], str(r["before"]), str(r["title"])))


def column_changes(n: str, before: list[dict], after: list[dict], items: list[dict]) -> list[dict]:
    """What changed in the gradebook (S4), matched by column ID. A deleted column is an ID an outside
    system may track. A column whose item was renamed but whose own title wasn't is listed too."""
    b, a = _by(before, "col_pk"), _by(after, "col_pk")
    out = []

    def row(change, r, was="", now=""):
        out.append({"course_id": n, "what": "grade column", "change": change, "content_pk": r.get("col_pk"),
                    "title": plain(r.get("title")), "type": r.get("score_provider_handle") or "",
                    "before": was, "after": now})

    for pk, r in b.items():
        if pk not in a:
            row("deleted", r)
    for pk, r in a.items():
        if pk not in b:
            row("added", r)
    renamed_items = {r["content_pk"]: r for r in items if r["change"] == "renamed"}
    for pk in b.keys() & a.keys():
        x, y = b[pk], a[pk]
        if plain(x.get("title")) != plain(y.get("title")):
            row("renamed", y, plain(x.get("title")), plain(y.get("title")))
        elif y.get("content_pk") in renamed_items and plain(y.get("title")) == renamed_items[y["content_pk"]]["before"]:
            row("title not following its item", y, plain(y.get("title")), renamed_items[y["content_pk"]]["after"])
        vis = lambda r: (r.get("visible_ind") or "", r.get("visible_in_book_ind") or "")
        if vis(x) != vis(y):
            row("visibility changed", y, "/".join(vis(x)), "/".join(vis(y)))
        if x.get("content_pk") != y.get("content_pk"):
            row("attached item changed", y, x.get("content_pk") or "", y.get("content_pk") or "")
    return out


def condition_changes(n: str, before: list[dict], after: list[dict]) -> list[dict]:
    """Release conditions (S9) added or removed on each item, matched by the item's content ID. Each
    condition is compared on its rule title and everything but the item's own title, so a renamed item
    keeps its conditions. Counted, so the same rule added twice shows twice."""
    from collections import Counter
    from .compare import _crit_sig, describe_condition, norm

    def key(r):
        return (r.get("content_pk"), norm(r.get("rule_title"))) + _crit_sig(r)[1:]

    b, a = Counter(key(r) for r in before), Counter(key(r) for r in after)
    out = []
    for change, extra, rows in (("removed", b - a, before), ("added", a - b, after)):
        seen = Counter()
        for r in rows:
            k = key(r)
            if seen[k] < extra[k]:
                seen[k] += 1
                text = describe_condition(r)
                out.append({"course_id": n, "what": "release condition", "change": change,
                            "content_pk": r.get("content_pk"), "title": plain(r.get("item_title")),
                            "type": r.get("crit_type") or "",
                            "before": text if change == "removed" else "", "after": text if change == "added" else ""})
    return out


def records_unchanged(before: list[dict], after: list[dict], key: tuple, fields: tuple) -> dict:
    """Learner records before and after Remediation, matched by key: how many are the same, changed or gone,
    with a few examples of each difference (IDs only)."""
    def k(r):
        return tuple(r.get(x) for x in key)
    b, a = {k(r): r for r in before}, {k(r): r for r in after}
    same = changed = 0
    gone = [x for x in b if x not in a]
    examples, log = [], [{"row": b[x], "change": "gone", "fields": ""} for x in gone]
    for x in b.keys() & a.keys():
        diff = [f for f in fields if f in b[x] and f in a[x] and b[x].get(f) != a[x].get(f)]
        if diff:
            changed += 1
            log.append({"row": b[x], "change": "changed", "fields": " ".join(diff)})
            if len(examples) < 10:
                examples.append({"key": dict(zip(key, x)), "fields": diff})
        else:
            same += 1
    return {"records": len(b), "same": same, "changed": changed, "gone": len(gone),
            "added": len([x for x in a if x not in b]), "examples": examples, "log": log}


# SCORM learner records lost or changed during Remediation: learner-level, so written to the run's data
# folder (data/remediation_scorm_log.csv), never to the reports folder.
SCORM_LOG_COLUMNS = ("course_id", "users_pk1", "content_pk", "scorm_title", "attempt_no", "change", "fields")


def scorm_log(n: str, scorm: dict | None) -> list[dict]:
    return [{"course_id": n, **{k: e["row"].get(k) for k in ("users_pk1", "content_pk", "scorm_title", "attempt_no")},
             "change": e["change"], "fields": e["fields"]} for e in (scorm or {}).get("log", [])]


def scorm_lost_check(scorm: dict | None) -> dict | None:
    """The hand-off check for SCORM learner records lost or changed during Remediation. Unlike losses in
    conversion, which are expected, these aren't: Remediation shouldn't touch learners' SCORM progress.
    There is no fix; they are logged and investigated against the Remediation tool's own log."""
    if not scorm:
        return None
    lost = scorm["gone"] + scorm["changed"]
    note = ("None lost or changed." if not lost else
            f"{scorm['gone']} gone and {scorm['changed']} changed during Remediation, of {scorm['records']} in "
            "the copy as converted. Not expected: investigate against the Remediation log (an item deleted with "
            "its SCORM package is the usual cause). There is no fix: each is logged in "
            "data/remediation_scorm_log.csv. The learners keep their grades and attempts.")
    return {"area": "SCORM", "check": "SCORM learner records kept through Remediation",
            "original": scorm["records"], "ultra": scorm["records"] - lost,
            "status": DIFFERENT if lost else SAME, "note": note, "details": [],
            # As converted, every record counted here was there: the check starts from them.
            "before_status": SAME, "before_ultra": scorm["records"],
            "transition": CHANGED if lost else NO_CHANGE}


def transitions(before: list[dict], after: list[dict]) -> list[dict]:
    """Each hand-off check after Remediation, with its result as converted. Checks are paired by area and
    name (and by order, where a name repeats)."""
    seen, index = {}, {}
    for c in before:
        key = (c["area"], c["check"])
        index.setdefault(key, []).append(c)
    out = []
    for c in after:
        key = (c["area"], c["check"])
        i = seen.get(key, 0)
        seen[key] = i + 1
        prev = index.get(key, [])[i] if i < len(index.get(key, [])) else None
        was = prev["status"] if prev else None
        now = c["status"]
        if prev is None:
            move = NEW
        elif was in _OPEN and now == was:
            move = STILL_OPEN
        elif was == now and prev.get("ultra") == c.get("ultra"):
            move = NO_CHANGE
        elif was in _OPEN and now in _GOOD:
            move = FIXED
        else:
            move = CHANGED           # better or worse: read it with the list of changes
        out.append({**c, "before_status": was, "before_ultra": prev.get("ultra") if prev else None,
                    "transition": move})
    return out


def compare_remediation(o: str, n: str, prev: dict, now: dict, ran_prev: set, ran_now: set) -> dict:
    """Everything the hand-off report says about Remediation for one course. prev and now are post runs."""
    both = lambda label: label in ran_prev and label in ran_now
    items = item_changes(n, _rows(prev, "S3b", n), _rows(now, "S3b", n)) if both("S3b") else []
    cols = column_changes(n, _rows(prev, "S4", n), _rows(now, "S4", n), items) if both("S4") else []
    conds = condition_changes(n, _rows(prev, "S9", n), _rows(now, "S9", n)) if both("S9") else []
    grades = (records_unchanged(_rows(prev, "S7", n), _rows(now, "S7", n), ("users_pk1", "col_pk"),
                                S7_FIELDS + ("last_attempt_score",)) if both("S7") else None)
    scorm = (records_unchanged(_rows(prev, "S10", n), _rows(now, "S10", n), ("users_pk1", "content_pk", "attempt_no"),
                               S10_FIELDS) if both("S10") else None)
    counts = {}
    for r in items + cols + conds:
        counts[(r["what"], r["change"])] = counts.get((r["what"], r["change"]), 0) + 1
    # Items whose conditions changed: an item deleted with its conditions isn't counted twice.
    deleted = {r["content_pk"] for r in items if r["change"] == "deleted"}
    added = {r["content_pk"] for r in items if r["change"] == "added"}
    gated = sorted({(r["content_pk"], r["title"]) for r in conds
                    if not (r["change"] == "removed" and r["content_pk"] in deleted)
                    and not (r["change"] == "added" and r["content_pk"] in added)}, key=lambda x: str(x[1]))
    # A copy deleted and made again has a new course key: nothing in it can be matched by ID.
    keys = [(_rows(d, "S1", n) or [{}])[0].get("crs_pk") for d in (prev, now)]
    recreated = {"before": keys[0], "now": keys[1]} if all(keys) and str(keys[0]) != str(keys[1]) else None
    # Enrollments (course_users) are not learner records: a student who is no longer enrolled takes their
    # grades and SCORM records out of the scan with them, which is an enrollment change, not lost progress.
    def students(d):
        r = (_rows(d, "S2", n) or [{}])[0]
        return int(r["students"]) if r.get("students") not in (None, "") else None
    enrolled = {"before": students(prev), "now": students(now)} if both("S2") else None
    return {"item_changes": items, "column_changes": cols, "condition_changes": conds,
            "conditions_changed_on": [{"content_pk": k, "title": t} for k, t in gated],
            "grades": grades, "scorm": scorm, "recreated": recreated, "enrolled": enrolled,
            "counts": [{"what": w, "change": c, "n": k} for (w, c), k in sorted(counts.items())]}


def ids_kept(idmap: list[dict], prev: dict, now: dict, n: str) -> list[dict]:
    """The ID map as converted, checked against the copy now: each grade column's ID and its item's ID
    should still exist. Adds 'after_remediation' to each row (kept, column gone, item gone). An item counts
    as gone only if the copy as converted had it."""
    cols = {r.get("col_pk") for r in _rows(now, "S4", n)}
    had = {r.get("content_pk") for r in _rows(prev, "S3b", n)}
    items = {r.get("content_pk") for r in _rows(now, "S3b", n)}
    out = []
    for r in idmap:
        r = dict(r)
        if r.get("kind") == "grade column" and r.get("new_pk1") not in ("", None):
            item = r.get("new_course_contents_pk1")
            item = int(item) if item not in ("", None) else None
            if int(r["new_pk1"]) not in cols:
                r["after_remediation"] = "column gone"
            elif item is not None and item in had and item not in items:
                r["after_remediation"] = "item gone"
            else:
                r["after_remediation"] = "kept"
        else:
            r["after_remediation"] = ""
        out.append(r)
    # Grade columns Remediation created: not in the copy as converted, so not in its ID map. A column
    # Remediation deleted and made again is a new ID that an outside system needs: where one column
    # gone and one added share a title (and only one does), the new one takes the gone one's Original ID.
    before = {r.get("col_pk") for r in _rows(prev, "S4", n)}
    # Without the as-converted columns (S4 not read), nothing can be told apart as added.
    added = [c for c in _rows(now, "S4", n) if c.get("col_pk") not in before] if prev.get("S4") else []
    if added and out:
        gone = {}
        for r in out:
            if r.get("after_remediation") == "column gone":
                gone.setdefault(norm(r.get("title")), []).append(r)
        titles = [norm(c.get("title")) for c in added]
        o, course = out[0].get("orig_course_id", ""), out[0].get("new_course_id", n)
        for c, t in zip(added, titles):
            was = gone.get(t, [])
            replaces = was[0] if len(was) == 1 and titles.count(t) == 1 else None
            row = dict.fromkeys(out[0].keys(), "")
            row.update(orig_course_id=o, new_course_id=course, kind="grade column", table="gradebook_main",
                       orig_pk1=replaces["orig_pk1"] if replaces else "",
                       orig_course_contents_pk1=replaces["orig_course_contents_pk1"] if replaces else "",
                       new_pk1=c["col_pk"], title=c.get("title", ""),
                       new_course_contents_pk1=c.get("content_pk") if c.get("content_pk") is not None else "",
                       attached_item=plain(c.get("content_title")),
                       match_status=(f"replaces {replaces['new_pk1']} (made again in Remediation)" if replaces
                                     else "added in Remediation"),
                       after_remediation="added")
            out.append(row)
    return out
