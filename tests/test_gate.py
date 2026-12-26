import dataclasses
import hashlib
import json
import unittest

from multidict import CIMultiDict

from backend.gate import Gate
from tests.signer import encode, mac, principal, signed_headers

SECRET = "test-secret"
NOW = 1_800_000_000
POST = ("POST", "/api/call?mode=talk&x=%20a", b'{"a":1}')
V2, NONCE, PRINCIPAL = "X-KiroCrew-Proxy-V2", "X-KiroCrew-Proxy-Nonce", "X-KiroCrew-Principal"


class GateCase(unittest.TestCase):
    def setUp(self):
        self.now, self.ticks = float(NOW), 100.0
        self.gate = self.make()

    def make(self, secret=SECRET, origin="http://127.0.0.1:7777"):
        return Gate(secret, origin, now=lambda: self.now, clock=lambda: self.ticks)

    def headers(self, **kw):
        return signed_headers(SECRET, *POST, **({"now": NOW} | kw))


class Signed(GateCase):
    def refused(self, headers, request=POST):
        self.assertFalse(self.gate.signed(headers, *request))

    def test_right_signature(self):
        self.assertTrue(self.gate.signed(self.headers(), *POST))

    def test_header_names_in_any_case(self):
        lower = {k.lower(): v for k, v in self.headers().items()}
        self.assertTrue(self.gate.signed(lower, *POST))
        self.assertTrue(self.gate.signed(CIMultiDict(self.headers()), *POST))

    def test_no_secret(self):
        for secret in ("", None):
            gate = self.make(secret)
            headers = signed_headers("", *POST, now=NOW)
            self.assertFalse(gate.signed(headers, *POST))
            self.assertIsNone(gate.claim(headers, *POST))
            self.assertIsNone(gate.issue_ticket())

    def test_other_secret(self):
        self.refused(signed_headers("other", *POST, now=NOW))

    def test_missing_headers(self):
        self.refused({})
        for name in (V2, NONCE):
            headers = self.headers()
            del headers[name]
            self.refused(headers)

    def test_header_given_twice(self):
        for name in (V2, NONCE):
            headers = CIMultiDict(self.headers())
            headers.add(name, headers[name])
            self.refused(headers)

    def test_changed_request(self):
        method, target, body = POST
        for request in (("PUT", target, body), (method, target + "&y=1", body), (method, "/api/call", body),
                        (method, target.replace("%20", " "), body), (method, target, body + b" ")):
            self.refused(self.headers(), request)

    def test_changed_nonce_or_time(self):
        self.refused(self.headers() | {NONCE: "0" * 32})
        headers = self.headers()
        self.refused(headers | {V2: f"{NOW + 1}:" + headers[V2].split(":")[1]})

    def sign(self, stamp, nonce):
        body_hash = hashlib.sha256(POST[2]).hexdigest()
        return mac(SECRET, f"v2:{stamp}:{nonce}:{POST[0]}:{POST[1]}:{body_hash}")

    def test_malformed_even_when_signed(self):
        good = "a" * 32
        arabic = str(NOW).translate({ord("0") + i: 0x660 + i for i in range(10)})
        for stamp in ("", "x", "-5", f"+{NOW}", f" {NOW}", f"{NOW}.0", arabic, f"{NOW}".zfill(13)):
            with self.subTest(stamp=stamp):
                self.refused({V2: f"{stamp}:{self.sign(stamp, good)}", NONCE: good})
        for nonce in ("", "a" * 31, "a" * 33, "A" * 32, "g" * 32, "a" * 32 + "\n", "é" * 32):
            with self.subTest(nonce=nonce):
                self.refused({V2: f"{NOW}:{self.sign(NOW, nonce)}", NONCE: nonce})

    def test_malformed_signature(self):
        headers = self.headers()
        digest = headers[V2].split(":")[1]
        for value in ("", str(NOW), f"{NOW}:", f"{NOW}:{digest[:-1]}", f"{NOW}:{digest}0", f"{NOW}:{digest}\n",
                      f"{NOW}:{digest.upper()}", f"{NOW}:{'é' * 64}", f"{NOW}:{digest}:x", digest):
            with self.subTest(value=value):
                self.refused(headers | {V2: value})

    def test_twelve_digit_time_is_allowed(self):
        stamp, nonce = str(NOW).zfill(12), "b" * 32
        self.assertTrue(self.gate.signed({V2: f"{stamp}:{self.sign(stamp, nonce)}", NONCE: nonce}, *POST))

    def test_time_window(self):
        for away in (60, -60):
            self.assertTrue(self.gate.signed(self.headers(now=NOW + away), *POST))
        for away in (61, -61):
            self.refused(self.headers(now=NOW + away))

    def test_target_that_is_not_text(self):
        self.refused(self.headers(), ("POST", "/\ud800", b""))

    def test_replay(self):
        headers = self.headers()
        self.assertTrue(self.gate.signed(headers, *POST))
        self.refused(headers)

    def test_same_nonce_in_a_new_signature(self):
        self.assertTrue(self.gate.signed(self.headers(nonce="c" * 32), *POST))
        self.refused(self.headers(nonce="c" * 32, now=NOW + 1))

    def test_replay_of_a_time_ahead_stays_refused_for_its_whole_window(self):
        headers = self.headers(now=NOW + 60)
        self.assertTrue(self.gate.signed(headers, *POST))
        self.now = NOW + 120
        self.refused(headers)

    def test_nonce_is_forgotten_after_its_window(self):
        self.assertTrue(self.gate.signed(self.headers(nonce="c" * 32), *POST))
        self.now = NOW + 61
        self.assertTrue(self.gate.signed(self.headers(nonce="c" * 32, now=NOW + 61), *POST))

    def test_wrong_signature_does_not_use_up_the_nonce(self):
        self.refused(self.headers(nonce="d" * 32) | {V2: f"{NOW}:{'0' * 64}"})
        self.assertTrue(self.gate.signed(self.headers(nonce="d" * 32), *POST))

    def test_full_memory_refuses_until_ids_expire(self):
        for i in range(4096):
            self.assertTrue(self.gate.signed(self.headers(nonce=f"{i:032x}"), *POST))
        self.refused(self.headers())
        self.assertIsNotNone(self.gate.claim(self.headers(), *POST))  # its memory is another one
        self.now = NOW + 61
        self.assertTrue(self.gate.signed(self.headers(now=NOW + 61), *POST))


