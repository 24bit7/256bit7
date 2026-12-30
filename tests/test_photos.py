"""photos.py: the index, the picker and the capped cache, against a fake Amazon."""
import json
import random
from datetime import date, datetime, timedelta

import pytest

from fakes import JPEG, FakeAmazon, node
from photos import SCHEMA, Library, Rule, in_span, node_to_row


@pytest.fixture
def lib(tmp_path):
    clock = {"now": datetime(2026, 11, 26, 12, 0, 0)}
    lib = Library(tmp_path / "db.sqlite", tmp_path / "cache", cap_bytes=10_000, now=lambda: clock["now"])
    lib.clock = clock
    yield lib
    lib.close()


def test_refresh_indexes_every_page(lib):
    am = FakeAmazon([node(i) for i in range(450)])
    assert lib.refresh(am) == (450, 450, 0)
    assert lib.count() == 450
    assert am.search_calls == 4  # three pages, and one question about which account is you


def test_refresh_keeps_dates_sizes_people_and_tags(lib):
    am = FakeAmazon([node(1, taken="2023-12-25T10:30:00.000Z", w=3000, h=4000, people=["Evie", "Jo"], tags=["christmas tree", "hat"])])
    lib.refresh(am)
    p = lib.all()[0]
    assert p.date == date(2023, 12, 25)
    assert p.portrait
    assert p.people == ["Evie", "Jo"]
    assert p.tags == ["christmas tree", "hat"]
    assert lib.people() == [("Evie", 1), ("Jo", 1)]


def test_tags_and_faces_come_from_amazons_group_searches(lib):
    """A real node carries no tags or faces; Amazon answers them only through its filters."""
    am = FakeAmazon([
        node(1, people=["cluster1"], tags=["plant"], inline=False),
        node(2, tags=["plant", "food"], inline=False),
        node(3, inline=False),
    ])
    steps = []
    lib.refresh(am, label_progress=lambda field, match, i, of: steps.append((field, match, i, of)))
    by_id = {p.id: p for p in lib.all()}
    assert by_id["node0001"].tags == ["plant"] and by_id["node0001"].people == ["cluster1"]
    assert by_id["node0002"].tags == ["food", "plant"] and by_id["node0002"].people == []
    assert by_id["node0003"].tags == [] and by_id["node0003"].people == []
    assert lib.tags() == [("plant", 2), ("food", 1)]
    assert steps == [("things", "plant", 1, 3), ("things", "food", 2, 3), ("people", "cluster1", 3, 3)]


def test_faces_come_from_named_and_unnamed_groups(lib):
    lib.refresh(FakeAmazon([
        node(1, people=["Evie"], inline=False),
        node(2, unnamed=["Bzq1"], inline=False),
        node(3, tags=["food"], inline=False),
    ]))
    by_id = {p.id: p for p in lib.all()}
    assert by_id["node0001"].faces and by_id["node0002"].faces and not by_id["node0003"].faces
    assert lib.with_faces() == 2
    assert [p.id for p in lib.all(Rule(faces=True))] == ["node0001", "node0002"]
    assert lib.count(Rule(faces=True, tags=("food",))) == 0


def test_scenery_counts_when_asked_for(lib):
    lib.refresh(FakeAmazon([
        node(1, people=["Evie"], inline=False),
        node(2, tags=["sea", "beach"], inline=False),
        node(3, tags=["food"], inline=False),
        node(4, tags=["document"], inline=False),
    ]))
    assert [p.id for p in lib.all(Rule(faces=True))] == ["node0001"]
    assert [p.id for p in lib.all(Rule(faces=True, scenery=True))] == ["node0001", "node0002"]
    assert lib.count(Rule()) == 4


def test_an_old_index_gains_the_faces_column(tmp_path):
    import sqlite3
    db = tmp_path / "old.db"
    c = sqlite3.connect(db)
    c.executescript(SCHEMA.replace(",\n    faces INTEGER DEFAULT 0", ""))
    c.close()
    lib = Library(db, tmp_path / "photos")
    lib.refresh(FakeAmazon([node(1, people=["Evie"], inline=False)]))
    assert lib.all()[0].faces
    lib.close()


