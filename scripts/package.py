"""Reproducibly build dist/leadbond-trend.zip and dist/LeadBondTrend-Windows-Setup.zip.

Python 3.9+, standard library only.
"""

from __future__ import annotations

import argparse
import zipfile
from pathlib import Path


TEXT_EXTENSIONS = {".md", ".py", ".yaml", ".yml", ".json", ".txt", ".html", ".css", ".js", ".ps1", ".bat"}
WINDOWS_CRLF_EXTENSIONS = {".bat", ".ps1", ".txt"}
UTF8_BOM_EXTENSIONS = {".ps1"}
SKIP_NAMES = {"__pycache__", ".DS_Store", "Thumbs.db"}
FIXED_ZIP_TIME = (1980, 1, 1, 0, 0, 0)


def _should_skip(path: Path) -> bool:
    if path.name in SKIP_NAMES or path.suffix == ".pyc":
        return True
    return any(part in SKIP_NAMES for part in path.parts)


def _read_normalized(path: Path, *, windows_script_mode: bool = False) -> bytes:
    data = path.read_bytes()
    ext = path.suffix.lower()
    if ext not in TEXT_EXTENSIONS:
        return data
    # Strip existing BOM before normalizing line endings
    if data.startswith(b"\xef\xbb\xbf"):
        data = data[3:]
    data = data.replace(b"\r\n", b"\n")
    if windows_script_mode and ext in WINDOWS_CRLF_EXTENSIONS:
        data = data.replace(b"\n", b"\r\n")
    if windows_script_mode and ext in UTF8_BOM_EXTENSIONS:
        data = b"\xef\xbb\xbf" + data
    return data


def _write_zip(output_zip: Path, entries: list[tuple[str, bytes]]) -> list[tuple[str, int]]:
    output_zip.parent.mkdir(parents=True, exist_ok=True)
    manifest: list[tuple[str, int]] = []
    with zipfile.ZipFile(output_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for arcname, payload in entries:
            info = zipfile.ZipInfo(filename=arcname, date_time=FIXED_ZIP_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            zf.writestr(info, payload)
            manifest.append((arcname, len(payload)))
    return manifest


def build_zip(repo_root: Path, output_zip: Path) -> list[tuple[str, int]]:
    skill_dir = repo_root / "skills" / "leadbond-trend"
    readme = repo_root / "README.md"
    if not skill_dir.is_dir():
        raise FileNotFoundError(f"Skill directory not found: {skill_dir}")

    entries: list[tuple[str, bytes]] = []
    if readme.is_file():
        entries.append(("README.md", _read_normalized(readme)))

    files = sorted(p for p in skill_dir.rglob("*") if p.is_file() and not _should_skip(p.relative_to(skill_dir)))
    for file_path in files:
        rel = file_path.relative_to(skill_dir).as_posix()
        entries.append((f"leadbond-trend/{rel}", _read_normalized(file_path)))
    return _write_zip(output_zip, entries)


def build_windows_installer_zip(repo_root: Path, output_zip: Path) -> list[tuple[str, int]]:
    skill_dir = repo_root / "skills" / "leadbond-trend"
    win_dir = repo_root / "installer" / "windows"
    if not skill_dir.is_dir() or not win_dir.is_dir():
        raise FileNotFoundError("Missing skill or installer/windows directory")

    root_prefix = "LeadBondTrend-Windows-Setup"
    entries: list[tuple[str, bytes]] = []

    top_files = {"双击安装-领邦观潮.bat", "使用说明.txt"}
    for file_path in sorted(p for p in win_dir.iterdir() if p.is_file() and not _should_skip(p)):
        data = _read_normalized(file_path, windows_script_mode=True)
        if file_path.name in top_files:
            arcname = f"{root_prefix}/{file_path.name}"
        else:
            arcname = f"{root_prefix}/installer/{file_path.name}"
        entries.append((arcname, data))

    skill_files = sorted(p for p in skill_dir.rglob("*") if p.is_file() and not _should_skip(p.relative_to(skill_dir)))
    for file_path in skill_files:
        rel = file_path.relative_to(skill_dir).as_posix()
        entries.append((f"{root_prefix}/leadbond-trend/{rel}", _read_normalized(file_path)))

    return _write_zip(output_zip, entries)


def main() -> int:
    cli = argparse.ArgumentParser(description="重新打包 dist/leadbond-trend.zip 与 dist/LeadBondTrend-Windows-Setup.zip")
    cli.add_argument("--output", default=None, help="自定义 Skill zip 输出路径，默认 dist/leadbond-trend.zip")
    cli.add_argument("--skip-windows", action="store_true", help="跳过 Windows 电脑版安装包构建")
    args = cli.parse_args()

    repo_root = Path(__file__).resolve().parent.parent
    skill_zip = Path(args.output) if args.output else repo_root / "dist" / "leadbond-trend.zip"
    manifest = build_zip(repo_root, skill_zip)
    print(f"Built {skill_zip} ({skill_zip.stat().st_size} bytes, {len(manifest)} files):")
    for arcname, size in manifest:
        print(f"  - {arcname} ({size} B)")

    if not args.skip_windows and (repo_root / "installer" / "windows").is_dir():
        win_zip = repo_root / "dist" / "LeadBondTrend-Windows-Setup.zip"
        win_manifest = build_windows_installer_zip(repo_root, win_zip)
        print(f"\nBuilt {win_zip} ({win_zip.stat().st_size} bytes, {len(win_manifest)} files):")
        for arcname, size in win_manifest:
            print(f"  - {arcname} ({size} B)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
