#!/usr/bin/env python3
"""scratch-guard.py — single implementation of the .claude/tmp/ containment check
and of the lookup of the working tree that holds it.

Usage: python3 scratch-guard.py [-p|-w] <path>
       python3 scratch-guard.py --main-root

Prints the normalized path on stdout and exits 0 when <path> stays under
.claude/tmp/ of the current directory (printed relative to it) or, for an
absolute path outside the current directory, under .claude/tmp/ of any
working tree root of the same repository, the current one included (printed
absolute). Exits 1 on any violation (message on stderr).
With -p the parent directory is additionally resolved to its physical path
and re-checked, so a symlinked directory component cannot escape; exits 3
when the parent directory does not exist and its deepest existing ancestor
resolves inside .claude/tmp/ (an ancestor resolving outside exits 1, so a
follow-up mkdir -p cannot escape). With -w the final component is
resolved as well (following even a dangling symlink), so a symlinked entry
cannot redirect a file write outside .claude/tmp/; use it for write targets.
Both exit 1 when .claude or .claude/tmp is a symlink or an NTFS junction.

With --main-root prints, spelled as git prints it, the root of the
repository's main working tree, or the root of the current working tree when
git names no main one (a bare repository, or a linked worktree of a submodule
or of a repository with a separate git directory). Exits 1 outside a working
tree. The current directory may be a subdirectory of the working tree.
"""

import os
import subprocess
import sys
from pathlib import Path

SCRATCH_ROOT = Path(".claude/tmp")
SYMLINK_RULE = (".claude, .claude/tmp, and .claude/worktrees "
                "must not be symlinks or junctions")


class GitError(Exception):
    pass


def fail(message):
    print(f"Error: {message}", file=sys.stderr)
    return 1


def to_windows_drive_path(raw):
    # Git Bash spells Windows absolute paths as /<drive>/rest; native Windows
    # Python does not treat that as absolute. Rewrite it to <DRIVE>:/rest.
    # No-op off Windows and on paths that are not in that form.
    if os.name != "nt":
        return raw
    if len(raw) >= 2 and raw[0] == "/" and raw[1].isalpha():
        if len(raw) == 2 or raw[2] == "/":
            return f"{raw[1].upper()}:{raw[2:]}"
    return raw


def cwd_candidates():
    # $PWD (exported by shells) keeps the logical cwd with symlinks
    # unresolved, matching how shell callers spell absolute paths;
    # Path.cwd() is the physical form.
    yield Path.cwd()
    env_pwd = os.environ.get("PWD", "")
    if env_pwd:
        pwd = Path(to_windows_drive_path(env_pwd))
        if pwd.is_absolute():
            yield pwd


def executable(name):
    # Windows looks a bare program name up in the working directory before
    # PATH, and the working directory can hold untrusted checked-out files.
    if os.name == "nt" and not name.lower().endswith(".exe"):
        name += ".exe"
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        entry = entry.strip('"')
        path = os.path.join(entry, name)
        if os.path.isabs(entry) and os.path.isfile(path) and os.access(path, os.X_OK):
            return path
    return None


def is_worktree(path):
    # A main working tree has a .git directory and a linked one a .git file.
    # Python before 3.13 raises on errors such as EACCES or ESTALE; treat an
    # unreachable entry as absent like later versions do.
    try:
        return (path / ".git").exists()
    except OSError:
        return False


def git_lines(*args):
    # git ends lines with "\n" alone; a path may hold what str.splitlines() also splits on.
    git = executable("git")
    if git is None:
        raise GitError("git not found on PATH")
    try:
        proc = subprocess.run([git, *args], capture_output=True)
    except OSError as e:
        raise GitError(f"git could not be run: {e}") from None
    if proc.returncode != 0:
        raise GitError(proc.stderr.decode("utf-8", "replace").strip()
                       or f"git {args[0]} exited with {proc.returncode}")
    return proc.stdout.decode("utf-8", "surrogateescape").removesuffix("\n").split("\n")


def worktree_entries():
    # Yields (root, usable) per entry, the main working tree's first and root as git spells
    # it. Bare entries, prunable entries, and entries without a .git entry (a locked worktree
    # that was removed, even if its directory was recreated) are not usable working trees.
    root, listed = None, True
    for line in git_lines("worktree", "list", "--porcelain") + [""]:
        if not line:
            if root is not None:
                yield root, listed and is_worktree(Path(to_windows_drive_path(root)))
            root, listed = None, True
        elif line.startswith("worktree "):
            root = line[len("worktree "):]
        elif line in ("bare", "prunable") or line.startswith("prunable "):
            listed = False


def worktree_roots():
    # A session switched into a linked worktree still keeps its scratch files
    # in the working tree it was launched from.
    try:
        for root, usable in worktree_entries():
            if usable:
                yield Path(to_windows_drive_path(root))
    except GitError:
        return


def main_root():
    lines = git_lines("rev-parse", "--show-toplevel", "--absolute-git-dir", "--git-common-dir")
    if len(lines) != 3:
        raise GitError("a repository path containing a newline is not supported")
    toplevel, git_dir, common_dir = lines
    try:
        if os.path.samefile(to_windows_drive_path(git_dir), to_windows_drive_path(common_dir)):
            return toplevel
    except OSError as e:
        raise GitError(f"cannot compare the git directories: {e}") from None
    root, usable = next(worktree_entries(), (None, False))
    return root if usable else toplevel


