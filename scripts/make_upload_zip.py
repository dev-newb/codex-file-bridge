#!/usr/bin/env python3
"""Create a safe ZIP bundle while preserving inner filenames."""

from __future__ import annotations

import argparse
import json
from pathlib import Path, PurePosixPath
import sys
import zipfile


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create a ZIP while preserving safe inner filenames."
    )
    parser.add_argument("--output", required=True, type=Path, help="New ZIP path")
    parser.add_argument(
        "--root",
        type=Path,
        help="Optional common root used to preserve relative member paths",
    )
    parser.add_argument("files", nargs="+", type=Path, help="Regular files to add")
    return parser.parse_args()


def resolved_regular_file(path: Path) -> Path:
    resolved = path.expanduser().resolve(strict=True)
    if not resolved.is_file():
        raise ValueError(f"Not a regular file: {resolved}")
    return resolved


def member_name(path: Path, root: Path | None) -> str:
    if root is None:
        relative = Path(path.name)
    else:
        try:
            relative = path.relative_to(root)
        except ValueError as exc:
            raise ValueError(f"File is outside --root: {path}") from exc

    member = PurePosixPath(*relative.parts).as_posix()
    if not member or member.startswith("/") or ".." in PurePosixPath(member).parts:
        raise ValueError(f"Unsafe ZIP member name: {member!r}")
    return member


def main() -> int:
    args = parse_args()
    output = args.output.expanduser().resolve(strict=False)
    if output.exists():
        raise ValueError(f"Output already exists: {output}")

    root = args.root.expanduser().resolve(strict=True) if args.root else None
    if root is not None and not root.is_dir():
        raise ValueError(f"--root is not a directory: {root}")

    entries: list[tuple[Path, str]] = []
    used_members: set[str] = set()
    for source_arg in args.files:
        source = resolved_regular_file(source_arg)
        member = member_name(source, root)
        folded = member.casefold()
        if folded in used_members:
            raise ValueError(f"Duplicate ZIP member name: {member}")
        used_members.add(folded)
        entries.append((source, member))

    output.parent.mkdir(parents=True, exist_ok=True)
    try:
        with zipfile.ZipFile(
            output,
            mode="x",
            compression=zipfile.ZIP_DEFLATED,
            compresslevel=6,
        ) as archive:
            for source, member in entries:
                archive.write(source, arcname=member)
    except Exception:
        output.unlink(missing_ok=True)
        raise

    result = {
        "output": str(output),
        "members": [member for _, member in entries],
        "size_bytes": output.stat().st_size,
    }
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(2)
