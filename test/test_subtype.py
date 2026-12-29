#!/usr/bin/env python

import datetime
from collections import namedtuple

import pytest

from msgpack import Timestamp, packb, unpackb

UTC = datetime.timezone.utc


class MyList(list):
    pass


class MyDict(dict):
    pass


class MyTuple(tuple):
    pass


MyNamedTuple = namedtuple("MyNamedTuple", "x y")


class MyDateTime(datetime.datetime):
    pass


class MyTimedelta(datetime.timedelta):
    pass


class DateTimeWithDeltaSubtype(datetime.datetime):
    def __sub__(self, other):
        delta = datetime.datetime.__sub__(self, other)
        return MyTimedelta(days=delta.days, seconds=delta.seconds, microseconds=delta.microseconds)


class MyTimestamp(Timestamp):
    pass


def test_types():
    assert packb(MyDict()) == packb(dict())
    assert packb(MyList()) == packb(list())
    assert packb(MyNamedTuple(1, 2)) == packb((1, 2))


@pytest.mark.parametrize("cls", [MyDateTime, DateTimeWithDeltaSubtype])
def test_datetime_subtype(cls):
    aware = cls(2026, 12, 29, 10, 11, 12, 131415, tzinfo=UTC)
    plain = datetime.datetime(2026, 12, 29, 10, 11, 12, 131415, tzinfo=UTC)
    assert packb(aware, datetime=True) == packb(plain, datetime=True)
    assert unpackb(packb(aware, datetime=True), timestamp=3) == plain

    # A serializable subclass must not be handed to `default`.
    assert packb(aware, datetime=True, default=lambda o: "fallback") == packb(plain, datetime=True)

    with pytest.raises(ValueError, match="tzinfo=None"):
        packb(cls(2026, 12, 29), datetime=True)


def test_timestamp_subtype():
    assert packb(MyTimestamp(1767002400, 131415000)) == packb(Timestamp(1767002400, 131415000))
    assert packb(MyTimestamp(0, 0), default=lambda o: "fallback") == packb(Timestamp(0, 0))


def test_strict_types_rejects_datetime_and_timestamp_subtypes():
    with pytest.raises(TypeError):
        packb(MyDateTime(2026, 12, 29, tzinfo=UTC), datetime=True, strict_types=True)
    with pytest.raises(TypeError):
        packb(MyTimestamp(0, 0), strict_types=True)
