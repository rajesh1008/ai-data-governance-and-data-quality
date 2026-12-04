from haldenkit import claims as cl
from haldenkit import diagnostic as d


def test_forty_questions_eight_per_family_none_names_a_technology():
    assert len(d.QUESTIONS) == 40 and len(set(d.QIDS)) == 40
    assert {f: len(v) for f, v in d.bank_by_family().items()} == {f: 8 for f in d.FAMILIES}
    assert [q.qid for q in d.QUESTIONS if d.names_a_technology(q.text)] == []


def test_bank_order_is_clean_and_prerequisites_exist():
    assert d.order_problems(list(d.QIDS)) == []
    for q in d.QUESTIONS:
        assert all(p in d.Q for p in q.after)
        assert all(d.QIDS.index(p) < d.QIDS.index(q.qid) for p in q.after)


def test_money_waits_for_the_consequence_of_error():
    for q in d.QUESTIONS:
        if q.family == "money":
            assert "X2" in q.after
    probs = d.order_problems(["W1", "X1", "M1"])
    assert any("M1 asked before X2 (money before the consequence of error)" in p for p in probs)


def test_tool_first_plan_is_flagged():
    probs = d.order_problems(d.inject_tool_first())
    assert probs[0].startswith("position 1") and "technology or solution question" in probs[0]
    assert sum("money before the consequence of error" in p for p in probs) == 2


def test_states_from_notes():
    n = lambda who, kind, ans: d.Note(1, "W1", who, kind, ans)
    assert d.question_state([]) == "unanswered"
    assert d.question_state([n("Walt Brubaker", "said", None)]) == "unanswered"
    assert d.question_state([n("Walt Brubaker", "said", "a")]) == "said only"
    assert d.question_state([n("Walt Brubaker", "said", "a"), n("Teresa Lund", "record", "a")]) == "evidenced"
    assert d.question_state([n("Walt Brubaker", "said", "a"), n("Teresa Lund", "observed", "b")]) == "contradicted"


def test_every_arc_answers_all_forty_once_per_question():
    for a in d.ARCS:
        rep = d.report(a)
        assert sum(rep["totals"].values()) == 40
        assert set(rep["states"]) == set(d.QIDS)


def test_arc_totals():
    t = {a: d.report(a)["totals"] for a in d.ARCS}
    assert t[1] == {"evidenced": 28, "said only": 8, "contradicted": 2, "unanswered": 2}
    assert t[2] == {"evidenced": 18, "said only": 12, "contradicted": 4, "unanswered": 6}
    assert t[3] == {"evidenced": 18, "said only": 13, "contradicted": 3, "unanswered": 6}
    assert t[4] == {"evidenced": 11, "said only": 13, "contradicted": 4, "unanswered": 12}


def test_contradictions_are_recorded_not_resolved():
    r = d.run_chapter()["contradictions_all"]
    assert r["total"] == 13 and r["said_versus_did"] == 10 and r["said_versus_said"] == 3
    for a in d.ARCS:
        for c in d.report(a)["contradictions"]:
            assert c["status"] == "recorded, not resolved" and len(c["parties"]) >= 2


def test_only_arc_one_is_ready_for_intent():
    ready = {a: d.report(a)["readiness"]["ready"] for a in d.ARCS}
    assert ready == {1: True, 2: False, 3: False, 4: False}
    r4 = d.report(4)["readiness"]["reasons"]
    assert any("Ingrid Solberg's rule" in x for x in r4) and any("not" in x or "no owner" in x for x in r4)


def test_signatures_need_a_person_who_owns_the_decision():
    assert d.report(1)["signatures"]["fair_to_the_decision"] == "Walt Brubaker"
    assert d.report(2)["signatures"]["fair_to_the_decision"] is None
    assert "not a person" in d.report(4)["signatures"]["why_unsigned"]
    assert d.report(4)["first_reader"] == "Ingrid Solberg"


def test_owner_contradiction_injection_and_refusal():
    notes = d.inject_owner_contradiction(d.notes_for(2))
    rep = d.report(2, notes)
    assert rep["states"]["D2"] == "contradicted" and rep["totals"]["contradicted"] == 5
    r = d.resolve_by_assumption(rep, "D2", "Teresa Lund owns the ship-line record")
    assert r["accepted"] is False and r["state_after"] == "contradicted"
    _, refused = d.resolve(notes, "D2", "Elena Vasquez", "registry", "Teresa Lund", owner=None)
    assert refused["accepted"] is False
    fixed, ok = d.resolve(notes, "D2", "Walt Brubaker", "registry change 2027-02-01", "Teresa Lund", owner="Walt Brubaker")
    assert ok["accepted"] and d.report(2, fixed)["states"]["D2"] == "evidenced"


def test_seven_roles_in_arc_two():
    assert d.run_chapter()["arc2_seven_roles"] == sorted(d.SEVEN_ROLES)


def test_copilot_reading_is_a_record_and_moves_nothing():
    r = d.copilot_reading()
    assert (r["sampled"], r["scorable"], r["matched"], r["unscorable"]) == (120, 23, 14, 97)
    assert r["matched_share_of_scorable"] == 0.6087 and r["wilson_95"] == [0.4079, 0.7784]
    led, m = d.ledger_after_reading()
    assert not m.accepted and led["LW-COP85"].status == "Claimed"
    assert cl.status_counts(led) == cl.status_counts(cl.ledger_at("2026-12-31"))


def test_calendar_and_copperfield():
    cal = d.calendar()
    assert len(cal) == 20 and cal[0]["date"] == "2027-01-04" and cal[-1]["date"] == "2027-01-29"
    cp = d.copperfield()
    assert cp["contradictions"] == [("W4", "said versus record")] and sum(cp["totals"].values()) == 40


def test_bank_markdown_lists_every_question(tmp_path):
    from haldenkit.cli import ch08
    out = ch08(tmp_path)
    md = (tmp_path / "diagnostic-question-bank.md").read_text()
    assert all(f"| {q} |" in md for q in d.QIDS)
    assert out["diagnostic"]["scoreboard"]["moved_this_chapter"] == "none"


def test_bank_profile():
    prof = d.bank_profile()
    assert prof["unanswered_in_every_arc"] == ["C4"]
    assert prof["said_only_in_every_arc"] == ["X5", "M5"]
    assert set(prof["evidenced_in_every_arc"]) == {"W5", "W6", "W8", "D2", "X7", "C5", "C8", "M4"}
    assert prof["unanswered_in_three_or_more"] == ["X4", "C4", "M1"]
