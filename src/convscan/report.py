"""Course facts and report rendering (Markdown through Jinja2 templates)."""
from __future__ import annotations

import csv
import datetime as dt
import json
import pathlib

import jinja2

from . import __version__, compare, kit, remediation, rules
from .compare import _one, _rows   # one course's rows, from the batch's rows indexed once by course


def load_tracked(path) -> dict | None:
    """The tracked_columns CSV: {Original grade column pk1 (text): {"orig_course_id", "title"}}, or None
    when the setting is off. The header must have orig_pk1; orig_course_id and title are optional."""
    if not path:
        return None
    path = pathlib.Path(path)
    if not path.exists():
        raise SystemExit(f"tracked_columns: {path} doesn't exist")
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        if "orig_pk1" not in (reader.fieldnames or []):
            raise SystemExit(f"tracked_columns: {path} needs an orig_pk1 column (Original gradebook_main.pk1)")
        out = {}
        for r in reader:
            pk = str(r.get("orig_pk1") or "").strip()
            if pk.isdigit():
                out[pk] = {"orig_course_id": (r.get("orig_course_id") or "").strip(),
                           "title": (r.get("title") or "").strip()}
    return out


def apply_tracked(idmap: list[dict], tracked: dict | None, o: str, n: str) -> dict:
    """Mark each grade column row tracked Y/N, add a row for each tracked column of this course that
    isn't in the Original any more, and return this course's tracked counts (empty when off)."""
    if tracked is None:
        return {}
    present = set()
    for r in idmap:
        if r["kind"] == "grade column" and r["orig_pk1"] != "":
            pk = str(r["orig_pk1"])
            r["tracked"] = "Y" if pk in tracked else "N"
            present.add(pk)
        elif r["kind"] == "grade column":
            r["tracked"] = "N"           # new in Ultra: no Original column to track
    for pk, t in sorted(tracked.items(), key=lambda kv: int(kv[0])):
        if t["orig_course_id"] == o and pk not in present:
            row = dict.fromkeys(compare.ID_MAP_COLUMNS, "")
            row.update(orig_course_id=o, new_course_id=n, kind="grade column", table="gradebook_main",
                       orig_pk1=int(pk), title=t["title"], match_status="not in the Original", tracked="Y")
            idmap.append(row)
    rows = [r for r in idmap if r.get("tracked") == "Y"]
    return {"tracked": len(rows),
            "matched": sum(1 for r in rows if str(r["match_status"]).startswith("matched")),
            "other": sum(1 for r in rows if not str(r["match_status"]).startswith("matched"))}


def course_facts(data: dict, cid: str) -> dict:
    """Plain counts for the 'The course' table. Missing queries give blanks, not zeros."""
    s1, s2, s3, s5b, s11 = (_one(data, q, cid) for q in ("S1", "S2", "S3", "S5b", "S11"))
    s9 = _rows(data, "S9", cid)
    return {
        "course_id": cid,
        "course_name": s1.get("course_name", ""),
        "crs_pk": s1.get("crs_pk"), "batch_uid": s1.get("batch_uid"),
        "available": {"Y": "Yes", "N": "No"}.get(s1.get("available_ind"), s1.get("available_ind", "")),
        "new_course_id": s1.get("expected_new_course_id", ""),
        "members": s2.get("members"), "staff": s2.get("staff"), "students": s2.get("students"),
        "in_progress": s2.get("in_progress"), "completed": s2.get("completed"),
        "students_disabled": s2.get("students_disabled"), "ip_lt30d": s2.get("ip_lt30d"),
        "ip_gt90d": s2.get("ip_gt90d"), "ip_never": s2.get("ip_never"),
        "item_count": s3.get("items"), "tests": s3.get("tests"), "assignments": s3.get("assignments"),
        "scorm": s3.get("scorm"), "forum_links": s3.get("forum_links"), "lti_items": s3.get("lti_items"),
        "gated_items": len({r["content_pk"] for r in s9}) if "S9" in data else None,
        "groups": len(_rows(data, "S8", cid)) if "S8" in data else None,
        "grade_columns": len(_rows(data, "S4", cid)) if "S4" in data else None,
        "partial_credit_questions": s5b.get("partial_credit_questions", 0) if "S5b" in data else None,
        "posts": s11.get("posts", 0) if "S11" in data else None,
    }