def test_named_people_are_indexed_by_name_and_unnamed_groups_not_at_all(lib):
    """Amazon's `people` are the groups Ben has named, a cluster id with the name alongside;
    `clusterId` holds the unnamed ones, codes nobody can ask the screensaver for."""
    am = FakeAmazon([
        node(1, people=["Evie"], unnamed=["Bzq1"], inline=False),
        node(2, unnamed=["Bzq1", "Cxy2"], inline=False),
    ])
    lib.refresh(am)
    by_id = {p.id: p for p in lib.all()}
    assert by_id["node0001"].people == ["Evie"]
    assert by_id["node0002"].people == []
    assert lib.people() == [("Evie", 1)]
    assert [p.id for p in lib.all(Rule(people=("evie",)))] == ["node0001"]


def test_a_second_refresh_keeps_labels_without_doubling_them(lib):
    am = FakeAmazon([node(1, people=["cluster1"], tags=["plant"], inline=False)])
    lib.refresh(am)
    lib.refresh(am)
    p = lib.all()[0]
    assert p.tags == ["plant"] and p.people == ["cluster1"]


def test_undated_photos_are_kept_without_a_date(lib):
    am = FakeAmazon([node(1, taken="1000-01-01T00:00:00.000Z")])
    lib.refresh(am)
    assert lib.all()[0].date is None


def test_second_refresh_updates_and_marks_gone(lib):
    am = FakeAmazon([node(1), node(2)])
    lib.refresh(am)
    am.nodes = [node(1, people=["Evie"])]
    lib.clock["now"] = datetime(2026, 11, 27, 12, 0, 0)
    assert lib.refresh(am) == (1, 0, 1)
    assert lib.count() == 1
    assert lib.all()[0].people == ["Evie"]


def test_pick_avoids_recently_shown(lib):
    lib.refresh(FakeAmazon([node(i) for i in range(5)]))
    shown = lib.pick(3, rng=random.Random(1))
    for p in shown:
        lib.mark_shown(p)
    rest = lib.pick(2, rng=random.Random(2))
    assert {p.id for p in rest}.isdisjoint({p.id for p in shown})


def test_pick_returns_stale_ones_oldest_first_when_nothing_else(lib):
    lib.refresh(FakeAmazon([node(1), node(2)]))
    a, b = lib.all()
    lib.mark_shown(a)
    lib.clock["now"] = datetime(2026, 11, 26, 13, 0, 0)
    lib.mark_shown(b)
    assert [p.id for p in lib.pick(2)] == [a.id, b.id]


@pytest.mark.parametrize("apart", (timedelta(seconds=9), timedelta(hours=2, minutes=30)))
def test_a_library_seen_right_through_comes_round_in_a_new_order_and_not_too_soon(lib, apart):
    # Ben, 30 Dec 2026: "The same photos keep coming again ... Jo mentioned it and the kids mentioned it". With everything seen
    # in the last three days it was longest ago first, so the same loop for ever. And with a trip taking just over three days,
    # each came out of its three days alone, in that same order.
    lib.refresh(FakeAmazon([node(i) for i in range(40)]))
    rng, order = random.Random(7), []
    for _ in range(200):
        p = lib.pick(5, rng=rng)[0]
        order.append(p.id)
        lib.clock["now"] += apart
        lib.mark_shown(p)
    trips = [order[i:i + 40] for i in range(0, 200, 40)]
    assert len(set(trips[0])) == 40, "every photo once before any comes back"
    for a, b in zip(trips, trips[1:]):
        assert sum(x == y for x, y in zip(a, b)) < 10, "a new order each time round"
    followed = [set(zip(t, t[1:])) for t in trips]
    assert all(len(a & b) < 10 for a, b in zip(followed, followed[1:])), "and not the same photo after the same photo"
    last = {}
    for i, pid in enumerate(order):
        assert i - last.get(pid, -99) > 20, "half the library goes by before one comes back"
        last[pid] = i
    lib.refresh(FakeAmazon([node(i) for i in range(41)]))
    assert lib.pick(5, rng=rng)[0].id == "node0040", "a new photo goes straight to the front"


