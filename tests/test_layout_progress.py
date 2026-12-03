from clashbot.layout import BaseLayout
from clashbot.planner import Upgrade
from clashbot.progress import Progress


def test_layout_offsets_follow_anchor():
    lay = BaseLayout("anchor_townhall")
    lay.add("gold_mine_1", 600, 450, anchor_x=500, anchor_y=400)
    assert lay.buildings["gold_mine_1"] == (100, 50)
    # camera panned: anchor now at (520, 390)
    assert lay.locate(520, 390)["gold_mine_1"] == (620, 440)


def test_layout_roundtrip(tmp_path):
    p = tmp_path / "layout.yaml"
    lay = BaseLayout("anchor_townhall", {"lab": (-30, 12)})
    lay.save(p)
    assert BaseLayout.load(p) == lay
    assert BaseLayout.load(tmp_path / "missing.yaml") is None


def U(b, lvl, hours=1.0):
    return Upgrade(b, lvl, "gold", 10, hours, 1)


def test_candidates_pick_next_level_and_skip_running(tmp_path):
    pr = Progress(tmp_path / "p.json")
    pr.levels = {"mine": 2}
    pr.running = {"lab": {"to_level": 5, "finish": 1000.0}}
    ups = [U("mine", 2), U("mine", 4), U("mine", 3), U("lab", 6), U("camp", 1)]
    got = {u.building: u.to_level for u in pr.candidates(ups, now=500.0)}
    assert got == {"mine": 3, "camp": 1}


def test_finished_upgrades_become_levels_and_persist(tmp_path):
    path = tmp_path / "p.json"
    pr = Progress(path)
    pr.start(U("lab", 5, hours=1.0), now=0.0)
    assert pr.busy_count(now=100.0) == 1
    assert pr.busy_count(now=3600.0) == 0
    assert pr.levels == {"lab": 5}
    pr.save()
    again = Progress(path)
    assert again.levels == {"lab": 5} and again.running == {}
