import unittest

from backend.crew import CrewError
from backend.slots import bot_slug, list_row, own_detail, row_detail, slot_key, state_of

BOT = "member-ana.memory-main"


class Keys(unittest.TestCase):
    def test_slot_key(self):
        self.assertEqual(slot_key("  dashboard:abc "), "abc")
        self.assertEqual(slot_key("abc"), "abc")

    def test_bot_slug(self):
        self.assertEqual(bot_slug(BOT), "ana")
        for key in ("member-ana", "ana.memory-main", "x", ""):
            self.assertEqual(bot_slug(key), "")


class ListRow(unittest.TestCase):
    def test_unusable_rows(self):
        for raw in (None, 3, "x", [], {}, {"key": ""}, {"key": 5, "id": None}):
            self.assertIsNone(list_row(raw))

    def test_key_and_title_aliases(self):
        self.assertEqual(list_row({"slot": "s", "id": "i"})["key"], "s")
        self.assertEqual(list_row({"id": "i"})["title"], "i")
        self.assertEqual(list_row({"key": "k", "name": "n", "label": "l"})["title"], "n")
        self.assertEqual(list_row({"key": "k", "title": 4, "label": "l" * 200})["title"], "l" * 120)

    def test_wrong_types_everywhere(self):
        names = ("title", "running", "last_activity", "options", "todo", "queue_depth", "last_message",
                 "last_conv_role", "last_activity_ts", "mode", "agent", "messages")
        for bad in (None, 1.5, True, "x", [], [1], {"a": 1}, float("nan"), float("inf"), 10 ** 400):
            raw = {"key": BOT, "has_options": True, "mode": "member"} | dict.fromkeys(names, bad)
            list_row(raw)
            row_detail(raw)

    def test_todo_options_queue(self):
        row = list_row({"key": "k", "has_options": True, "options": ["a", 1, "b"], "queue_depth": 2,
                        "todo": {"current": "Test", "completed": 2, "total": 5}})
        self.assertEqual((row["options"], row["step"], row["steps"], row["queue_len"]), (["a", "b"], "Test", "2 of 5", 2))
        row = list_row({"key": "k", "has_options": "yes", "options": ["a"], "queue_depth": True,
                        "todo": {"completed": 0, "total": 0}, "waiting_for_input": True})
        self.assertEqual((row["options"], row["steps"], row["queue_len"]), ([], "", 0))
        self.assertNotIn("waiting_for_input", row)

    def test_last_ts(self):
        def ts(value):
            return list_row({"key": "k", "last_activity_ts": value})["last_ts"]
        for value in (3600, 3600.0, "1970-01-01T01:00:00Z", "1970-01-01T01:00:00", "1970-01-01T03:00:00+02:00"):
            self.assertEqual(ts(value), 3600.0)
        for value in ("soon", None, True, [], float("nan"), 10 ** 400):
            self.assertEqual(ts(value), 0.0)

    def test_last_activity(self):
        self.assertEqual(list_row({"key": "k", "updated_at": "2026"})["last_activity"], "2026")
        self.assertEqual(list_row({"key": "k", "last_activity": 7, "updated_at": 9})["last_activity"], 7)
        self.assertEqual(list_row({"key": "k"})["last_activity"], 0)

    def test_bot(self):
        def bot(**more):
            row = list_row({"key": BOT, "mode": "member"} | more)
            return row["bot"], row["bot_agent"]
        self.assertEqual(bot(title=" Ana  Smith ", agent="helper"), ("Ana Smith", "helper"))
        self.assertEqual(bot(), ("ana", "ana"))
        for title in ("Bot", "NEW session", "new chat", "Untitled", "Member-x"):
            self.assertEqual(bot(title=title), ("ana", "ana"))
        self.assertEqual(bot(title="Ana", mode="chat"), ("", ""))
        self.assertEqual(list_row({"key": "k", "mode": "member", "agent": "a"})["bot_agent"], "")

    def test_interrupted(self):
        self.assertTrue(list_row({"key": "k", "interrupted_by_sign_in": 1})["interrupted"])


class RowDetail(unittest.TestCase):
    def test_reply_only_when_the_agent_spoke_last(self):
        self.assertEqual(row_detail({"key": "k", "last_message": "hi", "last_conv_role": "user"})["last_assistant"], "")
        self.assertEqual(row_detail({"key": "k", "last_message": "hi"})["last_assistant"], "hi")

    def test_total(self):
        for given, total in ((4, 4), ([1, 2], 2), (True, None), ("4", None)):
            self.assertEqual(row_detail({"key": "k", "messages": given})["total"], total)

    def test_approval_info_and_sign_in(self):
        row = row_detail({"key": "k", "pending_approval_info": {"x": 1}, "interrupted_by_sign_in": True,
                          "last_activity_ts": 5})
        self.assertTrue(row["pending_approval"])
        self.assertIn("sign-in", row["last_error"])
        self.assertEqual(row["activity"], 5)

    def test_unusable(self):
        for raw in (None, {}, {"running": True}):
            row = row_detail(raw)
            self.assertEqual((row["key"], row["title"], row["running"], row["last_assistant"], row["total"]),
                             ("", "", False, "", None))


class OwnDetail(unittest.TestCase):
    def test_not_a_dict(self):
        for raw in (None, [], "x"):
            with self.assertRaises(CrewError):
                own_detail(raw)

    def test_messages(self):
        detail = own_detail({"key": "k", "title": "T", "total": 9, "queue": [1, 2], "activity": ["turn"], "messages": [
            {"role": "agent", "content": ["one", {"text": "two"}, {"content": "three"}, 4]},
            {"role": "assistant", "content": " "}, {"role": "user", "text": "more"}, "junk", {"role": "tool"}]})
        self.assertEqual(detail["last_assistant"], "one\ntwo\nthree")
        self.assertEqual((detail["last_role"], detail["total"], detail["queue_len"], detail["activity"]),
                         ("user", 9, 2, ["turn"]))
        self.assertEqual((detail["pending_approval"], detail["last_error"]), (False, ""))

    def test_only_the_last_six_messages_count(self):
        fill = [{"role": "assistant", "content": "x"}]
        permission, error = {"role": "permission", "meta": {}}, {"role": "error", "content": "e" * 400}
        self.assertTrue(own_detail({"messages": [permission] + fill * 5})["pending_approval"])
        self.assertFalse(own_detail({"messages": [permission] + fill * 6})["pending_approval"])
        self.assertEqual(own_detail({"messages": [error] + fill * 5})["last_error"], "e" * 300)
        self.assertEqual(own_detail({"messages": [error] + fill * 6})["last_error"], "")

    def test_resolved_and_meta_error(self):
        detail = own_detail({"messages": [{"role": "permission", "meta": {"resolved": True}},
                                          {"role": "assistant", "meta": {"error": True}}]})
        self.assertEqual((detail["pending_approval"], detail["last_error"]), (False, "error"))


class State(unittest.TestCase):
    def test_first_that_applies(self):
        order = [("pending_approval", "waits for the owner's approval"), ("needs_input", "asked the owner a question"),
                 ("running", "working"), ("queue_len", "has messages queued"),
                 ("options", "waits for the owner to choose an answer"), ("interrupted", "was interrupted")]
        row = {name: 1 for name, _ in order}
        for name, phrase in order:
            self.assertEqual(state_of(row), phrase)
            del row[name]
        self.assertEqual(state_of(row), "idle")
