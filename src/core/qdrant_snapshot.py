"""Read only the version markers of the pinned standalone Qdrant snapshot format."""
import re
import tarfile
from pathlib import Path


_MAX_METADATA_SIZE = 1024 * 1024
_MAX_EXTENSIONS_PER_MEMBER = 16
_EXTENDED_HEADERS = (
    tarfile.XHDTYPE, tarfile.XGLTYPE, tarfile.SOLARIS_XHDTYPE,
    tarfile.GNUTYPE_LONGNAME, tarfile.GNUTYPE_LONGLINK,
)


def _invalid(reason):
    raise ValueError(f"Invalid Qdrant snapshot: {reason}")


class _SnapshotInfo(tarfile.TarInfo):
    def _proc_member(self, archive):
        # tarfile may read a single extension in several small chunks. Check
        # its declared length before dispatch, including chained extensions.
        reader = archive.fileobj
        if self.type in _EXTENDED_HEADERS:
            if not 0 <= self.size <= _MAX_METADATA_SIZE:
                _invalid("excessive metadata size")
            if reader.header_depth >= _MAX_EXTENSIONS_PER_MEMBER:
                _invalid("too many extended headers")
        # PAX and GNU long names parse the next header recursively. A regular
        # member ends the chain, so the limit does not count unrelated files.
        reader.header_depth += 1
        try:
            return super()._proc_member(archive)
        finally:
            reader.header_depth -= 1


class _Reader:
    """Allow seeks past vectors and WAL data. Bound reads of extended tar headers."""

    def __init__(self, stream):
        self._stream = stream
        self.header_depth = 0
        self.seek = stream.seek
        self.seekable = stream.seekable
        self.tell = stream.tell

    def read(self, size):
        if not 0 <= size <= _MAX_METADATA_SIZE:
            _invalid("excessive metadata size")
        data = self._stream.read(size)
        # A continuation block (including a GNU sparse map) must be complete.
        # Outside member processing, tarfile may probe EOF after the last file.
        if self.header_depth and len(data) != size:
            _invalid("truncated metadata")
        return data


def _open_archive(stream):
    return tarfile.open(fileobj=_Reader(stream), mode="r:", tarinfo=_SnapshotInfo)


def _members(archive, *, segment=False):
    for member in archive:
        if (any(part in ("", ".", "..") for part in member.name.split("/"))
                or "\\" in member.name or member.size < 0
                or not (member.isfile() or member.isdir())):
            _invalid("unexpected archive member")
        yield member
    # tarfile can silently stop at a partial header. Qdrant may finish a
    # nested segment precisely at the final block without zero end markers.
    archive.fileobj.seek(archive.offset)
    end = archive.fileobj.read(1024)
    if end != bytes(1024) and not (segment and not end):
        _invalid("missing tar end markers")


def _version(archive, member):
    if not member.isfile() or not 5 <= member.size <= 64:
        _invalid("invalid version.info entry")
    with archive.extractfile(member) as data:
        if not re.fullmatch(rb"[0-9]+\.[0-9]+\.[0-9]+", data.read(65)):
            _invalid("unreadable version.info")


def _segment(stream):
    with _open_archive(stream) as inner:
        found = False
        for entry in _members(inner, segment=True):
            if entry.name == "snapshot/files/version.info":
                if found:
                    _invalid("duplicate segment version.info")
                _version(inner, entry)
                found = True
        if not found:
            _invalid("missing segment version.info")


def check_snapshot(path: Path, server_version: str) -> None:
    """Catch damaged source metadata even when the downloaded SHA-256 matches.

    The internal paths are specific to this server build. Preserve the existing
    inventory, checksum and exact-version restore checks for other formats.
    """
    if server_version != "1.20.3":
        return
    try:
        with path.open("rb") as source, _open_archive(source) as outer:
            segments = set()
            found = False
            for entry in _members(outer):
                if entry.name == "version.info":
                    if found:
                        _invalid("duplicate collection version.info")
                    _version(outer, entry)
                    found = True
                elif "segments" in entry.name.split("/") and not entry.isdir():
                    if (not re.fullmatch(r"[0-9]+/segments/[^/]+\.tar", entry.name)
                            or entry.name in segments):
                        _invalid("unexpected or duplicate segment")
                    segments.add(entry.name)
                    with outer.extractfile(entry) as stream:
                        _segment(stream)
            if not found or not segments:
                _invalid("missing collection version.info or segments")
    except (tarfile.TarError, EOFError, OverflowError) as exc:
        raise ValueError("Invalid Qdrant snapshot: damaged tar archive") from exc
