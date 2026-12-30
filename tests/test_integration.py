"""Tests inside Home Assistant."""

from datetime import timedelta
import json
from pathlib import Path
import shutil

import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
    async_mock_service,
)

from custom_components.backup_monitor.checks.files import FolderCopy
from custom_components.backup_monitor.const import DOMAIN
from homeassistant.config_entries import SOURCE_RECONFIGURE, SOURCE_USER
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util

HEALTH = "/api/backup_monitor/health"
MIN = timedelta(minutes=5, seconds=1)


async def settle(hass):
    await hass.async_block_till_done(wait_background_tasks=True)


async def add(hass, kind, title, days, **data):
    data = {"type": kind, "max_age": {"days": days}, **data}
    entry = MockConfigEntry(domain=DOMAIN, title=title, data=data)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await settle(hass)
    return entry


async def later(hass, freezer, delta):
    freezer.tick(delta)
    async_fire_time_changed(hass)
    await settle(hass)


def write(path, **data):
    path.write_text(json.dumps(data))


def now():
    return dt_util.utcnow().timestamp()


def status(hass, name="backup"):
    problem = hass.states.get(f"binary_sensor.{name}_problem")
    return (
        hass.states.get(f"sensor.{name}_status").state,
        problem.state,
        problem.attributes["reason"],
    )


async def start(hass, kind):
    flows = hass.config_entries.flow
    flow = await flows.async_init(DOMAIN, context={"source": SOURCE_USER})
    return await flows.async_configure(flow["flow_id"], {"next_step_id": kind})


async def test_folder_in_the_app(hass, folder):
    (folder / "1.jpg").write_text("x")
    flows = hass.config_entries.flow
    flow = await start(hass, "newest_file")
    form = {"name": "Phone", "path": str(folder), "max_age": {"days": 14}}
    for change, error in (
        ({"path": str(folder / "typo")}, {"path": "cannot_read"}),
        ({"path": "/etc"}, {"path": "not_allowed"}),
        ({"max_age": {"seconds": 5}}, {"max_age": "too_short"}),
    ):
        flow = await flows.async_configure(flow["flow_id"], {**form, **change})
        assert flow["errors"] == error
    flow = await flows.async_configure(flow["flow_id"], form)
    await settle(hass)
    assert flow["type"] == "create_entry"
    assert status(hass, "phone") == ("ok", "off", None)

    flow = await start(hass, "newest_file")
    flow = await flows.async_configure(flow["flow_id"], form)
    assert flow["reason"] == "already_configured"
    flow = await start(hass, "folder_copy")  # the same folder, checked differently
    (folder / "copy").mkdir()
    copy = {**form, "target": str(folder / "copy")}
    flow = await flows.async_configure(flow["flow_id"], copy)
    assert flow["type"] == "create_entry"
    await settle(hass)

    entry = hass.config_entries.async_entries(DOMAIN)[0]
    flow = await flows.async_init(
        DOMAIN, context={"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id}
    )
    flow = await flows.async_configure(
        flow["flow_id"], {**form, "name": "Tablet", "max_age": {"hours": 26}}
    )
    await settle(hass)
    assert flow["reason"] == "reconfigure_successful"
    assert (entry.title, entry.data["max_age"]) == ("Tablet", {"hours": 26})


async def test_signal(hass, freezer, hass_client_no_auth):
    assert await async_setup_component(hass, DOMAIN, {})
    hass.config.internal_url = "http://ha.example:8123"
    flows = hass.config_entries.flow
    flow = await start(hass, "webhook")
    form = {"name": "Backup", "local_only": True, "max_age": {"days": 2}}
    flow = await flows.async_configure(flow["flow_id"], form)
    assert flow["step_id"] == "hint"
    url = flow["description_placeholders"]["hint"]
    assert url.startswith("http://ha.example:8123/api/webhook/")
    await flows.async_configure(flow["flow_id"], {})
    await settle(hass)
    assert status(hass) == ("waiting", "off", None)

    client, path = (
        await hass_client_no_auth(),
        url.removeprefix("http://ha.example:8123"),
    )
    assert (await client.post(path)).status == 200
    await settle(hass)
    assert status(hass) == ("ok", "off", None)

    for bad in ("{", '{"message": "x"}', '{"result": "ok", "last_success": 9e12}'):
        assert (await client.post(path, data=bad)).status == 400
    assert status(hass)[0] == "ok"

    body = json.dumps({"result": "failed", "message": "disk full"})
    assert (await client.post(path, data=body)).status == 200
    await settle(hass)
    assert status(hass) == ("failed", "on", "failed, disk full")
    await client.post(path)
    await settle(hass)
    await later(hass, freezer, timedelta(days=3))  # silence is noticed
    assert status(hass) == ("overdue", "on", "no backup for 3 days")

    entry = hass.config_entries.async_entries(DOMAIN)[0]
    flow = await flows.async_init(
        DOMAIN, context={"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id}
    )
    assert flow["description_placeholders"]["hint"] == url
    await flows.async_configure(flow["flow_id"], {**form, "max_age": {"days": 9}})
    await settle(hass)
    assert status(hass)[0] == "ok"  # still known, with the new limit
    assert (await client.post(path)).status == 200  # same address


async def test_existing_sensor(hass, freezer):
    when = dt_util.utcnow()
    hass.states.async_set("sensor.x", when.isoformat())
    hass.states.async_set("binary_sensor.bad", "off")
    flow = await start(hass, "entity")
    form = {"name": "Backup", "entity": "sensor.x", "max_age": {"days": 2}}
    form["failed_entity"] = "binary_sensor.bad"
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], form)
    await settle(hass)
    assert flow["type"] == "create_entry"
    assert status(hass) == ("ok", "off", None)
    hass.states.async_set("binary_sensor.bad", "on")
    await settle(hass)
    assert status(hass)[0] == "failed"
    hass.states.async_set("binary_sensor.bad", "off")
    await settle(hass)
    assert status(hass)[0] == "ok"
    hass.states.async_remove("sensor.x")
    await later(hass, freezer, MIN)
    assert status(hass)[0] == "ok"
    await later(hass, freezer, timedelta(hours=1))
    assert status(hass)[2] == "cannot be checked, sensor.x is not available"


