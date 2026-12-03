from clashbot.planner import Upgrade, plan


def U(name, res, cost, hours, prio):
    return Upgrade(name, 1, res, cost, hours, prio)


def test_respects_free_builders():
    ups = [U("a", "gold", 10, 1, 5), U("b", "gold", 10, 1, 4), U("c", "gold", 10, 1, 3)]
    assert [u.building for u in plan(ups, {"gold": 100}, 2)] == ["a", "b"]


def test_respects_budget_per_resource():
    ups = [U("lab", "elixir", 500, 10, 10), U("mine", "gold", 50, 1, 1)]
    out = plan(ups, {"gold": 100, "elixir": 100}, 2)
    assert [u.building for u in out] == ["mine"]


def test_one_upgrade_per_building():
    ups = [U("x", "gold", 10, 1, 5), U("x", "gold", 10, 1, 4)]
    assert len(plan(ups, {"gold": 100}, 5)) == 1


def test_prefers_priority_per_hour():
    ups = [U("slow", "gold", 10, 100, 10), U("fast", "gold", 10, 1, 2)]
    assert plan(ups, {"gold": 10}, 1)[0].building == "fast"
