"""Build the versioned source zip for submission from the files git tracks.

    python -m scripts.package_release            # refuses uncommitted changes
    python -m scripts.package_release --allow-dirty --output-dir dist

The zip holds one top-level folder, helpdesk-<version>/, and a SHA-256 file is written next to it.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import subprocess
import sys
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REQUIRED = (
    "README.md",
    "CHANGELOG.md",
    "compose.yaml",
    "Dockerfile",
    "pyproject.toml",
    "uv.lock",
    "settings.example.toml",
    "data/tickets.jsonl",
    "data/training_extra.jsonl",
    "data/tester_tickets.jsonl",
    "data/fresh_holdout.jsonl",
    "docs/ACCURACY.md",
    "app/main.py",
    "migrations/001_initial.sql",
)
NEVER = re.compile(r"(^|/)(\.env|settings\.toml|staff-setup\.txt|.*\.db(-wal|-shm)?)$")
FIXED_TIME = (2026, 1, 1, 0, 0, 0)  # Identical inputs give an identical zip.


def project_version(root: Path = ROOT) -> str:
    match = re.search(r'^version\s*=\s*"([^"]+)"', (root / "pyproject.toml").read_text(encoding="utf-8"), re.MULTILINE)
    if not match:
        raise ValueError("pyproject.toml has no version")
    return match.group(1)


def tracked_files(root: Path = ROOT) -> list[str]:
    output = subprocess.run(["git", "ls-files", "-z"], cwd=root, check=True, capture_output=True).stdout
    return sorted(name for name in output.decode("utf-8").split("\0") if name)


def uncommitted(root: Path = ROOT) -> list[str]:
    output = subprocess.run(["git", "status", "--porcelain"], cwd=root, check=True, capture_output=True, text=True).stdout
    return [line for line in output.splitlines() if line.strip()]


def check_contents(files: list[str], version: str, root: Path = ROOT) -> None:
    missing = [name for name in REQUIRED if name not in files]
    if missing:
        raise ValueError("Release is missing required files: " + ", ".join(missing))
    private = [name for name in files if NEVER.search(name)]
    if private:
        raise ValueError("Release would include private or runtime files: " + ", ".join(private))
    if f"## {version}" not in (root / "CHANGELOG.md").read_text(encoding="utf-8"):
        raise ValueError(f"CHANGELOG.md has no section for version {version}")


def build(output_dir: Path, root: Path = ROOT) -> Path:
    version = project_version(root)
    files = tracked_files(root)
    check_contents(files, version, root)
    output_dir.mkdir(parents=True, exist_ok=True)
    folder = f"helpdesk-{version}"
    archive = output_dir / f"{folder}.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as bundle:
        for name in files:
            source = root / name
            if not source.is_file():  # deleted in the working tree but still tracked
                continue
            info = zipfile.ZipInfo(f"{folder}/{name}", date_time=FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            bundle.writestr(info, source.read_bytes())
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    archive.with_name(archive.name + ".sha256").write_text(f"{digest}  {archive.name}\n", encoding="utf-8")
    return archive


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "dist")
    parser.add_argument("--allow-dirty", action="store_true", help="Build even with uncommitted changes (for testing)")
    args = parser.parse_args()
    changes = uncommitted()
    if changes and not args.allow_dirty:
        parser.error("commit or stash these changes first so the zip matches a commit:\n" + "\n".join(changes))
    try:
        archive = build(args.output_dir)
    except (ValueError, subprocess.CalledProcessError) as error:
        parser.error(str(error))
    size = archive.stat().st_size / 1024
    print(f"{archive} ({size:,.0f} KB)")
    print(archive.with_name(archive.name + ".sha256").read_text(encoding="utf-8").strip())
    return 0


if __name__ == "__main__":
    sys.exit(main())