def test_pick_forgets_after_avoid_days(lib):
    lib.refresh(FakeAmazon([node(1)]))
    lib.mark_shown(lib.all()[0])
    assert lib.pick(1, avoid_days=3)  # still comes back, it's all there is
    lib.clock["now"] = datetime(2026, 11, 30, 12, 0, 0)
    assert lib.pick(1, avoid_days=3)[0].last_shown is not None


def test_rule_span_within_a_year():
    r = Rule(span=((12, 20), (12, 27)))
    assert in_span(date(2023, 12, 25), r.span)
    assert not in_span(date(2023, 12, 28), r.span)
    assert not in_span(date(2023, 11, 25), r.span)


def test_rule_span_across_new_year():
    span = ((12, 28), (1, 2))
    assert in_span(date(2023, 12, 31), span)
    assert in_span(date(2024, 1, 1), span)
    assert not in_span(date(2024, 1, 3), span)


def test_rule_people_and_tags_match_any_case_insensitively(lib):
    lib.refresh(FakeAmazon([
        node(1, people=["Evie"], tags=["beach"]),
        node(2, people=["Jo"], tags=["Christmas Tree"]),
        node(3),
    ]))
    assert [p.id for p in lib.all(Rule(people=("evie",)))] == ["node0001"]
    assert [p.id for p in lib.all(Rule(tags=("christmas tree",)))] == ["node0002"]
    assert len(lib.all(Rule(people=("Evie", "Jo")))) == 2
    assert lib.count(Rule(span=((6, 1), (6, 1)), people=("Evie",))) == 1


def test_default_cap_is_a_rolling_gigabyte(tmp_path):
    lib = Library(tmp_path / "db", tmp_path / "photos")
    assert lib.cap_bytes == 1_000_000_000, "the whole library in time (Ben, 9 Dec 2026; it was a hundred megabytes)"
    lib.close()


def test_pick_among_limits_the_choice(lib):
    lib.refresh(FakeAmazon([node(i) for i in range(10)]))
    got = lib.pick(5, among={"node0003", "node0007"})
    assert sorted(p.id for p in got) == ["node0003", "node0007"]
    assert lib.pick(5, among=set()) == []


def test_pick_among_limits_the_choice(lib):
    lib.refresh(FakeAmazon([node(i) for i in range(10)]))
    got = lib.pick(5, among={"node0003", "node0007"})
    assert sorted(p.id for p in got) == ["node0003", "node0007"]
    assert lib.pick(5, among=set()) == []


def test_undated_photo_never_matches_a_span(lib):
    lib.refresh(FakeAmazon([node(1, taken="1000-01-01T00:00:00.000Z")]))
    assert lib.count(Rule(span=((1, 1), (12, 31)))) == 0
    assert lib.count() == 1


def test_path_fetches_once_then_uses_the_cache(lib):
    am = FakeAmazon([node(1)])
    lib.refresh(am)
    p = lib.all()[0]
    f = lib.path(p, am)
    assert f.read_bytes() == JPEG
    lib.path(p, am)
    assert am.thumb_calls == [("node0001", "AOWNER1", (1920, 1080))]


def test_cache_trims_least_recently_shown_first(lib):
    # cap is 10,000 bytes; each fake JPEG is 1,006 bytes, so nine fit and the tenth evicts
    am = FakeAmazon([node(i) for i in range(12)])
    lib.refresh(am)
    photos = lib.all()
    for i, p in enumerate(photos[:10]):
        lib.path(p, am)
        lib.clock["now"] = datetime(2026, 11, 26, 12, i + 1, 0)
        lib.mark_shown(p)
    assert lib.cache_bytes() <= 10_000
    survivors = {f.stem for f in lib.cache_dir.glob("*.jpg")}
    assert photos[0].id not in survivors  # the first shown went first
    assert photos[9].id in survivors


