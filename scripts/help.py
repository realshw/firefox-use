#!/usr/bin/env python3
"""Show what snippets offer without importing or running them.

usage: scripts/help.py <path>...

  snippets/                  sites, snippet counts and headings
  snippets/<site>/           heading, snippet summaries and callable names
  snippets/<site>/<file>.py  each public function's signature and docstring

Parsed with ast; no browser needed. Several paths may be given at once.
"""

import ast
import sys
from pathlib import Path

PROG = Path(__file__).name
ROOT = Path(__file__).resolve().parent.parent
INIT = "__init__.py"


def doc_lines(node):
    return (ast.get_docstring(node) or "").splitlines()


def summary(node):
    """First paragraph of the node's docstring as one line."""
    out = []
    for line in doc_lines(node):
        if out and not line.strip():
            break
        out.append(line.strip())
    return " ".join(out)


def parse(path):
    try:
        return ast.parse(path.read_text(encoding="utf-8"), str(path))
    except (OSError, SyntaxError, UnicodeDecodeError) as e:
        sys.stdout.flush()
        print(f"{PROG}: {path}: {type(e).__name__}: {e}", file=sys.stderr)
        return None


def shown(path):
    """Path relative to the skill root, so it pastes into exec(open(...))."""
    path = path.resolve()
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def snippets_in(directory):
    return sorted(p for p in directory.glob("*.py") if p.is_file() and p.name != INIT)


def heading(directory):
    path = directory / INIT
    tree = parse(path) if path.is_file() else None
    return summary(tree) if tree else ""


def callables(tree):
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("_"):
            yield node.name, node


def signature(name, node):
    ret = f" -> {ast.unparse(node.returns)}" if node.returns else ""
    return f"{name}({ast.unparse(node.args)}){ret}"


def list_sites(directory):
    sites = sorted(p for p in directory.iterdir() if p.is_dir() and not p.name.startswith("."))
    rows = [(p.name, len(snippets_in(p)), heading(p)) for p in sites]
    width = max((len(name) for name, _, _ in rows), default=0)
    digits = max((len(str(n)) for _, n, _ in rows), default=1)
    for name, n, head in rows:
        print(f"{name:<{width}}  {n:>{digits}}  {head}".rstrip())
    print(f"SITES {len(rows)}, SNIPPETS {sum(n for _, n, _ in rows)}")
    return 0


def list_snippets(directory):
    head = heading(directory)
    if head:
        print(f"{shown(directory)}\n{head}")
    files = snippets_in(directory)
    total = 0
    for path in files:
        tree = parse(path)
        print()
        print(f"{shown(path)}\n{summary(tree) if tree else '(unreadable)'}")
        if tree:
            names = [name for name, _ in callables(tree)]
            total += len(names)
            if names:
                print("callables: " + ", ".join(names))
    print()
    print(f"SNIPPETS {len(files)}, CALLABLES {total}")
    return 0


def list_file(path):
    tree = parse(path)
    if tree is None:
        return 1
    print(f"{shown(path)}\n{summary(tree) or '(no docstring)'}")
    found = 0
    for name, node in callables(tree):
        print()
        print(signature(name, node))
        for line in doc_lines(node):
            print(f"    {line}".rstrip())
        found += 1
    print()
    print(f"CALLABLES {found}")
    return 0


def list_path(arg):
    target = Path(arg)
    if not target.exists():
        target = ROOT / target
    if not target.exists():
        print(f"{PROG}: no such path: {arg}", file=sys.stderr)
        return 1
    target = target.resolve()
    if target.is_file():
        if target.suffix != ".py":
            print(f"{PROG}: not a .py file: {arg}", file=sys.stderr)
            return 1
        return list_file(target)
    if snippets_in(target) or heading(target):
        return list_snippets(target)
    if any(p.is_dir() for p in target.iterdir()):
        return list_sites(target)
    print(f"{PROG}: nothing to list under {arg}", file=sys.stderr)
    return 1


def main():
    args = sys.argv[1:]
    if args and args[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0
    if not args:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    status = 0
    for i, arg in enumerate(args):
        if i:
            print()
        status = max(status, list_path(arg))
    return status


if __name__ == "__main__":
    sys.exit(main())