class Claims(GateCase):
    GOOD = {"version": 1, "kind": "owner-session", "ownerId": "me", "issuedAt": NOW, "requestId": "a" * 32}

    def claim(self, headers, request=POST):
        return self.gate.claim(headers, *request)

    def of(self, payload, issued_at=NOW):
        text = payload if isinstance(payload, str) else encode(payload)
        return {PRINCIPAL: principal(SECRET, *POST, text, issued_at)}

    def test_owner(self):
        claim = self.claim(self.headers(owner="me", request_id="e" * 32))
        self.assertEqual((claim.kind, claim.owner_id, claim.issued_at, claim.request_id),
                         ("owner-session", "me", NOW, "e" * 32))
        self.assertTrue(claim.is_owner)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            claim.kind = "none"

    def test_others_are_not_the_owner(self):
        for kind in ("app-token", "agent-tool", "none"):
            claim = self.claim(self.headers(kind=kind))
            self.assertEqual((claim.kind, claim.owner_id, claim.is_owner), (kind, "", False))

    def test_missing_or_doubled_header(self):
        self.assertIsNone(self.claim({}))
        headers = CIMultiDict(self.headers())
        headers.add(PRINCIPAL, headers[PRINCIPAL])
        self.assertIsNone(self.claim(headers))

    def test_other_secret(self):
        self.assertIsNone(self.claim(signed_headers("other", *POST, now=NOW)))

    def test_changed_request(self):
        method, target, body = POST
        for request in (("PUT", target, body), (method, target + "1", body), (method, target, b"")):
            self.assertIsNone(self.claim(self.headers(), request))

    def test_changed_payload(self):
        given = self.headers()[PRINCIPAL].split(".")[1]
        self.assertIsNone(self.claim({PRINCIPAL: encode(self.GOOD) + "." + given}))

    def test_malformed_header(self):
        good = self.of(self.GOOD)[PRINCIPAL]
        payload, digest = good.split(".")
        for value in ("", ".", payload, f"{payload}.", f".{digest}", f"{payload}.{digest}.x", good + "\n", good[:-1],
                      f"{payload}.{digest.upper()}", f"{payload}.{'é' * 64}", f"é{good}", good + "0"):
            with self.subTest(value=value):
                self.assertIsNone(self.claim({PRINCIPAL: value}))
        self.assertIsNotNone(self.claim({PRINCIPAL: good}))

    def test_fields(self):
        for change in (
            {"version": 2}, {"version": True}, {"version": 1.0}, {"version": "1"},
            {"kind": "admin"}, {"kind": "admin", "ownerId": ""}, {"kind": "", "ownerId": ""}, {"kind": None}, {"kind": ["none"]},
            {"ownerId": ""}, {"ownerId": None}, {"ownerId": 5}, {"ownerId": "x" * 257},
            {"kind": "app-token"}, {"kind": "agent-tool"}, {"kind": "none"},  # these must have no owner
            {"requestId": "a" * 31}, {"requestId": "A" * 32}, {"requestId": None}, {"requestId": "a" * 32 + "\n"},
            {"extra": 1},
        ):
            with self.subTest(change=change):
                self.assertIsNone(self.claim(self.of(self.GOOD | change)))
        for name in self.GOOD:
            with self.subTest(missing=name):
                self.assertIsNone(self.claim(self.of({k: v for k, v in self.GOOD.items() if k != name})))
        self.assertIsNotNone(self.claim(self.of(self.GOOD | {"ownerId": "x" * 256})))

    def test_issued_at_type(self):
        for issued in (True, float(NOW), str(NOW), None, -1, 10**400):
            with self.subTest(issued=str(issued)[:20]):
                self.assertIsNone(self.claim(self.of(self.GOOD | {"issuedAt": issued}, issued)))
        self.now = 1.0
        self.assertIsNone(self.claim(self.of(self.GOOD | {"issuedAt": True}, True)))
        self.assertIsNone(self.claim(self.of(self.GOOD | {"issuedAt": True}, 1)))

    def test_payload_that_is_not_the_object(self):
        twice = json.dumps(self.GOOD)[:-1] + ', "kind": "owner-session"}'
        for raw in (b"", b"[]", b"null", b"1", b"{", b"\xff\xfe", b"[" * 2500, twice.encode()):
            with self.subTest(raw=raw[:20]):
                self.assertIsNone(self.claim(self.of(encode(raw))))

    def test_base64_is_strict(self):
        text = encode(self.GOOD | {"ownerId": "me2"})
        self.assertNotEqual(len(text) % 4, 0)  # so there is padding to add and a spare bit to set
        self.assertIsNone(self.claim(self.of(text + "=" * (-len(text) % 4))))
        self.assertIsNone(self.claim(self.of(text[:5] + "+" + text[5:])))
        self.assertIsNone(self.claim(self.of(text[:5] + "\n" + text[5:])))
        self.assertIsNone(self.claim(self.of("abcde")))
        alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
        spare_bit = text[:-1] + alphabet[alphabet.index(text[-1]) | 1]
        self.assertNotEqual(spare_bit, text)
        self.assertIsNone(self.claim(self.of(spare_bit)))
        self.assertIsNotNone(self.claim(self.of(text)))

    def test_size_limit(self):
        def padded(size):
            text = json.dumps(self.GOOD)
            return self.of(encode((text + " " * (size - len(text))).encode()))
        fits, over = padded(3021), padded(3024)   # 4028 and 4032 characters before the 65 of the signature
        self.assertLessEqual(len(fits[PRINCIPAL]), 4096)
        self.assertGreater(len(over[PRINCIPAL]), 4096)
        self.assertIsNone(self.claim(over))
        self.assertIsNotNone(self.claim(fits))

    def test_time_window(self):
        for away in (60, -60):
            self.assertIsNotNone(self.claim(self.headers(now=NOW + away)))
        for away in (61, -61):
            self.assertIsNone(self.claim(self.headers(now=NOW + away)))

    def test_replay(self):
        headers = self.headers()
        self.assertIsNotNone(self.claim(headers))
        self.assertIsNone(self.claim(headers))
        self.assertTrue(self.gate.signed(headers, *POST))  # the nonce is remembered apart

    def test_request_id_and_nonce_memories_are_separate(self):
        self.assertTrue(self.gate.signed(self.headers(nonce="f" * 32), *POST))
        self.assertIsNotNone(self.claim(self.headers(request_id="f" * 32)))

    def test_wrong_signature_does_not_use_up_the_id(self):
        bad = self.headers(request_id="f" * 32)
        bad[PRINCIPAL] = bad[PRINCIPAL].split(".")[0] + "." + "0" * 64
        self.assertIsNone(self.claim(bad))
        self.assertIsNotNone(self.claim(self.headers(request_id="f" * 32)))

    def test_full_memory_refuses(self):
        for i in range(4096):
            self.assertIsNotNone(self.claim(self.headers(request_id=f"{i:032x}")))
        self.assertIsNone(self.claim(self.headers()))
        self.now = NOW + 61
        self.assertIsNotNone(self.claim(self.headers(now=NOW + 61)))