def test_trim_never_drops_the_photo_just_fetched(lib):
    am = FakeAmazon([node(i) for i in range(12)])
    lib.refresh(am)
    photos = lib.all()
    for p in photos[:11]:
        lib.path(p, am)  # none marked shown: the newest fetched is the one to keep
    assert lib.cached_path(photos[10]).exists()


def test_node_to_row_copes_with_missing_fields():
    row = node_to_row({"id": "x", "contentProperties": {}})
    assert row["taken"] is None and row["width"] == 0 and json.loads(row["people"]) == []


def test_no_call_leaves_a_transaction_open(lib):
    am = FakeAmazon([node(i) for i in range(3)])
    lib.refresh(am)
    assert not lib.db.in_transaction
    p = lib.pick(1)[0]
    lib.path(p, am)
    lib.mark_shown(p)
    lib.trim()
    lib.all(); lib.people(); lib.tags(); lib.with_faces(); lib.refreshed()
    assert not lib.db.in_transaction


def test_a_writer_waits_for_another_instead_of_failing(lib):
    """The show marks a photo shown while a refresh on another connection is mid-write."""
    import sqlite3
    import threading
    import time
    lib.refresh(FakeAmazon([node(1)]))
    other = sqlite3.connect(lib.db_path, isolation_level=None, check_same_thread=False)
    other.execute("BEGIN IMMEDIATE")
    other.execute("UPDATE photos SET shown=shown+1")
    threading.Timer(0.5, lambda: other.execute("COMMIT")).start()
    t0 = time.time()
    lib.mark_shown(lib.all()[0])  # waits for the other writer rather than raising
    assert time.time() - t0 >= 0.4
    assert lib.all()[0].last_shown
    other.close()


def test_a_write_after_a_read_survives_another_connection_committing_in_between(lib):
    """SQLite's snapshot conflict: read, someone else commits, then write. It must not fail at once."""
    import sqlite3
    lib.refresh(FakeAmazon([node(1), node(2)]))
    photos = lib.all()
    other = sqlite3.connect(lib.db_path, isolation_level=None)
    other.execute("UPDATE photos SET shown=shown+5")
    other.close()
    lib.mark_shown(photos[0])
    assert lib.all()[0].last_shown


def test_androids_binned_photos_never_show(lib):
    am = FakeAmazon([node(1), node(2)])
    am.nodes[1]["name"] = ".trashed-1715248310-PXL_20230911.jpg"
    lib.refresh(am)
    assert [p.id for p in lib.all()] == ["node0001"]
    assert lib.count() == 1 and [p.id for p in lib.pick(5)] == ["node0001"]


def test_owners_and_which_one_is_you(lib):
    from fakes import OWNER
    am = FakeAmazon([node(1), node(2), node(3, owner="AJO")])
    assert lib.me() is None
    lib.refresh(am)
    assert lib.owners() == [(OWNER, 2), ("AJO", 1)]
    assert lib.me() == OWNER  # the refresh asked Amazon


def test_on_this_day_is_this_month_and_day_in_earlier_years(lib):
    lib.refresh(FakeAmazon([
        node(1, taken="2023-11-26T10:00:00.000Z"),
        node(2, taken="2021-11-26T10:00:00.000Z"),
        node(3, taken="2024-11-27T10:00:00.000Z"),
        node(4, taken="2026-11-26T10:00:00.000Z"),  # today itself doesn't count
    ]))
    got = lib.on_this_day(today=date(2026, 11, 26))
    assert sorted(p.id for p in got) == ["node0001", "node0002"]


# ---- Skip names (Ben, 28 Nov 2026): a face group named skip1, skip2 ... is someone not to show

@pytest.fixture
def party(lib):
    lib.refresh(FakeAmazon([
        node(1, people=["skip1"], inline=False),               # another family's kid alone: hidden
        node(2, people=["Evie", "skip3"], inline=False),       # Evie with a friend: stays, as Evie's
        node(3, unnamed=["Bzq1"], inline=False),               # ours, missed by Amazon: stays
        node(4, people=["Skip 2"], unnamed=["Bzq2"], inline=False),  # a Skip face and nobody named: hidden
        node(5, people=["SKIP11", "skip4"], inline=False),     # two Skip faces: hidden
        node(6, tags=["sea"], inline=False),                   # nobody: stays
    ]))
    return lib


