import io
import logging
import os
import sys
import unittest
import warnings
from unittest import mock

from backend import privacy
from backend.privacy import Scrubber, outbound, saved_secrets, short_home, start_logging

GOOGLE = "AIza" + "b" * 20
XAI = "xai-" + "c" * 16
OPENAI = "sk-" + "d" * 16
GITHUB = "ghp_" + "e" * 20
AWS = "AKIA" + "F" * 16
JWT = "eyJhbGci.eyJzdWIi.c2lnbmF0"


class Clock:
    now = 100.0

    def __call__(self):
        return self.now


class Known(unittest.TestCase):
    def test_longest_first_short_and_foreign_values_ignored(self):
        scrubber = Scrubber(lambda: ["abcdef", "abcdefgh", "12345", None, 7])
        self.assertEqual(scrubber.scrub("x abcdefgh y abcdef z 12345"), "x [secret] y [secret] z 12345")

    def test_read_once_per_refresh(self):
        clock, reads = Clock(), []
        scrubber = Scrubber(lambda: reads.append(1) or [f"value{len(reads)}"], refresh=5, clock=clock)
        self.assertEqual(scrubber.scrub("value1"), "[secret]")
        clock.now += 4.9
        self.assertEqual(scrubber.scrub("value2"), "value2")
        clock.now += 0.1
        self.assertEqual(scrubber.scrub("value2"), "[secret]")
        self.assertEqual(len(reads), 2)

    def test_failure_leaves_patterns_working(self):
        scrubber = Scrubber(mock.Mock(side_effect=RuntimeError))
        self.assertEqual(scrubber.scrub("hello " + GOOGLE), "hello [redacted]")

    def test_known_may_log(self):
        scrubber = Scrubber(lambda: [scrubber.scrub("reading")] and ["mysecret"])
        self.assertEqual(scrubber.scrub("mysecret"), "[secret]")

    def test_saved_secrets(self):
        env = {"KIROCREW_PROXY_SECRET": "proxy-one", "KIROCREW_GATEWAY_ORIGIN_PROOF": "proof-two"}
        with mock.patch.dict(os.environ, env):
            self.assertEqual(
                sorted(saved_secrets(lambda: {"grok": "saved-key", "x": None})()),
                ["proof-two", "proxy-one", "saved-key"],
            )
            self.assertEqual(len(saved_secrets(mock.Mock(side_effect=OSError))()), 2)


class Patterns(unittest.TestCase):
    def check(self, cases):
        for text, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(Scrubber().scrub(text), expected)

    def test_home_folders(self):
        self.check(
            [
                ("/Users/jo/app.py", "~/app.py"),
                ("at '/home/jo'", "at '~'"),
                (r"C:\Users\jo\app", r"~\app"),
                (r"C:\Users\Jo Doe\app", r"~\app"),
                (r"C:\\Users\\jo\\app", r"~\\app"),
            ]
        )

    def test_headers(self):
        self.check(
            [
                ("Authorization: Bearer abc", "Authorization: [redacted]"),
                ("{'Authorization': 'Bearer abc', 'A': 'b'}", "{'Authorization': '[redacted]', 'A': 'b'}"),
                ("Authorization: Basic abc then more", "Authorization: [redacted] then more"),
                ("Cookie: a=1; b=2; c=3", "Cookie: [redacted]"),
                ("set-cookie=sid=1; Path=/; HttpOnly", "set-cookie=[redacted]"),
                ("X-Goog-Api-Key: a", "X-Goog-Api-Key: [redacted]"),
                ("x-kirocrew-user=jo, status=500", "x-kirocrew-user=[redacted] status=500"),
            ]
        )

    def test_shapes(self):
        for secret in (GOOGLE, "xai-" + "c" * 12, OPENAI, AWS, "ASIA" + "F" * 16, JWT):
            self.check([(f"got {secret} here", "got [redacted] here")])
        for prefix in ("ghp_", "gho_", "ghu_", "ghs_", "ghr_"):
            self.check([(f"({prefix}{'e' * 20})", "([redacted])")])
        self.check([("Bearer abc.def", "Bearer [redacted]"), ("kv-ticket.abc, v1", "kv-ticket.[redacted], v1")])

    def test_shapes_below_their_length_stay(self):
        for text in (GOOGLE[:-1], "xai-" + "c" * 11, OPENAI[:-1], GITHUB[:-1], AWS[:-1], "risk-" + "d" * 16):
            self.check([(text, text)])

    def test_named_values(self):
        names = "api_key api-key apikey key token ticket nonce secret password sig signature"
        for name in names.split():
            self.check(
                [
                    (f"{name}=abc123", f"{name}=[redacted]"),
                    (f"{name.upper()}: abc123", f"{name.upper()}: [redacted]"),
                    (f'"{name}": "abc 123", "n": 1', f'"{name}": "[redacted]", "n": 1'),
                    (f"{name}=abc12", f"{name}=abc12"),
                ]
            )
        self.check(
            [
                ("/x?ticket=abcdef&page=1", "/x?ticket=[redacted]&page=1"),
                ("client_secret=abcdef accessToken=abcdef", "client_secret=[redacted] accessToken=[redacted]"),
                ("token=bcdefgh", "token=[redacted]"),
                ("token=b'abcdef'", "token=b'[redacted]'"),
                ("monkey: banana", "monkey: banana"),
                ("token=ab,cdefgh", "token=[redacted]"),
            ]
        )
        escaped = Scrubber().scrub(r'{\"token\": \"abcdef\"}')
        self.assertNotIn("abcdef", escaped)

    def test_runs(self):
        self.check(
            [
                ("a" * 32, "[redacted]"),
                ("a" * 31, "a" * 31),
                ("xY_-" * 10, "[redacted]"),
                ("xY_-" * 9 + "xyz", "xY_-" * 9 + "xyz"),
                ("-" * 60, "-" * 60),
            ]
        )

    def test_addresses(self):
        self.check(
            [
                ("to jo.doe+x@mail.example.com now", "to [email] now"),
                ("10.0.0.5:80 127.0.0.1:80 127.9.9.9 0.0.0.0", "[ip]:80 127.0.0.1:80 127.9.9.9 0.0.0.0"),
            ]
        )

    def test_what_must_survive(self):
        for text in (
            "ClientConnectorError: KeyError: 'token'",
            "HTTP 401 close code 1008",
            "v=0.2.0 build=0.2.0-1a2b3c4d5e",
            "gemini grok nova openai key ending abcd1234",
        ):
            self.check([(text, text)])

    def test_twice_changes_nothing(self):
        once = Scrubber(lambda: ["known-value"]).scrub(
            f"key=known-value token=abcdef Authorization: Bearer x {GOOGLE} jo@example.com"
        )
        self.assertEqual(Scrubber().scrub(once), once)

    def test_outbound(self):
        for secret in (GOOGLE, XAI, OPENAI, GITHUB, AWS, "Bearer " + "g" * 16):
            self.assertEqual(outbound(f"a {secret} b"), "a [redacted] b")
            self.assertEqual(outbound(secret[:-1]), secret[:-1])
        for name in ("AWS_SECRET_ACCESS_KEY=", 'aws_session_token: "', '"SecretAccessKey": "aws_secret_access_key = '):
            self.assertEqual(outbound(name + "abc/DEF+ghi0123456789"), name + "[redacted]")
        self.assertEqual(outbound("a github_pat_" + "B1_" * 10 + " b"), "a [redacted] b")
        own = "/Users/jo/x 10.0.0.5 jo@example.com password=hunter22"
        self.assertEqual(Scrubber().outbound(own), own)

    def test_short_home(self):
        self.assertEqual(short_home("/Users/jo/a/home/b/c"), "~/a/home/b/c")
        self.assertEqual(short_home("/opt/app"), "/opt/app")


