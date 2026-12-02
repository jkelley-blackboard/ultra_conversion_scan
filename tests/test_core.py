"""Offline tests: kit splitting, scope SQL, rule evaluation. No database needed."""
from convscan import config, kit, rules
from convscan.scope import Scope

EXPECTED = ["S0", "S1", "S2", "S2b", "S2c", "S3", "S3c", "S3b", "S3d", "S3e", "S4", "S5b", "S5c", "S5d", "S5e", "S5f", "S6", "S7",
            "S8", "S8b", "S9", "S10", "S11", "S11b", "S12", "S12b", "S13", "S14", "M2"]


def test_kit_splits_into_every_labeled_statement():
    stmts = kit.statements(kit.load_template(), "select 1", "7777", pairs_sql="select 1")
    assert [label for label, _ in stmts] == EXPECTED


def test_no_comment_line_ends_in_semicolon():
    """The splitter cuts on a semicolon at the end of a line, so a comment ending in one breaks the kit."""
    bad = [n for n, line in enumerate(kit.load_template().splitlines(), 1)
           if line.lstrip().startswith("--") and line.rstrip().endswith(";")]
    assert not bad, f"comment lines ending in ';': {bad}"


def test_placeholders_all_replaced():
    for label, sql in kit.statements(kit.load_template(), "SCOPE_X", "7777", pairs_sql="PAIRS_X"):
        assert "{SCOPE}" not in sql and "{PAIRS}" not in sql and "{SUFFIX}" not in sql, label
        assert "{LEARNERS}" not in sql, label


def test_learner_filter_defaults_to_students_in_progress():
    by_label = dict(kit.statements(kit.load_template(), "select 1", "7777"))
    for label in ("S7", "S8b", "S10"):
        assert "cu.available_ind = 'Y'" in by_label[label], label
    everyone = dict(kit.statements(kit.load_template(), "select 1", "7777", learners=kit.ALL_LEARNERS))
    assert "cu.available_ind = 'Y'" not in everyone["S7"]


def test_post_scan_reads_the_learners_its_baseline_read():
    data = {"S7": [{"course_id": "A", "users_pk1": 5002}, {"course_id": "B", "users_pk1": 5001}],
            "S10": [{"course_id": "A", "users_pk1": 5002}], "S8b": []}
    pairs = [("A", "A-7777"), ("B", "B-7777")]
    filt = kit.learner_filter({"learners": "active"}, data, pairs)
    # Course by course, on the Original and its copy: 5001 isn't read in A, nor 5002 in B.
    assert "('A', 5002), ('A-7777', 5002), ('B', 5001), ('B-7777', 5001)) as lf(c, u)" in filt
    assert kit.learner_filter({}, data, pairs) == ""             # an older baseline read everyone
    assert kit.learner_filter({"learners": "all"}, data, pairs) == ""
    assert kit.learner_filter({"learners": "active"}, {}, pairs) == "and false"


def test_m2_left_out_without_pairs_and_learner_skip():
    labels = [label for label, _ in kit.statements(kit.load_template(), "select 1", "7777", skip=kit.LEARNER)]
    assert "M2" not in labels and not (set(labels) & kit.LEARNER)


def test_suffix_in_s1():
    sql = dict(kit.statements(kit.load_template(), "select 1", "_U"))["S1"]
    assert "|| '_U'" in sql


def test_manifest_defaults_new_id(tmp_path):
    f = tmp_path / "m.csv"
    f.write_text("orig_course_id,new_course_id\nA1,\nB2,B2_NEW\n", encoding="utf-8")
    s = Scope.from_manifest(str(f), "7777")
    assert s.pairs == [("A1", "A17777"), ("B2", "B2_NEW")]
    assert "'A1', 'B2'" in s.originals_sql()
    assert "('B2', 'B2_NEW')" in s.pairs_sql()


def test_prefix_in_s1():
    sql = dict(kit.statements(kit.load_template(), "select 1", "", prefix="ULTRA-"))["S1"]
    assert "'ULTRA-' || s.course_id || ''" in sql
    assert "{PREFIX}" not in sql


def test_no_prefix_by_default():
    sql = dict(kit.statements(kit.load_template(), "select 1", "-7777"))["S1"]
    assert "'' || s.course_id || '-7777'" in sql


def test_manifest_prefix(tmp_path):
    f = tmp_path / "m.csv"
    f.write_text("orig_course_id,new_course_id\nECON101,\nHIST200,HIST200_KEEP\n", encoding="utf-8")
    s = Scope.from_manifest(str(f), "", "ULTRA-")
    assert s.pairs == [("ECON101", "ULTRA-ECON101"), ("HIST200", "HIST200_KEEP")]
    assert s.new_id("BIO150") == "ULTRA-BIO150"


def test_node_scope_prefix():
    s = Scope.from_node("wave1", "", "W1-")
    assert "'W1-' || o.course_id || ''" in s.copies_sql()
    assert "'W1-' || o.course_id || '' as new_course_id" in s.pairs_sql()


def test_node_scope_quotes_uid():
    s = Scope.from_node("cohort'2", "7777")
    assert "'cohort''2'" in s.originals_sql()
    assert "|| '7777'" in s.copies_sql()


def test_default_rules_load_and_reference_real_queries():
    doc = rules.load_rules(config.load(None)["rules"])
    for r in doc["rules"]:
        assert r["source"] in EXPECTED, r["id"]
        assert r["severity"] in rules.SEVERITY, r["id"]
        assert "—" not in r.get("says", "") + r.get("action", ""), r["id"]


def test_rule_evaluation():
    doc = {"rules": [
        {"id": "a", "title": "Open", "source": "S12", "measure": "sum(open_attempts)", "severity": 1,
         "examples": "test_title", "says": "{value} open in {n}: {examples}", "action": "x"},
        {"id": "b", "title": "Hidden", "source": "S4", "where": {"visible_ind": "N"}, "severity": 2, "says": "{n}"},
        {"id": "c", "title": "Skipped", "source": "S7", "severity": 0},
    ]}
    data = {"S12": [{"course_id": "C1", "test_title": "T1", "open_attempts": 2},
                    {"course_id": "C1", "test_title": "T2", "open_attempts": 0},
                    {"course_id": "C2", "test_title": "T9", "open_attempts": 5}],
            "S4": [{"course_id": "C1", "visible_ind": "Y"}]}
    findings, not_checked = rules.evaluate(doc, data, "C1", {"S12", "S4"})
    assert [f["id"] for f in findings] == ["a"]
    assert findings[0]["says"] == "2 open in 2: T1; T2"
    assert [n["id"] for n in not_checked] == ["c"]


def _blob(reg_id, location):
    import struct
    import zlib
    xml = (f'<RunTimeData RegistrationId="{reg_id}"><Activity ItemIdentifier="sco1" ActivityAttemptCount="1" dbid="0">'
           f'<ActivityRunTime ActivityId="1" Location="{location}" SuspendData="abc" CompletionStatus="1" '
           f'ScoreRaw="85"></ActivityRunTime></Activity></RunTimeData>').encode()
    return struct.pack("<I", len(xml)) + zlib.compress(xml)


def test_scorm_blob_fingerprint_ignores_identity_but_not_state():
    from convscan.scorm import summarize
    a, b, c = summarize(_blob("reg-A", "page5")), summarize(_blob("reg-B", "page5")), summarize(_blob("reg-A", "page3"))
    assert a["blob_md5"] == b["blob_md5"]          # a copy has a new registration id: same state
    assert a["blob_md5"] != c["blob_md5"]          # a different bookmark is a different state
    assert a["blob_locations"] == "page5" and a["blob_scos"] == 1
    assert summarize(None)["blob_md5"] == ""


