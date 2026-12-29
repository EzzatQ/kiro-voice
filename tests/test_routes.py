"""Every address the pages ask for exists in the backend."""

import re
import sys
import tempfile
import unittest
from fnmatch import fnmatchcase
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


IN_TEMPLATE = re.compile(r"\$\{\s*(?:BASE|API|apiBase)\s*\}")
IN_SUM = re.compile(r"(?<![\w.$])(?:BASE|API|apiBase)(?=\s*\+)")
PLUS = re.compile(r"\s*\+\s*")
QUOTED = re.compile(r"""(['"])((?:\\.|(?!\1)[^\\\n])*)\1""")
CLOSING = {"(": ")", "[": "]", "{": "}"}


def skip_expression(source: str, at: int, stop: str) -> int:
    """Index of the first character of `stop` outside brackets and strings."""
    while at < len(source) and source[at] not in stop:
        if source[at] in CLOSING:
            at = skip_expression(source, at + 1, CLOSING[source[at]])
        elif m := QUOTED.match(source, at):
            at = m.end() - 1
        elif source[at] == "`":
            at = read_template(source, at + 1)[1] - 1
        at += 1
    return at


def read_template(source: str, at: int) -> tuple[str, int]:
    """Text up to the closing backtick, each `${...}` as `*`, and the index after it."""
    text = ""
    while at < len(source) and source[at] != "`":
        if source.startswith("${", at):
            text += "*"
            at = skip_expression(source, at + 2, "}") + 1
        else:
            text += source[at]
            at += 1
    return text, at + 1


def read_sum(source: str, at: int) -> str:
    """The terms of `BASE + a + b` after BASE, each variable as `*`."""
    text = ""
    while plus := PLUS.match(source, at):
        at = plus.end()
        if m := QUOTED.match(source, at):
            text += m[2]
            at = m.end()
        elif source.startswith("`", at):
            part, at = read_template(source, at + 1)
            text += part
        else:
            text += "*"
            at = skip_expression(source, at, "+,;)]}\n?:")
    return text


def addresses(source: str) -> set[str]:
    found = {read_template(source, m.end())[0] for m in IN_TEMPLATE.finditer(source)}
    found |= {read_sum(source, m.end()) for m in IN_SUM.finditer(source)}
    paths = {address.partition("?")[0] for address in found}
    # `BASE + path` is the api client itself; the address stands at its callers.
    return {path for path in paths if path.startswith("/")}


def served(address: str, routes: set[str]) -> bool:
    asked = f"/api{address}".split("/")
    return any(
        len(asked) == len(parts := route.split("/"))
        and all(part.startswith("{") or fnmatchcase(part, want) for want, part in zip(asked, parts, strict=True))
        for route in routes
    )


class Scanner(unittest.TestCase):
    def test_finds_addresses(self):
        source = """
            const BASE = '/apps/kiro-voice/api'
            get(`${BASE}/settings/keys/${provider}`)
            get(BASE + '/tasks')
            post(API + '/tasks/' + encodeURIComponent(ids[0] + 'x') + "/stop", {body: 1})
            get(`${BASE}/history?before=${a ? `${b}` : ''}`)
            get(`${BASE}/find${query({a: '}'})}`)
            const call = (path) => fetch(BASE + path)
            const other = (path) => fetch(`${BASE}${path}`)
            new WebSocket(`wss:${host}${BASE}/call`)
        """
        self.assertEqual(
            addresses(source), {"/settings/keys/*", "/tasks", "/tasks/*/stop", "/history", "/find*", "/call"}
        )

    def test_compares_by_segment(self):
        routes = {"/api/tasks", "/api/tasks/{id}/stop", "/api/keys/nova"}
        for address in ("/tasks", "/tasks*", "/tasks/*/stop", "/keys/*"):
            self.assertTrue(served(address, routes), address)
        for address in ("/task", "/tasks/*", "/tasks/*/start", "/tasks/a/b/stop"):
            self.assertFalse(served(address, routes), address)


class Routes(unittest.TestCase):
    def test_every_address_is_served(self):
        for part in ("backend", "ui/dist"):
            if not (ROOT / part).is_dir():
                self.skipTest(f"{part} is not here")
        from backend.settings import Settings
        from backend.web import Services, make_app

        with tempfile.TemporaryDirectory() as folder:
            services = Services(settings=Settings(Path(folder)), secret="s", gateway_origin="http://127.0.0.1:1", port=1)
            routes = {resource.canonical for resource in make_app(services).router.resources()}
        asked = {
            (path.name, address)
            for path in (ROOT / "ui/dist").glob("*.mjs")
            for address in addresses(path.read_text(encoding="utf-8"))
        }
        self.assertTrue(asked, "no address found in ui/dist: does the scanner still fit the pages?")
        missing = sorted(f"{name}: {address}" for name, address in asked if not served(address, routes))
        self.assertEqual(missing, [], "the backend has no such route")


if __name__ == "__main__":
    unittest.main()
