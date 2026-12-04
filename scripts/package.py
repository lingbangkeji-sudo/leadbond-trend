"""Reproducibly build dist/leadbond-trend.zip from skills/leadbond-trend and README.md.

Python 3.9+, standard library only.
"""

from __future__ import annotations

import argparse
import zipfile
from pathlib import Path


TEXT_EXTENSIONS = {".md", ".py", ".yaml", ".yml", ".json", ".txt", ".html", ".css", ".js"}
SKIP_NAMES = {"__pycache__", ".DS_Store", "Thumbs.db"}
FIXED_ZIP_TIME = (1980, 1, 1, 0, 0, 0)


def _should_skip(path: Path) -> bool:
    if path.name in SKIP_NAMES or path.suffix == ".pyc":
        return True
    return any(part in SKIP_NAMES for part in path.parts)


def _read_normalized(path: Path) -> bytes:
    data = path.read_bytes()
    if path.suffix.lower() in TEXT_EXTENSIONS:
        data = data.replace(b"\r\n", b"\n")
    return data


def build_zip(repo_root: Path, output_zip: Path) -> list[tuple[str, int]]:
    skill_dir = repo_root / "skills" / "leadbond-trend"
    readme = repo_root / "README.md"
    if not skill_dir.is_dir():
        raise FileNotFoundError(f"Skill directory not found: {skill_dir}")

    output_zip.parent.mkdir(parents=True, exist_ok=True)
    entries: list[tuple[str, bytes]] = []

    if readme.is_file():
        entries.append(("README.md", _read_normalized(readme)))

    files = sorted(p for p in skill_dir.rglob("*") if p.is_file() and not _should_skip(p.relative_to(skill_dir)))
    for file_path in files:
        rel = file_path.relative_to(skill_dir).as_posix()
        arcname = f"leadbond-trend/{rel}"
        entries.append((arcname, _read_normalized(file_path)))

    manifest: list[tuple[str, int]] = []
    with zipfile.ZipFile(output_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for arcname, payload in entries:
            info = zipfile.ZipInfo(filename=arcname, date_time=FIXED_ZIP_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            zf.writestr(info, payload)
            manifest.append((arcname, len(payload)))
    return manifest


def main() -> int:
    cli = argparse.ArgumentParser(description="重新打包 dist/leadbond-trend.zip")
    cli.add_argument("--output", default=None, help="自定义输出 zip 路径，默认 dist/leadbond-trend.zip")
    args = cli.parse_args()

    repo_root = Path(__file__).resolve().parent.parent
    output_zip = Path(args.output) if args.output else repo_root / "dist" / "leadbond-trend.zip"
    manifest = build_zip(repo_root, output_zip)
    print(f"Built {output_zip} ({output_zip.stat().st_size} bytes, {len(manifest)} files):")
    for arcname, size in manifest:
        print(f"  - {arcname} ({size} B)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