class Logging(unittest.TestCase):
    def setUp(self):
        root = logging.getLogger()
        saved = (root.handlers[:], root.level, sys.stderr, privacy._Active.scrubber)
        root.handlers[:] = []
        self.err = sys.stderr = io.StringIO()

        def restore():
            logging.captureWarnings(False)
            root.handlers[:] = saved[0]
            root.setLevel(saved[1])
            sys.stderr = saved[2]
            privacy._Active.scrubber = saved[3]

        self.addCleanup(restore)

    def test_records_tracebacks_and_warnings(self):
        start_logging()
        try:
            raise ValueError("token=abcdef")
        except ValueError:
            logging.getLogger("app").exception("at %s", "/Users/jo/x")
        with warnings.catch_warnings():
            warnings.simplefilter("always")
            warnings.warn("key=abcdef", stacklevel=1)
        out = self.err.getvalue()
        self.assertRegex(out, r"^\d{4}-\d\d-\d\d \S+ app ERROR at ~/x\n")
        self.assertIn("ValueError: token=[redacted]", out)
        self.assertIn("py.warnings WARNING", out)
        self.assertNotIn("abcdef", out)

    def test_stderr_by_line(self):
        start_logging()
        self.assertEqual(sys.stderr.write("a token=abc"), 11)
        self.assertEqual(self.err.getvalue(), "")
        sys.stderr.write("def\nkey=")
        self.assertEqual(self.err.getvalue(), "a token=[redacted]\n")
        sys.stderr.writelines(["abc", "xyz"])
        sys.stderr.flush()
        self.assertEqual(self.err.getvalue(), "a token=[redacted]\nkey=[redacted]")
        self.assertFalse(hasattr(sys.stderr, "buffer"))
        self.assertFalse(sys.stderr.isatty())

    def test_second_call_only_swaps_the_scrubber(self):
        first = start_logging()
        wrapped = sys.stderr
        self.assertIs(start_logging(Scrubber(lambda: ["plainword"])), first)
        self.assertIs(sys.stderr, wrapped)
        logging.getLogger("app").info("one plainword")
        print("two plainword", file=sys.stderr)
        out = self.err.getvalue()
        self.assertEqual(out.count("[secret]"), 2)
        self.assertEqual(len(out.splitlines()), 2)
        start_logging()
        logging.getLogger("app").info("plainword")
        self.assertNotIn("plainword", self.err.getvalue())

    def test_replaces_a_plain_stderr_handler(self):
        logging.getLogger().addHandler(logging.StreamHandler(self.err))
        start_logging()
        logging.getLogger("app").info("key=abcdef")
        self.assertEqual(len(self.err.getvalue().splitlines()), 1)

    def test_own_stream(self):
        stream = io.StringIO()
        start_logging(stream=stream, level=logging.WARNING)
        self.assertIs(sys.stderr, self.err)
        logging.getLogger("app").info("no")
        logging.getLogger("app").warning("key=abcdef")
        self.assertTrue(stream.getvalue().endswith("app WARNING key=[redacted]\n"))
        self.assertEqual(len(stream.getvalue().splitlines()), 1)
        self.assertEqual(self.err.getvalue(), "")
