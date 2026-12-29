"""The owner's own press on an approval. It reaches exactly the request that was shown, and nothing of the voice leads there."""
import ast
import json
import unittest
from pathlib import Path

from backend import board
from backend.approvals import Approvals
from backend.slots import MAX_REQUEST, approval_of, list_row

from tests.test_crew import CrewCase
from tests.test_orchestrator import Base
from tests.test_web import WebCase

BACKEND = Path(__file__).parents[1] / "backend"
PATH = "/api/chat/slots/chat-7/approve"
PRESS = "press-0001"


def raw(**more):
    info = {"origin": "native", "tool": "Run the migration", "tool_kind": "execute", "tool_purpose": "The new column is needed.",
            "tool_input": '{\n  "command": "make migrate"\n}', "request_id": "r1", "request_mid": "m1"}
    row = {"key": "chat-7", "title": "Database move", "origin": "user", "app": "", "mode": "", "pending_approval": True}
    return row | {k: v for k, v in more.items() if k not in info or k == "origin_of_row"} | {
        "pending_approval_info": info | {k: v for k, v in more.items() if k in info}}


class WhatIsShown(unittest.TestCase):
    def test_the_whole_request(self):
        long = "x" * (MAX_REQUEST - 2000)
        shown = approval_of(raw(tool_input=long))
        self.assertEqual((shown["input"], shown["tool"], shown["purpose"], shown["here"]), (long, "Run the migration", "The new column is needed.", True))

    def test_every_change_gives_another_mark(self):
        marks = [approval_of(raw(**more))["mark"] for more in (
            {}, {"tool": "x"}, {"tool_input": "make migrate "}, {"tool_kind": "x"}, {"tool_purpose": ""}, {"request_id": "r2"}, {"request_mid": "m2"})]
        self.assertEqual(len(set(marks)), len(marks))
        self.assertEqual(marks[0], approval_of(raw())["mark"])

    def test_text_beyond_what_is_shown_changes_the_mark_and_takes_the_buttons_away(self):
        one, two = (approval_of(raw(tool_input="x" * MAX_REQUEST + end)) for end in ("a", "b"))
        self.assertNotEqual(one["mark"], two["mark"])
        self.assertFalse(one["here"])

    def test_only_sessions_that_an_app_may_answer(self):
        def here(**more):
            return approval_of(raw() | more)["here"]
        self.assertTrue(here(linked_session_key="dashboard:chat-7"))
        self.assertTrue(here(app="kiro-voice", origin="app"))
        for more in ({"mode": "member"}, {"app": "other"}, {"executor": "remote"}, {"origin": "cron"}, {"linked_session_key": "slack:1"}, {"app": "kiro-voice", "linked_session_key": "slack:1"}):
            with self.subTest(more):
                self.assertFalse(here(**more))
        for info in ({"request_id": ""}, {"request_mid": None}, {"tool": "", "tool_input": ""}):
            with self.subTest(info):
                self.assertFalse(approval_of(raw(**info))["here"])
        spawn = raw()
        spawn["pending_approval_info"]["origin"] = "spawn"
        self.assertFalse(approval_of(spawn)["here"])
        for nothing in (None, {}, "x"):
            self.assertIsNone(approval_of({"pending_approval_info": nothing}))

    def test_the_page_gets_no_ids(self):
        view = board.approval_view(list_row(raw()))
        self.assertEqual(set(view), {"mark", "tool", "kind", "purpose", "input", "here"})
        self.assertIsNone(board.approval_view(list_row(raw() | {"pending_approval": False})))


class APress(CrewCase):
    def setUp(self):
        super().setUp()
        self.approvals = Approvals(self.crew)
        self.waits(raw())
        self.gateway.on("POST " + PATH, (200, {"ok": True, "decision": {"outcome": "approved"}}))
        self.mark = approval_of(raw())["mark"]

    def waits(self, *rows):
        self.gateway.on("GET /api/chat/slots", (200, list(rows)))

    def sent(self):
        return [c["json"] for c in self.gateway.calls if c["what"].endswith("/approve")]

    async def refused(self, code, mark=None, **more):
        got = await self.approvals.answer("chat-7", mark or self.mark, more.get("allow", True), more.get("press", PRESS))
        self.assertEqual(got.get("code"), code, got)
        return got

    async def test_it_names_the_request_that_was_shown(self):
        self.assertEqual(await self.approvals.answer("dashboard:chat-7", self.mark, True, PRESS), {"status": "allowed"})
        self.gateway.on("POST " + PATH, (200, {"ok": True}))
        self.assertEqual(await self.approvals.answer("chat-7", self.mark, False, "press-0002"), {"status": "rejected"})
        same = {"origin": "native", "request_id": "r1", "request_mid": "m1"}
        self.assertEqual(self.sent(), [{"action": "approved", "response_id": PRESS, **same}, {"action": "rejected_once", "response_id": "press-0002", **same}])

    async def test_a_request_that_changed_or_went_is_not_answered(self):
        for rows, code in (([raw(tool_input="rm -r data")], "changed"), ([raw(request_id="r2")], "changed"), ([raw(request_mid="m2")], "changed"),
                           ([{"key": "chat-7", "title": "x"}], "gone"), ([], "gone"), ([raw() | {"key": "chat-8"}], "gone")):
            self.waits(*rows)
            await self.refused(code)
        self.waits(raw() | {"mode": "member"})
        await self.refused("not_here")
        self.assertEqual(self.sent(), [])

    async def test_a_press_that_is_none(self):
        await self.refused("invalid", press="")
        await self.refused("invalid", press="a b c d e")
        self.assertEqual(await self.approvals.answer("chat-7", "", True, PRESS), {"error": "That is not a press on a card.", "code": "invalid"})
        self.assertEqual(self.gateway.calls, [])

    async def test_what_kiro_crew_says(self):
        for status, code, ours in ((409, "already_resolved", "gone"), (404, "approval_not_pending", "gone"), (404, "slot_not_found", "not_here"),
                                   (400, "deny_override_card_answer", "not_here"), (403, "session_approval_not_granted", "not_allowed"), (500, "", "failed")):
            with self.subTest(code):
                self.gateway.on("POST " + PATH, (status, {"code": code}))
                await self.refused(ours)
        self.gateway.on("POST " + PATH, OSError("away"))
        self.assertIn("not known", (await self.refused("failed"))["error"])
        self.gateway.on("GET /api/chat/slots", OSError("away"))
        self.assertIn("Nothing was sent", (await self.refused("offline"))["error"])

    async def test_answered_the_other_way_elsewhere(self):
        self.gateway.on("POST " + PATH, (200, {"ok": True, "decision": {"outcome": "rejected_once"}}))
        self.assertIn("rejected once", (await self.refused("gone"))["error"])


