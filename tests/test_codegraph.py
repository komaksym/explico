from __future__ import annotations

import json

import pytest

from explico.codegraph import MAX_PARSE_BYTES, Index, ParsedFile, language_of, parse_file


def parse(path: str, text: str | bytes) -> ParsedFile:
    parsed = parse_file(path, text.encode() if isinstance(text, str) else text)

    assert parsed is not None

    return parsed


def defs(path: str, text: str | bytes) -> set[tuple[str, str, tuple[int, int]]]:
    return {(d.qualname, d.kind, d.span) for d in parse(path, text).definitions}


def edges(files: dict[str, str]) -> set[tuple[str, str, str]]:
    index = Index({path: parse(path, text) for path, text in files.items()})

    return {
        (f"{call.path}::{call.scope}", call.target, call.resolution) for call in index.resolve_all()
    }


@pytest.mark.parametrize(
    ("path", "language"),
    [
        ("a.py", "python"),
        ("a.pyi", "python"),
        ("a.js", "javascript"),
        ("a.jsx", "javascript"),
        ("a.mjs", "javascript"),
        ("a.cjs", "javascript"),
        ("a.ts", "typescript"),
        ("a.mts", "typescript"),
        ("a.cts", "typescript"),
        ("a.tsx", "tsx"),
        ("a.go", None),
        ("Makefile", None),
        ("a.py.txt", None),
    ],
)
def test_registry_maps_extensions_to_languages(path: str, language: str | None) -> None:
    assert language_of(path) == language


def test_mjs_and_jsx_files_parse_with_the_javascript_grammar() -> None:
    assert defs("a.mjs", "export function f() {}\n") == {("f", "function", (1, 1))}
    assert parse("a.jsx", "export const App = () => <div>{f()}</div>;\n").calls[0].scope == "App"