def test_filters():
    row = {"a": 3, "b": None, "c": "resource/x-bb-forumlink"}
    assert rules.matches(row, {"a__gt": 2, "b__null": True, "c__startswith": "resource/"})
    assert not rules.matches(row, {"a__lt": 3})
    assert rules.matches(row, {"b__ne": ["N"]}) and not rules.matches(row, {"b__ne": ["N", None]})


def _pair(base, post, **kw):
    from convscan.compare import Pair
    labels = set(base) | set(post)
    return Pair("C1", "U-C1", base, post, labels, labels, **kw)


def _status(p, check):
    return next(c for c in p.checks if c["check"] == check)


def test_grade_columns_default_totals_dropped_when_nothing_graded():
    from convscan.compare import EXPECTED, check_grade_columns
    base = {"S4": [{"course_id": "C1", "title": "OutcomeDefinition.Total.title", "calculated_ind": "T"},
                   {"course_id": "C1", "title": "OutcomeDefinition.WeightedTotal.title", "calculated_ind": "W"}]}
    p = _pair(base, {"S4": []})
    check_grade_columns(p)
    assert _status(p, "Grade columns")["status"] == EXPECTED


def test_a_lost_column_is_not_explained_by_a_kept_total():
    """The Total stays when the course has graded columns, so one fewer column in the copy is a loss."""
    from convscan.compare import DIFFERENT, EXPECTED, EXPECTED_FIX, check_grade_columns
    col = lambda c, pk, title, calc="N": {"course_id": c, "col_pk": pk, "title": title, "calculated_ind": calc}
    m2 = lambda pk, title, new, status: {"orig_course_id": "C1", "orig_col_pk": pk, "title": title,
                                         "new_col_pk": new, "match_status": status}
    base = {"S4": [col("C1", 1, "Quiz 1"), col("C1", 2, "Quiz 2"), col("C1", 3, "Total", "T")]}
    post = {"S4": [col("U-C1", 11, "Quiz 1"), col("U-C1", 13, "Total", "C")],
            "M2": [m2(1, "Quiz 1", 11, "matched"), m2(2, "Quiz 2", "", "not found"), m2(3, "Total", 13, "matched")]}
    p = _pair(base, post)
    check_grade_columns(p)
    assert _status(p, "Grade columns")["status"] == DIFFERENT
    # More columns than the undeployed tests explain: Expected, not "should fix".
    post = {"S4": [col("U-C1", 11, "Quiz 1"), col("U-C1", 12, "Quiz 2"), col("U-C1", 13, "Total", "C"),
                   dict(col("U-C1", 14, "Draft"), content_pk=21), col("U-C1", 15, "Manual")],
            "S3b": [{"course_id": "U-C1", "content_pk": 20, "parent_pk": 10, "title": "Undeployed Tests", "depth": 1,
                     "cnthndlr_handle": "resource/x-bb-folder", "available_ind": "N"},
                    {"course_id": "U-C1", "content_pk": 21, "parent_pk": 20, "title": "Draft", "depth": 2,
                     "cnthndlr_handle": "resource/x-bb-asmt-test-link", "available_ind": "N"}],
            "M2": [m2(1, "Quiz 1", 11, "matched"), m2(2, "Quiz 2", 12, "matched"), m2(3, "Total", 13, "matched")]}
    base["S3b"] = []
    p = _pair(base, post)
    check_grade_columns(p)
    got = _status(p, "Grade columns")
    assert got["status"] == EXPECTED and "1 other column(s)" in got["note"]
    post["S4"] = post["S4"][:4]                                   # only the undeployed test's column extra
    p = _pair(base, post)
    check_grade_columns(p)
    assert _status(p, "Grade columns")["status"] == EXPECTED_FIX


def test_members_copied_without_students():
    from convscan.compare import DIFFERENT, EXPECTED, check_members
    base = {"S2": [{"course_id": "C1", "members": 120, "students": 100, "in_progress": 60, "completed": 40}]}
    post = {"S2": [{"course_id": "U-C1", "members": 20, "students": 0, "in_progress": 0, "completed": 0}]}
    p = _pair(base, post, students_copied=False)
    check_members(p)
    assert all(c["status"] == EXPECTED for c in p.checks if c["original"] != c["ultra"])
    p = _pair(base, post)   # students expected to copy: the same counts are losses
    check_members(p)
    assert _status(p, "Students")["status"] == DIFFERENT


def test_learner_rows_copied_without_students():
    from convscan.compare import (DIFFERENT, EXPECTED, check_learner_records, check_scorm,
                                  check_work_in_progress)
    base = {"S7": [{"course_id": "C1", "users_pk1": 1, "col_pk": 10, "open": 1, "needs_grading": 0,
                    "score_provider_handle": "resource/x-bb-assessment"}],
            "S10": [{"course_id": "C1", "users_pk1": 1, "scorm_title": "Unit 1", "attempt_no": 1}]}
    post = {"S7": [], "S10": [], "M2": []}
    p = _pair(base, post, students_copied=False)
    for check in (check_work_in_progress, check_learner_records, check_scorm):
        check(p)
    assert {c["check"]: c["status"] for c in p.checks} == {
        "Attempts in progress": EXPECTED, "Submissions waiting for grading": "same",
        "Grade and attempt records matching": EXPECTED, "SCORM records with the same resume state": EXPECTED}
    assert not p.diffs
    p = _pair(base, post)   # students expected to copy: the same empty copy is a loss
    check_learner_records(p)
    assert _status(p, "Grade and attempt records matching")["status"] == DIFFERENT


def test_question_draw_note_follows_direction():
    from convscan.compare import check_question_sources
    base = {"S5e": [{"course_id": "C1", "block_draws": 0}]}
    p = _pair(base, {"S5e": [{"course_id": "U-C1", "block_draws": 240}]})
    check_question_sources(p)
    assert "More draws" in p.checks[0]["note"]


def test_nesting_folder_found_higher_with_contents():
    from convscan.compare import DIFFERENT, EXPECTED_FIX, check_nesting
    F, L = "resource/x-bb-folder", "resource/x-bb-forumlink"
    deep = "Content / Unit 1 / Readings"   # a folder in a folder in a content area: level 3 of 3
    row = lambda c, pk, parent, title, path, depth, h: {"course_id": c, "content_pk": pk, "parent_pk": parent,
                                                         "title": title, "path": path, "depth": depth,
                                                         "cnthndlr_handle": h}
    base = {"S3d": [{"course_id": "C1", "content_pk": 3, "title": "Readings", "path": deep, "ultra_level": 3,
                     "max_level": 3}],
            "S3b": [row("C1", 3, 2, "Readings", deep, 2, F),
                    row("C1", 4, 3, "Ch 1", deep + " / Ch 1", 3, L), row("C1", 5, 3, "Ch 2", deep + " / Ch 2", 3, L)]}
    # The copy has another folder at the same path (as when a moved folder lands beside a namesake):
    # matching by parent ID keeps their items apart.
    moved = "ROOT / Content / Readings"
    post = {"S3b": [row("U-C1", 93, 91, "Readings", moved, 2, F),
                    row("U-C1", 94, 93, "Ch 1", moved + " / Ch 1", 3, L),
                    row("U-C1", 95, 93, "Ch 2", moved + " / Ch 2", 3, L),
                    row("U-C1", 96, 91, "Readings", moved, 2, F),
                    row("U-C1", 97, 96, "Other", moved + " / Other", 3, L)]}
    p = _pair(base, post)
    check_nesting(p)
    c = _status(p, "Folders moved up by conversion")
    assert c["status"] == EXPECTED_FIX and "doesn't block release" in c["note"]
    assert c["details"][0]["ultra_path"] == "Content / Readings" and c["details"][0]["ultra_level"] == 2
    assert c["details"][0]["items_ultra"] == 2
    post["S3b"] = post["S3b"][:2]      # one item lost on the way
    p = _pair(base, post)
    check_nesting(p)
    assert _status(p, "Folders moved up by conversion")["status"] == DIFFERENT


