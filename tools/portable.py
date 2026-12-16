"""Create or install a deterministic, local Python application archive.
No package registry, PATH changes, or commands are run by installation.
"""
import argparse
from hashlib import sha256
from pathlib import Path
import re
from zipfile import BadZipFile, ZipFile, ZipInfo

MAX_BYTES = 8 * 1024 * 1024
APP_NAME = "Alexandria.pyz"
SOURCE = ("alexandria_ledger/__init__.py", "alexandria_ledger/__main__.py", "alexandria_ledger/core.py")
BOOT = b"from alexandria_ledger.__main__ import main\nraise SystemExit(main())\n"


def hash_bytes(data):
    return sha256(data).hexdigest()


def bounded(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_BYTES:
        raise ValueError("expected a small, regular local file")
    with path.open("rb") as f:
        data = f.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("file exceeds size bound")
    return data


def build(source, destination):
    files = dict((name, bounded(source / name)) for name in SOURCE)
    files["__main__.py"] = BOOT
    with ZipFile(destination, "x") as z:
        for name, data in sorted(files.items()):
            entry = ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            z.writestr(entry, data)
    return hash_bytes(bounded(destination))


def install(archive, digest, directory):
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("expected a trusted lower-case SHA-256 digest")
    data = bounded(archive)
    if hash_bytes(data) != digest:
        raise ValueError("archive hash does not match the reviewed build")
    import io
    with ZipFile(io.BytesIO(data)) as z:
        names = {*SOURCE, "__main__.py"}
        if set(z.namelist()) != names or len(z.namelist()) != len(names):
            raise ValueError("installer only accepts this fixed archive layout")
        if sum(x.file_size for x in z.infolist()) > MAX_BYTES or z.testzip() is not None:
            raise ValueError("invalid or oversized archive")
        if z.read("__main__.py") != BOOT:
            raise ValueError("unexpected entry point")
    directory.mkdir(mode=0o700)
    app = directory / APP_NAME
    with app.open("xb") as f:
        f.write(data)
    with (directory / "INSTALLATION.sha256").open("x", encoding="ascii") as f:
        f.write(digest + "  " + APP_NAME + "\n")
    return digest


def main():
    args = argparse.ArgumentParser(description=__doc__)
    s = args.add_subparsers(required=True, dest="command")
    b = s.add_parser("build")
    b.add_argument("source", type=Path)
    b.add_argument("archive", type=Path)
    i = s.add_parser("install")
    i.add_argument("archive", type=Path)
    i.add_argument("sha256")
    i.add_argument("new_dir", type=Path)
    p = args.parse_args()
    try:
        print(build(p.source, p.archive) if p.command=="build" else
              install(p.archive, p.sha256, p.new_dir))
    except (OSError, ValueError, BadZipFile) as exc:
        args.exit(2, "Portable setup refused: " + type(exc).__name__ + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
