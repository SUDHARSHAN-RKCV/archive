#!/usr/bin/env python3
"""
find_packages.py — Crawl a codebase and list all external packages used.

Usage:
    python find_packages.py [path]          # Scan directory (default: current dir)
    python find_packages.py [path] --json   # Output as JSON
    python find_packages.py [path] --requirements  # Output as requirements.txt format
"""

import ast
import sys
import os
import json
import argparse
from pathlib import Path


# ── Standard library module names (Python 3) ─────────────────────────────────
# Built from sys.stdlib_module_names (3.10+) or a comprehensive static list.
def _get_stdlib_modules() -> set[str]:
    """Return a set of all standard library module top-level names."""
    # Python 3.10+ exposes sys.stdlib_module_names
    if hasattr(sys, "stdlib_module_names"):
        return set(sys.stdlib_module_names)

    # Fallback: comprehensive static list for older Pythons
    return {
        "__future__", "_thread", "abc", "aifc", "argparse", "array", "ast",
        "asynchat", "asyncio", "asyncore", "atexit", "audioop", "base64",
        "bdb", "binascii", "binhex", "bisect", "builtins", "bz2", "calendar",
        "cgi", "cgitb", "chunk", "cmath", "cmd", "code", "codecs", "codeop",
        "colorsys", "compileall", "concurrent", "configparser", "contextlib",
        "contextvars", "copy", "copyreg", "cProfile", "csv", "ctypes",
        "curses", "dataclasses", "datetime", "dbm", "decimal", "difflib",
        "dis", "distutils", "doctest", "email", "encodings", "enum",
        "errno", "faulthandler", "fcntl", "filecmp", "fileinput", "fnmatch",
        "fractions", "ftplib", "functools", "gc", "getopt", "getpass",
        "gettext", "glob", "grp", "gzip", "hashlib", "heapq", "hmac",
        "html", "http", "idlelib", "imaplib", "imghdr", "imp", "importlib",
        "inspect", "io", "ipaddress", "itertools", "json", "keyword",
        "lib2to3", "linecache", "locale", "logging", "lzma", "mailbox",
        "mailcap", "marshal", "math", "mimetypes", "mmap", "modulefinder",
        "multiprocessing", "netrc", "nis", "nntplib", "numbers", "operator",
        "optparse", "os", "ossaudiodev", "pathlib", "pdb", "pickle",
        "pickletools", "pipes", "pkgutil", "platform", "plistlib", "poplib",
        "posix", "posixpath", "pprint", "profile", "pstats", "pty", "pwd",
        "py_compile", "pyclbr", "pydoc", "queue", "quopri", "random", "re",
        "readline", "reprlib", "resource", "rlcompleter", "runpy", "sched",
        "secrets", "select", "selectors", "shelve", "shlex", "shutil",
        "signal", "site", "smtpd", "smtplib", "sndhdr", "socket",
        "socketserver", "spwd", "sqlite3", "sre_compile", "sre_constants",
        "sre_parse", "ssl", "stat", "statistics", "string", "stringprep",
        "struct", "subprocess", "sunau", "symtable", "sys", "sysconfig",
        "syslog", "tabnanny", "tarfile", "telnetlib", "tempfile", "termios",
        "test", "textwrap", "threading", "time", "timeit", "tkinter",
        "token", "tokenize", "tomllib", "trace", "traceback", "tracemalloc",
        "tty", "turtle", "turtledemo", "types", "typing", "unicodedata",
        "unittest", "urllib", "uu", "uuid", "venv", "warnings", "wave",
        "weakref", "webbrowser", "winreg", "winsound", "wsgiref", "xdrlib",
        "xml", "xmlrpc", "zipapp", "zipfile", "zipimport", "zlib",
        "zoneinfo", "_collections_abc", "_weakrefset", "antigravity",
        "cgi", "cgitb", "chunk", "imghdr", "mailcap", "msilib", "nntplib",
        "ossaudiodev", "pipes", "sndhdr", "spwd", "sunau", "telnetlib",
        "uu", "xdrlib",
    }


STDLIB = _get_stdlib_modules()

# Known top-level import name → PyPI package name remappings
# (when `import foo` installs as `bar` on PyPI)
IMPORT_TO_PYPI = {
    "cv2": "opencv-python",
    "PIL": "Pillow",
    "sklearn": "scikit-learn",
    "skimage": "scikit-image",
    "bs4": "beautifulsoup4",
    "yaml": "PyYAML",
    "dotenv": "python-dotenv",
    "Crypto": "pycryptodome",
    "OpenSSL": "pyOpenSSL",
    "gi": "PyGObject",
    "wx": "wxPython",
    "usb": "pyusb",
    "serial": "pyserial",
    "dateutil": "python-dateutil",
    "google.cloud": "google-cloud",
    "google.auth": "google-auth",
    "attr": "attrs",
    "pkg_resources": "setuptools",
    "jwt": "PyJWT",
    "magic": "python-magic",
    "MySQLdb": "mysqlclient",
    "psycopg2": "psycopg2-binary",
    "fitz": "PyMuPDF",
    "docx": "python-docx",
    "pptx": "python-pptx",
    "openpyxl": "openpyxl",
    "boto3": "boto3",
    "botocore": "botocore",
}