class Tickets(GateCase):
    def test_works_once(self):
        ticket = self.gate.issue_ticket()
        self.assertRegex(ticket, r"^[A-Za-z0-9_-]{43}$")
        self.assertTrue(self.gate.redeem_ticket(ticket))
        self.assertFalse(self.gate.redeem_ticket(ticket))

    def test_only_a_digest_is_kept(self):
        ticket = self.gate.issue_ticket()
        self.assertNotIn(ticket, repr(vars(self.gate)))

    def test_lifetime(self):
        first, second = self.gate.issue_ticket(), self.gate.issue_ticket()
        self.ticks += 29.9
        self.assertTrue(self.gate.redeem_ticket(first))
        self.ticks += 0.2
        self.assertFalse(self.gate.redeem_ticket(second))
        self.ticks -= 10
        self.assertFalse(self.gate.redeem_ticket(second))  # used up by the late attempt

    def test_unknown(self):
        self.gate.issue_ticket()
        for ticket in ("", "x", "é", "\ud800", None, 5, b"x"):
            self.assertFalse(self.gate.redeem_ticket(ticket))

    def test_at_most_64(self):
        tickets = [self.gate.issue_ticket() for _ in range(64)]
        self.assertEqual(len(set(tickets)), 64)
        self.assertIsNone(self.gate.issue_ticket())
        self.gate.redeem_ticket(tickets[0])
        self.assertIsNotNone(self.gate.issue_ticket())
        self.assertIsNone(self.gate.issue_ticket())
        self.ticks += 30
        self.assertIsNotNone(self.gate.issue_ticket())

    def test_from_protocols(self):
        for value, ticket in (("kv.v1, kv-ticket.abc", "abc"), ("kv-ticket.abc,kv.v1", "abc"),
                              ("kv.v1, kv-ticket.a, kv-ticket.b", "a"), ("kv-ticket.abc", ""), ("kv.v1", ""),
                              ("kv.v2, kv-ticket.abc", ""), ("kv.v1, KV-ticket.abc", ""), ("", ""), (None, "")):
            with self.subTest(value=value):
                self.assertEqual(self.gate.ticket_from(value), ticket)


