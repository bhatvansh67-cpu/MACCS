"""Safe repository snapshot loading (GitHub tarball + local directory) with secret scanning."""

import fnmatch
import io
import re
import tarfile
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

IGNORED_DIRS = frozenset(
    {
        ".git",
        "node_modules",
        "dist",
        "build",
        ".next",
        ".nuxt",
        "coverage",
        ".turbo",
        "vendor",
        "__pycache__",
    }
)

IGNORED_FILE_GLOBS = (
    "*.min.js",
    "*.min.css",
    "*.map",
    "*.lock",
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
)

SECRET_FILE_GLOBS = (
    ".env",
    ".env.*",
    "*.pem",
    "*.key",
    "*.p12",
    "*.pfx",
    "id_rsa",
    "id_ed25519",
)

SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("private_key_header", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github_token", re.compile(r"\b(?:ghp|gho|ghs|ghu|github_pat)_[A-Za-z0-9_]{20,}\b")),
    ("openai_key", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}\b")),
    ("maccs_api_key", re.compile(r"\bmaccs_ak_[a-z0-9]{12}_[A-Za-z0-9_-]{16,}\b")),
)


class SnapshotSafetyError(Exception):
    """Raised when a snapshot violates size, count, path-traversal, or symlink limits."""


@dataclass(frozen=True)
class SnapshotFile:
    path: str  # Normalized POSIX relative path (e.g. "src/auth/login.ts")
    content: bytes


@dataclass
class SnapshotBundle:
    files: dict[str, SnapshotFile] = field(default_factory=dict)
    skipped_counts: Counter[str] = field(default_factory=Counter)
    skipped_samples: list[dict[str, str]] = field(default_factory=list)

    def record_skip(self, path: str, reason: str) -> None:
        self.skipped_counts[reason] += 1
        if len(self.skipped_samples) < 50:
            self.skipped_samples.append({"path": path, "reason": reason})


def _normalize_member_path(raw_path: str, *, strip_top_dir: bool) -> str | None:
    cleaned = raw_path.replace("\\", "/").lstrip("./")
    if not cleaned:
        return None
    if raw_path.startswith("/") or re.match(r"^[A-Za-z]:", raw_path):
        raise SnapshotSafetyError(f"Absolute path forbidden in snapshot: {raw_path}")
    pure = PurePosixPath(cleaned)
    if ".." in pure.parts:
        raise SnapshotSafetyError(f"Path traversal forbidden in snapshot: {raw_path}")
    parts = pure.parts[1:] if strip_top_dir else pure.parts
    if not parts:
        return None
    return PurePosixPath(*parts).as_posix()


def _skip_reason_for_path(rel_path: str) -> str | None:
    parts = PurePosixPath(rel_path).parts
    if any(part in IGNORED_DIRS for part in parts[:-1]):
        return "ignored_dir"
    name = parts[-1]
    if any(fnmatch.fnmatch(name, pat) for pat in SECRET_FILE_GLOBS):
        return "secret_filename"
    if any(fnmatch.fnmatch(name, pat) for pat in IGNORED_FILE_GLOBS):
        return "ignored_glob"
    return None


def scan_for_secrets(content: bytes) -> str | None:
    text = content.decode("utf-8", errors="ignore")
    for label, pattern in SECRET_PATTERNS:
        if pattern.search(text):
            return f"secret_pattern:{label}"
    return None


def _is_binary(content: bytes) -> bool:
    return b"\x00" in content[:8192]


def _accept_file(
    bundle: SnapshotBundle,
    rel_path: str,
    content: bytes,
    *,
    max_file_bytes: int,
) -> None:
    reason = _skip_reason_for_path(rel_path)
    if reason:
        bundle.record_skip(rel_path, reason)
        return
    if len(content) > max_file_bytes:
        bundle.record_skip(rel_path, "file_too_large")
        return
    if _is_binary(content):
        bundle.record_skip(rel_path, "binary_file")
        return
    secret_hit = scan_for_secrets(content)
    if secret_hit:
        bundle.record_skip(rel_path, secret_hit)
        return
    bundle.files[rel_path] = SnapshotFile(path=rel_path, content=content)


def load_tarball_snapshot(
    tarball_bytes: bytes,
    *,
    strip_top_dir: bool = True,
    max_archive_bytes: int = 50 * 1024 * 1024,
    max_file_bytes: int = 1 * 1024 * 1024,
    max_files: int = 5000,
) -> SnapshotBundle:
    if len(tarball_bytes) > max_archive_bytes:
        raise SnapshotSafetyError(f"Archive exceeds {max_archive_bytes} bytes")

    bundle = SnapshotBundle()
    extracted_total = 0
    seen_files = 0
    with tarfile.open(fileobj=io.BytesIO(tarball_bytes), mode="r:*") as tf:
        for member in tf.getmembers():
            if member.issym() or member.islnk():
                raise SnapshotSafetyError(f"Symlink/hardlink forbidden in snapshot: {member.name}")
            if member.isdev():
                raise SnapshotSafetyError(f"Device entry forbidden in snapshot: {member.name}")
            rel_path = _normalize_member_path(member.name, strip_top_dir=strip_top_dir)
            if rel_path is None or member.isdir():
                continue
            if not member.isfile():
                continue

            seen_files += 1
            if seen_files > max_files:
                raise SnapshotSafetyError(f"Snapshot exceeds maximum file count ({max_files})")
            reason = _skip_reason_for_path(rel_path)
            if reason:
                bundle.record_skip(rel_path, reason)
                continue
            if member.size > max_file_bytes:
                bundle.record_skip(rel_path, "file_too_large")
                continue
            extracted_total += member.size
            if extracted_total > max_archive_bytes:
                raise SnapshotSafetyError(
                    f"Extracted snapshot exceeds maximum size ({max_archive_bytes} bytes)"
                )

            fh = tf.extractfile(member)
            if fh is None:
                continue
            data = fh.read(max_file_bytes + 1)
            _accept_file(bundle, rel_path, data, max_file_bytes=max_file_bytes)
    return bundle


def load_directory_snapshot(
    root: Path,
    *,
    max_file_bytes: int = 1 * 1024 * 1024,
    max_files: int = 5000,
) -> SnapshotBundle:
    bundle = SnapshotBundle()
    resolved_root = root.resolve()
    seen_files = 0

    for item in sorted(resolved_root.rglob("*")):
        if item.is_symlink():
            raise SnapshotSafetyError(f"Symlink forbidden in snapshot: {item}")
        if not item.is_file():
            continue
        rel_path = item.relative_to(resolved_root).as_posix()
        seen_files += 1
        if seen_files > max_files:
            raise SnapshotSafetyError(f"Snapshot exceeds maximum file count ({max_files})")
        reason = _skip_reason_for_path(rel_path)
        if reason:
            bundle.record_skip(rel_path, reason)
            continue
        if item.stat().st_size > max_file_bytes:
            bundle.record_skip(rel_path, "file_too_large")
            continue
        _accept_file(bundle, rel_path, item.read_bytes(), max_file_bytes=max_file_bytes)
    return bundle
