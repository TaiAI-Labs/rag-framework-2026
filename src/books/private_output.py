"""Write a new local review artifact. The operator controls its parent directory."""
import os
from pathlib import Path


def _write_windows(path: Path, data: bytes) -> None:
    # Python mode bits alone do not describe Windows file access. Supply the
    # security descriptor at creation, then verify the open handle before I/O.
    try:
        import ntsecuritycon as rights
        import pywintypes
        import win32api
        import win32con
        import win32file
        import win32security as sec
    except ImportError as exc:
        raise RuntimeError("Private Windows output requires the review extra") from exc

    is_reserved = os.path.isreserved(path.name) if hasattr(os.path, "isreserved") else path.is_reserved()
    if ":" in path.name or is_reserved or path.name.endswith((" ", ".")):
        raise ValueError("Expected a regular review file")
    token = sec.OpenProcessToken(win32api.GetCurrentProcess(), win32con.TOKEN_QUERY)
    try:
        user = sec.GetTokenInformation(token, sec.TokenUser)[0]
    finally:
        token.Close()
    sid = sec.ConvertSidToStringSid(user)
    attrs = pywintypes.SECURITY_ATTRIBUTES()
    attrs.bInheritHandle = False
    attrs.SECURITY_DESCRIPTOR = sec.ConvertStringSecurityDescriptorToSecurityDescriptor(
        f"O:{sid}D:P(A;;FA;;;{sid})", sec.SDDL_REVISION_1
    )
    try:
        handle = win32file.CreateFile(
            str(path), win32con.GENERIC_WRITE | rights.READ_CONTROL, 0, attrs,
            win32con.CREATE_NEW, win32con.FILE_ATTRIBUTE_NORMAL, None
        )
    except pywintypes.error as exc:
        if exc.winerror in (80, 183):
            raise FileExistsError(path) from exc
        raise
    try:
        sd = sec.GetSecurityInfo(handle, sec.SE_FILE_OBJECT,
                                 sec.OWNER_SECURITY_INFORMATION | sec.DACL_SECURITY_INFORMATION)
        acl = sd.GetSecurityDescriptorDacl()
        flags, _ = sd.GetSecurityDescriptorControl()
        if (sd.GetSecurityDescriptorOwner() != user or not flags & sec.SE_DACL_PROTECTED
                or acl is None or acl.GetAceCount() != 1):
            raise PermissionError("Private file permissions not established")
        header, mask, trustee = acl.GetAce(0)
        if (header != (sec.ACCESS_ALLOWED_ACE_TYPE, 0) or mask != rights.FILE_ALL_ACCESS
                or trustee != user):
            raise PermissionError("Unexpected access on private output")
        error, written = win32file.WriteFile(handle, data)
        if error or written != len(data):
            raise OSError("Incomplete private output")
        win32file.FlushFileBuffers(handle)
    finally:
        handle.Close()


def write_bytes_private(path: Path, data: bytes) -> None:
    """Create an owner-only file without replacing an existing file or link."""
    if os.name == "nt":
        _write_windows(Path(path), data)
        return
    if os.name != "posix":
        raise RuntimeError("Unsupported platform for private output")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as handle:
        if os.fstat(handle.fileno()).st_mode & 0o077:
            raise PermissionError("Private file permissions not established")
        handle.write(data)
