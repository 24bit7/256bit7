"""paths.py: data beside the program, local app data only when that folder can't be written."""
import os
import stat

import paths


def test_data_sits_beside_the_program_when_writable(tmp_path):
    assert paths.data_folder(tmp_path) == tmp_path


def test_data_falls_back_to_local_app_data_when_not_writable(tmp_path, monkeypatch):
    locked = tmp_path / "locked"
    locked.mkdir()
    monkeypatch.setattr(paths, "writable", lambda folder: False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    assert paths.data_folder(locked) == tmp_path / "appdata" / "256bit7"


def test_writable_probe_leaves_nothing_behind(tmp_path):
    assert paths.writable(tmp_path)
    assert list(tmp_path.iterdir()) == []
    assert not paths.writable(tmp_path / "does-not-exist")