def test_oversize_binary_and_unsupported_files_are_not_parsed() -> None:
    assert parse_file("big.py", b"x = 1\n" * (MAX_PARSE_BYTES // 6 + 1)) is None
    assert parse_file("nul.py", b"def f():\x00\n") is None
    assert parse_file("main.go", b"package main\n") is None


def test_nested_functions_get_dotted_qualnames_and_scoped_resolution() -> None:
    source = (
        "def outer():\n"
        "    def inner():\n"
        "        helper()\n"
        "    return inner()\n"
        "\n"
        "def helper():\n"
        "    inner()\n"
    )

    assert defs("m.py", source) == {
        ("outer", "function", (1, 4)),
        ("outer.inner", "function", (2, 3)),
        ("helper", "function", (6, 7)),
    }
    assert edges({"m.py": source}) == {
        ("m.py::outer.inner", "m.py::helper", "exact"),
        ("m.py::outer", "m.py::outer.inner", "exact"),
    }


def test_decorated_function_span_and_decorator_call_belong_to_the_function() -> None:
    source = "def deco(n):\n    return n\n\n\n@deco(1)\n@other\ndef wrapped():\n    pass\n"

    assert ("wrapped", "function", (5, 8)) in defs("m.py", source)
    assert edges({"m.py": source}) == {("m.py::wrapped", "m.py::deco", "exact")}


def test_method_and_function_with_the_same_name() -> None:
    source = (
        "def run():\n    pass\n\n"
        "class Job:\n"
        "    def run(self):\n        run()\n        self.run()\n\n"
        "def go(job):\n    job.run()\n"
    )

    assert {(q, k) for q, k, _ in defs("m.py", source)} == {
        ("run", "function"),
        ("Job", "class"),
        ("Job.run", "method"),
        ("go", "function"),
    }
    assert edges({"m.py": source}) == {
        ("m.py::Job.run", "m.py::run", "exact"),
        ("m.py::Job.run", "m.py::Job.run", "exact"),
        ("m.py::go", "m.py::Job.run", "name"),
    }


def test_self_and_this_resolve_to_the_enclosing_class() -> None:
    python = "class A:\n    def a(self):\n        self.b()\n\n    def b(self):\n        pass\n"
    script = "class K {\n  a() { this.b(); }\n  b = () => 1;\n}\n"

    assert edges({"m.py": python, "k.js": script}) == {
        ("m.py::A.a", "m.py::A.b", "exact"),
        ("k.js::K.a", "k.js::K.b", "exact"),
    }


NAMED = {
    "shop/cart.py": "class Cart:\n    def subtotal(self):\n        pass\n\n    def total(self):\n        pass\n",
    "shop/order.py": "class Order:\n    def total(self):\n        pass\n",
    "legacy/order.py": "class Order:\n    def total(self):\n        pass\n",
    "lib/pushbutton_download.py": "def prepare():\n    pass\n",
    "runner.py": "class EnvCliRunner:\n    def invoke(self):\n        pass\n",
    "scratch.py": (
        "class _ScratchProof:\n    def execute(self):\n        pass\n\n"
        "    def __enter__(self):\n        pass\n"
    ),
    "base.py": "class Base:\n    def helper(self):\n        pass\n",
    "utils.py": "def json():\n    pass\n",
    "strings.py": "class Joiner:\n    def join(self, parts):\n        pass\n",
    "pkg/billing/__init__.py": "def charge():\n    pass\n",
}


def named(call: str, prelude: str = "") -> set[str]:
    source = f"{prelude}\n\nclass Child(Base):\n    def run(self, x):\n        {call}\n"
    found = edges({**NAMED, "app.py": source})

    assert all(resolution == "name" for _, _, resolution in found)

    return {target for _, target, _ in found}


@pytest.mark.parametrize(
    ("call", "target"),
    [
        ("cart.subtotal()", "shop/cart.py::Cart.subtotal"),
        ("cart.total()", "shop/cart.py::Cart.total"),
        ("self._cart.subtotal()", "shop/cart.py::Cart.subtotal"),
        ("self.cli_runner.invoke()", "runner.py::EnvCliRunner.invoke"),
        ("scratch_proof.execute()", "scratch.py::_ScratchProof.execute"),
        ("download.prepare()", "lib/pushbutton_download.py::prepare"),
        ("billing.charge()", "pkg/billing/__init__.py::charge"),
        ("self.helper()", "base.py::Base.helper"),
    ],
)
def test_name_match_accepts_a_receiver_named_after_its_class_or_module(
    call: str, target: str
) -> None:
    assert named(call) == {target}


@pytest.mark.parametrize(
    ("call", "prelude"),
    [
        pytest.param("scratch_proof.__enter__()", "", id="dunder"),
        pytest.param("self.__enter__()", "", id="inherited-dunder"),
        pytest.param('"".join(x)', "", id="literal"),
        pytest.param("make().join(x)", "", id="call-result"),
        pytest.param("super().helper()", "", id="super"),
        pytest.param("cart.subtotal()", "from session import cart", id="import-bound"),
        pytest.param("db.execute()", "", id="not-a-subset"),
        pytest.param("res.json()", "", id="module-stem-mismatch"),
        pytest.param("self.json()", "", id="inherited-non-method"),
        pytest.param("order.total()", "", id="ambiguous"),
        pytest.param("_.subtotal()", "", id="no-receiver-words"),
    ],
)
def test_name_match_rejects(call: str, prelude: str) -> None:
    assert named(call, prelude) == set()


def test_name_match_needs_an_enclosing_class_for_self() -> None:
    assert edges({**NAMED, "app.py": "def go(self):\n    self.helper()\n"}) == set()


def test_name_match_splits_camel_case_and_digit_runs() -> None:
    files = {
        "store.ts": "export class CartStore {\n  load() {}\n}\n",
        "s3.ts": "export class S3Client {\n  put() {}\n}\n",
        "app.ts": "function go(cartStore, s3Client) {\n  cartStore.load();\n  s3Client.put();\n}\n"
        "function client(store) {\n  store.put();\n}\n",
    }

    assert edges(files) == {
        ("app.ts::go", "store.ts::CartStore.load", "name"),
        ("app.ts::go", "s3.ts::S3Client.put", "name"),
    }


def test_name_resolution_never_crosses_language_families() -> None:
    files = {
        "a.ts": "export class View {\n  render() {}\n}\n",
        "b.py": "def go(view):\n    view.render()\n",
    }

    assert edges(files) == set()


def test_import_dotted_module_then_call_through_it() -> None:
    files = {
        "src/a/__init__.py": "",
        "src/a/b.py": "def f():\n    pass\n",
        "app.py": "import a.b\nimport a.b as alias\n\n\ndef go():\n    a.b.f()\n    alias.f()\n",
    }

    assert edges(files) == {("app.py::go", "src/a/b.py::f", "exact")}
    assert len(Index({p: parse(p, t) for p, t in files.items()}).resolve_all()) == 2


def test_python_relative_imports() -> None:
    files = {
        "pkg/__init__.py": "from .core import Engine\n",
        "pkg/core.py": "class Engine:\n    def start(self):\n        pass\n",
        "pkg/sub/__init__.py": "",
        "pkg/sub/mod.py": (
            "from .. import core\n"
            "from ..core import Engine as E\n"
            "from . import sibling\n"
            "\n\ndef go():\n"
            "    core.Engine()\n"
            "    E.start(None)\n"
            "    sibling.helper()\n"
        ),
        "pkg/sub/sibling.py": "def helper():\n    pass\n",
        "app.py": "from pkg import Engine\n\n\ndef boot():\n    Engine()\n",
    }

    assert edges(files) == {
        ("pkg/sub/mod.py::go", "pkg/core.py::Engine", "exact"),
        ("pkg/sub/mod.py::go", "pkg/core.py::Engine.start", "exact"),
        ("pkg/sub/mod.py::go", "pkg/sub/sibling.py::helper", "exact"),
        ("app.py::boot", "pkg/core.py::Engine", "exact"),
    }


def test_external_imports_never_fall_back_to_name_resolution() -> None:
    files = {
        "paths.py": "def join(*parts):\n    pass\n",
        "app.py": "import os\nfrom json import loads\n\n\ndef go():\n    os.path.join('a')\n    loads('1')\n",
        "loads.py": "def loads(text):\n    pass\n",
    }

    assert edges(files) == set()


def test_star_import_resolves_bare_names() -> None:
    files = {
        "lib.py": "def f():\n    pass\n",
        "app.py": "from lib import *\n\n\ndef go():\n    f()\n",
    }

    assert edges(files) == {("app.py::go", "lib.py::f", "exact")}


def test_typescript_relative_imports_probe_extensions_and_index_files() -> None:
    files = {
        "web/src/lib.ts": "export function a() {}\n",
        "web/src/util/index.ts": "export function b() {}\n",
        "web/src/esm.ts": "export function c() {}\n",
        "web/src/widget.tsx": "export default function Widget() { return null; }\n",
        "web/src/legacy.mjs": "export function d() {}\n",
        "web/src/app.tsx": (
            'import { a } from "./lib";\n'
            'import * as util from "./util";\n'
            'import { c as see } from "./esm.js";\n'
            'import Widget from "./widget";\n'
            'import { d } from "./legacy.mjs";\n'
            'import { e } from "react";\n'
            "export function App() {\n"
            "  a(); util.b(); see(); Widget(); d(); e();\n"
            "}\n"
        ),
    }
    app = "web/src/app.tsx::App"

    assert edges(files) == {
        (app, "web/src/lib.ts::a", "exact"),
        (app, "web/src/util/index.ts::b", "exact"),
        (app, "web/src/esm.ts::c", "exact"),
        (app, "web/src/widget.tsx::Widget", "exact"),
        (app, "web/src/legacy.mjs::d", "exact"),
    }


def test_const_arrow_functions_are_symbols_only_at_top_level_or_in_a_class() -> None:
    source = (
        "export const top = () => helper();\n"
        "const expr = function () { return 1; };\n"
        "function helper() {\n"
        "  const local = () => top();\n"
        "  return local();\n"
        "}\n"
        "class C {\n"
        "  field = () => helper();\n"
        "}\n"
    )

    assert {(q, k) for q, k, _ in defs("m.ts", source)} == {
        ("top", "function"),
        ("expr", "function"),
        ("helper", "function"),
        ("C", "class"),
        ("C.field", "method"),
    }
    assert edges({"m.ts": source}) == {
        ("m.ts::top", "m.ts::helper", "exact"),
        ("m.ts::helper", "m.ts::top", "exact"),
        ("m.ts::C.field", "m.ts::helper", "exact"),
    }


def test_class_instantiation_is_a_call_to_the_class() -> None:
    files = {
        "m.py": "class Cart:\n    pass\n\n\ndef make():\n    return Cart()\n",
        "m.ts": "class Box {}\nfunction build() {\n  return new Box();\n}\n",
    }

    assert edges(files) == {
        ("m.py::make", "m.py::Cart", "exact"),
        ("m.ts::build", "m.ts::Box", "exact"),
    }


def test_calls_in_lambdas_and_comprehensions_belong_to_the_enclosing_def() -> None:
    source = (
        "def f(x):\n    pass\n\n\n"
        "def g(xs):\n"
        "    key = lambda x: f(x)\n"
        "    return [f(x) for x in xs]\n"
    )
    parsed = parse("m.py", source)

    assert {(c.scope, c.name, c.line) for c in parsed.calls} == {("g", "f", 6), ("g", "f", 7)}


def test_module_level_calls_have_no_scope() -> None:
    parsed = parse("m.py", "def f():\n    pass\n\n\nf()\n")

    assert [(c.scope, c.name, c.receiver) for c in parsed.calls] == [(None, "f", "bare")]


def test_syntax_errors_keep_the_definitions_tree_sitter_recovers() -> None:
    parsed = parse("m.py", "def good():\n    pass\n\n\ndef broken(:\n    ((\n")

    assert ("good", "function", (1, 2)) in {
        (d.qualname, d.kind, d.span) for d in parsed.definitions
    }
    assert parse_file("x.ts", b"export function ok() {}\nclass {{{ ]]]\n") is not None


def test_non_utf8_bytes_do_not_shift_lines() -> None:
    assert defs("m.py", b"# \xff\xfe caf\xe9\ndef f():\n    return '\xe9'\n") == {
        ("f", "function", (2, 3))
    }


def test_crlf_and_form_feed_line_endings_count_like_the_diff() -> None:
    assert defs("m.py", b"x = 1\r\n\r\ndef f():\r\n    pass\r\n") == {("f", "function", (3, 4))}
    assert defs("m.py", b"x = 1\n\x0c\ndef f():\n    pass\n") == {("f", "function", (4, 5))}


def test_duplicate_qualnames_merge_into_one_symbol_id() -> None:
    source = (
        "class A:\n"
        "    @property\n"
        "    def x(self):\n        return 1\n\n"
        "    @x.setter\n"
        "    def x(self, value):\n        pass\n"
    )
    parsed = parse("m.py", source)

    assert [d.qualname for d in parsed.definitions].count("A.x") == 2
    assert parsed.innermost(7) == "A.x" and parsed.innermost(1) == "A"
    assert parsed.innermost(5) == "A"


def test_commonjs_require_binds_modules_and_destructured_names() -> None:
    files = {
        "lib/x.js": "function f() {}\nmodule.exports = { f };\n",
        "lib/y.js": "function a() {}\nfunction b() {}\nmodule.exports = { a, b };\n",
        "lib/app.js": (
            'const x = require("./x");\n'
            'const { a, b: c } = require("./y");\n'
            "function go() {\n  x.f();\n  a();\n  c();\n}\n"
        ),
    }

    assert edges(files) == {
        ("lib/app.js::go", "lib/x.js::f", "exact"),
        ("lib/app.js::go", "lib/y.js::a", "exact"),
        ("lib/app.js::go", "lib/y.js::b", "exact"),
    }


def test_non_relative_require_binds_so_its_calls_drop() -> None:
    files = {
        "tests/helpers/fs.js": "function writeFile() {}\nmodule.exports = { writeFile };\n",
        "src/save.js": (
            'const fs = require("fs");\n'
            'const { join } = require("path");\n'
            "function save() {\n  fs.writeFile();\n  join();\n}\n"
        ),
        "src/join.js": "function join() {}\n",
    }

    assert edges(files) == set()


def test_only_require_calls_bind() -> None:
    files = {
        "lib/fs.ts": "export function writeFile() {}\n",
        "app.ts": 'const fs = load("./lib/fs");\nfunction go() {\n  fs.writeFile();\n}\n',
    }

    assert edges(files) == {("app.ts::go", "lib/fs.ts::writeFile", "name")}


def test_jsx_components_are_calls_and_intrinsic_tags_are_not() -> None:
    files = {
        "web/src/CartView.tsx": "export function CartView() {\n  return null;\n}\n",
        "web/src/ui/index.tsx": "export function Button() {\n  return null;\n}\n",
        "web/src/App.tsx": (
            'import { CartView } from "./CartView";\n'
            'import * as Ui from "./ui";\n'
            "function div() {}\n"
            "function span() {}\n"
            "export function App() {\n"
            "  return (\n"
            "    <div>\n"
            "      <CartView />\n"
            "      <Ui.Button>go</Ui.Button>\n"
            "      <span />\n"
            "    </div>\n"
            "  );\n"
            "}\n"
        ),
    }
    app = "web/src/App.tsx::App"

    assert edges(files) == {
        (app, "web/src/CartView.tsx::CartView", "exact"),
        (app, "web/src/ui/index.tsx::Button", "exact"),
    }
    assert [(c.name, c.line) for c in parse("web/src/App.tsx", files["web/src/App.tsx"]).calls] == [
        ("CartView", 8),
        ("Button", 9),
    ]


def test_jsx_components_count_in_the_javascript_grammar() -> None:
    source = (
        "function Widget() {}\nexport const Page = () => <section><Widget>x</Widget></section>;\n"
    )

    assert edges({"page.jsx": source}) == {("page.jsx::Page", "page.jsx::Widget", "exact")}


def test_object_handler_same_file_resolves() -> None:
    source = (
        "const command = { exec() { return 1; } };\nfunction caller() { return command.exec(); }\n"
    )

    assert {(q, k) for q, k, _ in defs("command.ts", source)} == {
        ("command.exec", "function"),
        ("caller", "function"),
    }
    assert edges({"command.ts": source}) == {
        ("command.ts::caller", "command.ts::command.exec", "exact"),
    }


def test_object_handler_imported_resolves() -> None:
    files = {
        "command.ts": "export const command = { exec() { return 1; } };\n",
        "tests/test_command.ts": (
            'import { command } from "../command";\n'
            "function test_exec() { return command.exec(); }\n"
        ),
    }

    assert edges(files) == {
        ("tests/test_command.ts::test_exec", "command.ts::command.exec", "exact"),
    }


def test_nested_object_handler_resolves_same_file_and_imported() -> None:
    nested = "const a = { b: { c() { return 1; } } };\n"
    same = nested + "function caller() { return a.b.c(); }\n"

    assert {(q, k) for q, k, _ in defs("nested.ts", same)} == {
        ("a.b.c", "function"),
        ("caller", "function"),
    }
    assert edges({"nested.ts": same}) == {
        ("nested.ts::caller", "nested.ts::a.b.c", "exact"),
    }

    files = {
        "nested.ts": "export const a = { b: { c() { return 1; } } };\n",
        "tests/test_nested.ts": (
            'import { a } from "../nested";\nfunction test_nested() { return a.b.c(); }\n'
        ),
    }

    assert edges(files) == {
        ("tests/test_nested.ts::test_nested", "nested.ts::a.b.c", "exact"),
    }


def test_object_containers_are_not_public_symbols() -> None:
    source = (
        "export const command = { exec() { return 1; } };\n"
        "export const a = { b: { c() { return 1; } } };\n"
    )
    parsed = parse("shapes.ts", source)
    qualnames = {d.qualname for d in parsed.definitions}

    assert qualnames == {"command.exec", "a.b.c"}
    assert "command" not in qualnames
    assert "a" not in qualnames
    assert "a.b" not in qualnames


def test_object_handler_shadowed_and_duplicate_has_no_false_edge() -> None:
    shadowed = {
        "command.ts": "export const command = { exec() { return 1; } };\n",
        "app.ts": (
            "class command {\n"
            "  other() { return 1; }\n"
            "}\n"
            "function caller() { return command.exec(); }\n"
        ),
    }

    assert edges(shadowed) == set()

    duplicate = {
        "one.ts": "export const command = { exec() { return 1; } };\n",
        "two.ts": "export const command = { exec() { return 2; } };\n",
        "app.ts": "function caller() { return command.exec(); }\n",
    }

    assert edges(duplicate) == set()


@pytest.mark.parametrize("extension", ["ts", "js", "tsx"])
def test_quoted_object_paths_keep_segment_identity(extension: str) -> None:
    path = f"command.{extension}"
    source = (
        "export const command = {\n"
        '  "nested.run": () => 1,\n'
        '  nested: { "run": () => 11 },\n'
        '  "nested.exec": { run() { return 2; } },\n'
        '  "": { run() { return 3; } },\n'
        '  "a[b]": { run() { return 4; } },\n'
        '  "a@b": { run() { return 5; } },\n'
        '  "a\\"b": { run() { return 6; } },\n'
        '  "plain": () => 7,\n'
        "};\n"
        "function caller() { command.nested.run(); command.plain(); }\n"
    )
    index = Index({path: parse(path, source)})
    names = set(index.definitions[path])

    assert 'command["nested.run"]' in names
    assert "command.nested.run" in names
    assert 'command["nested.exec"].run' in names
    assert 'command[""].run' in names
    assert 'command["a[b]"].run' in names
    assert 'command["a@b"].run' in names
    assert len(names) == 9
    assert edges({path: source}) == {
        (f"{path}::caller", f"{path}::command.nested.run", "exact"),
        (f"{path}::caller", f"{path}::command.plain", "exact"),
    }


def test_unsafe_quoted_key_cannot_resolve_as_nested_import() -> None:
    assert (
        edges(
            {
                "command.ts": 'export const command = { "nested.run": () => 1 };\n',
                "test.ts": (
                    'import { command } from "./command";\n'
                    "function test_run() { command.nested.run(); }\n"
                ),
            }
        )
        == set()
    )


@pytest.mark.parametrize("extension", ["js", "ts", "tsx"])
@pytest.mark.parametrize(
    ("key", "name", "call"),
    [
        (r'"\\u0072un"', r"\u0072un", r"\u0072un"),
        (r'"\\u{72}un"', r"\u{72}un", r"\u{72}un"),
        (r'"\\x72un"', r"\x72un", "run"),
        (r'"r\\u0075n"', r"r\u0075n", r"r\u0075n"),
        (r'"\u005cu0072un"', r"\u0072un", r"\u0072un"),
        (r"'\\u0072un'", r"\u0072un", r"\u0072un"),
    ],
)
def test_literal_backslash_keys_have_no_identifier_edges(
    extension: str, key: str, name: str, call: str
) -> None:
    path = f"command.{extension}"
    source = f"export const command = {{ {key}: () => 1 }};\n"
    index = Index({path: parse(path, source)})

    assert set(index.definitions[path]) == {f"command[{json.dumps(name)}]"}
    assert (
        edges(
            {
                path: source,
                f"test.{extension}": (
                    'import { command } from "./command";\n'
                    f"function test_run() {{ command.{call}(); }}\n"
                ),
            }
        )
        == set()
    )


@pytest.mark.parametrize("extension", ["js", "ts", "tsx"])
def test_genuine_escaped_identifiers_keep_exact_edges(extension: str) -> None:
    path = f"command.{extension}"
    source = r"export const command = { \u0072un: () => 1 };"

    assert edges(
        {
            path: source,
            f"test.{extension}": (
                'import { command } from "./command";\n'
                r"function test_run() { command.\u0072un(); }"
            ),
        }
    ) == {(f"test.{extension}::test_run", f"{path}::command.\\u0072un", "exact")}


@pytest.mark.parametrize("extension", ["js", "ts", "tsx"])
@pytest.mark.parametrize("key", [r'"\uZZ"', r'"a\ub"', r'"\xGG"'])
def test_malformed_quoted_key_escapes_do_not_crash_indexing(extension: str, key: str) -> None:
    path = f"command.{extension}"
    source = f"export const c = {{ {key}: () => 1 }};"
    assert edges({path: source}) == set()


@pytest.mark.parametrize("extension", ["ts", "js", "tsx"])
def test_escaped_quoted_identifiers_resolve_exported_objects(extension: str) -> None:
    path = f"command.{extension}"
    source = r"""export const command = {
  "\u006eested": { '\x72un': () => 11 },
  "pl\u{61}in": () => 7,
  "nested\x2erun": () => 1,
  'a\'b': () => 2,
  "a\"b": () => 3,
};"""
    names = set(Index({path: parse(path, source)}).definitions[path])
    assert names == {
        "command.nested.run",
        "command.plain",
        'command["nested.run"]',
        'command["a\'b"]',
        'command["a\\"b"]',
    }
    assert edges(
        {
            path: source,
            f"test.{extension}": (
                'import { command } from "./command";\n'
                "function caller() { command.nested.run(); command.plain(); }\n"
            ),
        }
    ) == {
        (f"test.{extension}::caller", f"{path}::command.nested.run", "exact"),
        (f"test.{extension}::caller", f"{path}::command.plain", "exact"),
    }


def test_quoted_path_does_not_create_nested_name_fallback() -> None:
    assert (
        edges(
            {
                "command.ts": 'export const command = { "nested.exec": { run() {} } };\n',
                "test.ts": "function caller() { external.exec.run(); }\n",
            }
        )
        == set()
    )


@pytest.mark.parametrize("name", ["e\u0301", "a\u200cb", "a\u200db"])
@pytest.mark.parametrize("quoted", [False, True])
@pytest.mark.parametrize("extension", ["ts", "js", "tsx"])
def test_unicode_property_identifiers_keep_dot_identity(
    name: str, quoted: bool, extension: str
) -> None:
    path = f"command.{extension}"
    key = f'"{name}"' if quoted else name
    source = (
        f"export const command = {{ {key}: () => 1 }};\nfunction caller() {{ command.{name}(); }}\n"
    )
    assert set(Index({path: parse(path, source)}).definitions[path]) == {
        f"command.{name}",
        "caller",
    }
    assert edges({path: source}) == {
        (f"{path}::caller", f"{path}::command.{name}", "exact"),
    }
