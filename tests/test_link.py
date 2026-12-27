import asyncio
import logging
import sys
import types
import unittest
from unittest import mock

from backend.providers import make_link, model_key
from backend.providers.link import Ended, Fault, Link, Words, usage_key
from backend.providers.socket_link import Recent, SocketLink, websocket, why
from tests.fakes import KEY, Dialer, FakeSocket, events, setup, soon


class Plain(SocketLink):
    name, vendor = "plain", "Plain"

    def _url(self):
        return "wss://vendor.test/"

    async def _begin(self, socket):
        await self._put(socket, {"hello": self.language})

    async def _read(self, message):
        return [Words("assistant", message["say"])] if "say" in message else []


class Closed(Exception):
    def __init__(self, code=None, reason="", rcvd=False, text=""):
        super().__init__(text)
        if rcvd:
            self.rcvd = types.SimpleNamespace(code=code, reason=reason)
        else:
            self.close_code, self.close_reason = code, reason


class Shape(unittest.IsolatedAsyncioTestCase):
    def test_key_is_not_in_repr(self):
        self.assertNotIn(KEY, repr(setup()))

    def test_usage_key(self):
        self.assertEqual(usage_key("gemini", "models/gemini-x"), "gemini/gemini-x")
        self.assertEqual(usage_key("openai", "gpt"), "openai/gpt")

    def test_factory(self):
        for name in ("gemini", "grok", "openai"):
            self.assertEqual(make_link(name, setup()).name, name)
        with self.assertRaises(ValueError):
            make_link("other", setup())

    def test_model_keys(self):
        self.assertEqual([model_key(name) for name in ("gemini", "grok", "openai", "other", "")],
                         ["gemini/gemini-4-live", "grok/grok-voice-3.0", "openai/gpt-realtime-2.1", "", ""])

    async def test_defaults(self):
        link = Link()
        await link.quiet()
        for call in (link.open, link.close, link.renew, link.rest, lambda: link.hear(b""), lambda: link.note(""),
                     lambda: link.answer("1", "a", ""), lambda: link.speak("pl")):
            with self.assertRaises(NotImplementedError):
                await call()
        with self.assertRaises(NotImplementedError):
            link.stream()

    async def test_typed_is_a_note_that_says_so(self):
        link = Link()
        link.note = mock.AsyncMock()
        await link.typed("open the door")
        said = link.note.await_args.args[0]
        self.assertIn("typed", said)
        self.assertTrue(said.endswith("open the door"))


class Why(unittest.TestCase):
    def test_close_code_and_reason(self):
        self.assertEqual(why(Closed(1008, "r" * 101, rcvd=True)), "Closed 1008 " + "r" * 100)
        self.assertEqual(why(Closed(1011, "bad")), "Closed 1011 bad")
        self.assertEqual(why(Closed(1006)), "Closed 1006")

    def test_message(self):
        self.assertEqual(why(ValueError("m" * 121)), "ValueError: " + "m" * 120)
        self.assertEqual(why(TimeoutError()), "TimeoutError")

    def test_recent_keeps_the_newest(self):
        recent = Recent(2)
        for item in "abc":
            recent.add(item)
        self.assertEqual([item in recent for item in "abc"], [False, True, True])


