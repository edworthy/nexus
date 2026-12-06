"""Alpha3-56: copy an operator-downloaded recovery file without overwriting.

This intentionally does NOT call urbackupclientctl restore-start, parse ZIP
archives, access backup repositories or alter existing client files. Source
origin and backup/version authenticity are not verified; the operator must
retrieve the chosen file from the authenticated UrBackup interface first.
"""
from __future__ import annotations

from contextlib import ExitStack
import hashlib
import os
from pathlib import Path
import secrets
import stat

MAX_RESTORE_BYTES = 512 * 1024 * 1024
O_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
O_CLOEXEC = getattr(os, "O_CLOEXEC", 0)
DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC


class SafeRestoreError(ValueError):
    """Safe local copy error; never contains recovered file bytes."""


def _relative_parts(path: Path, home: Path, *, allow_file: bool = False) -> tuple[str, ...]:
    if not path.is_absolute() or ".." in path.parts:
        raise SafeRestoreError("Choose an absolute path without parent traversal.")
    try:
        parts = path.relative_to(home).parts
    except ValueError as exc:
        raise SafeRestoreError("Choose a path inside your home folder.") from exc
    if not parts or (not allow_file and len(parts) < 1):
        raise SafeRestoreError("Choose a subfolder inside your home.")
    if any(p in ("", ".", "..") or p.startswith(".") or
           len(p.encode("utf-8")) > 255 or any(ord(c) < 32 for c in p)
           for p in parts):
        raise SafeRestoreError("Hidden, unsafe or special path components are unsupported.")
    return parts


def _walk_directory(base_fd: int, parts: tuple[str, ...], stack: ExitStack) -> int:
    current = base_fd
    for part in parts:
        try:
            child = os.open(part, DIR_FLAGS, dir_fd=current)
        except OSError as exc:
            raise SafeRestoreError("A folder could not be opened securely.") from exc
        stack.callback(os.close, child)
        info = os.fstat(child)
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
            raise SafeRestoreError("The selected folder is not owned by this user.")
        current = child
    return current


def copy_downloaded_file(source: str, destination_folder: str, home: Path | None = None) -> dict:
    """Stream at most 512 MiB into a *new* file in a user-owned home subfolder.

    Every directory component is followed using dir_fd/O_NOFOLLOW; the file
    is opened O_NOFOLLOW and the output is created via an exclusive hard-link
    from a staged, same-directory temporary file, so no destination can be
    overwritten even after a race. Source is never modified.
    """
    base = (home or Path.home()).resolve(strict=True)
    src, dst = Path(source), Path(destination_folder)
    src_parts = _relative_parts(src, base, allow_file=True)
    dst_parts = _relative_parts(dst, base)
    if len(src_parts) < 2:
        raise SafeRestoreError("Choose a file from a subfolder such as Downloads.")
    basename = src_parts[-1]
    if not basename or basename.startswith("."):
        raise SafeRestoreError("The selected filename cannot be restored.")
    if src_parts[:-1] == dst_parts:
        raise SafeRestoreError("Choose a separate destination folder, not the download location.")

    with ExitStack() as stack:
        try:
            root = os.open(str(base), DIR_FLAGS)
        except OSError as exc:
            raise SafeRestoreError("Cannot open the user's home folder.") from exc
        stack.callback(os.close, root)
        from_fd = _walk_directory(root, src_parts[:-1], stack)
        to_fd = _walk_directory(root, dst_parts, stack)
        try:
            in_fd = os.open(basename, os.O_RDONLY | O_NOFOLLOW | O_CLOEXEC, dir_fd=from_fd)
        except OSError as exc:
            raise SafeRestoreError("The downloaded file could not be opened safely.") from exc
        stack.callback(os.close, in_fd)
        before = os.fstat(in_fd)
        if not stat.S_ISREG(before.st_mode) or before.st_uid != os.getuid():
            raise SafeRestoreError("Select a regular downloaded file owned by you.")
        if not 0 < before.st_size <= MAX_RESTORE_BYTES:
            raise SafeRestoreError("Choose a nonempty file of at most 512 MiB.")

        # The temporary file lives in the destination directory on the same
        # filesystem. The final link is exclusive and never replaces a file.
        stage = ".nexus-restore-" + secrets.token_hex(16)
        try:
            out_fd = os.open(stage, os.O_CREAT | os.O_EXCL | os.O_WRONLY |
                             O_NOFOLLOW | O_CLOEXEC, 0o600, dir_fd=to_fd)
        except OSError as exc:
            raise SafeRestoreError("Cannot create a private recovery staging file.") from exc
        try:
            digest = hashlib.sha256()
            copied = 0
            while True:
                chunk = os.read(in_fd, 1024 * 1024)
                if not chunk:
                    break
                copied += len(chunk)
                if copied > MAX_RESTORE_BYTES:
                    raise SafeRestoreError("The selected file exceeds the 512 MiB limit.")
                digest.update(chunk)
                view = memoryview(chunk)
                while view:
                    written = os.write(out_fd, view)
                    if written <= 0:
                        raise SafeRestoreError("Could not write the recovered file.")
                    view = view[written:]
            after = os.fstat(in_fd)
            if (copied != before.st_size or after.st_size != before.st_size or
                    after.st_mtime_ns != before.st_mtime_ns or
                    after.st_ctime_ns != before.st_ctime_ns):
                raise SafeRestoreError("The downloaded file changed during recovery.")
            os.fsync(out_fd)
            # os.link fails with EEXIST if final name already exists.
            try:
                os.link(stage, basename, src_dir_fd=to_fd, dst_dir_fd=to_fd,
                        follow_symlinks=False)
            except FileExistsError as exc:
                raise SafeRestoreError("A file with this name already exists in the destination; nothing was overwritten.") from exc
            except OSError as exc:
                raise SafeRestoreError("Recovery copy could not be committed safely.") from exc
        finally:
            os.close(out_fd)
            try:
                os.unlink(stage, dir_fd=to_fd)
            except FileNotFoundError:
                pass
        return {
            "file_name": basename, "destination": str(dst / basename),
            "bytes_copied": copied, "sha256": digest.hexdigest(),
            "copy_created": True, "source_untouched": True,
            "overwrote_existing": False, "backup_origin_verified": False,
            "restore_verified": False,
        }