def test_folders_added_by_conversion_should_be_fixed():
    from convscan.compare import EXPECTED, EXPECTED_FIX, check_added_folders, check_grade_columns
    F, D, T = "resource/x-bb-folder", "resource/x-bb-document", "resource/x-bb-asmt-test-link"
    row = lambda c, pk, parent, title, depth, h, avail="Y": {"course_id": c, "content_pk": pk, "parent_pk": parent,
                                                             "title": title, "depth": depth, "cnthndlr_handle": h,
                                                             "available_ind": avail}
    base = {"S3b": [row("C1", 1, 0, "Unit 1", 1, F), row("C1", 2, 1, "Note", 2, "resource/x-bb-blankpage")],
            "S4": [{"course_id": "C1", "title": "Quiz"}]}
    post = {"S3b": [row("U-C1", 11, 10, "Unit 1", 1, F), row("U-C1", 12, 11, "Note", 2, F),
                    row("U-C1", 13, 12, "Note", 3, D),
                    row("U-C1", 20, 10, "Undeployed Tests", 1, F, "N"),
                    row("U-C1", 21, 20, "All Questions", 2, T), row("U-C1", 22, 20, "All Questions", 2, T)],
            "S4": [{"course_id": "U-C1", "title": "Quiz", "content_pk": 30},
                   {"course_id": "U-C1", "title": "Pool 1", "content_pk": 21},
                   {"course_id": "U-C1", "title": "Pool 2", "content_pk": 22}]}
    p = _pair(base, post)
    check_added_folders(p)
    check_grade_columns(p)
    got = {c["check"]: c for c in p.checks}
    assert got["Undeployed tests in a hidden folder"]["status"] == EXPECTED_FIX
    assert got["Undeployed tests in a hidden folder"]["ultra"] == 2
    assert got["Items wrapped in a folder by conversion"]["status"] == EXPECTED_FIX
    assert got["Grade columns"]["status"] == EXPECTED_FIX and got["Grade columns"]["note"].startswith("2 column(s)")
    page = dict(post, S3b=[dict(r, folder_type="P") if r["content_pk"] == 12 else r for r in post["S3b"]])
    p = _pair(base, page)               # the same folder as an Ultra document (folder_type P): one item
    check_added_folders(p)
    assert "Items wrapped in a folder by conversion" not in {c["check"] for c in p.checks}
    post["S3b"] = post["S3b"][:3]       # no undeployed-tests folder: extra columns are plain Expected
    p = _pair(base, post)
    check_added_folders(p)
    check_grade_columns(p)
    assert _status(p, "Grade columns")["status"] == EXPECTED
    assert "Undeployed tests in a hidden folder" not in {c["check"] for c in p.checks}


def test_undeployed_tests_explain_extra_tests_and_questions():
    """The Original's undeployed tests have no content item, so the copy has more tests and questions:
    Expected when the extra matches the hidden undeployed-tests folder, Different otherwise."""
    from convscan.compare import DIFFERENT, EXPECTED, check_content_counts, check_question_types
    F, T = "resource/x-bb-folder", "resource/x-bb-asmt-test-link"
    row = lambda c, pk, parent, title, depth, h, avail="Y": {"course_id": c, "content_pk": pk, "parent_pk": parent,
                                                             "title": title, "depth": depth, "cnthndlr_handle": h,
                                                             "available_ind": avail}
    counts = lambda c, tests: {"course_id": c, "items": 5, "tests": tests, "assignments": 0, "scorm": 0,
                               "forum_links": 0, "lti_items": 0}
    qtype = lambda c, test, n: {"course_id": c, "test_title": test, "question_type_code": 3, "questions": n}
    base = {"S3b": [row("C1", 1, 0, "Unit 1", 1, F)], "S3": [counts("C1", 1)], "S5d": [qtype("C1", "Quiz", 10)]}
    post = {"S3b": [row("U-C1", 11, 10, "Unit 1", 1, F),
                    row("U-C1", 20, 10, "Undeployed Tests", 1, F, "N"),
                    row("U-C1", 21, 20, "Draft A", 2, T), row("U-C1", 22, 20, "Draft B", 2, T)],
            "S3": [counts("U-C1", 3)],
            "S5d": [qtype("U-C1", "Quiz", 10), qtype("U-C1", "Draft A", 4), qtype("U-C1", "Draft B", 6)]}
    p = _pair(base, post)
    check_content_counts(p)
    check_question_types(p)
    assert _status(p, "Tests and assignments")["status"] == EXPECTED
    assert _status(p, "Questions in tests")["status"] == EXPECTED
    post["S3"] = [counts("U-C1", 4)]                     # one test more than the folder explains
    post["S5d"].append(qtype("U-C1", "Other", 1))
    p = _pair(base, post)
    check_content_counts(p)
    check_question_types(p)
    assert _status(p, "Tests and assignments")["status"] == DIFFERENT
    assert _status(p, "Questions in tests")["status"] == DIFFERENT


def test_items_match_across_content_area_conversion_and_entities():
    """A content area (folder) becomes a learning module; titles with HTML entities match their plain
    form; an empty content area that conversion drops is Expected, not missing."""
    from convscan.compare import EXPECTED, check_availability
    F, L, D = "resource/x-bb-folder", "resource/x-bb-lesson", "resource/x-bb-document"
    row = lambda c, pk, parent, title, h: {"course_id": c, "content_pk": pk, "parent_pk": parent, "title": title,
                                           "cnthndlr_handle": h, "available_ind": "Y"}
    base = {"S3b": [row("C1", 1, None, "Course Content", F), row("C1", 2, 1, "Exam Q&amp;A", D),
                    row("C1", 3, None, "Old Area", F), row("C1", 4, 1, "Opérations « boîte »", D),
                    row("C1", 5, 1, "Exam info", "resource/x-bb-toollink")]}
    post = {"S3b": [row("U-C1", 10, None, "ROOT", F), row("U-C1", 11, 10, "Course Content", L),
                    row("U-C1", 12, 11, "Exam Q&A", D), row("U-C1", 13, 11, "Opérations < boîte >", D)]}
    p = _pair(base, post)
    check_availability(p)
    checks = {c["check"]: c for c in p.checks}
    assert "Items not found by title in Ultra" not in checks
    assert checks["Empty folders not carried over"]["status"] == EXPECTED
    assert "Old Area" in checks["Empty folders not carried over"]["note"]


def test_ambiguous_columns_share_one_copy_column_in_the_id_map():
    """Two Original 'Course Home' columns, one in the copy: neither is matched, and the copy's column
    isn't listed again as new in Ultra."""
    from convscan.compare import id_map
    base = {"S1": [{"course_id": "C1", "crs_pk": 1}],
            "S4": [{"course_id": "C1", "col_pk": 11, "title": "Course Home", "calculated_ind": "N"},
                   {"course_id": "C1", "col_pk": 12, "title": "Course Home", "calculated_ind": "N"}]}
    m2 = lambda pk: {"orig_course_id": "C1", "orig_col_pk": pk, "title": "Course Home", "new_col_pk": None,
                     "match_status": "ambiguous", "candidates": "21"}
    post = {"S1": [{"course_id": "U-C1", "crs_pk": 2}],
            "S4": [{"course_id": "U-C1", "col_pk": 21, "title": "Course Home", "calculated_ind": "N"}],
            "M2": [m2(11), m2(12)]}
    rows = id_map("C1", "U-C1", base, post)
    cols = [r for r in rows if r["kind"] == "grade column"]
    assert [r["match_status"] for r in cols] == ["ambiguous", "ambiguous"]
    assert all(r["new_pk1"] == "" for r in cols)


