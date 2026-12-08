"""Repository safeguards for local runtime data, time sources and docs."""

import subprocess
from pathlib import Path

import config


def _git(*args):
    return subprocess.run(
        ["git", *args], cwd=config.PROJECT_DIR, check=True, capture_output=True, text=True
    ).stdout


def test_gitignore_covers_database_sidecars_env_and_uploads():
    samples = (
        "data/check.db", "data/check.sqlite", "data/check.sqlite3",
        "data/check-wal", "data/check-shm", ".env", "uploads/id-proof.pdf",
    )
    for path in samples:
        result = subprocess.run(
            ["git", "check-ignore", "--no-index", "--quiet", path],
            cwd=config.PROJECT_DIR,
        )
        assert result.returncode == 0, f"Expected {path} to be ignored."


def test_no_database_env_or_upload_files_are_tracked():
    tracked = [Path(path) for path in _git("ls-files").splitlines()]
    unsafe = []
    for path in tracked:
        name = path.name.lower()
        if (name.endswith((".db", ".sqlite", ".sqlite3", "-wal", "-shm"))
                or name == ".env"
                or (name.startswith(".env.") and name != ".env.example")
                or "uploads" in {part.lower() for part in path.parts}):
            unsafe.append(path.as_posix())
    assert unsafe == []


def test_backend_and_core_use_the_shared_clock_module():
    direct_calls = ("datetime.now(", "datetime.utcnow(", "date.today(")
    offenders = []
    for folder in ("backend", "core"):
        for path in (config.PROJECT_DIR / folder).rglob("*.py"):
            if path == config.PROJECT_DIR / "core" / "clock.py":
                continue
            source = path.read_text(encoding="utf-8")
            if any(call in source for call in direct_calls):
                offenders.append(path.relative_to(config.PROJECT_DIR).as_posix())
    assert offenders == []


def test_readme_and_docs_do_not_use_absolute_d_drive_links():
    documents = [config.PROJECT_DIR / "README.md", *(config.PROJECT_DIR / "docs").rglob("*.md")]
    offenders = [path.relative_to(config.PROJECT_DIR).as_posix() for path in documents
                 if "D:/" in path.read_text(encoding="utf-8")
                 or "D:\\" in path.read_text(encoding="utf-8")]
    assert offenders == []
