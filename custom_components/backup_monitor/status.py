"""Decides whether a backup is fine. The same rules apply to every kind of backup."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

# Wait this long before a source that cannot be read becomes a problem.
READ_GRACE = 3600
# Clocks of two machines are never exactly the same.
CLOCK_TOLERANCE = 300


class Result(StrEnum):
    """What a backup program says about its last run."""

    OK = "ok"
    FAILED = "failed"
    RUNNING = "running"


class Status(StrEnum):
    """What we make of it."""

    OK = "ok"
    WAITING = "waiting"
    OVERDUE = "overdue"
    FAILED = "failed"
    CANNOT_CHECK = "cannot_check"


class CannotCheck(Exception):
    """The source could not be read."""


@dataclass(frozen=True, kw_only=True)
class Report:
    """What a check found out. Only facts, no judgement. Times are Unix timestamps."""

    last_success: float | None = None
    result: Result | None = None
    message: str = ""


@dataclass
class Facts:
    """Everything known about a backup. Survives restarts."""

    added: float
    last_success: float | None = None
    failed_since: float | None = None
    unreadable_since: float | None = None
    message: str = ""
    error: str = ""

    def apply(self, report: Report, now: float) -> None:
        """Remember what a check found out."""
        last = report.last_success
        if last is not None and not 0 < last <= now + CLOCK_TOLERANCE:
            raise CannotCheck("the date of the last backup makes no sense")
        self.unreadable_since, self.error = None, ""
        self.message = report.message
        newer = last is not None and last > (self.last_success or 0)
        if newer:
            self.last_success = last
        if report.result is Result.FAILED:
            self.failed_since = self.failed_since or now
        elif newer or report.result is Result.OK:
            self.failed_since = None

    def unreadable(self, error: str, now: float) -> None:
        """Remember that a check did not work."""
        self.unreadable_since = self.unreadable_since or now
        self.error = error


@dataclass(frozen=True)
class Verdict:
    """The status, and for a problem the reason and when it began."""

    status: Status
    reason: str | None = None
    since: float | None = None


def duration(seconds: float) -> str:
    """Return a duration for a message."""
    if seconds < 2 * 3600:
        return f"{int(seconds // 60)} minutes"
    if seconds < 2 * 86400:
        return f"{int(seconds // 3600)} hours"
    return f"{int(seconds // 86400)} days"


def judge(facts: Facts, now: float, max_age: float, overdue: str) -> Verdict:
    """Return the status. The first rule that fits wins."""
    if facts.unreadable_since and now - facts.unreadable_since >= READ_GRACE:
        return Verdict(
            Status.CANNOT_CHECK,
            f"cannot be checked, {facts.error}",
            facts.unreadable_since + READ_GRACE,
        )
    if facts.failed_since:
        return Verdict(
            Status.FAILED,
            f"failed, {facts.message or 'no reason given'}",
            facts.failed_since,
        )
    # Before the first backup, the age counts from when monitoring started.
    start = facts.last_success or facts.added
    if now >= start + max_age:
        return Verdict(
            Status.OVERDUE,
            overdue.format(age=duration(now - start), message=facts.message),
            start + max_age,
        )
    return Verdict(Status.OK if facts.last_success else Status.WAITING)