def test_titles_keep_guillemet_text_and_decode_entities():
    from convscan.compare import norm
    assert norm("Opérations « boîte »") == norm("Opérations < boîte >") == "opérations < boîte >"
    assert norm("Quiz «Part 1»") != norm("Quiz «Part 2»")
    assert norm("<u>Exam Q&amp;A</u>") == norm("Exam Q&A") == "exam q&a"


def test_default_column_language_keys_match_their_converted_titles():
    """Conversion renames 'OutcomeDefinition.Total.title' to 'Total', so they must normalize alike, in
    Python and in the M2 SQL."""
    from convscan.compare import norm
    assert norm("OutcomeDefinition.Total.title") == norm("Total") == "total"
    assert norm("OutcomeDefinition.WeightedTotal.title") == norm("Weighted Total") == "weighted total"
    assert norm("My OutcomeDefinition.Total.title") != "total"          # whole titles only
    m2 = dict(kit.statements(kit.load_template(), "select 1", "7777", pairs_sql="select 1"))["M2"]
    assert "when 'OutcomeDefinition.Total.title' then 'Total'" in m2
    assert "when 'OutcomeDefinition.WeightedTotal.title' then 'Weighted Total'" in m2


def test_order_tie_break_uses_grade_center_order():
    """Tied columns pair off in Grade Center order (position), which the copy keeps; creation order (pk)
    only breaks ties between equal positions."""
    m2 = dict(kit.statements(kit.load_template(), "select 1", "7777", pairs_sql="select 1"))["M2"]
    assert "order by v.new_gb_position nulls last, v.new_col_pk" in m2
    assert "order by g.o_position nulls last, g.col_pk" in m2


def test_conversion_log_path_is_predicted_from_the_copy_task():
    """S13 builds the conversion log's Content Collection path from the task pk and the copy's ID."""
    s13 = dict(kit.statements(kit.load_template(), "select 1", "7777"))["S13"]
    assert "'/internal/courses/'" in s13 and "'/report/ReportFile__' || t.pk1 || '_1convert'" in s13
    assert "as conversion_log" in s13 and "_Summary.json' as conversion_log_summary" in s13


def test_language_pack_rule_and_check():
    """A custom course language pack is flagged before conversion; its loss is reported, not fixed."""
    from convscan.compare import DIFFERENT, EXPECTED, SAME, check_language_pack
    from convscan.config import PACKAGE
    doc = rules.load_rules(PACKAGE / "rules" / "default.yaml")
    s1 = lambda c, loc, enf="N", custom=False: {"course_id": c, "locale": loc, "is_locale_enforced": enf,
                                                "locale_custom": custom}
    fired = lambda rows: {f["id"]: f for f in rules.evaluate(doc, {"S1": rows}, "C1", {"S1"}, {})[0]}
    assert "en_GB_custom" in fired([s1("C1", "en_GB_custom", custom=True)])["course_language_pack"]["says"]
    assert "course_language_pack" not in fired([s1("C1", "fr_FR")])      # Blackboard packs are kept
    assert "course_language_pack" not in fired([s1("C1", "")])
    p = _pair({"S1": [s1("C1", "en_GB_custom", "Y", custom=True)]}, {"S1": [s1("U-C1", "", "Y")]})
    check_language_pack(p)
    c = _status(p, "Language pack")
    assert c["status"] == EXPECTED and "en_GB_custom (enforced in the Original)" in c["note"]   # report only
    p = _pair({"S1": [s1("C1", "fr_FR")]}, {"S1": [s1("U-C1", "")]})
    check_language_pack(p)
    assert _status(p, "Language pack")["status"] == DIFFERENT          # a Blackboard pack should survive
    p = _pair({"S1": [s1("C1", "en_US")]}, {"S1": [s1("U-C1", "en_US")]})
    check_language_pack(p)
    assert _status(p, "Language pack")["status"] == SAME
    p = _pair({"S1": [s1("C1", "")]}, {"S1": [s1("U-C1", "")]})
    check_language_pack(p)
    assert not p.checks                                   # no row when neither has one
    p = _pair({"S1": [{"course_id": "C1"}]}, {"S1": [{"course_id": "U-C1"}]})
    check_language_pack(p)
    assert not p.checks                                   # runs saved before S1 read the locale


def test_blogs_journals_wikis_rule_and_check():
    """Ultra has no blogs, journals or wikis: Expected when empty, Needs action with entries, Different
    with a wiki (its pages can't be counted)."""
    from convscan.compare import ACTION, DIFFERENT, EXPECTED, check_blogs_journals_wikis
    from convscan.config import PACKAGE
    doc = rules.load_rules(PACKAGE / "rules" / "default.yaml")
    tool = lambda kind, entries, survives=False: {"course_id": "C1", "kind": kind, "title": "QA", "entries": entries,
                                                  "survives": survives, "label": f'{kind.title()} "QA" (group QA)'}
    found = {f["id"]: f for f in rules.evaluate(doc, {"S11b": [tool("blog", 3), tool("wiki", None)]}, "C1",
                                                {"S11b"}, {})[0]}
    assert 'Blog "QA" (group QA)' in found["blogs_journals_wikis"]["says"]
    assert "3 blog and journal entries" in found["blogs_journals_wikis"]["says"]
    course_journal = tool("journal", 5, survives=True)       # an individual journal survives conversion
    assert "blogs_journals_wikis" not in {f["id"] for f in rules.evaluate(doc, {"S11b": [course_journal]}, "C1",
                                                                           {"S11b"}, {})[0]}

    def status(rows):
        p = _pair({"S11b": rows}, {"S11b": []})
        check_blogs_journals_wikis(p)
        return _status(p, "Blogs, group journals and wikis")["status"]
    assert status([tool("blog", 0), tool("journal", 0)]) == EXPECTED
    assert status([tool("blog", 2)]) == ACTION
    assert status([tool("journal", 0), tool("wiki", None)]) == DIFFERENT
    for rows in ([], [course_journal]):
        p = _pair({"S11b": rows}, {"S11b": []})
        check_blogs_journals_wikis(p)
        assert not p.checks


def test_tracked_columns_limit_the_id_map(tmp_path):
    """tracked_columns marks each column tracked or not, adds tracked columns gone from the Original, and
    counts them; off, nothing changes."""
    from convscan.compare import ID_MAP_COLUMNS
    from convscan.report import apply_tracked, load_tracked
    f = tmp_path / "tracked.csv"
    f.write_text("orig_pk1,orig_course_id,title\n11,C1,Quiz 1\n13,C1,Deleted quiz\n99,C2,Other course\n",
                 encoding="utf-8")
    tracked = load_tracked(f)
    assert set(tracked) == {"11", "13", "99"}
    row = lambda pk, new, status: dict(dict.fromkeys(ID_MAP_COLUMNS, ""), orig_course_id="C1", new_course_id="U-C1",
                                       kind="grade column", table="gradebook_main", orig_pk1=pk, new_pk1=new,
                                       match_status=status)
    idmap = [dict(dict.fromkeys(ID_MAP_COLUMNS, ""), kind="course"), row(11, 21, "matched"), row(12, 22, "matched"),
             row("", 23, "new in Ultra")]
    counts = apply_tracked(idmap, tracked, "C1", "U-C1")
    assert [r["tracked"] for r in idmap[1:4]] == ["Y", "N", "N"]
    gone = idmap[-1]
    assert gone["orig_pk1"] == 13 and gone["match_status"] == "not in the Original" and gone["title"] == "Deleted quiz"
    assert counts == {"tracked": 2, "matched": 1, "other": 1}
    assert apply_tracked([row(11, 21, "matched")], None, "C1", "U-C1") == {}
    bad = tmp_path / "bad.csv"
    bad.write_text("ASSESSMENT_ID\n11\n", encoding="utf-8")
    import pytest
    with pytest.raises(SystemExit):
        load_tracked(bad)