def locate(target, raw):
    # Returns (base, rel): rel is the path below base, and base is None when
    # rel is relative to the CWD. rel is None when <path> is under neither the
    # CWD nor .claude/tmp/ of any worktree root.
    if not (target.is_absolute() or raw.startswith(("/", "\\"))):
        return None, target
    for cwd in cwd_candidates():
        try:
            return None, target.relative_to(cwd)
        except ValueError:
            continue
    for root in worktree_roots():
        try:
            rel = target.relative_to(root)
        except ValueError:
            continue
        if rel.parts[: len(SCRATCH_ROOT.parts)] == SCRATCH_ROOT.parts:
            return root, rel
    return None, None


def is_link(path):
    # is_symlink() and os.path.islink() are false for an NTFS junction. os.readlink() raises
    # ValueError on a Windows reparse point that is neither a symlink nor a junction.
    try:
        os.readlink(path)
    except (OSError, ValueError):
        return False
    return True


def resolve(path):
    # Path.resolve() of some Python 3.9 releases on Windows does not follow a dangling link.
    return Path(os.path.realpath(path))


def missing_parent_status(target, raw, scratch_root, scratch_real):
    # rc=3 lets the caller mkdir -p every missing component, so the deepest
    # existing ancestor (following even a dangling link) must itself
    # resolve inside scratch_root, or a symlinked component could redirect
    # the mkdir outside. Ancestors at or above scratch_root are skipped:
    # scratch_real resolves through those same components, so they can
    # never appear to escape.
    ancestor = target.parent
    while not (ancestor.exists() or is_link(ancestor)):
        if ancestor == ancestor.parent:
            break
        ancestor = ancestor.parent
    if len(ancestor.parts) > len(scratch_root.parts):
        try:
            resolved_ancestor = resolve(ancestor)
        except OSError:
            return fail(f"cannot resolve the parent directory: {raw}")
        if not resolved_ancestor.is_relative_to(scratch_real):
            return fail(f"resolved path escapes {SCRATCH_ROOT.as_posix()}/: {raw}")
    return 3


def guard(mode, raw):
    base, target = locate(Path(to_windows_drive_path(raw)), raw)
    if target is None:
        return fail(f"absolute path is outside the current project: {raw}")

    parts = target.parts
    if ".." in parts:
        return fail(f"path containing '..' is not allowed: {raw}")
    if parts[: len(SCRATCH_ROOT.parts)] != SCRATCH_ROOT.parts:
        return fail(f"path is not under {SCRATCH_ROOT.as_posix()}/: {raw}")
    if len(parts) <= len(SCRATCH_ROOT.parts):
        return fail(f"the bare {SCRATCH_ROOT.as_posix()}/ root is not allowed: {raw}")

    scratch_root = SCRATCH_ROOT
    if base is not None:
        scratch_root = base / SCRATCH_ROOT
        target = base / target

    if mode is not None:
        # Resolve physical (link-free) paths so a linked component
        # cannot escape scratch_root.
        if is_link(scratch_root):
            return fail(f"{SCRATCH_ROOT.as_posix()} itself is a symlink or junction: "
                        f"{raw} ({SYMLINK_RULE})")
        if is_link(scratch_root.parent):
            return fail(f"{SCRATCH_ROOT.parent.as_posix()} is a symlink or junction: "
                        f"{raw} ({SYMLINK_RULE})")
        try:
            # Non-strict: scratch_root may not exist yet (rc=3 lets the
            # caller create it).
            scratch_real = resolve(scratch_root)
        except OSError:
            return fail(f"cannot resolve {SCRATCH_ROOT.as_posix()}: {raw}")
        try:
            resolved_parent = target.parent.resolve(strict=True)
        except FileNotFoundError:
            return missing_parent_status(target, raw, scratch_root, scratch_real)
        except OSError:
            return fail(f"cannot resolve the parent directory: {raw}")
        if not resolved_parent.is_dir():
            return fail(f"parent directory exists but cannot be entered: {raw}")
        if not resolved_parent.is_relative_to(scratch_real):
            return fail(f"resolved path escapes {SCRATCH_ROOT.as_posix()}/: {raw}")
        if mode == "-w":
            try:
                resolved_target = resolve(target)
            except OSError:
                return fail(f"cannot resolve the write target: {raw}")
            if not resolved_target.is_relative_to(scratch_real):
                return fail(f"resolved path escapes {SCRATCH_ROOT.as_posix()}/: {raw}")

    sys.stdout.buffer.write((target.as_posix() + "\n").encode())
    return 0


def main(argv):
    mode = None
    args = list(argv)
    if args and args[0] == "--main-root":
        if len(args) != 1:
            return fail("--main-root takes no argument")
        try:
            root = main_root()
        except GitError as e:
            return fail(str(e))
        sys.stdout.buffer.write((root + "\n").encode("utf-8", "surrogateescape"))
        return 0
    if args and args[0] in ("-p", "-w"):
        mode = args.pop(0)
    if len(args) != 1 or not args[0]:
        return fail("a path argument is required")
    return guard(mode, args[0])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
