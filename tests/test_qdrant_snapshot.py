"""Small, in-memory examples of the standalone Qdrant 1.20.3 snapshot layout."""
import io
import json
import tarfile
from unittest.mock import Mock

import pytest

from src.core.disaster_recovery import backup, digest, restore, verify
from src.core.encrypted_backup import backup_encrypted, seal
from src.core.qdrant_snapshot import check_snapshot
from tests.recovery_helpers import FakeQdrant, requires_posix, state


VERSION = "1.20.3"
MARKER = "snapshot/files/version.info"
SEGMENT = "0/segments/second.tar"


def archive(entries):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as out:
        for name, data in entries:
            entry = tarfile.TarInfo(name)
            if data is None:
                entry.type = tarfile.SYMTYPE
                entry.linkname = "unrelated"
            else:
                entry.size = len(data)
            out.addfile(entry, io.BytesIO(data or b""))
    return buf.getvalue()


ROOT = ("version.info", b"0.4.2")
GOOD = archive([("snapshot/files/segment.json", b"{}"), (MARKER, b"0.6.0")])
FIRST = ("0/segments/first.tar", GOOD)
BAD = archive([(MARKER, bytes(5))])


def snapshot(last=GOOD):
    return archive([ROOT, FIRST, ("0/wal/open-1", bytes(5000)), (SEGMENT, last)])


def test_valid_snapshot_across_shards_without_unpacking(tmp_path):
    path = tmp_path / "test.snapshot"
    path.write_bytes(archive([FIRST, ("1/segments/first.tar", GOOD), ROOT]))
    check_snapshot(path, VERSION)
    assert list(tmp_path.iterdir()) == [path]


def test_qdrant_segments_can_end_exactly_after_last_file_block(tmp_path):
    path = tmp_path / "test.snapshot"
    path.write_bytes(snapshot(GOOD[:2048]))
    check_snapshot(path, VERSION)


def sparse_header(name, *, extended=False):
    # A GNU sparse entry with a logical length of five and no data extents.
    entry = tarfile.TarInfo(name)
    entry.type = tarfile.GNUTYPE_SPARSE
    header = bytearray(entry.tobuf(format=tarfile.GNU_FORMAT))
    header[482] = int(extended)
    header[483:495] = b"00000000005\x00"
    header[148:156] = b"        "
    header[148:156] = b"%06o\x00 " % sum(header)
    return bytes(header)


def test_sparse_files_are_checked_by_content(tmp_path):
    path = tmp_path / "test.snapshot"
    path.write_bytes(snapshot(sparse_header("snapshot/files/status.dat") + GOOD))
    check_snapshot(path, VERSION)
    path.write_bytes(snapshot(sparse_header(MARKER)))
    with pytest.raises(ValueError, match="unreadable version.info"):
        check_snapshot(path, VERSION)


@pytest.mark.parametrize("nested", [False, True])
def test_extension_chain_limit_applies_to_one_member_at_a_time(tmp_path, nested):
    def prefix(count):
        header = tarfile.TarInfo("extension")
        header.type = tarfile.XHDTYPE
        record = b"11 uid=123\n"
        header.size = len(record)
        return (header.tobuf() + record.ljust(tarfile.BLOCKSIZE, b"\0")) * count

    def chained(count):
        # Two members at the limit must work even in the same archive.
        data = GOOD if nested else snapshot()
        first_end = 2 * tarfile.BLOCKSIZE
        data = prefix(16) + data[:first_end] + prefix(count) + data[first_end:]
        return snapshot(data) if nested else data

    path = tmp_path / "test.snapshot"
    path.write_bytes(chained(16))
    check_snapshot(path, VERSION)
    path.write_bytes(chained(17))
    with pytest.raises(ValueError, match="too many extended headers"):
        check_snapshot(path, VERSION)


def test_long_extension_chain_stops_before_reading_next_payload():
    class HeadersOnly(io.BytesIO):
        def read(self, n):
            if self.tell() + n > 17 * tarfile.BLOCKSIZE:
                pytest.fail("read payload beyond the extension chain limit")
            return super().read(n)

    header = tarfile.TarInfo("extension")
    header.type = tarfile.XGLTYPE
    data = header.tobuf() * 16
    header.type = tarfile.GNUTYPE_LONGNAME
    header.size = 10
    path = Mock()
    path.open.return_value = HeadersOnly(data + header.tobuf())
    with pytest.raises(ValueError, match="too many extended headers"):
        check_snapshot(path, VERSION)