_SETTINGS = {
    "release_number": "Blackboard LMS version",
    "featureFlags:feature.course.release.condition.inheritance:Tenant":
        "Content takes the release conditions of its folder or learning module",
    "course.structure.max_level_of_nesting": "Levels of nested content (3 by default, 4 with the additional level)",
    "ultraui.converting.content.areas.to.learning.modules": "Content areas become learning modules",
    "ultraui.converting.folder.and.learning.module.descriptions.to.documents":
        "Folder and learning module descriptions become documents",
    "ultraui.converting.undeployed.tests.to.question.banks": "Undeployed tests become question banks",
}
SETTING_KEYS = tuple(_SETTINGS)


# What a setting that's never been changed (no registry row) means, as Ultra Experience Management
# shows it. A key that's absent isn't "not set" to the conversion: it runs with the default.
_SETTING_DEFAULTS = {
    "course.structure.max_level_of_nesting": "3 (default)",
    "ultraui.converting.folder.and.learning.module.descriptions.to.documents": "Yes (default)",
    "ultraui.converting.undeployed.tests.to.question.banks": "No (default)",
}


def _first_word(v) -> str:
    return str(v or "").strip().split(" ")[0].lower()


def site_settings(data: dict, expected: dict | None = None) -> list[dict]:
    """S14 rows as labeled settings, for the reports. Empty if S14 wasn't run.

    expected (config expected_settings): registry key -> the value agreed for the site, as the reports
    show it ("4", "Yes", "No"; only the first word is compared). Each such setting gets 'agreed' and 'ok'."""
    have = {r["registry_key"]: r.get("registry_value") for r in data.get("S14", [])}
    if not have:
        return []
    expected = expected or {}
    unknown = set(expected) - set(_SETTINGS)
    if unknown:
        raise SystemExit(f"expected_settings: unknown setting(s) {', '.join(sorted(unknown))}; "
                         f"use one of {', '.join(_SETTINGS)}")
    def show(v, key=None):
        if key == "course.structure.max_level_of_nesting" and key in have:
            # Any row means the additional level is on, whatever its value (even empty), as S3d decides.
            return "4 (additional level on)"
        if v is None and key in _SETTING_DEFAULTS:
            return _SETTING_DEFAULTS[key]
        if isinstance(v, str) and v.startswith("{"):   # a feature flag, stored as JSON
            try:
                v = json.loads(v).get("value", v)
            except ValueError:
                pass
        return {"true": "Yes", "false": "No", "none": "not set"}.get(str(v).lower(), v)
    out = []
    for k, label in _SETTINGS.items():
        s = {"key": k, "label": label, "value": show(have.get(k), k), "agreed": None, "ok": True}
        if k in expected:
            want = expected[k]
            s["agreed"] = ("Yes" if want else "No") if isinstance(want, bool) else str(want)
            s["ok"] = _first_word(s["value"]) == _first_word(s["agreed"])
        out.append(s)
    return out


def _env(templates: pathlib.Path) -> jinja2.Environment:
    # A custom templates folder wins; anything it lacks (for example a template added in a later
    # version, such as report_key.md.j2) comes from the packaged templates.
    packaged = pathlib.Path(__file__).parent / "templates"
    loader = jinja2.ChoiceLoader([jinja2.FileSystemLoader(str(templates)), jinja2.FileSystemLoader(str(packaged))])
    env = jinja2.Environment(loader=loader, trim_blocks=True,
                             lstrip_blocks=True, keep_trailing_newline=True, undefined=jinja2.StrictUndefined)
    env.filters["n"] = lambda v: "" if v is None else (f"{v:,}" if isinstance(v, int) else v)
    env.filters["stamp"] = stamp
    return env


