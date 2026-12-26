#!/usr/bin/env python3
"""
Stop personal or internal information from being published: check_private.py <folder>

Looks inside every file (zip archives included) for e-mail addresses, home folders, keys,
cloud project names and similar. The name, e-mail and user name of whoever runs it are read
from this machine at run time, so they are never written down here. If the folder is part of a
git repository, only the files git would publish are checked, except for build output.
"""

from __future__ import annotations

from collections.abc import Iterator
import getpass
import io
from pathlib import Path
import re
import socket
import subprocess
import sys
import zipfile

SECRETS = {
    "private key": rb"-----BEGIN [A-Z ]*PRIVATE KEY",
    "Google API key": rb"AIza[\w-]{35}",
    "Google OAuth client": rb"\d{10,}-[a-z0-9]{20,}\.apps\.googleusercontent\.com",
    "Google OAuth secret": rb"GOCSPX-[\w-]{20,}",
    "Stripe key or price": rb"\b(?:[srp]k_(?:live|test)|whsec|price)_[A-Za-z0-9]{14,}",
    "GitHub token": rb"\bgh[opsur]_[A-Za-z0-9]{36}",
    "AWS key": rb"\bAKIA[A-Z0-9]{16}\b",
    "signed token": rb"\beyJ[\w-]{15,}\.eyJ[\w-]{15,}",
    "database address": rb"\b(?:postgres(?:ql)?(?:\+\w+)?|rediss?|mysql|mongodb(?:\+srv)?)://[^\s\"'<>]+@[^\s\"'<>]+",
    "cloud service address": rb"[\w-]+\.(?:a\.run\.app|neon\.tech|upstash\.io|firebaseapp\.com)|\bgs://[\w-]+",
    "home folder": rb"(?:/home/|/Users/|C:\\Users\\)[A-Za-z][\w.-]*",
}
EMAIL = rb"[A-Za-z0-9][\w.+-]*@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}"
# Placeholders, and the home folder Python has inside the browser
ALLOWED = re.compile(
    rb"@(?:example\.(?:com|org)|users\.noreply\.github\.com)$|^/home/(?:pyodide|web_user)$"
    # The word "example" in the languages of the app
    rb"|@(?:ejemplo\.es|exemple\.com|esempio\.com|exemplo\.com|beispiel\.de|voorbeeld\.nl|przyklad\.pl)$",
    re.I,
)
# Third-party code shipped unchanged. It names its own authors and build folders, which are already
# public, so there we only look for keys and for the details of whoever is publishing.
THIRD_PARTY = re.compile(r"(?:^|[/!])(?:pyodide-|ort-|pdfium-|models/|python\.[0-9a-f]+\.zip!(?!app/|notesight|browser_entry))|assets/(?:opensheetmusicdisplay|verovio)|package-lock\.json$|licenses\.txt$")
# The address of the source code is published on purpose, and can contain an account name. The name is
# still refused anywhere else.
SOURCE_ADDRESS = Path(__file__).resolve().parent.parent / "SOURCE_ADDRESS"
SKIP_FOLDERS = {"node_modules", ".cache", ".git"}


def personal_terms() -> dict[str, bytes]:
    def git(key: str) -> str:
        return subprocess.run(["git", "config", key], capture_output=True, text=True, check=False).stdout.strip()

    email = git("user.email")
    terms = {
        "your user name": getpass.getuser(),
        "this computer's name": socket.gethostname().split(".")[0],
        "your git name": git("user.name"),
        "your git e-mail": email,
        "your git e-mail name": email.split("@")[0].split("+")[-1],
    }
    generic = {"root", "user", "runner", "localhost", "fedora", "ubuntu", "admin"}
    # Third-party code can contain a user name as an ordinary word, but not this path. Except on GitHub's
    # computers: some of that code was built there too.
    if getpass.getuser().lower() not in generic:
        terms["your home folder"] = str(Path.home())
    return {label: term.encode() for label, term in terms.items() if len(term) >= 5 and term.lower() not in generic}


def published_address() -> bytes:
    address = SOURCE_ADDRESS.read_bytes().strip() if SOURCE_ADDRESS.is_file() else b""
    if address and not re.fullmatch(rb"https://[\w.-]+(?:/[\w.-]+)+", address):
        sys.exit("SOURCE_ADDRESS has to be a plain https address.")
    return address


def files_in(folder: Path) -> list[Path]:
    listed = subprocess.run(
        ["git", "-C", str(folder), "ls-files", "-z", "--cached", "--others", "--exclude-standard"], capture_output=True, check=False
    )
    if listed.returncode == 0 and listed.stdout:
        return [folder / name for name in listed.stdout.decode().split("\0") if name and (folder / name).is_file()]
    return [p for p in folder.rglob("*") if p.is_file() and not SKIP_FOLDERS & set(p.relative_to(folder).parts)]


def contents(name: str, data: bytes) -> Iterator[tuple[str, bytes]]:
    """The file, or everything in it if it is an archive, also with others inside (an app has some)."""
    if not zipfile.is_zipfile(io.BytesIO(data)):
        yield name, data
        return
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for item in archive.namelist():
            if not item.endswith("/"):
                yield from contents(f"{name}!{item}", archive.read(item))


def main() -> None:
    folder = Path(sys.argv[1]).resolve()
    personal = {label: re.compile(rb"(?<![A-Za-z0-9])" + re.escape(term) + rb"(?![A-Za-z0-9])", re.I) for label, term in personal_terms().items()}
    secrets = {label: re.compile(pattern) for label, pattern in SECRETS.items()}
    address = published_address()
    problems, checked = [], 0
    for path in files_in(folder):
        for name, data in contents(path.relative_to(folder).as_posix(), path.read_bytes()):
            checked += 1
            if address:
                data = data.replace(address, b"")
            patterns = {**secrets, **personal, "e-mail address": re.compile(EMAIL)}
            if THIRD_PARTY.search(name):
                for label in ("home folder", "your user name", "e-mail address"):
                    patterns.pop(label, None)
            for label, pattern in patterns.items():
                for match in {m.group() for m in pattern.finditer(data)}:
                    if not ALLOWED.search(match):
                        line = data[: data.find(match)].count(b"\n") + 1
                        problems.append(f"  {name}:{line}: {label}")
    if problems:
        print("Private information found (not shown here on purpose):", *sorted(set(problems)), sep="\n")
        sys.exit(1)
    print(f"No private information found in {checked} files.")


if __name__ == "__main__":
    main()