def test_discussion_links_added_in_the_discussions_folder_are_expected():
    """Conversion links each forum the Original didn't link from content, in the hidden INTERACTIVE
    folder: Expected when that explains every extra link, Different otherwise."""
    from convscan.compare import DIFFERENT, EXPECTED, check_content_counts
    L = "resource/x-bb-forumlink"
    row = lambda c, pk, parent, h="resource/x-bb-folder": {"course_id": c, "content_pk": pk, "title": f"Item {pk}",
                                                           "parent_title": parent, "cnthndlr_handle": h,
                                                           "available_ind": "Y", "depth": 1}
    counts = lambda c, links: {"course_id": c, "items": 5, "tests": 0, "assignments": 0, "scorm": 0,
                               "forum_links": links, "lti_items": 0}
    base = {"S3b": [row("C1", 1, "")], "S3": [counts("C1", 0)]}
    post = {"S3b": [row("U-C1", 11, ""), row("U-C1", 12, "INTERACTIVE", L)], "S3": [counts("U-C1", 1)]}
    p = _pair(base, post)
    check_content_counts(p)
    assert _status(p, "Discussion links")["status"] == EXPECTED
    assert "Item 12" in _status(p, "Discussion links")["note"]
    post["S3"] = [counts("U-C1", 2)]                     # one more link than the folder explains
    p = _pair(base, post)
    check_content_counts(p)
    assert _status(p, "Discussion links")["status"] == DIFFERENT


def test_conditions_losing_groups_and_learners_without_students():
    from convscan.compare import ACTION, check_release_conditions
    crit = lambda c, groups, users: {"course_id": c, "item_title": "Unit 2", "crit_type": "ACL", "negate_ind": "N",
                                     "groups_named": groups, "users_named": users}
    p = _pair({"S9": [crit("C1", "Cohort A", "123")]}, {"S9": [crit("U-C1", "", "")]}, students_copied=False)
    check_release_conditions(p)
    assert _status(p, "Conditions carried over exactly")["status"] == ACTION   # the group repair


def test_named_learner_conditions_in_a_copy_without_students():
    from convscan.compare import DIFFERENT, EXPECTED, check_release_conditions
    crit = lambda c, users: {"course_id": c, "item_title": "All Questions", "crit_type": "ACL", "negate_ind": "N",
                             "users_named": users, "users_named_count": 1 if users else 0}
    base, post = {"S9": [crit("C1", "123")]}, {"S9": [crit("U-C1", "")]}
    p = _pair(base, post, students_copied=False)
    check_release_conditions(p)
    assert _status(p, "Conditions carried over exactly")["status"] == EXPECTED
    p = _pair(base, post)                                # copied with learners: a real difference
    check_release_conditions(p)
    assert _status(p, "Conditions carried over exactly")["status"] == DIFFERENT


def test_undeployed_tests_rule_follows_the_bank_setting():
    from convscan.config import PACKAGE
    doc = rules.load_rules(PACKAGE / "rules" / "default.yaml")
    rows = [{"course_id": "C1", "becomes_bank": False, "drawing_tests": 0}] * 3
    fired = lambda data: {f["id"] for f in rules.evaluate(doc, {"S5f": data}, "C1", {"S5f"}, {})[0]}
    assert "undeployed_tests_hidden_folder" in fired(rows)
    assert "undeployed_tests_hidden_folder" not in fired([dict(r, becomes_bank=True) for r in rows])


def test_description_rules_follow_the_setting():
    from convscan.config import PACKAGE
    doc = rules.load_rules(PACKAGE / "rules" / "default.yaml")
    fired = lambda data: {f["id"]: f["severity"] for f in rules.evaluate(doc, {"S3e": data}, "C1", {"S3e"}, {})[0]}
    row = {"course_id": "C1", "label": "Unit 1", "has_formatting": True, "has_links": True}
    on = fired([dict(row, becomes_document=True, loses_content=False, loses_formatting=False)])
    off = fired([dict(row, becomes_document=False, loses_content=True, loses_formatting=True)])
    assert on == {"descriptions_become_documents": 3}
    assert off == {"descriptions_lose_content": 2, "descriptions_lose_formatting": 3}


def test_hidden_items_and_wrapped_items():
    from convscan.config import PACKAGE
    doc = rules.load_rules(PACKAGE / "rules" / "default.yaml")
    data = {"S3b": [{"course_id": "C1", "title": "Staff note", "available_ind": "N"}],
            "S3c": [{"course_id": "C1", "cnthndlr_handle": "resource/x-bb-document", "items": 4}]}
    got = {f["id"]: f for f in rules.evaluate(doc, data, "C1", {"S3b", "S3c"}, {})[0]}
    assert got["hidden_items"]["severity"] == 0 and "Staff note" in got["hidden_items"]["says"]
    assert "documents_wrapped" not in got     # documents become Ultra documents, not wrappers


def test_hidden_column_rules_split_by_item():
    from convscan.config import PACKAGE
    doc = rules.load_rules(PACKAGE / "rules" / "default.yaml")
    col = lambda title, pk, avail, reach: {"course_id": "C1", "title": title, "visible_ind": "N", "content_pk": pk,
                                           "item_available": avail, "item_reachable": reach}
    s4 = [col("Quiz 1", 5, "Y", "Y"), col("Total", "", "", ""), col("Staff test", 6, "N", "N"),
          col("In a hidden folder", 7, "Y", "N")]          # the item is available, its folder isn't
    got = {f["id"]: f for f in rules.evaluate(doc, {"S4": s4}, "C1", {"S4"}, {})[0]}
    assert got["hidden_columns_shown"]["n"] == 1 and "Quiz 1" in got["hidden_columns_shown"]["says"]
    assert got["hidden_columns_no_item"]["n"] == 1 and "Total" in got["hidden_columns_no_item"]["says"]
    # Rows saved by an earlier version, without item_reachable: not checked, and it says why.
    old = [{k: v for k, v in r.items() if k != "item_reachable"} for r in s4]
    findings, not_checked = rules.evaluate(doc, {"S4": old}, "C1", {"S4"}, {})
    assert "hidden_columns_shown" not in {f["id"] for f in findings}
    assert any(n["id"] == "hidden_columns_shown" and "earlier version" in n["reason"] for n in not_checked)


def test_hidden_column_follows_its_item_in_the_copy():
    from convscan.compare import ACTION, EXPECTED, check_hidden_columns
    post = {"M2": [{"orig_course_id": "C1", "orig_col_pk": 1, "new_col_pk": 11, "title": "Quiz 1", "visible_ind": "N"},
                   {"orig_course_id": "C1", "orig_col_pk": 2, "new_col_pk": 12, "title": "Total", "visible_ind": "N"},
                   {"orig_course_id": "C1", "orig_col_pk": 3, "new_col_pk": 13, "title": "Old", "visible_ind": "N"}],
            "S4": [{"course_id": "U-C1", "col_pk": 11, "visible_ind": "N", "content_pk": 50, "item_available": "Y"},
                   {"course_id": "U-C1", "col_pk": 12, "visible_ind": "N", "content_pk": None},
                   {"course_id": "U-C1", "col_pk": 13, "visible_ind": "Y", "content_pk": None}]}
    p = _pair({"S4": []}, post)
    check_hidden_columns(p)
    got = {c["check"]: c for c in p.checks}
    assert got["Hidden columns that learners see with their item"]["status"] == EXPECTED
    assert "Quiz 1" in got["Hidden columns that learners see with their item"]["note"]
    assert got["Hidden columns now visible"]["status"] == ACTION and "Old" in got["Hidden columns now visible"]["note"]


