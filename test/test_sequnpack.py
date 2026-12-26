#!/usr/bin/env python
import io

from pytest import raises

from msgpack import BufferFull, ExtType, Unpacker, pack, packb
from msgpack.exceptions import OutOfData
from msgpack.fallback import Unpacker as FallbackUnpacker


def test_partialdata():
    unpacker = Unpacker()
    unpacker.feed(b"\xa5")
    with raises(StopIteration):
        next(iter(unpacker))
    unpacker.feed(b"h")
    with raises(StopIteration):
        next(iter(unpacker))
    unpacker.feed(b"a")
    with raises(StopIteration):
        next(iter(unpacker))
    unpacker.feed(b"l")
    with raises(StopIteration):
        next(iter(unpacker))
    unpacker.feed(b"l")
    with raises(StopIteration):
        next(iter(unpacker))
    unpacker.feed(b"o")
    assert next(iter(unpacker)) == "hallo"


def test_foobar():
    unpacker = Unpacker(read_size=3, use_list=1)
    unpacker.feed(b"foobar")
    assert unpacker.unpack() == ord(b"f")
    assert unpacker.unpack() == ord(b"o")
    assert unpacker.unpack() == ord(b"o")
    assert unpacker.unpack() == ord(b"b")
    assert unpacker.unpack() == ord(b"a")
    assert unpacker.unpack() == ord(b"r")
    with raises(OutOfData):
        unpacker.unpack()

    unpacker.feed(b"foo")
    unpacker.feed(b"bar")

    k = 0
    for o, e in zip(unpacker, "foobarbaz"):
        assert o == ord(e)
        k += 1
    assert k == len(b"foobar")


def test_foobar_skip():
    unpacker = Unpacker(read_size=3, use_list=1)
    unpacker.feed(b"foobar")
    assert unpacker.unpack() == ord(b"f")
    unpacker.skip()
    assert unpacker.unpack() == ord(b"o")
    unpacker.skip()
    assert unpacker.unpack() == ord(b"a")
    unpacker.skip()
    with raises(OutOfData):
        unpacker.unpack()


def test_fallback_skip_does_not_slice_payloads():
    class NoSliceBuffer(bytearray):
        def __getitem__(self, key):
            assert not isinstance(key, slice)
            return super().__getitem__(key)

    data = packb({"key": ["a" * 40, b"data", ExtType(1, b"ab"), ExtType(1, b"abc")]})
    unpacker = FallbackUnpacker()
    unpacker._buffer = NoSliceBuffer()
    unpacker.feed(data[:-1])
    with raises(OutOfData):
        unpacker.skip()

    unpacker.feed(data[-1:] + packb(42))
    unpacker.skip()
    assert unpacker.tell() == len(data)
    assert unpacker.unpack() == 42


def test_maxbuffersize():
    with raises(ValueError):
        Unpacker(read_size=5, max_buffer_size=3)
    unpacker = Unpacker(read_size=3, max_buffer_size=3, use_list=1)
    unpacker.feed(b"fo")
    with raises(BufferFull):
        unpacker.feed(b"ob")
    unpacker.feed(b"o")
    assert ord("f") == next(unpacker)
    unpacker.feed(b"b")
    assert ord("o") == next(unpacker)
    assert ord("o") == next(unpacker)
    assert ord("b") == next(unpacker)


def test_negative_sizes_rejected():
    # Negative sizes used to be accepted: the fallback treated a
    # negative read_size as file.read(-1) (read everything), while the
    # C extension passed it to PyMem_Malloc as a huge size_t.
    for kwargs in (
        {"read_size": -1},
        {"max_buffer_size": -1},
        {"max_str_len": -2},
        {"max_bin_len": -2},
        {"max_array_len": -2},
        {"max_map_len": -2},
        {"max_ext_len": -2},
    ):
        with raises(ValueError):
            Unpacker(**kwargs)
        with raises(ValueError):
            FallbackUnpacker(**kwargs)
    # Controls: 0 and -1 keep their documented meanings.
    unpacker = Unpacker(io.BytesIO(packb(1)), read_size=0, max_buffer_size=0)
    assert unpacker.unpack() == 1
    unpacker = Unpacker(max_str_len=-1)
    unpacker.feed(packb("a"))
    assert unpacker.unpack() == "a"