@pytest.mark.parametrize("nested", [False, True])
@pytest.mark.parametrize("available", [0, 504, 511])
def test_short_sparse_extension_block_is_rejected(tmp_path, nested, available):
    # A sparse header with the continuation flag set requires a complete block.
    data = sparse_header("snapshot/files/status.dat", extended=True) + bytes(available)
    path = tmp_path / "test.snapshot"
    # Start with valid markers. A final short block must not be mistaken for
    # an allowed segment EOF after an otherwise complete member.
    path.write_bytes(snapshot(GOOD[:2048] + data) if nested else data)
    with pytest.raises(ValueError, match="truncated metadata"):
        check_snapshot(path, VERSION)


def test_complete_sparse_extension_block_is_accepted(tmp_path):
    data = sparse_header("snapshot/files/status.dat", extended=True) + bytes(tarfile.BLOCKSIZE)
    path = tmp_path / "test.snapshot"
    path.write_bytes(snapshot(data + GOOD))
    check_snapshot(path, VERSION)


@pytest.mark.parametrize("kind", [
    tarfile.XHDTYPE, tarfile.XGLTYPE, tarfile.SOLARIS_XHDTYPE,
    tarfile.GNUTYPE_LONGNAME, tarfile.GNUTYPE_LONGLINK,
])
@pytest.mark.parametrize("size", [1024 * 1024 + 1, -1])
def test_invalid_extension_size_stops_at_header(kind, size):
    class HeaderOnly(io.BytesIO):
        def read(self, n):
            if self.tell() + n > tarfile.BLOCKSIZE:
                pytest.fail("read extension payload before validating its declared size")
            return super().read(n)

    header = tarfile.TarInfo("extension")
    header.type = kind
    header.size = size
    path = Mock()
    path.open.return_value = HeaderOnly(header.tobuf(format=tarfile.GNU_FORMAT))
    with pytest.raises(ValueError, match="excessive metadata size"):
        check_snapshot(path, VERSION)


@pytest.mark.parametrize("nested", [False, True])
def test_complete_pax_record_limit_is_independent_of_read_chunking(tmp_path, nested):
    def extended(size):
        header = tarfile.TarInfo("extension")
        header.type = tarfile.XHDTYPE
        header.size = size
        prefix = f"{size} comment=".encode()
        record = prefix + b"a" * (size - len(prefix) - 1) + b"\n"
        padding = bytes(-size % tarfile.BLOCKSIZE)
        data = header.tobuf() + record + padding
        return snapshot(data + GOOD) if nested else data + snapshot()

    path = tmp_path / "test.snapshot"
    path.write_bytes(extended(1024 * 1024))
    check_snapshot(path, VERSION)
    path.write_bytes(extended(1024 * 1024 + 1))
    with pytest.raises(ValueError, match="excessive metadata size"):
        check_snapshot(path, VERSION)


def test_global_pax_header_cannot_hide_an_oversized_extension(tmp_path):
    first = tarfile.TarInfo("global")
    first.type = tarfile.XGLTYPE
    record = b"11 uid=123\n"
    first.size = len(record)
    second = tarfile.TarInfo("extension")
    second.type = tarfile.GNUTYPE_LONGNAME
    second.size = 2 * 1024 * 1024
    path = tmp_path / "test.snapshot"
    path.write_bytes(first.tobuf() + record.ljust(tarfile.BLOCKSIZE, b"\0") + second.tobuf())
    with pytest.raises(ValueError, match="excessive metadata size"):
        check_snapshot(path, VERSION)


def test_large_regular_members_are_skipped(tmp_path):
    segment = archive([("snapshot/files/vectors.dat", bytes(2 * 1024 * 1024)), (MARKER, b"0.6.0")])
    path = tmp_path / "test.snapshot"
    path.write_bytes(snapshot(segment))
    check_snapshot(path, VERSION)


def test_excessive_extended_header_size_is_rejected_before_read(tmp_path):
    header = tarfile.TarInfo("extension")
    header.type = tarfile.XHDTYPE
    header.size = 2 * 1024 * 1024
    path = tmp_path / "test.snapshot"
    path.write_bytes(header.tobuf())
    with pytest.raises(ValueError, match="excessive metadata size"):
        check_snapshot(path, VERSION)


