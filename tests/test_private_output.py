"""Real output permissions and no-replace behavior using synthetic records."""
import os
import stat
from pathlib import Path

import pytest

from src.books.private_output import write_bytes_private


def assert_private(path: Path):
    assert stat.S_ISREG(path.lstat().st_mode)
    if os.name != "nt":
        assert path.stat().st_mode & 0o077 == 0
        return
    import win32api
    import win32con
    import win32security as sec

    token = sec.OpenProcessToken(win32api.GetCurrentProcess(), win32con.TOKEN_QUERY)
    try:
        user, _ = sec.GetTokenInformation(token, sec.TokenUser)
    finally:
        token.Close()
    sd = sec.GetFileSecurity(str(path), sec.DACL_SECURITY_INFORMATION | sec.OWNER_SECURITY_INFORMATION)
    assert sd.GetSecurityDescriptorOwner() == user
    assert sd.GetSecurityDescriptorControl()[0] & sec.SE_DACL_PROTECTED
    acl = sd.GetSecurityDescriptorDacl()
    assert acl is not None and acl.GetAceCount() == 1
    (kind, flags), mask, trustee = acl.GetAce(0)
    assert kind == sec.ACCESS_ALLOWED_ACE_TYPE and not flags and trustee == user
    assert mask & 3 == 3


def test_private_bytes_are_exclusive_and_preserve_utf8(tmp_path):
    dst = tmp_path / "phiếu.json"
    payload = '{"nhãn": ""}\n'.encode()
    write_bytes_private(dst, payload)
    assert_private(dst)
    with pytest.raises(FileExistsError):
        write_bytes_private(dst, b"overwritten")
    assert dst.read_bytes() == payload


def test_private_destination_must_be_new_even_when_a_hardlink(tmp_path):
    original = tmp_path / "original"
    original.write_bytes(b"intact")
    link = tmp_path / "new"
    os.link(original, link)
    with pytest.raises(FileExistsError):
        write_bytes_private(link, b"replaced")
    assert original.read_bytes() == b"intact"


@pytest.mark.skipif(os.name != "nt", reason="Windows file descriptors only")
def test_unverified_windows_file_gets_no_private_bytes(tmp_path, monkeypatch):
    import win32security as sec
    dst = tmp_path / "denied.json"
    def deny(*args):
        raise PermissionError("Unable to read ACL")
    monkeypatch.setattr(sec, "GetSecurityInfo", deny)
    with pytest.raises(PermissionError):
        write_bytes_private(dst, b"sample")
    assert dst.read_bytes() == b""


@pytest.mark.skipif(os.name != "nt", reason="Windows device names")
@pytest.mark.parametrize("leaf", ["report.json:alternate", "NUL", "com1.txt", "report.", "report "])
def test_reject_windows_special_files(tmp_path, leaf):
    with pytest.raises(ValueError, match="regular"):
        write_bytes_private(tmp_path / leaf, b"sample")
    assert not list(tmp_path.iterdir())