class TheRoute(WebCase):
    async def test_only_a_clear_answer(self):
        asked = []

        async def answer(*args):
            asked.append(args)
            return {"status": "allowed"}
        self.services.approvals.answer = answer
        given = {"session": "chat-7", "mark": "m", "press": PRESS}
        for bad in ("", "yes", True, None):
            await self.assert_code(400, "invalid", "POST", "/api/approvals", given | {"answer": bad})
        self.assertEqual(asked, [])
        self.assertEqual((await self.ask("POST", "/api/approvals", given | {"answer": "allow"}))[0], 200)
        await self.ask("POST", "/api/approvals", given | {"answer": "reject"})
        self.assertEqual(asked, [("chat-7", "m", True, PRESS), ("chat-7", "m", False, PRESS)])
        self.assertIn("look_again", self.desk.asked, "the page sees at once how things stand")

    async def test_a_refusal_has_its_reason(self):
        async def answer(*_):
            return {"error": "The request changed.", "code": "changed"}
        self.services.approvals.answer = answer
        await self.assert_code(409, "changed", "POST", "/api/approvals", {"session": "s", "mark": "m", "press": PRESS, "answer": "allow"})


class NeverTheVoice(unittest.TestCase):
    def test_only_the_page_route_reaches_it(self):
        for file in BACKEND.glob("*.py"):
            text = file.read_text(encoding="utf-8")
            names = {a.name.split(".")[-1] for n in ast.walk(ast.parse(text)) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
            names |= {(n.module or "").split(".")[-1] for n in ast.walk(ast.parse(text)) if isinstance(n, ast.ImportFrom)}
            with self.subTest(file.name):
                self.assertEqual(bool(names & {"approvals", "Approvals"}), file.name == "web.py")
                self.assertEqual("/approve\"" in text or "rejected_once" in text, file.name == "approvals.py")
        web = (BACKEND / "web.py").read_text(encoding="utf-8")
        self.assertEqual(web.count("approvals.answer("), 1)
        self.assertEqual(web.count("services.approvals"), 1)

    def test_no_tool_is_for_it(self):
        from backend.orchestrator import ORCHESTRATOR_TOOLS
        from backend.talk_tools import TOOLS
        for tool in (*ORCHESTRATOR_TOOLS, *TOOLS):
            self.assertNotRegex(json.dumps(tool), r'"[a-z_]*(approv|allow|permit)[a-z_]*":|"name": "[a-z_]*(approv|allow|reject|permit)')


class OnTheDesk(Base):
    async def shows(self, row):
        async def rows():
            return [list_row(row)]
        self.gw.list_slots = rows
        await self.o.look_again()
        view = self.o.view()
        return (view["tasks"] or view["sessions"])[0]

    async def test_the_view_has_it_and_a_new_request_comes_back_after_a_dismissal(self):
        shown = await self.shows(raw())
        self.assertEqual(shown["approval"]["input"], raw()["pending_approval_info"]["tool_input"])
        await self.o.dismiss("", "chat-7", shown["at"])
        self.assertTrue((await self.shows(raw()))["dismissed"])
        self.assertFalse((await self.shows(raw(request_id="r2", request_mid="m2")))["dismissed"])

    async def test_a_task_shows_the_request_of_its_session(self):
        await self.start()
        task = next(iter(self.o.ledger.tasks.values()))
        task.status = "approval"
        first, second = (raw(**more) | {"key": task.target} for more in ({}, {"request_id": "r2"}))
        self.assertEqual((await self.shows(first))["approval"]["tool"], "Run the migration")
        await self.o.dismiss(task.id, "", task.updated)
        self.assertTrue((await self.shows(first))["dismissed"])
        self.assertFalse((await self.shows(second))["dismissed"], "another request of the same session")
        task.status = "working"
        self.assertIsNone((await self.shows(second))["approval"])


if __name__ == "__main__":
    unittest.main()