@pytest.mark.parametrize("payload", [
    b"garbage", archive([]), archive([ROOT]), archive([FIRST]),
    archive([ROOT, ROOT, FIRST]), archive([("version.info", bytes(5)), FIRST]),
    archive([ROOT, FIRST, FIRST]), archive([ROOT, FIRST, (SEGMENT, None)]),
    archive([ROOT, FIRST, ("../" + SEGMENT, BAD)]),
    archive([ROOT, FIRST, ("./" + SEGMENT, BAD)]),
    archive([ROOT, FIRST, ("0/segments/second", BAD)]),
    snapshot(b"garbage"), snapshot(archive([])), snapshot(archive([(MARKER, None)])),
    snapshot(archive([(MARKER, b"0.6.0"), (MARKER, b"0.6.0")])),
    snapshot(archive([(MARKER, b"0.6.0"), ("./" + MARKER, bytes(5))])),
    snapshot(GOOD[:1600]), snapshot(GOOD[:2300]), snapshot(BAD), snapshot()[:12000],
], ids=["invalid", "empty", "no-segments", "no-root", "duplicate-root", "zero-root",
        "duplicate-segment", "linked-segment", "traversal", "aliased-segment", "missing-tar",
        "invalid-inner", "no-marker", "linked-marker", "duplicate-marker", "aliased-marker",
        "truncated-inner", "partial-end", "zero-segment", "truncated-outer"])
def test_reject_invalid_snapshot(tmp_path, payload):
    path = tmp_path / "test.snapshot"
    path.write_bytes(payload)
    with pytest.raises(ValueError, match="Qdrant snapshot"):
        check_snapshot(path, VERSION)


@pytest.mark.parametrize("bad", [b"", b"\x000.6.0", b"0.6.0\n", b"0-6-0", b"1.2", b"1.2." + b"1" * 100])
def test_invalid_marker_bytes(tmp_path, bad):
    path = tmp_path / "test.snapshot"
    path.write_bytes(snapshot(archive([(MARKER, bad)])))
    with pytest.raises(ValueError, match="Qdrant snapshot"):
        check_snapshot(path, VERSION)


def test_other_versions_keep_the_previous_compatibility_contract(tmp_path):
    path = tmp_path / "other.snapshot"
    path.write_bytes(b"unknown format")
    check_snapshot(path, "1.19.0")


class Node(FakeQdrant):
    corrupt = False

    def topology(self):
        return VERSION, sorted(self.names)

    def download(self, name, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(snapshot(BAD if self.corrupt and name == "second" else GOOD))


@requires_posix
@pytest.mark.parametrize("encrypted", [False, True])
def test_bad_last_collection_never_published(tmp_path, encrypted):
    source, target, staging = (tmp_path / n for n in ("source", "backup", "staging"))
    state(source)
    staging.mkdir(mode=0o700)
    node = Node(["first", "second"])
    node.corrupt = True
    with pytest.raises(ValueError, match="Qdrant snapshot"):
        if encrypted:
            backup_encrypted(source, target, node, bytes(32), staging)
        else:
            backup(source, target, node)
    assert not target.exists() and not list(staging.iterdir())
    assert not list(tmp_path.glob(".checkpoint-*"))


@requires_posix
def test_preexisting_bad_snapshot_with_matching_checksum_never_reaches_target(tmp_path):
    source, bundle, staging = (tmp_path / n for n in ("source", "backup", "staging"))
    state(source)
    staging.mkdir(mode=0o700)
    manifest = backup(source, bundle, Node(["first", "second"]))
    target = Node()
    restore(bundle, tmp_path / "positive", target)
    assert target.uploads == ["first", "second"]
    name = manifest["collections"][-1]["file"]
    path = bundle / name
    path.write_bytes(snapshot(BAD))
    with pytest.raises(ValueError, match="Checksum or size mismatch"):
        verify(bundle)
    # Simulate a bad source snapshot covered by a valid, pre-existing manifest.
    manifest["files"][name] = digest(path)
    (bundle / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    for operation in (lambda: verify(bundle),
                      lambda: seal(bundle, tmp_path / "envelope", bytes(32), staging),
                      lambda: restore(bundle, tmp_path / "negative", object())):
        with pytest.raises(ValueError, match="Qdrant snapshot"):
            operation()
    assert not (tmp_path / "negative").exists() and not (tmp_path / "envelope").exists()
    assert not list(staging.iterdir())