def test_a_photo_whose_only_named_faces_are_skip_ones_is_never_shown(party):
    shown = {p.id for p in party.all()}
    assert shown == {"node0002", "node0003", "node0006"}
    assert {p.id for p in party.pick(10)} == shown
    assert party.count() == 3 and party.skipped() == 3
    assert party.count(Rule(faces=True)) == 2 and party.with_faces() == 2


def test_skip_names_never_appear_as_people(party):
    assert party.people() == [("Evie", 1)]
    evie = next(p for p in party.all() if p.id == "node0002")
    assert evie.people == ["Evie"], "Face Swap's two-people check and captions don't count the Skip face"
    assert party.count(Rule(people=("skip1",))) == 0


def test_settings_says_how_many_are_skipped(party, tmp_path):
    from config import status
    st = status(party, tmp_path / "none.json", tmp_path / "photos", now=party.refreshed())
    assert st["skipped"] == 3 and st["photos"] == 3 and st["people"] == 1


# ---- a refresh that stops partway (28 Nov 2026: Settings closed during Refresh Now)

class Stops(FakeAmazon):
    """Amazon that stops answering once the group searches start, as when the window running the
    refresh is closed partway."""
    def walk(self, filters="type:(PHOTOS)", context="all", progress=None):
        if filters != "type:(PHOTOS)":
            raise ConnectionError("gone")
        yield from super().walk(filters, context, progress)


def test_a_refresh_that_stops_partway_leaves_the_names_as_they_were(lib):
    nodes = [node(1, people=["Evie"], tags=["plant"], inline=False), node(2, unnamed=["Bzq1"], inline=False)]
    lib.refresh(FakeAmazon(nodes))
    with pytest.raises(ConnectionError):
        lib.refresh(Stops(nodes))
    by_id = {p.id: p for p in lib.all()}
    assert by_id["node0001"].people == ["Evie"] and by_id["node0001"].tags == ["plant"] and by_id["node0001"].faces
    assert by_id["node0002"].faces, "the unnamed face is still known"
    assert lib.people() == [("Evie", 1)]


def test_a_name_taken_off_in_amazon_goes_at_the_next_full_refresh(lib):
    lib.refresh(FakeAmazon([node(1, people=["Evie"], tags=["plant"], inline=False)]))
    lib.refresh(FakeAmazon([node(1, inline=False)]))
    p = lib.all()[0]
    assert p.people == [] and p.tags == [] and not p.faces


# ---- Pick On (Ben, 29 Nov 2026): who the kids' app can pick on, from their photos alone

def test_a_photo_with_another_face_in_is_not_someones_photo_alone(lib):
    from photos import solo
    lib.refresh(FakeAmazon([
        node(1, people=["Evie"], inline=False),                     # Evie alone
        node(2, people=["Evie"], unnamed=["Bzq1"], inline=False),   # Evie and a face nobody named
        node(3, people=["Evie", "skip2"], inline=False),            # Evie and a Skip face
        node(4, people=["Evie", "Max"], inline=False),              # Evie and Max
    ]))
    by_id = {p.id: p for p in lib.all()}
    assert [pid for pid, p in sorted(by_id.items()) if solo(p, "evie")] == ["node0001"]
    assert by_id["node0002"].others and by_id["node0003"].others and not by_id["node0004"].others


def test_the_app_can_pick_on_people_with_four_photos_alone(lib):
    lib.refresh(FakeAmazon([node(i, people=["Evie"], inline=False) for i in range(1, 5)]
                           + [node(i, people=["Max"], inline=False) for i in range(5, 8)]
                           + [node(i, people=["Max"], unnamed=["Bzq1"], inline=False) for i in range(8, 12)]
                           + [node(12, people=["Jo", "Max"], inline=False)]))
    assert lib.pick_on() == ["Evie"], "Max is alone in only three; the rest have someone else in"