# ── Helpers ───────────────────────────────────────────────────────────────────

def is_internal(name: str, root: Path) -> bool:
    """Return True if `name` resolves to a module/package inside the scanned root."""
    top = name.split(".")[0]
    return (
        (root / top).is_dir()
        or (root / f"{top}.py").is_file()
    )


def extract_imports_from_file(filepath: Path) -> set[str]:
    """Parse a .py file and return top-level import names."""
    try:
        source = filepath.read_text(encoding="utf-8", errors="replace")
        tree = ast.parse(source, filename=str(filepath))
    except SyntaxError:
        return set()

    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                names.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            # Relative imports (level > 0) are always internal
            if node.level and node.level > 0:
                continue
            if node.module:
                names.add(node.module.split(".")[0])
    return names


def pypi_name(import_name: str) -> str:
    """Map an import name to its canonical PyPI package name."""
    return IMPORT_TO_PYPI.get(import_name, import_name)


def scan(root: Path) -> dict:
    """Crawl root for .py files and return per-file and aggregate import data."""
    all_external: dict[str, set[str]] = {}  # pypi_name -> set of files that import it
    file_map: dict[str, list[str]] = {}     # file -> list of pypi packages

    py_files = sorted(root.rglob("*.py"))

    # Directories to skip
    skip_dirs = {
        ".git", ".hg", ".svn", "__pycache__", ".tox", ".venv", "venv",
        "env", ".env", "node_modules", "dist", "build", "*.egg-info",
        ".mypy_cache", ".pytest_cache", ".ruff_cache",
    }

    filtered: list[Path] = []
    for f in py_files:
        parts = set(f.parts)
        if any(
            any(part == sd or part.endswith(".egg-info") for part in f.parts)
            for sd in skip_dirs
        ):
            continue
        filtered.append(f)

    for py_file in filtered:
        raw_imports = extract_imports_from_file(py_file)
        external: list[str] = []

        for name in sorted(raw_imports):
            if name in STDLIB:
                continue
            if is_internal(name, root):
                continue
            pkg = pypi_name(name)
            external.append(pkg)
            all_external.setdefault(pkg, set()).add(str(py_file.relative_to(root)))

        if external:
            file_map[str(py_file.relative_to(root))] = sorted(external)

    return {
        "packages": sorted(all_external.keys()),
        "details": {k: sorted(v) for k, v in sorted(all_external.items())},
        "by_file": file_map,
    }


# ── Output formatters ─────────────────────────────────────────────────────────

def print_summary(data: dict, root: Path) -> None:
    packages = data["packages"]
    details = data["details"]

    print(f"\n📦  External packages found in: {root.resolve()}")
    print(f"{'─' * 50}")
    if not packages:
        print("  (none found)\n")
        return

    for pkg in packages:
        files = details[pkg]
        file_list = ", ".join(files[:3])
        if len(files) > 3:
            file_list += f" … (+{len(files) - 3} more)"
        print(f"  {pkg:<35} ← {file_list}")

    print(f"\n  Total: {len(packages)} package(s)\n")


def print_requirements(packages: list[str]) -> None:
    for pkg in packages:
        print(pkg)


def print_json(data: dict) -> None:
    print(json.dumps({"packages": data["packages"], "used_in": data["details"]}, indent=2))


# ── Entry point ───────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Scan a Python codebase and list external packages."
    )
    parser.add_argument(
        "path",
        nargs="?",
        default=".",
        help="Root directory to scan (default: current directory)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output as JSON",
    )
    parser.add_argument(
        "--requirements",
        action="store_true",
        help="Output as requirements.txt format (one package per line)",
    )
    parser.add_argument(
        "--by-file",
        action="store_true",
        help="Also show which packages each file imports",
    )
    args = parser.parse_args()

    root = Path(args.path).resolve()
    if not root.is_dir():
        print(f"Error: '{root}' is not a directory.", file=sys.stderr)
        sys.exit(1)

    data = scan(root)

    if args.json:
        print_json(data)
    elif args.requirements:
        print_requirements(data["packages"])
    else:
        print_summary(data, root)
        if args.by_file and data["by_file"]:
            print("📄  Imports by file:")
            print(f"{'─' * 50}")
            for filepath, pkgs in sorted(data["by_file"].items()):
                print(f"  {filepath}")
                for pkg in pkgs:
                    print(f"      {pkg}")
            print()


if __name__ == "__main__":
    main()
