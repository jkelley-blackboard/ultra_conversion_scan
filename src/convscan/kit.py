"""The SQL kit: load the template, expand placeholders, split into labeled statements."""
from __future__ import annotations

import pathlib
import re

from .config import PACKAGE

TEMPLATE = PACKAGE / "sql" / "conversion_scan.template.sql"

# Per-learner queries: large on big courses, skippable with --no-learner.
LEARNER = {"S7", "S8b", "S10", "S12b"}

# Re-read from the Originals during the post-scan, saved as <label>_now.
NOW = {"S2", "S2b", "S7", "S10"}

# The {LEARNERS} filter in S7, S8b and S10. By default only students in progress (available) are read
# one by one; unavailable and disabled students are totalled in S2b. ALL_LEARNERS reads every enabled
# student (pre --all-learners).
ACTIVE_LEARNERS = "and cu.available_ind = 'Y'"
ALL_LEARNERS = ""

# The {NO_PREVIEW} filter: leaves out Student Preview enrollments (data source BB_STUDENT_PREVIEW)
# wherever students are counted or read. A preview account is enrolled as a student, and the LMS
# deletes its enrollment when someone exits or resets Student Preview, which looked like a learner
# lost in Remediation (production, 2026-12-02). Always follows a course_users join aliased cu.
NO_PREVIEW = ("and not exists (select 1 from data_source pv where pv.pk1 = cu.data_src_pk1"
              " and pv.batch_uid = 'BB_STUDENT_PREVIEW')")

# Query changes that change results, by the version that made them. A post-scan compares runs made
# by different versions (the baseline, the --after run, the run now), and a change between two of
# them shows up as a difference that isn't in the course: the reports name each one that applies.
QUERY_CHANGES = (
    ("0.8.2", {"S3d"}, "any nesting setting row means four levels (S3d)"),
    ("0.9.1", {"S5e"}, "random-block draws are counted in deployed tests only (S5e)"),
    ("0.9.2", {"S2b", "S10"}, "SCORM learner records are matched in both registration ID forms (S2b, S10)"),
    ("0.10.1", {"S2", "S2b", "S4", "S7", "S8b", "S10", "S12"},
     "Student Preview enrollments are left out of student counts (S2, S2b, S4, S12); their per-learner "
     "rows are dropped from older runs when compared"),
    ("0.11.0", {"S8", "S12b"}, "Student Preview enrollments are left out of group members and test exceptions "
     "(S8, S12b)"),
)


def _version(text) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", str(text or "0"))[:3])


def query_changes(older, newer) -> list[str]:
    """The query changes between two convscan versions (either order), as notes for the reports."""
    lo, hi = sorted((_version(older), _version(newer)))
    return [f"{v}: {note}" for v, _, note in QUERY_CHANGES if lo < _version(v) <= hi]


def learner_filter(run: dict, data: dict, pairs: list) -> str:
    """The post-scan's filter: in each course, the learners its baseline read, not their state now.

    A learner whose access ends (or is extended) between the scans is still compared. Each pair's
    Original and copy get the Original's learners, course by course, so a learner in progress in one
    course of the batch isn't read in another where they're inactive. A baseline made before the
    default changed, or with --all-learners, read everyone, so the post-scan does too.
    """
    if run.get("learners", "all") == "all":
        return ALL_LEARNERS
    copies = {}
    for o, n in pairs:
        copies.setdefault(o, set()).update({o, n})
    rows = sorted({(cid, int(r["users_pk1"])) for label in ("S7", "S8b", "S10") for r in data.get(label, [])
                   if r.get("users_pk1") not in (None, "") for cid in copies.get(r["course_id"], ())})
    if not rows:
        return "and false"
    values = ", ".join("('" + c.replace("'", "''") + f"', {u})" for c, u in rows)
    return ("and (cu.crsmain_pk1, cu.users_pk1) in (select lf_cm.pk1, lf.u from (values " + values
            + ") as lf(c, u) join course_main lf_cm on lf_cm.course_id = lf.c)")

_LABEL = re.compile(r"^-- ((?:S|M)\d+[a-z]?)\.", re.M)
_COMMENT_ONLY = re.compile(r"^\s*(--.*)?$")


def load_template(path: pathlib.Path | None = None) -> str:
    return (path or TEMPLATE).read_text(encoding="utf-8")


def statements(template: str, scope_sql: str, suffix: str, pairs_sql: str | None = None,
               only: set[str] | None = None, skip: set[str] | None = None,
               learners: str = ACTIVE_LEARNERS, prefix: str = "") -> list[tuple[str, str]]:
    """Return [(label, sql)] in template order.

    Statements are separated by a semicolon at the end of a line (comment lines in the template
    must never end in one). Each statement takes the last "-- S<n>." or "-- M<n>." label in its
    chunk. M2 needs pairs_sql and is left out without it. The copy's course_id is
    prefix + Original course_id + suffix.
    """
    out = []
    filled = (template.replace("{PREFIX}", prefix.replace("'", "''"))
              .replace("{SUFFIX}", suffix.replace("'", "''"))
              .replace("{NO_PREVIEW}", NO_PREVIEW))
    for chunk in re.split(r";\s*\n", filled):
        labels = _LABEL.findall(chunk)
        if not labels or all(_COMMENT_ONLY.match(line) for line in chunk.splitlines()):
            continue
        label = labels[-1]
        if (only and label not in only) or (skip and label in skip):
            continue
        if "{PAIRS}" in chunk:
            if pairs_sql is None:
                continue
            chunk = chunk.replace("{PAIRS}", pairs_sql)
        out.append((label, chunk.replace("{LEARNERS}", learners).replace("{SCOPE}", scope_sql).strip()))
    return out


def as_script(stmts: list[tuple[str, str]]) -> str:
    """One file for other tools: each statement ends with a semicolon on its own line."""
    return "\n\n".join(f"-- [{label}]\n{sql}\n;" for label, sql in stmts) + "\n"
