import asyncio
import base64
import json
import struct
import unittest
from unittest import mock

from backend import pipe as pipe_module
from backend.pipe import MAX_WAITING, Pipe, read_frames


def frame(kind, payload=b""):
    return struct.pack("<BI", kind, len(payload)) + payload


class Response:
    def __init__(self):
        self.chunks = []
        self.fail = None
        self.busy = False
        self.overlapped = False

    async def write(self, data):
        self.overlapped |= self.busy
        self.busy = True
        await asyncio.sleep(0)
        self.busy = False
        if self.fail:
            raise self.fail
        self.chunks.append(data)


class ReadFrames(unittest.TestCase):
    def test_all_types_in_order(self):
        data = frame(0, b"\x01\x02") + frame(1, '{"t":"zażółć"}'.encode()) + frame(2) + frame(0)
        self.assertEqual(read_frames(data), [b"\x01\x02", '{"t":"zażółć"}', None, b""])
        self.assertEqual(read_frames(b""), [])

    def test_refusals(self):
        for data in (b"\x00", frame(0, b"abc")[:-1], frame(0)[:4], frame(3), frame(1, b"\xff"),
                     frame(0) + b"\x01", struct.pack("<BI", 0, 2**32 - 1)):
            with self.subTest(data=data), self.assertRaises(ValueError):
                read_frames(data)


class PipeTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.response = Response()
        self.pipe = Pipe(self.response)

    async def drain(self, count):
        messages = self.pipe.messages()
        return [await anext(messages) for _ in range(count)]

    async def test_format_down(self):
        await self.pipe.opened()
        await self.pipe.send_json({"t": "x", "text": "a\n\nb"})
        await self.pipe.send_bytes(b"\x00\xff")
        await self.pipe.beat()
        await self.pipe.close(4001)
        first, message, sound, beat, last = self.response.chunks
        self.assertRegex(self.pipe.id, r"\A[0-9a-f]{32}\Z")
        self.assertEqual(json.loads(first[7:]), {"t": "_open", "id": self.pipe.id})
        self.assertTrue(message.startswith(b"data: j{") and message.endswith(b"}\n\n"))
        self.assertEqual(message.count(b"\n"), 2)
        self.assertEqual(json.loads(message[7:])["text"], "a\n\nb")
        self.assertEqual(sound, b"data: a" + base64.b64encode(b"\x00\xff") + b"\n\n")
        self.assertEqual(beat, b": hb\n\n")
        self.assertEqual(json.loads(last[7:]), {"t": "_close", "code": 4001})

    async def test_nothing_follows_close(self):
        await asyncio.gather(self.pipe.close(1), self.pipe.close(2), self.pipe.send_json({}))
        await self.pipe.beat()
        self.assertEqual(self.response.chunks, [b'data: j{"t": "_close", "code": 1}\n\n'])
        self.assertTrue(self.pipe.ended)

    async def test_writes_never_overlap(self):
        await asyncio.gather(*(self.pipe.send_json({"n": n}) for n in range(5)), self.pipe.send_bytes(b"a"))
        self.assertFalse(self.response.overlapped)
        self.assertEqual(len(self.response.chunks), 6)

    async def test_lost_connection_ends_it_quietly(self):
        for problem in (ConnectionResetError(), RuntimeError("closed")):
            pipe = Pipe(self.response)
            self.response.fail = problem
            await pipe.beat()
            self.assertTrue(pipe.ended)
            self.assertFalse(pipe.take(1, []))
            self.assertEqual([m async for m in pipe.messages()], [])

    async def test_a_page_that_takes_nothing_ends_it(self):
        class Stuck:
            async def write(self, _data):
                await asyncio.Event().wait()

        pipe = Pipe(Stuck())
        with mock.patch.object(pipe_module, "WRITE_TIMEOUT", 0.01):
            await pipe.send_bytes(b"x")
        self.assertTrue(pipe.ended)

    async def test_counters(self):
        self.assertFalse(self.pipe.take(0, ["zero"]))
        self.assertFalse(self.pipe.take(2, ["early"]))
        self.assertTrue(self.pipe.take(1, ["one"]))
        self.assertTrue(self.pipe.take(1, ["again"]))
        self.assertFalse(self.pipe.take(3, ["gap"]))
        self.assertTrue(self.pipe.take(2, ["two"]))
        self.assertFalse(self.pipe.take(1, ["old"]))
        self.assertEqual(await self.drain(2), ["one", "two"])
        self.assertEqual(len(self.pipe._waiting), 0)

    async def test_ended_takes_nothing_even_a_retry(self):
        self.pipe.take(1, [])
        self.pipe.end()
        self.assertFalse(self.pipe.take(1, []))
        self.assertFalse(self.pipe.take(2, []))

    async def test_only_sound_is_dropped_when_too_much_waits(self):
        full = b"s" * MAX_WAITING
        self.pipe.take(1, [full, b"!", "text", None])
        self.assertEqual([m async for m in self.pipe.messages()], [full, "text"])
        self.pipe.take(2, [b"again"])
        self.assertEqual(await self.drain(1), [b"again"])

    async def test_a_flood_of_text_ends_it(self):
        with mock.patch("backend.pipe.MAX_TEXT_WAITING", 10):
            self.assertTrue(self.pipe.take(1, ["12345"]))
            self.assertTrue(self.pipe.take(2, ["12345"]))
            self.assertFalse(self.pipe.take(3, ["1"]))
        self.assertTrue(self.pipe.ended)

    async def test_messages_wait_and_stop_at_hang_up(self):
        got = []

        async def read():
            async for item in self.pipe.messages():
                got.append(item)

        reader = asyncio.create_task(read())
        await asyncio.sleep(0)
        self.pipe.take(1, [b"a"])
        await asyncio.sleep(0.001)
        self.assertEqual(got, [b"a"])
        self.pipe.take(2, ["b", None, "after"])
        await asyncio.wait_for(reader, 1)
        self.assertEqual(got, [b"a", "b"])

    async def test_says_for_the_log_how_it_stood(self):
        self.pipe.take(1, [b"a"])
        self.assertRegex(self.pipe.stood(), r"^open 0s, last down 0s ago, last up 0s ago, posts 1$")
        self.response.fail = ConnectionResetError()
        await self.pipe.beat()
        self.assertTrue(self.pipe.stood().endswith("write failed: ConnectionResetError"))

    async def test_end_wakes_the_reader(self):
        async def read():
            return [m async for m in self.pipe.messages()]

        reader = asyncio.create_task(read())
        await asyncio.sleep(0)
        self.pipe.end()
        self.assertEqual(await asyncio.wait_for(reader, 1), [])


if __name__ == "__main__":
    unittest.main()
