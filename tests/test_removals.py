"""Photos to Remove (31 Dec 2026): Delete in the show marks a photo, and a list in Documents says which."""
import csv
import io
from datetime import datetime, timedelta

import pytest

import removals
import show
from fakes import FakeAmazon, node
from photos import Library

NAMES = {"me": "Ben"}


@pytest.fixture
def lib(tmp_path):
    clock = {"now": datetime(2026, 12, 31, 11, 0)}
    lib = Library(tmp_path / "db.sqlite", tmp_path / "cache", now=lambda: clock["now"])
    lib.clock = clock
    lib.refresh(FakeAmazon([node(i, taken=f"2024-09-0{i}T10:30:00.000Z", people=["Evie", "Jo"]) for i in range(1, 6)]))
    lib.db.execute("UPDATE photos SET owner='me'")
    yield lib
    lib.close()


@pytest.fixture
def path(tmp_path):
    return tmp_path / "Documents" / "Photos to Remove.csv"


def rows(path):
    return list(csv.reader(io.StringIO(path.read_bytes().decode("utf-8-sig"))))


def ids(lib):
    return sorted(p.id for p in lib.all())


def press(lib, path, photo_id):
    lib.clock["now"] += timedelta(minutes=1)
    return removals.mark(lib, path, photo_id, NAMES)


def test_delete_marks_a_photo_lists_it_and_keeps_it_out_of_the_show(lib, path):
    a, b, *rest = ids(lib)
    assert press(lib, path, a) is True and press(lib, path, b) is True
    assert ids(lib) == rest and {p.id for p in lib.pick(99)} == set(rest) and lib.count() == 3
    got = rows(path)
    assert got[0] == ["Taken", "File name", "Account", "People", "Link"] and [r[4].rsplit("/", 1)[1] for r in got[1:]] == [b, a], "last marked first"
    assert got[2][0] == "2024-09-01 10:30" and got[2][2:4] == ["Ben", "Evie, Jo"]
    assert press(lib, path, a) is False and a in ids(lib) and len(rows(path)) == 2, "Delete again keeps it"
    assert press(lib, path, "nothing like it") is None


def test_a_refresh_leaves_the_marks_and_a_photo_gone_from_amazon_drops_off_the_list(lib, path):
    a, b, *rest = ids(lib)
    press(lib, path, a), press(lib, path, b)
    lib.clock["now"] += timedelta(days=1)
    lib.refresh(FakeAmazon([node(i) for i in range(1, 6) if node(i)["id"] != a]))
    assert ids(lib) == rest, "still out of the show"
    removals.tidy(lib, path, NAMES)
    assert [r[4].rsplit("/", 1)[1] for r in rows(path)[1:]] == [b]


def test_a_row_deleted_from_the_list_puts_the_photo_back(lib, path):
    a, b, *_ = ids(lib)
    press(lib, path, a), press(lib, path, b)
    kept = [line for line in path.read_text(encoding="utf-8-sig").splitlines() if not line.endswith("/" + a)]
    path.write_bytes("\r\n".join(kept).encode("cp1252"))  # as Excel saves it
    before = path.read_bytes()
    removals.tidy(lib, path, NAMES)
    assert a in ids(lib) and b not in ids(lib) and path.read_bytes() == before, "nothing to write, so his copy is left alone"
    path.write_bytes(path.read_bytes().splitlines()[0])  # every row deleted
    removals.tidy(lib, path, NAMES)
    assert len(ids(lib)) == 5


def test_a_list_that_goes_missing_or_loses_its_links_is_written_again(lib, path):
    a, *rest = ids(lib)
    removals.tidy(lib, path, NAMES)
    assert not path.exists(), "no list until there's something to put in it"
    press(lib, path, a)
    path.unlink()
    removals.tidy(lib, path, NAMES)
    assert ids(lib) == rest and len(rows(path)) == 2
    path.write_text("Taken,File name\n2024-09-01 10:30,x.jpg\n", encoding="utf-8")
    removals.tidy(lib, path, NAMES)
    assert ids(lib) == rest and len(rows(path)) == 2 and path.with_name("Photos to Remove (old).csv").exists()


@pytest.mark.parametrize("shut", ["replace", "read_bytes"])
def test_while_excel_has_the_list_open_a_mark_waits_and_goes_in_later(lib, path, monkeypatch, shut):
    a, b, *rest = ids(lib)
    press(lib, path, a)
    said = []

    def refuse(*args, **kwargs):
        raise PermissionError("in use")
    with monkeypatch.context() as m:
        m.setattr(removals.os if shut == "replace" else removals.Path, shut, refuse)
        assert removals.mark(lib, path, b, NAMES, said.append) is True
    assert "wait" in said[0] and ids(lib) == rest and len(rows(path)) == 2 and not path.with_name(path.name + ".new").exists()
    removals.tidy(lib, path, NAMES)
    assert ids(lib) == rest and len(rows(path)) == 3, "not taken for a row he'd deleted"


def test_the_show_marks_through_its_api_and_a_failure_is_logged(lib, path, tmp_path):
    said = []

    class Feed:
        log = staticmethod(said.append)
    a = ids(lib)[0]
    api = show.Api(Feed(), {}, mark=lambda i: show.mark_photo(lib.db_path, tmp_path / "cache", i, NAMES, said.append, path))
    assert api.mark(a) is True and rows(path)[1][4].endswith("/" + a) and any("marked to remove" in s for s in said)
    assert api.mark(a) is False
    assert show.Api(Feed(), {}).mark(a) is None and "mark failed" in said[-1]