class Origin(GateCase):
    def test_allowed(self):
        for own in ("http://127.0.0.1:7777", "http://localhost:7777", "http://localhost:7777/"):
            gate = self.make(origin=own)
            self.assertTrue(gate.origin_ok("http://localhost:7777"))
            self.assertTrue(gate.origin_ok("http://localhost:7777/"))

    def test_refused(self):
        for origin in (None, "", "null", "https://localhost:7777", "http://127.0.0.1:7777", "http://[::1]:7777",
                       "http://localhost", "http://localhost:7778", "http://localhost:77777", "http://localhost:x",
                       "http://evil.example:7777", "http://localhost.evil.example:7777", "http://a@localhost:7777",
                       "http://localhost:7777@evil.example", "http://localhost:7777/a", "http://localhost:7777?",
                       "http://localhost:7777/?a", "http://localhost:7777#", "http://localhost:7777/#a",
                       "http://localhost:7777\n", " http://localhost:7777", "http://[", "http://localhost:٧٧٧٧", 5):
            with self.subTest(origin=origin):
                self.assertFalse(self.gate.origin_ok(origin))

    def test_unusable_gateway_origin_refuses_everyone(self):
        for own in ("", None, 5, "localhost:7777", "https://localhost:7777", "http://localhost", "http://localhost:0",
                    "http://localhost:99999", "http://localhost:x", "http://10.0.0.5:7777", "http://a@localhost:7777",
                    "http://localhost:7777/x", "http://localhost:7777?x", "http://localhost:7777#x", "http://["):
            with self.subTest(own=own):
                gate = self.make(origin=own)
                for origin in ("http://localhost:7777", "http://localhost", "", "/", None):
                    self.assertFalse(gate.origin_ok(origin))