async def test_quiet_phone(hass, folder, freezer):
    (folder / "1.jpg").write_text("x")
    await add(hass, "newest_file", "Backup", 14, path=str(folder))
    await later(hass, freezer, timedelta(days=13))
    assert status(hass) == ("ok", "off", None)
    await later(hass, freezer, timedelta(days=2))
    assert status(hass)[2].startswith("no new files for 1")


async def test_restart(hass, folder, freezer, hass_storage):
    (folder / "1.jpg").write_text("x")
    entry = await add(hass, "newest_file", "Backup", 14, path=str(folder))
    last = hass.states.get("sensor.backup_last_backup").state
    await hass.config_entries.async_unload(entry.entry_id)
    (folder / "1.jpg").unlink()
    freezer.tick(timedelta(days=15))
    await hass.config_entries.async_setup(entry.entry_id)
    await settle(hass)
    assert hass.states.get("sensor.backup_last_backup").state == last
    assert status(hass)[0] == "overdue"

    other = folder / "other"  # another folder starts from scratch
    other.mkdir()
    hass.config_entries.async_update_entry(
        entry, data={**entry.data, "path": str(other)}
    )
    await hass.config_entries.async_reload(entry.entry_id)
    await settle(hass)
    assert status(hass)[0] == "waiting"

    await hass.config_entries.async_remove(entry.entry_id)
    await settle(hass)
    assert not [key for key in hass_storage if key.startswith(DOMAIN)]


async def test_folder_copy_once_a_day(hass, folder, freezer, monkeypatch):
    await hass.config.async_set_time_zone("Europe/Berlin")
    freezer.move_to("2026-12-14 12:00:00+00:00")
    for name in ("a", "b"):
        (folder / name).mkdir()
        (folder / name / "1.jpg").write_text("x")
    looks, look = [], FolderCopy._look

    def counted(self):
        looks.append(dt_util.now().strftime("%d %H:%M"))
        return look(self)

    monkeypatch.setattr(FolderCopy, "_look", counted)
    data = {"path": str(folder / "a"), "target": str(folder / "b")}
    entry = await add(hass, "folder_copy", "Backup", 9, **data)
    assert looks == ["14 13:00"]  # a new one at once

    async def restart():
        assert await hass.config_entries.async_reload(entry.entry_id)
        await settle(hass)

    await restart()
    freezer.move_to("2026-12-14 22:55:00+00:00")
    await later(hass, freezer, MIN)  # 00:00
    assert len(looks) == 1
    await later(hass, freezer, MIN)  # 00:05
    assert looks[1:] == ["15 00:05"]
    for _ in range(3):
        await later(hass, freezer, timedelta(hours=7))
    await restart()
    assert len(looks) == 2
    freezer.move_to("2026-12-16 09:00:00+00:00")
    await restart()  # it was off at 00:05
    assert looks[2:] == ["16 10:00"]

    (folder / "b").rename(folder / "c")
    freezer.move_to("2026-12-16 23:05:00+00:00")
    await later(hass, freezer, MIN)
    (folder / "c").rename(folder / "b")
    await later(hass, freezer, timedelta(minutes=30))
    assert len(looks) == 4
    await later(hass, freezer, timedelta(minutes=31))  # again soon after an error
    await later(hass, freezer, timedelta(hours=5))
    assert len(looks) == 5
    assert status(hass)[0] == "ok"