def stamp(value) -> str:
    """A run's finish time for the reports: date, hour and minute, with the UTC offset when the run
    recorded one ('2026-11-19 10:35 (UTC-05:00)'). Older runs stored local time without an offset."""
    text = str(value or "")
    try:
        t = dt.datetime.fromisoformat(text)
    except ValueError:
        return text[:16].replace("T", " ")
    shown = t.strftime("%Y-%m-%d %H:%M")
    if t.utcoffset() is not None:
        minutes = int(t.utcoffset().total_seconds() // 60)
        sign = "-" if minutes < 0 else "+"
        shown += f" (UTC{sign}{abs(minutes) // 60:02d}:{abs(minutes) % 60:02d})"
    return shown


def _course_ids(data: dict) -> list[str]:
    return sorted({r["course_id"] for r in data.get("S1", [])}, key=lambda c: (len(c), c))


def _ran(run: dict) -> set[str]:
    return {k for k, v in run.get("queries", {}).items() if "error" not in v}


def render_pre(run_dir: pathlib.Path, run: dict, data: dict, cfg: dict,
               reports_dir: pathlib.Path | None = None) -> list[pathlib.Path]:
    doc = rules.load_rules(cfg["rules"])
    env = _env(cfg["templates"])
    out = reports_dir or run_dir / "reports"
    out.mkdir(parents=True, exist_ok=True)
    ran = _ran(run)
    common = {"run": run, "cfg": cfg, "version": __version__,
              "not_checked_by_sql": doc.get("not_checked_by_sql", []), "severity": rules.SEVERITY,
              "settings": site_settings(data, cfg.get("expected_settings")), "prev_run": None,
              "version_notes": []}
    common["settings_off"] = [s for s in common["settings"] if not s["ok"]]
    written, summary = [], []
    for cid in _course_ids(data):
        findings, not_checked = rules.evaluate(doc, data, cid, ran, cfg)
        facts = course_facts(data, cid)
        path = out / f"{_safe(cid)}_preflight.md"
        path.write_text(env.get_template("preflight.md.j2").render(
            c=facts, findings=findings, not_checked=not_checked, **common), encoding="utf-8")
        written.append(path)
        summary.append({"c": facts, "counts": {s: sum(1 for f in findings if f["severity"] == s) for s in rules.SEVERITY},
                        "decisions": sum(1 for f in findings if f["decision"]), "report": path.name})
    path = out / "batch_summary.md"
    path.write_text(env.get_template("batch_summary.md.j2").render(mode="pre", courses=summary, **common),
                    encoding="utf-8")
    return written + [path, _write_key(env, out, "pre", common)]


def render_post(run_dir: pathlib.Path, run: dict, data: dict, base_run: dict, base: dict,
                cfg: dict, reports_dir: pathlib.Path | None = None,
                prev: tuple[dict, dict] | None = None) -> list[pathlib.Path]:
    """Hand-off reports. With prev (an earlier post run of the same copies: the copy as converted), each
    report also says what Remediation changed, matched by ID, and each check's result before and after."""
    env = _env(cfg["templates"])
    labels = rules.load_rules(cfg["rules"]).get("labels") or {}   # plain names for content types
    out = reports_dir or run_dir / "reports"
    out.mkdir(parents=True, exist_ok=True)
    ran_base, ran_post = _ran(base_run), _ran(run)
    prev_run, prev_data = prev or (None, None)
    # Student Preview accounts' rows are dropped from every run compared: an older run read them, and
    # the LMS deletes a preview enrollment when Student Preview is exited, so they read as lost.
    preview = compare.preview_users(data, base, prev_data)
    base, data, prev_data = (compare.drop_preview(d, preview) for d in (base, data, prev_data))
    common = {"run": run, "base_run": base_run, "cfg": cfg, "version": __version__,
              "settings": site_settings(data, cfg.get("expected_settings")), "prev_run": prev_run,
              "version_notes": version_notes(run, base_run, prev_run)}
    common["settings_off"] = [s for s in common["settings"] if not s["ok"]]
    written, summary, all_map, all_diffs, all_changes, all_scorm_log = [], [], [], [], [], []
    tracked = load_tracked(cfg.get("tracked_columns"))
    common["tracked_on"] = tracked is not None
    for o, n in run["pairs"]:
        checks, diffs = compare.compare_course(o, n, base, data, ran_base, ran_post, labels=labels,
                                               students_copied=run.get("students_copied", True))
        rem = None
        if prev_run is not None:
            # The ID map comes from the copy as converted and is checked against the copy now: Remediation
            # renames and moves items, which the title-based column match (M2) can't follow.
            before, _ = compare.compare_course(o, n, base, prev_data, ran_base, _ran(prev_run), labels=labels,
                                               students_copied=prev_run.get("students_copied", True))
            checks = remediation.transitions(before, checks)
            rem = remediation.compare_remediation(o, n, prev_data, data, _ran(prev_run), ran_post)
            if rem.get("recreated"):
                # A copy made again has new IDs throughout: its records can't be matched to the old copy's,
                # so they aren't counted as gone (the report says the copy isn't comparable).
                rem["grades"] = rem["scorm"] = None
            lost = remediation.scorm_lost_check(rem["scorm"])
            if lost:
                checks.append(lost)
            all_scorm_log += remediation.scorm_log(n, rem["scorm"])
            if rem.get("recreated"):   # the old copy's IDs are all gone: map the Original to the copy now
                idmap = [{**r, "after_remediation": ""} for r in compare.id_map(o, n, base, data)]
            else:
                idmap = remediation.ids_kept(compare.id_map(o, n, base, prev_data), prev_data, data, n)
            rem["ids"] = {k: sum(1 for r in idmap if r["after_remediation"] == k)
                          for k in ("kept", "column gone", "item gone", "added")}
            rem["ids_added"] = [r for r in idmap if r["after_remediation"] == "added"]
            rem["ids_lost"] = [r for r in idmap if r["after_remediation"] in ("column gone", "item gone")]
            rem["moves"] = {t: sum(1 for c in checks if c["transition"] == t)
                            for t in (remediation.FIXED, remediation.STILL_OPEN, remediation.CHANGED,
                                      remediation.NEW, remediation.NO_CHANGE)}
            all_changes += rem["item_changes"] + rem["column_changes"] + rem["condition_changes"]
        else:
            idmap = compare.id_map(o, n, base, data)
        tracked_counts = apply_tracked(idmap, tracked, o, n)
        all_map += idmap
        all_diffs += diffs
        facts = course_facts(base, o)
        copy_s1 = _one(data, "S1", n)
        task = compare.copy_task(data, n)
        facts.update(new_course_id=n, new_crs_pk=copy_s1.get("crs_pk"), new_batch_uid=copy_s1.get("batch_uid"),
                     conversion_log=task.get("conversion_log"),
                     conversion_log_summary=task.get("conversion_log_summary"))
        statuses = {s: sum(1 for c in checks if c["status"] == s) for s in compare.STATUSES}
        # With tracked_columns set, the report's ID map shows the course row and tracked columns only.
        shown = idmap if tracked is None else [r for r in idmap if r["kind"] == "course" or r.get("tracked") == "Y"]
        map_counts = {}
        for r in shown:
            if r["kind"] == "grade column":
                map_counts[r["match_status"]] = map_counts.get(r["match_status"], 0) + 1
        path = out / f"{_safe(o)}_handoff.md"
        path.write_text(env.get_template("handoff.md.j2").render(
            c=facts, checks=checks, statuses=statuses, idmap=shown, map_counts=map_counts,
            tracked_counts=tracked_counts, rem=rem, **common),
            encoding="utf-8")
        written.append(path)
        summary.append({"c": facts, "statuses": statuses, "report": path.name, "tracked": tracked_counts,
                        "rem": rem})
    _write_csv(out / "idmap.csv", all_map,
               list(compare.ID_MAP_COLUMNS) + (["after_remediation"] if prev_run is not None else []))
    if prev_run is not None:
        _write_csv(out / "remediation_changes.csv", all_changes, list(remediation.CHANGE_COLUMNS))
        written.append(out / "remediation_changes.csv")
        _write_csv(run_dir / "data" / "remediation_scorm_log.csv", all_scorm_log,
                   list(remediation.SCORM_LOG_COLUMNS))
    _write_csv(run_dir / "data" / "diff_learner_records.csv", all_diffs,
               ["course_id", "users_pk1", "orig_col_pk", "new_col_pk", "field", "original", "copy"])
    path = out / "batch_summary.md"
    path.write_text(env.get_template("batch_summary.md.j2").render(mode="post", courses=summary, **common),
                    encoding="utf-8")
    return written + [out / "idmap.csv", path, _write_key(env, out, "post", common)]


def version_notes(run: dict, base_run: dict, prev_run: dict | None) -> list[dict]:
    """For each run compared with this one that a different convscan version made, the query changes
    between them: each can show as a difference that isn't in the course."""
    out = []
    for kind, other in (("baseline", base_run), ("as converted (--after)", prev_run)):
        if other is None:
            continue
        changes = kit.query_changes(other.get("convscan"), run.get("convscan"))
        if changes:
            out.append({"kind": kind, "name": other.get("name", ""), "version": other.get("convscan") or "unknown",
                        "now": run.get("convscan") or "unknown", "changes": changes})
    return out


def _write_key(env: jinja2.Environment, out: pathlib.Path, mode: str, common: dict) -> pathlib.Path:
    """REPORT_KEY.md: where each value in this batch's reports comes from (table.field), with the
    sections for the run type only."""
    path = out / "REPORT_KEY.md"
    path.write_text(env.get_template("report_key.md.j2").render(mode=mode, **common), encoding="utf-8")
    return path


def _write_csv(path: pathlib.Path, rows: list[dict], cols: list[str]):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def _safe(cid: str) -> str:
    return "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in cid)
