"""The coordinator's own rules through solve(). No database.
Expected values are worked out by hand."""

from app.solver import solve
from app.solver.cpsat import rule_violations
from app.solver.whatif import find_fixes

from tests.builders import course, inst, make_slots, problem, room, rule


def where(result):
    """{course_id: [slot_id of each placed class]}"""
    out = {}
    for p in result.placements:
        out.setdefault(p.course_id, []).append(p.slot_id)
    return out


def test_hard_forbid_times_moves_the_class():
    mon9, tue9 = slots = make_slots({0: [9], 1: [9]})
    p = problem([course(1)], [room(1)], slots, [inst(1, slots)],
                rules=[rule(1, "forbid_times", [mon9])])
    assert where(solve(p)) == {1: [tue9.id]}


def test_hard_forbid_times_counts_every_hour_of_the_block():
    # A 2-hour class starting Mon 9 would touch the forbidden Mon 10.
    slots = make_slots({0: [9, 10], 1: [9, 10]})
    p = problem([course(1, duration=2)], [room(1)], slots, [inst(1, slots)],
                rules=[rule(1, "forbid_times", [slots[1]])])
    assert where(solve(p)) == {1: [slots[2].id]}


def test_hard_only_times_keeps_the_whole_block_inside():
    slots = make_slots({0: [9, 10], 1: [9, 10]})
    # Allowed: Mon 9, Tue 9, Tue 10. Only Tuesday holds a 2-hour block.
    p = problem([course(1, duration=2)], [room(1)], slots, [inst(1, slots)],
                rules=[rule(1, "only_times", [slots[0], slots[2], slots[3]])])
    assert where(solve(p)) == {1: [slots[2].id]}


def test_rule_applies_only_to_its_target():
    mon9, tue9 = slots = make_slots({0: [9], 1: [9]})
    insts = [inst(1, slots), inst(2, slots)]
    lab = course(2, instructor_id=2, session_type="lab", prefer_morning=False,
                 preferred_days=[0])    # wants Monday
    for target, ids in (("course", [2]), ("instructor", [2]), ("session_type", ["lab"])):
        p = problem([course(1, preferred_days=[0]), lab], [room(1)], slots, insts,
                    rules=[rule(1, "forbid_times", [mon9], ids=ids, target=target)])
        assert where(solve(p)) == {1: [mon9.id], 2: [tue9.id]}, target


def test_room_rule_closes_the_room_not_the_time():
    mon9, = slots = make_slots({0: [9]})
    p = problem([course(1)], [room(1), room(2)], slots, [inst(1, slots)],
                rules=[rule(1, "forbid_times", [mon9], ids=[1], target="room")])
    result = solve(p)
    assert [(p.room_id, p.slot_id) for p in result.placements] == [(2, mon9.id)]


def test_hard_rule_that_leaves_no_option_is_named_as_the_reason():
    slots = make_slots({0: [9]})
    p = problem([course(1, code="CSC101")], [room(1)], slots, [inst(1, slots)],
                rules=[rule(1, "forbid_times", slots, name="No Monday classes")])
    result = solve(p)
    assert result.status == "partial" and result.placements == []
    u, = result.unscheduled
    assert u.code == "rule"
    assert 'the rule "No Monday classes"' in u.message

    fix, = find_fixes(p, result)
    assert (fix["kind"], fix["message"]) == ("drop_rule", 'Switch off the rule "No Monday classes"')
    assert fix["placed"] == 1


def test_soft_forbid_times_is_followed_when_possible_and_never_drops_a_class():
    mon9, tue9 = slots = make_slots({0: [9], 1: [9]})
    soft = rule(1, "forbid_times", [mon9], hard=False, weight=7)
    free = solve(problem([course(1)], [room(1)], slots, [inst(1, slots)], rules=[soft]))
    assert where(free) == {1: [tue9.id]} and free.soft_score == 0

    # Only Monday is possible: the class is still placed and the rule is charged.
    forced = solve(problem([course(1)], [room(1)], slots, [inst(1, [mon9])], rules=[soft]))
    assert where(forced) == {1: [mon9.id]}
    assert forced.soft_score == 7
    assert forced.rules == [{"id": 1, "name": "Rule 1", "hard": False, "broken": 1, "cost": 7}]


def test_hard_different_days():
    slots = make_slots({0: [9, 10], 1: [9]})
    insts = [inst(1, slots), inst(2, slots)]
    cs = [course(1, instructor_id=1, preferred_days=[0]),
          course(2, instructor_id=2, preferred_days=[0])]    # both want Monday
    apart = rule(1, "different_days", ids=[1, 2])
    result = solve(problem(cs, [room(1)], slots, insts, rules=[apart]))
    days = sorted(slots[s[0] - 1].day for s in where(result).values())
    assert days == [0, 1]
    # Without the rule both take Monday.
    assert solve(problem(cs, [room(1)], slots, insts)).soft_score == 0