def test_sums_placeholder_in_rule_text():
    doc = {"rules": [{"id": "r", "title": "t", "source": "S3d", "severity": 2,
                      "says": "{n} folder(s) holding {sums[items_below]} item(s)"}]}
    rows = [{"course_id": "C1", "items_below": 12}, {"course_id": "C1", "items_below": 3}]
    findings, _ = rules.evaluate(doc, {"S3d": rows}, "C1", {"S3d"})
    assert findings[0]["says"] == "2 folder(s) holding 15 item(s)"


def test_extra_text_follows_its_config_setting():
    doc = {"rules": [{"id": "r", "title": "t", "source": "S3d", "severity": 2, "says": "Base.",
                      "extra": {"config": "nesting_what_if", "says": "What if.", "decision": True}}]}
    data = {"S3d": [{"course_id": "C1"}]}
    on, _ = rules.evaluate(doc, data, "C1", {"S3d"}, {"nesting_what_if": True})
    off, _ = rules.evaluate(doc, data, "C1", {"S3d"}, {"nesting_what_if": False})
    assert on[0]["says"] == "Base. What if." and on[0]["decision"]
    assert off[0]["says"] == "Base." and not off[0]["decision"]


def test_dropped_link_types_named():
    from convscan.compare import check_content_types
    base = {"S3c": [{"course_id": "C1", "cnthndlr_handle": "resource/x-bb-toollink", "items": 2}]}
    p = _pair(base, {"S3c": []}, labels={"resource/x-bb-toollink": "Tool link"})
    check_content_types(p)
    assert "Known loss: conversion drops tool links" in p.checks[0]["note"]


def test_nesting_setting_row_means_four_levels():
    # Turning on the additional nesting level writes the registry row; its value (3 on both sites
    # checked, 2026-12-01) isn't the level count. No row = the default 3.
    from convscan.report import site_settings
    key = "course.structure.max_level_of_nesting"
    def shown(rows):
        return {s["label"]: s["value"] for s in site_settings({"S14": rows})}["Levels of nested content "
                                                                             "(3 by default, 4 with the additional level)"]
    other = {"registry_key": "release_number", "registry_value": "4001.7"}
    assert shown([other]) == "3 (default)"
    assert shown([other, {"registry_key": key, "registry_value": "3"}]) == "4 (additional level on)"
    assert "case when count(*) > 0 then 4 else 3 end as max_level" in kit.TEMPLATE.read_text(encoding="utf-8")


def test_scorm_registrations_matched_in_both_id_forms():
    # The Original writes '_<content>_1-_<user>_1'; bulk copy and convert writes '_<content>_1-<user>' for most.
    # One equality on the number read out of either form, so the join can be hashed (an IN list can't).
    stmts = dict(kit.statements(kit.load_template(), "select 1", "-7777"))
    extract = "substring(split_part(r.api_registration_id, '-', 2) from '^_?([0-9]+)')::bigint"
    assert f"{extract} = cu.users_pk1" in stmts["S10"]
    assert f"{extract} as users_pk1" in stmts["S2b"]
    assert "reg.users_pk1 = m.users_pk1" in stmts["S2b"]
    for label in ("S10", "S2b"):
        assert "users_pk1::text)" not in stmts[label]


def test_student_preview_enrollments_left_out():
    # Exiting Student Preview deletes the preview enrollment, which read as a learner lost in Remediation.
    stmts = dict(kit.statements(kit.load_template(), "select 1", "-7777"))
    for label in ("S2", "S2b", "S4", "S7", "S8b", "S10", "S12"):
        assert "pv.batch_uid = 'BB_STUDENT_PREVIEW'" in stmts[label], label
    assert all("{NO_PREVIEW}" not in sql for _, sql in stmts.items())


def test_block_draws_count_deployed_tests_only():
    # An undeployed test is never taken; conversion can drop one made only of random blocks.
    sql = dict(kit.statements(kit.load_template(), "select 1", "-7777"))["S5e"]
    # An exists per test, not a join to a distinct list of every deployed test on the site (0.11.0).
    assert "where exists (select 1 from course_assessment ca where ca.qti_asi_data_pk1 = a.asmt_pk)" in sql
    assert "select distinct ca.qti_asi_data_pk1" not in sql


def test_nesting_what_if_not_shown_at_four_levels():
    doc = {"rules": [{"id": "r", "title": "t", "source": "S3d", "severity": 2, "says": "Base.",
                      "extra": {"config": "nesting_what_if", "says": "What if.", "where": {"max_level__lt": 4}}}]}
    three, _ = rules.evaluate(doc, {"S3d": [{"course_id": "C1", "max_level": 3}]}, "C1", {"S3d"}, {})
    four, _ = rules.evaluate(doc, {"S3d": [{"course_id": "C1", "max_level": 4}]}, "C1", {"S3d"}, {})
    assert three[0]["says"] == "Base. What if." and four[0]["says"] == "Base."


def test_expected_settings_flag_differences():
    from convscan.report import site_settings
    data = {"S14": [{"registry_key": "release_number", "registry_value": "4001.4"},
                    {"registry_key": "ultraui.converting.undeployed.tests.to.question.banks", "registry_value": "true"}]}
    s = {x["key"]: x for x in site_settings(data, {"course.structure.max_level_of_nesting": "4",
                                                   "ultraui.converting.undeployed.tests.to.question.banks": "Yes"})}
    assert not s["course.structure.max_level_of_nesting"]["ok"]          # no row: still 3
    assert s["ultraui.converting.undeployed.tests.to.question.banks"]["ok"]
    assert s["release_number"]["agreed"] is None and s["release_number"]["ok"]
    import pytest
    with pytest.raises(SystemExit):
        site_settings(data, {"no.such.key": "Yes"})


def test_remediation_item_changes_by_id():
    from convscan.remediation import item_changes
    r = lambda pk, parent, title, pos, a="Y", path=None: {
        "content_pk": pk, "parent_pk": parent, "title": title, "position": pos, "available_ind": a,
        "cnthndlr_handle": "resource/x-bb-document", "path": path or f"ROOT / F{parent} / {title}"}
    before = [r(1, 0, "Folder", 0, path="ROOT / Folder"), r(2, 1, "A", 0), r(3, 1, "B", 1), r(4, 1, "Note", 2),
              r(5, 0, "Other", 1, path="ROOT / Other")]
    after = [r(1, 0, "Folder", 0, path="ROOT / Folder"), r(3, 1, "B", 0), r(2, 1, "A", 1),
             r(5, 0, "Other", 1, path="ROOT / Other"), r(6, 5, "Textbook", 0, a="N")]
    after[1]["parent_pk"] = 1
    moved = r(2, 5, "A2", 0, a="N", path="ROOT / Other / A2")   # moved, renamed and hidden at once
    ch = {(c["change"], c["content_pk"]): c for c in item_changes("X", before, after[:2] + [moved] + after[3:])}
    assert ("deleted", 4) in ch and ("added", 6) in ch
    assert ch[("moved", 2)]["before"] == "F1" and ch[("moved", 2)]["after"] == "Other"
    assert ch[("renamed", 2)]["after"] == "A2" and ("hidden", 2) in ch
    # Order within a folder: B now before A.
    ch2 = {(c["change"], c["content_pk"]): c for c in item_changes("X", before, after)}
    assert ch2[("reordered", 1)]["before"] == "A; B" and ch2[("reordered", 1)]["after"] == "B; A"


