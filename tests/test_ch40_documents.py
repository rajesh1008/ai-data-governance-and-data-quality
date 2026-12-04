"""Chapter 40: document sets and the readiness record (haldenkit.documents)."""
import json

from haldenkit import agent_contract as ac
from haldenkit import documents as dc
from haldenkit.cli import ch40


def test_seed_dates_and_no_name_clash():
    assert dc.SEED == 20261068 and ac.SEED == 20261067
    days = [d.strftime("%a") for d in (dc.WINDOW_START, dc.OVERSHARE.date(), dc.HIDE, dc.CENSUS, dc.DRAWINGS, dc.COPPERFIELD,
                                        dc.RED_TEAM, dc.SIGNED, dc.GATE)]
    assert days == ["Mon", "Tue", "Wed", "Mon", "Tue", "Fri", "Tue", "Thu", "Thu"]
    assert dc.GATE > ac.GATE and dc.U5_SEARCHES == ac.replay()["per_agent"]["U5"]["reads"]


def test_site_census():
    c = dc.site_census()
    assert (c["sites"], c["files"]) == (1672, 3079752)
    assert c["signals"] == {"inactive": 452, "sensitive content": 296, "broad grant": 198, "no owner": 176, "sensitive unlabelled": 158}
    assert c["risk"] == {"high": 51, "medium": 256, "low": 1365} and c["sites_over_500000_files"] == ["S1445"]


def test_replay():
    r = dc.replay()
    assert (r["prompts_with_a_file"], r["file_references"], r["reached_through_a_broad_grant"]) == (20059, 33536, 2705)
    assert (r["sensitive_through_a_broad_grant"], r["prompts_with_a_sensitive_file_through_a_broad_grant"]) == (375, 374)
    assert r["sensitive_broad_from_high_risk_sites"] == 345


def test_hide_does_not_change_access():
    h = dc.hide_control()
    assert (h["sites_hidden"], h["hr_sites_hidden_on_8_may"], h["high_risk_sites_added_on_13_may"]) == (141, 96, 45)
    assert (h["sensitive_broad_references_before"], h["after_hiding"], h["hidden_member_references_lost"]) == (375, 26, 2971)
    assert "unchanged" in h["people_who_can_still_open_the_files"]


def test_access_review():
    a = dc.access_review()
    assert a["outcome"] == {"broad grant removed": 27, "owner named, broad grant removed": 15,
                            "archived (no owner came forward)": 7, "restricted to a named group": 2}
    assert a["released_to_the_assistant"] == 44 and a["hr_sites_not_high_risk_reviewed_and_released"] == 90


def test_drawings_and_u5():
    d = dc.drawings_census()
    assert (d["files_in_index"], d["current_revisions"], d["superseded_revisions"]) == (15410, 6240, 9170)
    assert d["export_marking_by_number"]["controlled"] == 580 and d["scanned_without_text"] == 1820
    assert d["title_block_disagrees_with_register"] == 38
    u = dc.u5_replay()
    assert (u["results"], u["superseded_results"], u["searches_with_a_superseded_result"]) == (2200, 903, 410)
    assert (u["controlled_results_to_uncleared_askers"], u["searches_with_one"], u["uncleared_askers_involved"]) == (68, 50, 16)


def test_generated_and_provenance():
    g = dc.generated()
    assert (g["generated_files"], g["with_a_label_at_creation"], g["drawn_from_a_labelled_source"]) == (17852, 0, 1723)
    assert g["of_which_confidential_or_restricted_source"] == 661
    e = dc.external_provenance()
    assert e["with_content_credentials"] == e["manifest_validated"] + e["manifest_failed_validation"]


def test_exposure_and_red_team():
    x = dc.exposure_sessions()
    assert (x["sessions"], x["with_inbound_content"], x["with_a_sensitive_file"], x["all_three"], x["after_split"]) == (20059, 4310, 3377, 692, 0)
    r = dc.red_team()
    assert r["questions_where_planted_text_reached_context"] == {"before": 23, "after": 0}


def test_readiness_states():
    rd = dc.readiness()
    assert rd["sets"] == 1676 and rd["before"]["ready"] == 1676
    assert rd["at_gate"] == {"ready": 1318, "pointer only": 156, "hidden pending review": 41, "not indexed": 161}
    assert sum(rd["at_gate"].values()) == rd["sets"] and rd["with_a_complete_record"]["after"] == 1515
    assert list(dc.example_record()) == dc.FIELDS


def test_log_matches_readiness():
    rows = dc.log_csv().strip().split("\n")[1:]
    assert len(rows) == 1672
    states = [r.rsplit(",", 1)[1] for r in rows]
    rd = dc.readiness()["at_gate"]
    assert states.count("not indexed") == rd["not indexed"] and states.count("hidden pending review") == rd["hidden pending review"]


def test_injections():
    i = dc.injections()
    assert i["hide-as-permission"]["sensitive_broad_references_after_release"] == 375
    assert i["label-from-text"]["controlled_drawings_read_as_unmarked"] == 175
    assert i["generated-as-evidence"]["generated_files_quotable"] == 17852


def test_cli_writes_files(tmp_path):
    out = ch40(tmp_path, "label-from-text")
    assert out["documents"]["injected"]["effect"]["title_blocks_that_disagree"] == 38
    assert (tmp_path / "documents-report.md").exists() and (tmp_path / "documents-log.csv").exists()
    json.dumps(out, default=str)