async def test_broken_check_is_not_quiet(hass, folder, freezer, monkeypatch):
    (folder / "1.jpg").write_text("x")
    entry = await add(hass, "newest_file", "Backup", 14, path=str(folder))
    monkeypatch.setattr(entry.runtime_data.check, "_look", lambda: 1 / 0)
    await later(hass, freezer, timedelta(hours=1))
    assert not entry.runtime_data.healthy
    await later(hass, freezer, timedelta(hours=1, minutes=1))
    assert status(hass)[2] == "cannot be checked, see the log"


async def test_health(hass, folder, freezer, hass_client_no_auth):
    assert await async_setup_component(hass, DOMAIN, {})
    client = await hass_client_no_auth()

    async def health():
        return (await client.get(HEALTH)).status

    assert await health() == 503  # nothing is monitored
    phone = folder / "phone"
    phone.mkdir()
    (phone / "1").write_text("x")
    entry = await add(hass, "newest_file", "Backup", 14, path=str(phone))
    assert await health() == 200
    await later(hass, freezer, timedelta(days=20))  # old backup, working monitor
    assert (status(hass)[1], await health()) == ("on", 200)
    entry.runtime_data._judged -= 3700  # the check is stuck
    assert await health() == 503
    shutil.rmtree(phone)
    await later(hass, freezer, timedelta(hours=1))
    assert await health() == 503
    await hass.config_entries.async_unload(entry.entry_id)
    assert await health() == 503


@pytest.fixture
async def sent(hass, freezer):
    """Install the blueprint and return the messages it sends."""
    source = Path(__file__).parents[1] / "blueprints/automation/backup_monitor"
    target = Path(hass.config.path("blueprints/automation/backup_monitor"))
    shutil.copytree(source, target, dirs_exist_ok=True)
    await hass.config.async_set_time_zone("UTC")
    freezer.move_to("2026-12-14 12:00:00+00:00")  # Monday
    calls = async_mock_service(hass, "test", "send")

    async def automation(remind, *names):
        config = {
            "use_blueprint": {
                "path": "backup_monitor/notify.yaml",
                "input": {
                    "problems": [f"binary_sensor.{name}_problem" for name in names],
                    "remind": remind,
                    "send": [
                        {"action": "test.send", "data": {"text": "{{ message }}"}}
                    ],
                },
            }
        }
        assert await async_setup_component(hass, "automation", {"automation": config})
        await settle(hass)

    yield calls, automation
    await hass.services.async_call(
        "automation", "turn_off", {"entity_id": "all"}, blocking=True
    )
    shutil.rmtree(target)


def texts(calls):
    return [call.data["text"].strip() for call in calls]


async def test_message_and_monthly_reminder(hass, folder, freezer, sent):
    calls, automation = sent
    path = folder / "status.json"
    write(path, result="ok", last_success=now())
    await add(hass, "status_file", "Backup", 60, path=str(path))
    await automation("monthly", "backup")
    freezer.move_to("2026-12-20 18:00:00+00:00")  # Sunday, all is well
    async_fire_time_changed(hass)
    await settle(hass)
    assert not calls

    write(path, result="failed", message="bad password")
    await later(hass, freezer, MIN)
    await later(hass, freezer, timedelta(minutes=11))
    assert texts(calls) == ["🔴 Backup: failed, bad password."]
    for result in ("running", "failed"):  # a retry is not news
        write(path, result=result, message="bad password")
        await later(hass, freezer, MIN)
        await later(hass, freezer, timedelta(minutes=11))
    assert len(calls) == 1
    for day, count in (("2026-12-27", 1), ("2027-01-03", 2), ("2027-01-10", 2)):
        freezer.move_to(f"{day} 18:00:00+00:00")
        async_fire_time_changed(hass)
        await settle(hass)
        assert len(calls) == count, day


async def test_restart_neither_loses_nor_repeats_messages(hass, folder, freezer, sent):
    calls, automation = sent
    entries = []
    for name, days in (("One", 2), ("Two", 3), ("Three", 20)):
        path = folder / name
        write(path, result="ok", last_success=now())
        entries.append(await add(hass, "status_file", name, days, path=str(path)))
    await automation("never", "one", "two", "three")

    async def restart(away):
        for entry in entries:
            await hass.config_entries.async_unload(entry.entry_id)
        await settle(hass)
        freezer.tick(away)
        for entry in entries:
            await hass.config_entries.async_setup(entry.entry_id)
        await settle(hass)
        await later(hass, freezer, timedelta(minutes=11))

    await restart(timedelta(days=5))  # two became overdue meanwhile
    assert texts(calls) == [
        "🔴 One: no backup for 5 days.\n🔴 Two: no backup for 5 days."
    ]
    await restart(timedelta(minutes=2))
    assert len(calls) == 1
    await restart(timedelta(days=16))
    assert texts(calls)[1:] == ["🔴 Three: no backup for 21 days."]
