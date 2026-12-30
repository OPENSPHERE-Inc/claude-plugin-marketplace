#!/usr/bin/env python3
"""text-as-binary.py — print the diff of text that git renders as binary.

Usage: python3 -I text-as-binary.py <attr-source> <range> <diff-command>...

<diff-command> is a git diff command, one word per argument, with its options and
without revisions or paths; it must turn rename detection off. <range> is the
<from>..<to> to diff, and attributes are read from the tree-ish <attr-source>.

Prints a unified diff of each file that <diff-command> shows as binary in <range> but
that is judged to be text, and nothing when there is none. Control characters, except
a tab and a line's LF or CRLF, and bytes that are not UTF-8 are written as \\xNN, one
per byte. Exits 1 on a failure (message on stderr), with stdout possibly incomplete.

A file is judged to be text when every version of it, before and after:
  - is a blob of at most MAX_SIZE bytes,
  - does not start with a UTF-16 byte order mark, and
  - is empty, or holds something other than NUL and, NUL left out, at most
    MAX_NON_TEXT_PERCENT percent of undecodable bytes and of control characters other
    than tab, LF, and CR.

The detection is best effort. It also leaves out, without a message, a file whose diff
attribute is unset in <attr-source> (-diff or binary), and a path that is not UTF-8, is
longer than MAX_PATH_BYTES, or is a directory on the other side of <range>.
"""

import os
import re
import subprocess
import sys

MAX_SIZE = 1024 * 1024
MAX_NON_TEXT_PERCENT = 5
UTF16_BOMS = (b"\xff\xfe", b"\xfe\xff")
MAX_PATH_BYTES = 4096
# Windows limits a command line to 32,767 characters, and quoting can double a path.
MAX_BATCH_BYTES = 8000

NO_BLOB_MODES = (b"000000", b"160000")  # no file, submodule

ASCII_CONTROLS = bytes({*range(0x01, 0x20), 0x7F} - {0x09, 0x0A, 0x0D})
# Matched against text decoded with surrogateescape: U+DC80-U+DCFF are undecodable bytes.
NON_TEXT = re.compile("[\x01-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\udc80-\udcff]+")
ESCAPED = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\udc80-\udcff]|\r(?!\n)")


class Error(Exception):
    pass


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


def check(returncode, what):
    if returncode != 0:
        raise Error(f"{what} exited with {returncode}")


def run(cmd, what, cwd=None, input=b""):
    proc = subprocess.run(cmd, cwd=cwd, input=input, stdout=subprocess.PIPE)
    check(proc.returncode, what)
    return proc.stdout


def split_nul(output):
    return output.split(b"\0")[:-1]


def changed_files(output):
    """Parse --raw --numstat -z output.

    Returns the blobs of each changed path as {path: [oid, ...]}, and the paths shown as
    binary, in the order of the diff.
    """
    blobs = {}
    binary = []
    records = iter(split_nul(output))
    for record in records:
        if record.startswith(b":"):
            fields = record[1:].split(b" ")
            path = next(records, None)
            if len(fields) != 5 or path is None:
                raise Error("unexpected output of git diff --raw")
            sides = zip(fields[:2], fields[2:4])
            blobs[path] = [oid for mode, oid in sides if mode not in NO_BLOB_MODES]
        else:
            fields = record.split(b"\t", 2)
            if len(fields) != 3 or fields[2] not in blobs:
                raise Error("unexpected output of git diff --numstat")
            if fields[:2] == [b"-", b"-"]:
                binary.append(fields[2])
    return blobs, binary


def is_utf8(data):
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


def usable_paths(paths, changed):
    # A literal pathspec also matches the files under it when it names a directory.
    directories = {path[:m.start()] for path in changed for m in re.finditer(b"/", path)}
    return [
        path for path in paths
        if len(path) <= MAX_PATH_BYTES and path not in directories and is_utf8(path)
    ]


def without_unset_diff(git, root, attr_source, paths):
    output = split_nul(run(
        [*git, "check-attr", f"--source={attr_source}", "--stdin", "-z", "diff"],
        "git check-attr", root, b"".join(path + b"\0" for path in paths),
    ))
    if output[0::3] != paths or len(output) != 3 * len(paths):
        raise Error("unexpected output of git check-attr")
    return [path for path, value in zip(paths, output[2::3]) if value != b"unset"]