class Connection(unittest.IsolatedAsyncioTestCase):
    async def start(self, *sockets):
        self.dial = Dialer(*sockets)
        link = Plain(setup(), self.dial)
        await link.open()
        return link

    async def test_open_sends_the_setup_and_the_key_only_in_the_header(self):
        socket = FakeSocket()
        await self.start(socket)
        self.assertEqual(socket.sent, [{"hello": "en-US"}])
        self.assertEqual(self.dial.calls, [("wss://vendor.test/", {"Authorization": f"Bearer {KEY}"})])

    async def test_open_failure_is_readable_and_without_the_key(self):
        with self.assertRaisesRegex(ConnectionError, "Plain: OSError: no route"):
            await self.start(OSError("no route"))
        for error in (ValueError(f"bad header {KEY}"), ValueError("x" * 115 + KEY), Closed(1008, KEY, rcvd=True),
                      Closed(1008, KEY)):
            with self.assertRaises(ConnectionError) as caught:
                await self.start(error)
            self.assertNotIn(KEY[:4], str(caught.exception))

    async def test_failed_setup_closes_the_socket(self):
        socket = FakeSocket()
        socket.send_error = OSError("gone")
        with self.assertRaises(ConnectionError):
            await self.start(socket)
        self.assertTrue(socket.closed)

    async def test_normal_end_and_unreadable_messages(self):
        socket = FakeSocket()
        link = await self.start(socket)
        got = await events(link, socket, "{", "[1]", "3", b"\xff\xfe", "[" * 200_000, {"say": "hi"})
        self.assertEqual(got, [Words("assistant", "hi")])
        self.assertTrue(socket.closed)

    async def test_break_gives_one_fault(self):
        socket = FakeSocket()
        link = await self.start(socket)
        got = await events(link, socket, Closed(1011, "server trouble", rcvd=True))
        self.assertEqual(got, [Fault("connection error: Closed 1011 server trouble")])

    async def test_send_without_a_connection(self):
        link = Plain(setup(), Dialer())
        with self.assertRaisesRegex(ConnectionError, "Plain"):
            await link._send({})
        self.assertFalse(await link._send_now({}))

    async def test_send_failure_names_the_vendor(self):
        socket = FakeSocket()
        link = await self.start(socket)
        socket.send_error = OSError("gone")
        with self.assertRaisesRegex(ConnectionError, "Plain: OSError: gone"):
            await link._send_now({})

    async def test_renew_in_the_middle_of_a_stream(self):
        first, second = FakeSocket(), FakeSocket()
        link = await self.start(first, second)
        stream = link.stream()
        first.give({"say": "one"}, {"say": "too late"})
        self.assertEqual(await soon(anext(stream)), Words("assistant", "one"))
        await link.renew()
        self.assertTrue(first.closed)
        second.give({"say": "two"}, None)
        self.assertEqual([event async for event in stream], [Words("assistant", "two"), Ended()])

    async def test_renew_while_the_stream_waits(self):
        first, second = FakeSocket(), FakeSocket()
        link = await self.start(first, second)
        waiting = asyncio.create_task(anext(link.stream()))
        await asyncio.sleep(0)
        await link.renew()
        second.give({"say": "two"})
        self.assertEqual(await soon(waiting), Words("assistant", "two"))

    async def test_sending_during_renew(self):
        first, second = FakeSocket(), FakeSocket()
        link = await self.start(first)
        gate = asyncio.Event()

        async def slow(_url, _headers):
            await gate.wait()
            return second

        link._connect = slow
        renewing = asyncio.create_task(link.renew())
        await asyncio.sleep(0.01)
        self.assertFalse(await link._send_now({"dropped": 1}))
        waiting = asyncio.create_task(link._send({"kept": 1}))
        await asyncio.sleep(0)
        gate.set()
        await soon(asyncio.gather(renewing, waiting))
        self.assertEqual(second.sent, [{"hello": "en-US"}, {"kept": 1}])

    async def test_rest_and_going_on(self):
        first, second = FakeSocket(), FakeSocket({"say": "again"})
        link = Plain(setup(), Dialer(first, second))
        await link.open()
        stream = link.stream()
        waiting = asyncio.create_task(anext(stream))
        await asyncio.sleep(0)
        await soon(link.rest())
        await asyncio.sleep(0.01)
        self.assertTrue(first.closed)
        self.assertFalse(waiting.done(), "the stream waits, it does not end")
        await soon(link.renew())
        self.assertEqual((await soon(waiting)).text, "again")

    async def test_closing_while_it_rests_ends_the_stream(self):
        link = Plain(setup(), Dialer(FakeSocket()))
        await link.open()
        await link.rest()
        waiting = asyncio.create_task(anext(link.stream()))
        await asyncio.sleep(0)
        await link.close()
        self.assertEqual(await soon(waiting), Ended())
        await link.rest()

    async def test_failed_renew_raises_and_ends_the_stream(self):
        first = FakeSocket()
        link = await self.start(first, OSError("no route"))
        with self.assertRaises(ConnectionError):
            await link.renew()
        self.assertEqual([event async for event in link.stream()],
                         [Fault("connection error: Plain: OSError: no route"), Ended()])

    async def test_close_never_raises_and_ends_without_a_fault(self):
        socket = FakeSocket()
        link = await self.start(socket)
        waiting = asyncio.create_task(anext(link.stream()))
        await asyncio.sleep(0)
        await link.close()
        await link.close()
        self.assertEqual(await soon(waiting), Ended())
        with self.assertRaises(ConnectionError):
            await link.renew()

        broken = FakeSocket()
        link = await self.start(broken)
        broken.close = mock.AsyncMock(side_effect=OSError)
        await link.close()

    async def test_close_while_connecting(self):
        socket, gate = FakeSocket(), asyncio.Event()

        async def slow(_url, _headers):
            await gate.wait()
            return socket

        link = Plain(setup(), slow)
        opening = asyncio.create_task(link.open())
        await asyncio.sleep(0)
        await link.close()
        gate.set()
        with self.assertRaises(ConnectionError):
            await soon(opening)
        self.assertTrue(socket.closed)

    async def test_real_connector_arguments(self):
        connect = mock.AsyncMock(return_value="socket")
        client = types.ModuleType("websockets.asyncio.client")
        client.connect = connect
        modules = {"websockets": types.ModuleType("websockets"),
                   "websockets.asyncio": types.ModuleType("websockets.asyncio"), "websockets.asyncio.client": client}
        with mock.patch.dict(sys.modules, modules):
            self.assertEqual(await websocket("wss://a", {"h": "v"}), "socket")
        options = connect.await_args.kwargs
        self.assertEqual((options["additional_headers"], options["max_size"], options["open_timeout"]),
                         ({"h": "v"}, 8 * 1024 * 1024, 15))
        self.assertFalse(options["logger"].isEnabledFor(logging.DEBUG))