def test_hard_different_days_leaves_one_out_with_a_reason_when_one_day_exists():
    slots = make_slots({0: [9, 10]})
    insts = [inst(1, slots), inst(2, slots)]
    cs = [course(1, code="AAA1", instructor_id=1), course(2, code="BBB2", instructor_id=2)]
    p = problem(cs, [room(1)], slots, insts,
                rules=[rule(1, "different_days", ids=[1, 2], name="Year 1 spread")])
    result = solve(p)
    assert len(result.placements) == 1
    u, = result.unscheduled
    assert u.code == "rule_contention"
    assert 'the rule "Year 1 spread"' in u.message
    assert [b["kind"] for b in u.blockers] == ["rule"]
    assert rule_violations(p, result.placements) == {1: 0}

    fix, = find_fixes(p, result)
    assert fix["kind"] == "drop_rule" and fix["placed"] == 2


def test_soft_different_days_places_both_and_charges_once():
    slots = make_slots({0: [9, 10]})
    insts = [inst(1, slots), inst(2, slots)]
    cs = [course(1, instructor_id=1), course(2, instructor_id=2)]
    result = solve(problem(cs, [room(1)], slots, insts,
                           rules=[rule(1, "different_days", ids=[1, 2], hard=False, weight=6)]))
    assert len(result.placements) == 2
    assert result.soft_score == 6 and result.rules[0]["broken"] == 1


def test_hard_no_overlap_keeps_two_courses_out_of_the_same_hour():
    mon9, mon10 = slots = make_slots({0: [9, 10]})
    insts = [inst(1, slots), inst(2, slots)]
    # Two rooms and two instructors: nothing else stops both taking 09:00.
    cs = [course(1, instructor_id=1, prefer_morning=True),
          course(2, instructor_id=2, prefer_morning=True)]
    result = solve(problem(cs, [room(1), room(2)], slots, insts,
                           rules=[rule(1, "no_overlap", ids=[1, 2])]))
    assert sorted(s[0] for s in where(result).values()) == [mon9.id, mon10.id]


def test_soft_no_overlap_prefers_apart_but_allows_together():
    mon9, mon10 = slots = make_slots({0: [9, 10]})
    soft = rule(1, "no_overlap", ids=[1, 2], hard=False, weight=4)
    cs = [course(1, instructor_id=1), course(2, instructor_id=2)]
    rooms = [room(1), room(2)]
    apart = solve(problem(cs, rooms, slots, [inst(1, slots), inst(2, slots)], rules=[soft]))
    assert sorted(s[0] for s in where(apart).values()) == [mon9.id, mon10.id]
    assert apart.soft_score == 0

    together = solve(problem(cs, rooms, slots, [inst(1, [mon9]), inst(2, [mon9])],
                             rules=[soft]))
    assert len(together.placements) == 2 and together.soft_score == 4


def test_a_soft_rule_never_costs_a_class():
    # Weight 100 on a rule that every placement breaks: all classes still placed.
    slots = make_slots({0: [9, 10, 11]})
    cs = [course(i, instructor_id=i) for i in (1, 2, 3)]
    rules = [rule(1, "forbid_times", slots, hard=False, weight=100),
             rule(2, "different_days", ids=[1, 2, 3], hard=False, weight=100)]
    result = solve(problem(cs, [room(1)], slots, [inst(i, slots) for i in (1, 2, 3)],
                           rules=rules))
    assert len(result.placements) == 3
    assert result.soft_score == 3 * 100 + 2 * 100


def test_time_rule_that_narrows_is_mentioned_in_a_contention_reason():
    mon9, tue9 = slots = make_slots({0: [9], 1: [9]})
    cs = [course(1, code="AAA1", instructor_id=1), course(2, code="BBB2", instructor_id=2)]
    p = problem(cs, [room(1)], slots, [inst(1, slots), inst(2, slots)],
                rules=[rule(1, "forbid_times", [tue9], name="No Tuesdays")])
    u, = solve(p).unscheduled
    assert u.code == "room_contention"
    assert u.message.endswith('The rule "No Tuesdays" also rules out some of its times.')


def test_rule_for_things_that_do_not_exist_changes_nothing():
    slots = make_slots({0: [9]})
    base = problem([course(1)], [room(1)], slots, [inst(1, slots)])
    ghost = problem([course(1)], [room(1)], slots, [inst(1, slots)], rules=[
        rule(1, "forbid_times", slots, ids=[99], target="course"),
        rule(2, "different_days", ids=[1, 99]),
        rule(3, "only_times", slots, ids=[99], target="room")])
    assert where(solve(ghost)) == where(solve(base)) == {1: [slots[0].id]}
    assert [ghost.classes_under(r) for r in ghost.rules] == [0, 0, 0]