def blob_sizes(git, root, oids):
    output = run(
        [*git, "cat-file", "--batch-check"],
        "git cat-file --batch-check", root, b"".join(oid + b"\n" for oid in oids),
    )
    sizes = {}
    for line in output.splitlines():
        fields = line.split(b" ")
        if len(fields) == 3 and fields[1] == b"blob":
            sizes[fields[0]] = int(fields[2])
    return sizes


def is_text(content):
    if not content:
        return True
    if content.startswith(UTF16_BOMS):
        return False
    content = content.replace(b"\0", b"")
    # Rejects most binaries without the slow count below: characters never outnumber bytes.
    controls = len(content) - len(content.translate(None, ASCII_CONTROLS))
    if not content or controls * 100 > len(content) * MAX_NON_TEXT_PERCENT:
        return False
    text = content.decode("utf-8", "surrogateescape")
    non_text = len(text) - len(NON_TEXT.sub("", text))
    return non_text * 100 <= len(text) * MAX_NON_TEXT_PERCENT


def read_blob(process, oid):
    # cat-file answers each request before it reads the next, so neither pipe fills up.
    process.stdin.write(oid + b"\n")
    process.stdin.flush()
    header = process.stdout.readline().split()
    if len(header) != 3 or header[1] != b"blob":
        raise Error(f"git cat-file --batch could not read {oid.decode('ascii', 'replace')}")
    size = int(header[2])
    content = process.stdout.read(size + 1)
    if len(content) != size + 1:
        raise Error("git cat-file --batch ended early")
    return content[:size]


def text_paths(git, root, paths, blobs):
    sizes = blob_sizes(git, root, [oid for path in paths for oid in blobs[path]])
    paths = [
        path for path in paths
        if all(sizes.get(oid, MAX_SIZE + 1) <= MAX_SIZE for oid in blobs[path])
    ]
    if not paths:
        return []
    with subprocess.Popen(
        [*git, "cat-file", "--batch"], cwd=root,
        stdin=subprocess.PIPE, stdout=subprocess.PIPE,
    ) as process:
        found = [
            path for path in paths
            if all(is_text(read_blob(process, oid)) for oid in blobs[path])
        ]
    check(process.returncode, "git cat-file --batch")
    return found


def batches(paths):
    batch = []
    size = 0
    for path in paths:
        if batch and size + len(path) > MAX_BATCH_BYTES:
            yield batch
            batch = []
            size = 0
        batch.append(path)
        size += len(path)
    if batch:
        yield batch


def escape(line):
    text = line.decode("utf-8", "surrogateescape")
    text = ESCAPED.sub(
        lambda m: "".join(f"\\x{b:02x}" for b in m[0].encode("utf-8", "surrogateescape")), text,
    )
    return text.encode("utf-8")


def print_text_diff(diff, root, revisions, paths, out):
    env = {**os.environ, "GIT_LITERAL_PATHSPECS": "1"}
    for batch in batches(paths):
        args = [path.decode("utf-8") if os.name == "nt" else path for path in batch]
        with subprocess.Popen(
            [*diff, "--text", revisions, "--", *args], cwd=root, env=env,
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        ) as process:
            for line in process.stdout:
                out.write(escape(line))
        check(process.returncode, "git diff --text")


def print_diff(attr_source, revisions, diff_command, out):
    program = executable("git")
    if program is None:
        raise Error("git not found on PATH")
    diff = [program, *diff_command[1:]]
    # A relative core.fsmonitor resolves in the working tree, which can hold untrusted
    # files, and git runs that hook when it reads the index.
    git = [program, "-c", "core.fsmonitor="]

    cdup = run([*git, "rev-parse", "--show-cdup"], "git rev-parse")
    root = os.fsdecode(cdup.rstrip(b"\r\n")) or "."
    blobs, paths = changed_files(run(
        [*diff, "--raw", "--no-abbrev", "--numstat", "-z", revisions, "--"], "git diff", root,
    ))
    paths = usable_paths(paths, blobs)
    if paths:
        paths = without_unset_diff(git, root, attr_source, paths)
    if paths:
        paths = text_paths(git, root, paths, blobs)
    print_text_diff(diff, root, revisions, paths, out)


def main():
    if len(sys.argv) < 4:
        print(
            "Error: usage: text-as-binary.py <attr-source> <range> <diff-command>...",
            file=sys.stderr,
        )
        return 1
    try:
        print_diff(sys.argv[1], sys.argv[2], sys.argv[3:], sys.stdout.buffer)
        sys.stdout.buffer.flush()
    except (Error, OSError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
