"""Tests of the single checks."""

import os
import time

import pytest

from custom_components.backup_monitor.checks import CHECKS
from custom_components.backup_monitor.checks.files import FolderCopy, NewestFile
from custom_components.backup_monitor.checks.report import parse
from custom_components.backup_monitor.status import CannotCheck, Result


async def test_newest_file_uses_arrival_not_photo_date(hass, tmp_path):
    check = NewestFile(hass, {"path": str(tmp_path)}, {})
    (tmp_path / ".hidden").write_text("x")
    assert (await check.poll()).last_success is None
    (tmp_path / "Camera roll").mkdir()
    photo = tmp_path / "Camera roll" / "ü.jpg"
    photo.write_text("x")
    os.utime(photo, (1, 1))
    assert abs((await check.poll()).last_success - time.time()) < 5


async def test_missing_folder(hass, tmp_path):
    with pytest.raises(CannotCheck, match="not found"):
        await NewestFile(hass, {"path": str(tmp_path / "nope")}, {}).poll()


async def test_folder_copy(hass, tmp_path):
    source, target = tmp_path / "a", tmp_path / "b"
    config = {"path": str(source), "target": str(target)}
    for folder in (source, target):
        folder.mkdir()
    memory = {}
    check = FolderCopy(hass, config, memory)
    with pytest.raises(CannotCheck, match="empty"):
        await check.poll()
    (source / "1").write_text("x")
    (target / "1").write_text("x")
    assert abs((await check.poll()).last_success - time.time()) < 5
    (source / "2").write_text("new")
    (source / "1").write_text("longer now")
    report = await check.poll()
    assert report.message == "2 files not copied"
    memory["missing"]["2"] = 1000  # first seen long ago
    assert (await check.poll()).last_success == 1000
    (target / "2").write_text("new")
    report = await check.poll()
    assert (report.message, "2" in memory["missing"]) == ("1 file not copied", False)


def test_report():
    report = parse('{"result": "failed", "message": "bad password"}')
    assert (report.result, report.last_success) == (Result.FAILED, None)
    assert parse('{"last_success": 50}').last_success == 50


@pytest.mark.parametrize(
    "text",
    ["", "[]", "{", '{"last_success": "x"}', '{"last_success": NaN}']
    + ['{"last_success": Infinity}', '{"result": "great"}'],
)
def test_broken_report(text):
    with pytest.raises(CannotCheck):
        parse(text)


def test_every_check_has_texts():
    import json
    from pathlib import Path

    path = "custom_components/backup_monitor/translations/en.json"
    steps = json.loads(Path(path).read_text())["config"]["step"]
    for key, check in CHECKS.items():
        assert key in steps["user"]["menu_options"]
        fields = {str(field) for field in check.fields()}
        assert fields <= set(steps[key]["data"])
        assert fields <= set(steps["reconfigure"]["data"])