def test_maxbuffersize_file():
    buff = io.BytesIO(packb(b"a" * 10) + packb([b"a" * 20] * 2))
    unpacker = Unpacker(buff, read_size=1, max_buffer_size=19, max_bin_len=20)
    assert unpacker.unpack() == b"a" * 10
    # assert unpacker.unpack() == [b"a" * 20]*2
    with raises(BufferFull):
        print(unpacker.unpack())


def test_falsy_file_like():
    # A file-like object may define __bool__ or __len__ and be falsy
    # (e.g. a file wrapper without a name). Only `.read()` is required.
    class FalsyBytesIO(io.BytesIO):
        def __bool__(self):
            return False

    stream = FalsyBytesIO(packb([1, 2]) + packb({"a": 3}))
    assert list(Unpacker(stream)) == [[1, 2], {"a": 3}]

    unpacker = Unpacker(FalsyBytesIO(packb(1) + b"xy"))
    assert unpacker.unpack() == 1
    assert unpacker.read_bytes(2) == b"xy"


def test_readbytes():
    unpacker = Unpacker(read_size=3)
    unpacker.feed(b"foobar")
    assert unpacker.unpack() == ord(b"f")
    assert unpacker.read_bytes(3) == b"oob"
    assert unpacker.unpack() == ord(b"a")
    assert unpacker.unpack() == ord(b"r")

    # Test buffer refill
    unpacker = Unpacker(io.BytesIO(b"foobar"), read_size=3)
    assert unpacker.unpack() == ord(b"f")
    assert unpacker.read_bytes(3) == b"oob"
    assert unpacker.unpack() == ord(b"a")
    assert unpacker.unpack() == ord(b"r")

    # Issue 352
    u = Unpacker()
    u.feed(b"x")
    assert bytes(u.read_bytes(1)) == b"x"
    with raises(StopIteration):
        next(u)
    u.feed(b"\1")
    assert next(u) == 1


def test_read_bytes_returns_bytes():
    # Finding 4 of #683: the fallback used to return a bytearray slice.
    unpacker = Unpacker()
    unpacker.feed(b"foobar")
    assert unpacker.unpack() == ord(b"f")
    got = unpacker.read_bytes(3)
    assert got == b"oob"
    assert type(got) is bytes
    assert {got: 1}[b"oob"] == 1
    assert unpacker.unpack() == ord(b"a")

    short = Unpacker(io.BytesIO(b"ab")).read_bytes(5)
    assert short == b"ab"
    assert type(short) is bytes

    zero = Unpacker()
    zero.feed(b"z")
    assert zero.read_bytes(0) == b""
    got = zero.read_bytes(1)
    assert got == b"z"
    assert type(got) is bytes


def test_issue124():
    unpacker = Unpacker()
    unpacker.feed(b"\xa1?\xa1!")
    assert tuple(unpacker) == ("?", "!")
    assert tuple(unpacker) == ()
    unpacker.feed(b"\xa1?\xa1")
    assert tuple(unpacker) == ("?",)
    assert tuple(unpacker) == ()
    unpacker.feed(b"!")
    assert tuple(unpacker) == ("!",)
    assert tuple(unpacker) == ()


def test_unpack_tell():
    stream = io.BytesIO()
    messages = [2**i - 1 for i in range(65)]
    messages += [-(2**i) for i in range(1, 64)]
    messages += [
        b"hello",
        b"hello" * 1000,
        list(range(20)),
        {i: bytes(i) * i for i in range(10)},
        {i: bytes(i) * i for i in range(32)},
    ]
    offsets = []
    for m in messages:
        pack(m, stream)
        offsets.append(stream.tell())
    stream.seek(0)
    unpacker = Unpacker(stream, strict_map_key=False)
    for m, o in zip(messages, offsets):
        m2 = next(unpacker)
        assert m == m2
        assert o == unpacker.tell()