def test_remediation_records_and_transitions():
    from convscan.remediation import FIXED, NO_CHANGE, STILL_OPEN, CHANGED, records_unchanged, transitions
    b = [{"users_pk1": 1, "col_pk": 9, "attempts": 2}, {"users_pk1": 2, "col_pk": 9, "attempts": 1}]
    a = [{"users_pk1": 1, "col_pk": 9, "attempts": 2}, {"users_pk1": 2, "col_pk": 9, "attempts": 0}]
    res = records_unchanged(b, a, ("users_pk1", "col_pk"), ("attempts",))
    assert (res["same"], res["changed"], res["gone"]) == (1, 1, 0)
    c = lambda check, status, ultra=1: {"area": "A", "check": check, "status": status, "ultra": ultra}
    t = {x["check"]: x["transition"] for x in transitions(
        [c("fix", "action"), c("open", "different"), c("same", "same"), c("worse", "same")],
        [c("fix", "same"), c("open", "different"), c("same", "same"), c("worse", "different", 2)])}
    assert t == {"fix": FIXED, "open": STILL_OPEN, "same": NO_CHANGE, "worse": CHANGED}


def test_conditions_added_counted_per_item_title():
    # Three folders share a title, one per case; a case's rule copied onto another folder is one more.
    from convscan.compare import DIFFERENT, SAME, check_conditions_added
    c = lambda cid, rule, lo, hi: {"course_id": cid, "item_title": "Part 1", "parent_title": "Materials",
                                   "rule_title": rule, "crit_type": "GRADE_RANGE_PERCENT", "negate_ind": "N",
                                   "min_score": lo, "max_score": hi, "gate_column_title": "Case Assignment"}
    orig = [c("C1", "Case A", 39, 100), c("C1", "Case B", 1, 38)]
    p = _pair({"S9": orig}, {"S9": [c("U-C1", "Case A", 39, 100), c("U-C1", "Case B", 1, 38)]})
    check_conditions_added(p)
    assert _status(p, "Conditions added in Ultra")["status"] == SAME
    p = _pair({"S9": orig}, {"S9": [c("U-C1", "Case A", 39, 100), c("U-C1", "Case B", 1, 38),
                                    c("U-C1", "Case B", 1, 38)]})
    check_conditions_added(p)
    k = _status(p, "Conditions added in Ultra")
    assert k["status"] == DIFFERENT and k["ultra"] == 1 and "Part 1 (in Materials)" in k["note"]
    # A condition that only lost its group is the group repair's job, not an added condition.
    g = dict(c("C1", "Extra time", "", ""), crit_type="ACL", gate_column_title="", groups_named="Extra time")
    p = _pair({"S9": [g]}, {"S9": [dict(g, course_id="U-C1", groups_named="")]})
    check_conditions_added(p)
    assert _status(p, "Conditions added in Ultra")["status"] == SAME


def test_remediation_condition_changes_by_item_id():
    from convscan.remediation import condition_changes
    c = lambda pk, title, rule: {"content_pk": pk, "item_title": title, "rule_title": rule,
                                 "crit_type": "GRADE_COMPLETED", "gate_column_title": "Part 1"}
    before = [c(1, "Folder", "Case A"), c(2, "Folder", "Case B")]
    after = [c(1, "Folder", "Case A"), c(1, "Folder", "Case B"), c(2, "Folder renamed", "Case B")]
    ch = condition_changes("X", before, after)
    assert [(r["change"], r["content_pk"]) for r in ch] == [("added", 1)]   # a rename keeps conditions
    assert ch[0]["after"].startswith("Case B: GRADE_COMPLETED on Part 1")


def test_remediation_ids_kept():
    from convscan.remediation import ids_kept
    idmap = [{"kind": "grade column", "new_pk1": 9, "new_course_contents_pk1": 5},
             {"kind": "grade column", "new_pk1": 8, "new_course_contents_pk1": ""},
             {"kind": "grade column", "new_pk1": 7, "new_course_contents_pk1": 4},
             {"kind": "course", "new_pk1": 1}]
    prev = {"S3b": [{"course_id": "N", "content_pk": 5}, {"course_id": "N", "content_pk": 4}]}
    now = {"S4": [{"course_id": "N", "col_pk": 9}, {"course_id": "N", "col_pk": 7}],
           "S3b": [{"course_id": "N", "content_pk": 5}]}
    assert [r["after_remediation"] for r in ids_kept(idmap, prev, now, "N")] == ["kept", "column gone", "item gone", ""]
    # An item the copy as converted didn't have (not read, or never there) isn't "gone".
    assert ids_kept(idmap[2:3], {"S3b": []}, now, "N")[0]["after_remediation"] == "kept"


def test_scorm_records_lost_in_remediation_are_flagged_and_logged():
    # Lost in conversion: Expected. Lost during Remediation: Different, to investigate; logged, no fix.
    from convscan import remediation
    key, fields = ("users_pk1", "content_pk", "attempt_no"), remediation.S10_FIELDS
    rec = lambda u, md5: {"users_pk1": u, "content_pk": 5, "scorm_title": "Chapter 1", "attempt_no": 1,
                          "completed_dt_utc": "", "suspended": "", "runtime_md5": md5, "blob_md5": ""}
    scorm = remediation.records_unchanged([rec(1, "a"), rec(2, "b"), rec(3, "c")], [rec(1, "a"), rec(2, "x")],
                                          key, fields)
    check = remediation.scorm_lost_check(scorm)
    assert check["status"] == remediation.DIFFERENT and "1 gone and 1 changed" in check["note"]
    assert "no fix" in check["note"] and "remediation_scorm_log.csv" in check["note"]
    log = remediation.scorm_log("N", scorm)
    assert sorted((r["users_pk1"], r["change"]) for r in log) == [(2, "changed"), (3, "gone")]
    assert set(log[0]) == set(remediation.SCORM_LOG_COLUMNS)
    kept = remediation.records_unchanged([rec(1, "a")], [rec(1, "a")], key, fields)
    assert remediation.scorm_lost_check(kept)["status"] == remediation.SAME and not remediation.scorm_log("N", kept)
    assert check["before_status"] == remediation.SAME and check["before_ultra"] == 3   # not shown as "new"


# --- 0.11.0 review fixes -------------------------------------------------------------------

def _s7(cid, user, col, **kw):
    row = {"course_id": cid, "users_pk1": user, "col_pk": col, "score_provider_handle": "resource/x-bb-assessment",
           "attempts": 1, "submitted": 1, "open": 0, "needs_grading": 0, "highest_attempt_score": 5,
           "manual_score": None, "exempt_ind": "N"}
    row.update(kw)
    return row


def test_work_graded_after_the_prescan_isnt_lost():
    from convscan.compare import ACTION, EXPECTED, check_work_in_progress
    base = {"S7": [_s7("C1", 1, 10, needs_grading=12)]}
    copy = [_s7("U-C1", 1, 20, needs_grading=7)]
    p = _pair(base, {"S7": copy, "S7_now": [_s7("C1", 1, 10, needs_grading=7)]})
    check_work_in_progress(p)
    assert _status(p, "Submissions waiting for grading")["status"] == EXPECTED
    p = _pair(base, {"S7": copy})                                    # --no-reread: can't tell
    check_work_in_progress(p)
    assert _status(p, "Submissions waiting for grading")["status"] == ACTION
    p = _pair(base, {"S7": copy, "S7_now": [_s7("C1", 1, 10, needs_grading=12)]})
    check_work_in_progress(p)
    assert _status(p, "Submissions waiting for grading")["status"] == ACTION


