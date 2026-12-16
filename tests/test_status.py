"""Tests of the rules that decide whether a backup is fine."""

import pytest

from custom_components.backup_monitor.status import (
    CannotCheck,
    Facts,
    Report,
    Result,
    Status,
    judge,
)

DAY = 86400
NOW = 1_800_000_000


def status(facts, now=NOW, max_age=9 * DAY, overdue="no backup for {age}"):
    verdict = judge(facts, now, max_age, overdue)
    return verdict.status, verdict.reason


def test_life_of_a_backup():
    facts = Facts(added=NOW)
    assert status(facts) == (Status.WAITING, None)
    assert status(facts, NOW + 9 * DAY) == (Status.OVERDUE, "no backup for 9 days")
    facts.apply(Report(last_success=NOW + 9 * DAY), NOW + 9 * DAY)
    assert status(facts, NOW + 10 * DAY) == (Status.OK, None)
    assert judge(facts, NOW + 20 * DAY, 9 * DAY, "").since == NOW + 18 * DAY


def test_retries_do_not_hide_a_failure():
    facts = Facts(added=NOW)
    facts.apply(Report(last_success=NOW, result=Result.OK), NOW)
    failed = Report(last_success=NOW, result=Result.FAILED, message="disk full")
    facts.apply(failed, NOW + 10)
    facts.apply(Report(last_success=NOW, result=Result.RUNNING), NOW + 20)
    assert status(facts, NOW + 20)[0] is Status.FAILED
    facts.apply(failed, NOW + 30)
    assert status(facts, NOW + 30) == (Status.FAILED, "failed, disk full")
    assert facts.failed_since == NOW + 10
    facts.apply(Report(last_success=NOW + 40, result=Result.OK), NOW + 40)
    assert status(facts, NOW + 40) == (Status.OK, None)


def test_last_success_is_never_forgotten():
    facts = Facts(added=NOW, last_success=NOW)
    facts.apply(Report(last_success=None), NOW + 1)
    facts.apply(Report(last_success=NOW - DAY), NOW + 1)
    assert facts.last_success == NOW


def test_unreadable_only_after_an_hour():
    facts = Facts(added=NOW, last_success=NOW)
    facts.unreadable("/x not found", NOW)
    facts.unreadable("/x not found", NOW + 1800)
    assert status(facts, NOW + 3599)[0] is Status.OK
    assert status(facts, NOW + 3600) == (
        Status.CANNOT_CHECK,
        "cannot be checked, /x not found",
    )
    facts.apply(Report(), NOW + 3700)
    assert status(facts, NOW + 3700)[0] is Status.OK


@pytest.mark.parametrize("last", [NOW * 1000, NOW + DAY, -5])
def test_impossible_dates(last):
    facts = Facts(added=NOW)
    with pytest.raises(CannotCheck):
        facts.apply(Report(last_success=last), NOW)


def test_short_limits():
    facts = Facts(added=NOW, last_success=NOW)
    assert status(facts, NOW + 30 * 3600, 26 * 3600)[1] == "no backup for 30 hours"
