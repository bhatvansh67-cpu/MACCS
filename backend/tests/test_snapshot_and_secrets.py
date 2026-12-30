import io
import tarfile
from pathlib import Path

import pytest
from app.intelligence.snapshot import (
    SnapshotSafetyError,
    load_directory_snapshot,
    load_tarball_snapshot,
    scan_for_secrets,
)

FIXTURE_REPO = Path(__file__).parent / "fixtures" / "sample_ts_repo"


def _make_tar(entries: list[tuple[str, bytes, bytes | None]]) -> bytes:
    """entries: (name, content, symlink_target_or_none)."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for name, data, sym_target in entries:
            info = tarfile.TarInfo(name=name)
            if sym_target is not None:
                info.type = tarfile.SYMTYPE
                info.linkname = sym_target.decode("utf-8")
                tf.addfile(info)
            else:
                info.size = len(data)
                tf.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def test_directory_snapshot_ignores_node_modules_and_secrets(tmp_path: Path) -> None:
    # Create .env and node_modules dynamically so fresh git clones pass without tracking them.
    env_file = tmp_path / ".env"
    env_file.write_text("SECRET_TOKEN=should_never_be_indexed\n", encoding="utf-8")
    nm_file = tmp_path / "node_modules" / "pkg" / "index.js"
    nm_file.parent.mkdir(parents=True)
    nm_file.write_text("export const ignored = true;\n", encoding="utf-8")
    src_file = tmp_path / "src" / "ok.ts"
    src_file.parent.mkdir(parents=True)
    src_file.write_text("export const ok = true;\n", encoding="utf-8")

    tmp_bundle = load_directory_snapshot(tmp_path)
    assert "src/ok.ts" in tmp_bundle.files
    assert ".env" not in tmp_bundle.files
    assert "node_modules/pkg/index.js" not in tmp_bundle.files
    assert tmp_bundle.skipped_counts["ignored_dir"] >= 1
    assert tmp_bundle.skipped_counts["secret_filename"] >= 1

    bundle = load_directory_snapshot(FIXTURE_REPO)
    assert "src/auth/service.ts" in bundle.files
    assert "src/dashboard/StatusBanner.tsx" in bundle.files
    assert "src/leaked.ts" not in bundle.files
    assert bundle.skipped_counts["secret_pattern:aws_access_key"] >= 1


def test_tarball_rejects_path_traversal_and_symlinks() -> None:
    traversal = _make_tar([("repo-abc/../../etc/passwd", b"root", None)])
    with pytest.raises(SnapshotSafetyError, match="Path traversal"):
        load_tarball_snapshot(traversal)

    symlink = _make_tar([("repo-abc/src/link.ts", b"", b"/etc/passwd")])
    with pytest.raises(SnapshotSafetyError, match="Symlink"):
        load_tarball_snapshot(symlink)


def test_tarball_enforces_archive_size_and_file_count_limits() -> None:
    tar_bytes = _make_tar(
        [
            ("repo-abc/a.ts", b"export const a = 1;", None),
            ("repo-abc/b.ts", b"export const b = 2;", None),
        ]
    )
    with pytest.raises(SnapshotSafetyError, match="Archive exceeds"):
        load_tarball_snapshot(tar_bytes, max_archive_bytes=10)
    with pytest.raises(SnapshotSafetyError, match="file count"):
        load_tarball_snapshot(tar_bytes, max_files=1)


def test_tarball_strips_top_dir_and_scans_secrets() -> None:
    tar_bytes = _make_tar(
        [
            ("repo-abc/src/ok.ts", b"export const ok = true;\n", None),
            ("repo-abc/src/bad.ts", b"const k = 'ghp_1234567890abcdefghij123456';\n", None),
            ("repo-abc/src/bin.dat", b"abc\x00def", None),
        ]
    )
    bundle = load_tarball_snapshot(tar_bytes)
    assert list(bundle.files.keys()) == ["src/ok.ts"]
    assert bundle.skipped_counts["secret_pattern:github_token"] == 1
    assert bundle.skipped_counts["binary_file"] == 1
    assert scan_for_secrets(b"-----BEGIN RSA PRIVATE KEY-----\n") == (
        "secret_pattern:private_key_header"
    )