def test_learner_who_left_the_original_isnt_lost_progress():
    from convscan.compare import ACTION, EXPECTED, check_learner_records
    m2 = {"orig_course_id": "C1", "orig_col_pk": 10, "new_col_pk": 20, "match_status": "matched"}
    base = {"S7": [_s7("C1", 1, 10), _s7("C1", 2, 10)]}
    post = {"S7": [_s7("U-C1", 1, 20)], "S7_now": [_s7("C1", 1, 10)], "M2": [m2]}
    p = _pair(base, post)
    check_learner_records(p)
    c = _status(p, "Grade and attempt records matching")
    assert c["status"] == EXPECTED and "no longer enrolled" in c["note"] and c["ultra"] == 1
    post["S7_now"] = [_s7("C1", 1, 10), _s7("C1", 2, 10)]              # still in the Original: lost
    p = _pair(base, post)
    check_learner_records(p)
    assert _status(p, "Grade and attempt records matching")["status"] == ACTION


def test_student_preview_rows_dropped_from_older_runs():
    from convscan import compare
    old = {"S7": [_s7("C1", 1, 10), _s7("C1", 99, 10)], "S10": [{"course_id": "C1", "users_pk1": 99}],
           "S2": [{"course_id": "C1", "students": 2}]}
    new = {"S2c": [{"users_pk1": 99}], "S7_now": [_s7("C1", 99, 10)]}
    preview = compare.preview_users(new, old)
    assert preview == {"99"}
    kept = compare.drop_preview(old, preview)
    assert [r["users_pk1"] for r in kept["S7"]] == [1] and kept["S10"] == [] and kept["S2"] == old["S2"]
    assert compare.drop_preview(new, preview)["S7_now"] == [] and old["S7"][1]["users_pk1"] == 99   # copies


def test_query_changes_between_versions():
    assert kit.query_changes("0.10.1", "0.10.1") == []
    notes = kit.query_changes("0.10.0", "0.11.0")
    assert len(notes) == 2 and notes[0].startswith("0.10.1:") and kit.query_changes("0.11.0", "0.10.0") == notes
    assert len(kit.query_changes(None, "0.11.0")) == len(kit.QUERY_CHANGES)    # a run that recorded none
    from convscan.report import version_notes
    assert version_notes({"convscan": "0.11.0"}, {"convscan": "0.11.0", "name": "b"}, None) == []
    v = version_notes({"convscan": "0.11.0"}, {"convscan": "0.10.0", "name": "b"}, {"convscan": "0.9.0", "name": "a"})
    assert [x["kind"] for x in v] == ["baseline", "as converted (--after)"] and len(v[1]["changes"]) == 4


def test_after_run_must_cover_the_copies(tmp_path):
    import pytest
    from convscan.cli import _check_after
    run = {"pairs": [["DEMO101", "TEST-DEMO101"]], "baseline": str(tmp_path)}
    _check_after(run, tmp_path, [("DEMO101", "TEST-DEMO101")], tmp_path)
    with pytest.raises(SystemExit, match="didn't scan 1 of these copies"):
        _check_after(run, tmp_path, [("DEMO101", "ULTRA-DEMO101")], tmp_path)


def test_moved_item_condition_isnt_added():
    from convscan.compare import SAME, check_conditions_added
    cond = lambda cid, parent: {"course_id": cid, "item_title": "Folder A", "parent_title": parent,
                                "rule_title": "R1", "crit_type": "GRADE_RANGE", "gate_column_title": "Quiz"}
    p = _pair({"S9": [cond("C1", "Deep folder")]}, {"S9": [cond("U-C1", "Module 1")]})
    check_conditions_added(p)
    assert _status(p, "Conditions added in Ultra")["status"] == SAME
    # A rule copied onto a second same-named item, while the first keeps its own, still counts as added.
    p = _pair({"S9": [cond("C1", "Case A")]}, {"S9": [cond("U-C1", "Case A"), cond("U-C1", "Case B")]})
    check_conditions_added(p)
    assert _status(p, "Conditions added in Ultra")["ultra"] == 1


def test_columns_made_in_remediation_are_in_the_id_map():
    from convscan.remediation import ids_kept
    idmap = [{"orig_course_id": "O", "new_course_id": "N", "kind": "grade column", "orig_pk1": 1, "new_pk1": 9,
              "title": "Unit 1", "orig_course_contents_pk1": 3, "new_course_contents_pk1": ""},
             {"orig_course_id": "O", "new_course_id": "N", "kind": "grade column", "orig_pk1": 2, "new_pk1": 8,
              "title": "Unit 2", "orig_course_contents_pk1": 4, "new_course_contents_pk1": ""}]
    prev = {"S4": [{"course_id": "N", "col_pk": 9}, {"course_id": "N", "col_pk": 8}], "S3b": []}
    now = {"S4": [{"course_id": "N", "col_pk": 9, "title": "Unit 1"}, {"course_id": "N", "col_pk": 30, "title": "Unit 2"},
                  {"course_id": "N", "col_pk": 31, "title": "Bonus"}], "S3b": []}
    out = ids_kept(idmap, prev, now, "N")
    added = {r["new_pk1"]: r for r in out if r["after_remediation"] == "added"}
    assert added[30]["orig_pk1"] == 2 and "replaces 8" in added[30]["match_status"]
    assert added[31]["orig_pk1"] == "" and added[31]["match_status"] == "added in Remediation"


def test_expected_settings_yes_no_and_names_checked_at_load(tmp_path):
    import pytest
    from convscan.report import site_settings
    key = "ultraui.converting.undeployed.tests.to.question.banks"
    cfg_file = tmp_path / "c.yaml"
    cfg_file.write_text(f"expected_settings:\n  {key}: Yes\n  course.structure.max_level_of_nesting: 4\n",
                        encoding="utf-8")
    cfg = config.load(str(cfg_file))
    assert cfg["expected_settings"] == {key: "Yes", "course.structure.max_level_of_nesting": "4"}
    data = {"S14": [{"registry_key": key, "registry_value": "true"},
                    {"registry_key": "course.structure.max_level_of_nesting", "registry_value": None}]}
    shown = {s["key"]: s for s in site_settings(data, {key: True, "course.structure.max_level_of_nesting": 4})}
    assert shown[key]["ok"] and shown["course.structure.max_level_of_nesting"]["value"].startswith("4")
    assert shown["course.structure.max_level_of_nesting"]["ok"]       # an empty row still means 4 levels
    cfg_file.write_text("expected_settings:\n  no.such.key: Yes\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="unknown setting"):
        config.load(str(cfg_file))


def test_copy_still_running_isnt_needs_action():
    from convscan.compare import NOT_CHECKED, check_copy_task
    task = {"course_id": "U-C1", "task_type": "BulkCopyAndConvertOperation", "status": "R", "status_label": "running",
            "start_date": "2026-12-02T09:53:05"}
    p = _pair({}, {"S13": [task]})
    check_copy_task(p)
    c = _status(p, "Copy and convert task")
    assert c["status"] == NOT_CHECKED and "still being made" in c["note"]


def test_preview_filter_in_group_members_and_exceptions():
    stmts = dict(kit.statements(kit.load_template(), "select 1", "-7777"))
    for label in ("S8", "S12b"):
        assert "pv.batch_uid = 'BB_STUDENT_PREVIEW'" in stmts[label], label
    assert "BB_STUDENT_PREVIEW" in stmts["S2c"] and "{SCOPE}" not in stmts["S2c"]
