#!/usr/bin/env bash
# scratch-guard-test.sh — self-test for scripts/lib/scratch-guard.py, its consumers, worktree.sh,
# cdev's restore.sh, gh-pr.py's helpers, header parsing, and sparse checkout, gh-pr.py
# doc-checkout, gh-pr.py remove's path check, and render-review.py's metadata lines.
# Usage: bash tests/scratch-guard-test.sh
# Prints one FAIL line per broken case and exits non-zero; exits 0 when all pass.

set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
GUARD="${REPO_ROOT}/cdev/scripts/lib/scratch-guard.py"
CJ="${REPO_ROOT}/cdev/scripts/check-jsonl.py"
RM="${REPO_ROOT}/cdev/scripts/del-tmp.sh"
FD="${REPO_ROOT}/cdev/scripts/fetch-diff.sh"
CFD="${REPO_ROOT}/creview/scripts/fetch-diff.sh"
WT="${REPO_ROOT}/cdev/scripts/worktree.sh"
RS="${REPO_ROOT}/cdev/scripts/restore.sh"
GHPR="${REPO_ROOT}/creview/scripts/gh-pr.py"
RR="${REPO_ROOT}/creview/scripts/render-review.py"

fail=0
note() { printf '%s\n' "$*"; }
check() { # <name> <expected-rc> <actual-rc>
    if [[ "$2" -ne "$3" ]]; then
        note "FAIL: $1 (expected rc=$2, got rc=$3)"
        fail=1
    fi
}
# Creates a link to an existing directory, given as an absolute path. Returns non-zero, leaving
# nothing at <link>, where this kind of link cannot be created. Remove a link with rm <link>,
# without a trailing slash.
make_link() { # <symlink|junction> <target-dir> <link>
    case "$1" in
        symlink) MSYS=winsymlinks:nativestrict ln -s "$2" "$3" ;;
        junction)
            python3 -c 'import sys, _winapi; _winapi.CreateJunction(sys.argv[1], sys.argv[2])' \
                "$2" "$3"
            ;;
    esac 2>/dev/null
    [[ -L "$3" ]] && return 0
    rmdir "$3" 2>/dev/null
    return 1
}

# --- the shared copies must stay byte-identical -------------------------------
same() {
    cmp -s "${REPO_ROOT}/$1" "${REPO_ROOT}/$2" || { note "FAIL: $1 and $2 differ"; fail=1; }
}
same cdev/scripts/lib/scratch-guard.py src/cdev/scripts/lib/scratch-guard.py
same cdev/scripts/lib/scratch-guard.py creview/scripts/lib/scratch-guard.py
same cdev/scripts/lib/scratch-guard.py src/creview/scripts/lib/scratch-guard.py
same cdev/scripts/lib/scratch-guard.py cgh/scripts/lib/scratch-guard.py
same cdev/scripts/lib/scratch-guard.py src/cgh/scripts/lib/scratch-guard.py
same cdev/scripts/del-tmp.sh src/cdev/scripts/del-tmp.sh
same cdev/scripts/del-tmp.sh creview/scripts/del-tmp.sh
same cdev/scripts/del-tmp.sh src/creview/scripts/del-tmp.sh
same cdev/scripts/del-tmp.sh cgh/scripts/del-tmp.sh
same cdev/scripts/del-tmp.sh src/cgh/scripts/del-tmp.sh
same cdev/scripts/check-jsonl.py src/cdev/scripts/check-jsonl.py
same cdev/scripts/check-jsonl.py creview/scripts/check-jsonl.py
same cdev/scripts/check-jsonl.py src/creview/scripts/check-jsonl.py
same cdev/scripts/fetch-diff.sh src/cdev/scripts/fetch-diff.sh
same cdev/scripts/restore.sh src/cdev/scripts/restore.sh
same cdev/scripts/commit-plan.py src/cdev/scripts/commit-plan.py
same creview/scripts/fetch-diff.sh src/creview/scripts/fetch-diff.sh
same creview/scripts/lib/text-as-binary.py src/creview/scripts/lib/text-as-binary.py
same creview/scripts/gh-pr.py src/creview/scripts/gh-pr.py
same creview/scripts/compile-pr-comments.py src/creview/scripts/compile-pr-comments.py
same cgh/scripts/gh-review.py src/cgh/scripts/gh-review.py
same cdev/rules/prompt.md creview/rules/prompt.md
same src/cdev/rules/prompt.md src/creview/rules/prompt.md
for p in creview cgh; do
    same cdev/rules/scratch-root.md "${p}/rules/scratch-root.md"
    same src/cdev/rules/scratch-root.md "src/${p}/rules/scratch-root.md"
done
for d in src/cdev creview src/creview; do
    same cdev/scripts/worktree.sh "${d}/scripts/worktree.sh"
done

# --- consumer scripts must carry the executable bit in the git index ----------
mode_check() { # <repo-relative-script>
    local entry mode
    entry="$(git -C "${REPO_ROOT}" ls-files -s -- "$1")"
    mode="${entry%% *}"
    [[ "${mode}" == "100755" ]] \
        || { note "FAIL: $1 git mode '${mode:-missing}' (expected 100755)"; fail=1; }
}
for d in cdev creview src/cdev src/creview; do
    for s in fetch-diff.sh del-tmp.sh worktree.sh; do
        mode_check "${d}/scripts/${s}"
    done
done
for d in cgh src/cgh; do
    mode_check "${d}/scripts/del-tmp.sh"
done
for d in cdev src/cdev; do
    mode_check "${d}/scripts/restore.sh"
done

# --- syntax --------------------------------------------------------------------
for f in cdev/scripts/del-tmp.sh cdev/scripts/fetch-diff.sh creview/scripts/fetch-diff.sh \
    cdev/scripts/worktree.sh cdev/scripts/restore.sh; do
    bash -n "${REPO_ROOT}/${f}" || { note "FAIL: bash -n ${f}"; fail=1; }
done

# --- unit cases (sandbox) -------------------------------------------------------
SANDBOX="$(mktemp -d)"
trap 'cd / && { chmod -R u+rwx "${SANDBOX}" 2>/dev/null; rm -rf "${SANDBOX}"; }' EXIT
PYTHONPYCACHEPREFIX="${SANDBOX}/pycache" python3 -m py_compile "${GUARD}" \
    || { note "FAIL: python3 -m py_compile scratch-guard.py"; fail=1; }
PYTHONPYCACHEPREFIX="${SANDBOX}/pycache" python3 -m py_compile "${CJ}" || { note "FAIL: python3 -m py_compile check-jsonl.py"; fail=1; }
PYTHONPYCACHEPREFIX="${SANDBOX}/pycache" python3 -m py_compile "${GHPR}" \
    || { note "FAIL: python3 -m py_compile gh-pr.py"; fail=1; }
python3 -I -B - "${GHPR}" "${SANDBOX}" "${CJ}" <<'PY' || fail=1
import importlib.util
import json
import os
import subprocess
import sys

spec = importlib.util.spec_from_file_location("gh_pr", sys.argv[1])
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)
failed = False
SEPARATORS = "\u2028\u2029\u0085"


def jsonl(path):
    # Lines end at \n alone, with one \r before it removed.
    with open(path, encoding="utf-8", newline="") as f:
        lines = [line[:-1] if line.endswith("\r") else line for line in f.read().split("\n")]
    return [json.loads(line) for line in lines if line.strip()]


def report(case, want, got):
    global failed
    print(f"FAIL: gh-pr.py {case} (expected {want:.300}, got {got!r:.300})")
    failed = True


def expect(case, got, want):
    if got != want:
        report(case, repr(want), got)


def expect_error(case, func, *parts):
    try:
        got = func()
    except Exception as e:
        got = e
    if not isinstance(got, g.Error) or not all(p in str(got) for p in parts):
        report(case, f"an Error with {parts}", got)


job = "https://github.com/o/r/actions/runs/123/job/456"
for url, run_id in ((job, "123"), ("https://example.com/x", None), (None, None)):
    expect(f"check_key {url}", g.check_key({"workflowName": "w", "name": "n", "detailsUrl": url}),
           ("w", "n", run_id))

expect("any_case .mcp.json", g.any_case(".mcp.json"), ".[mM][cC][pP].[jJ][sS][oO][nN]")

for name in ("-x", "a..b", "", "bad name"):
    expect_error(f"valid_branch {name!r}", lambda name=name: g.valid_branch(name),
                 "invalid branch name")
expect("valid_branch creview-pr-12", g.valid_branch("creview-pr-12"), "creview-pr-12")


def threads_page(nodes, cursor=None):
    return json.dumps({"data": {"repository": {"pullRequest": {"reviewThreads": {
        "nodes": [{"isResolved": r, "comments": {"nodes": [{"databaseId": i}]}} for i, r in nodes],
        "pageInfo": {"hasNextPage": cursor is not None, "endCursor": cursor},
    }}}}})


def stub_run(*pages):
    # A page that is an Error fails that call.
    calls = []

    def run(cmd, **kwargs):
        calls.append(cmd)
        page = pages[len(calls) - 1]
        if isinstance(page, g.Error):
            raise page
        return page

    return run, calls


real_run, real_pages = g.run, g.api_pages
g.run, calls = stub_run(threads_page([(1, True), (2, False)], "c1"), threads_page([(3, True)]))
expect("resolved_threads over two pages", g.resolved_threads("h", "o/r", 7),
       ({1: True, 2: False, 3: True}, True))
expect("resolved_threads pages with the cursor", "cursor=c1" in calls[1], True)
expect("resolved_threads stops at the last page", len(calls), 2)
expect("resolved_threads starts with no cursor",
       [arg for arg in calls[0] if arg.startswith("cursor=")], [])
# calls[0][5:7] is the -f query= pair.
expect("resolved_threads command line", (calls[0][:5], calls[0][7:]),
       (["gh", "api", "graphql", "--hostname", "h"],
        ["-f", "owner=o", "-f", "name=r", "-F", "number=7"]))
g.run, _ = stub_run(threads_page([(1, True)], "c1"), g.Error("boom"))
expect("resolved_threads keeps what it read before a failure",
       g.resolved_threads("h", "o/r", 7), ({1: True}, False))
g.run, _ = stub_run("not json")
expect("resolved_threads on malformed output", g.resolved_threads("h", "o/r", 7), ({}, False))
unreadable = [
    {"isResolved": True, "comments": {"nodes": []}},
    {"isResolved": True, "comments": {"nodes": [{"databaseId": None}]}},
    {"isResolved": True, "comments": {"nodes": [{"databaseId": True}]}},
    {"isResolved": "yes", "comments": {"nodes": [{"databaseId": 4}]}},
    {"comments": {"nodes": [{"databaseId": 5}]}},
    None,
    {"isResolved": True, "comments": {"nodes": [{"databaseId": 1}]}},
]
page = json.loads(threads_page([]))
page["data"]["repository"]["pullRequest"]["reviewThreads"]["nodes"] = unreadable
g.run, _ = stub_run(json.dumps(page))
expect("resolved_threads skips only the threads it cannot read",
       g.resolved_threads("h", "o/r", 7), ({1: True}, False))
del page["data"]["repository"]["pullRequest"]["reviewThreads"]["pageInfo"]
page["data"]["repository"]["pullRequest"]["reviewThreads"]["nodes"] = unreadable[-1:]
g.run, _ = stub_run(json.dumps(page))
expect("resolved_threads keeps a page with no pageInfo", g.resolved_threads("h", "o/r", 7),
       ({1: True}, False))
real_max_pages, g.MAX_PAGES = g.MAX_PAGES, 2
g.run, _ = stub_run(threads_page([(1, True)], "c1"), threads_page([(2, True)], "c2"))
expect("resolved_threads past the page limit", g.resolved_threads("h", "o/r", 7),
       ({1: True, 2: True}, False))
g.MAX_PAGES = real_max_pages

g.run, _ = stub_run(threads_page([(10, True)]))
long_body = "y" * (g.BODY_CHARS + 1)
other_pages = {
    "repos/o/r/pulls/7/reviews": [
        {"id": 1, "state": "PENDING", "user": {"login": "me"}, "body": "draft"},
        {"id": 2, "state": "COMMENTED", "user": {"login": "x"}, "body": ""},
        {"id": 3, "state": "APPROVED", "user": {"login": "x"}, "submitted_at": "t1",
         "body": long_body},
        {"id": 4, "state": "DISMISSED", "user": {"login": "x"}, "submitted_at": "t3", "body": ""},
    ],
    "repos/o/r/issues/7/comments": [
        {"id": 8, "user": {"login": "y"}, "created_at": "t2", "body": long_body},
    ],
}
g.api_pages = lambda endpoint, host: ([
    {"id": 10, "line": 5, "side": "RIGHT", "path": "a", "user": {"login": "x"}, "body": "open"},
    {"id": 11, "in_reply_to_id": 10, "line": None, "original_line": 4, "path": "a", "body": "r"},
    {"id": 12, "line": None, "original_line": None, "side": "LEFT", "path": "b", "body": "file"},
    {"id": 13, "line": None, "original_line": 9, "path": "c", "body": "thread not known"},
    {"id": 14, "line": 1, "path": "d", "body": long_body},
    {"id": 15, "pull_request_review_id": 1, "line": 2, "path": "e", "body": "pending"},
    {"id": 16, "pull_request_review_id": 4, "line": 3, "path": "f", "body": "dismissed"},
] if endpoint.endswith("/pulls/7/comments") else other_pages[endpoint], True)
comments = g.all_comments("h", "o/r", 7)
got = comments["review_comments"]
expect("all_comments leaves out a pending review's comments", [c["id"] for c in got],
       [10, 11, 12, 13, 14, 16])
expect("all_comments keeps a submitted review with a body", comments["reviews"],
       [{"id": 3, "author": "x", "state": "APPROVED", "submitted_at": "t1",
         "body": long_body}])
expect("all_comments converts issue comments", comments["issue_comments"],
       [{"id": 8, "author": "y", "created_at": "t2", "body": long_body}])
expect("all_comments thread_resolved", [c["thread_resolved"] for c in got],
       [True, True, None, None, None, None])
expect("all_comments outdated", [c["outdated"] for c in got],
       [False, True, False, True, False, False])
expect("all_comments side", [c["side"] for c in got], ["RIGHT", None, "LEFT", None, None, None])
expect("all_comments review_dismissed", [c["review_dismissed"] for c in got],
       [False, False, False, False, False, True])
expect("all_comments keeps a body past BODY_CHARS", got[4]["body"], long_body)
expect("all_comments omitted", comments["omitted"], False)
expect("all_comments thread_states_complete with a comment in no known thread",
       comments["thread_states_complete"], False)
g.run, _ = stub_run(g.Error("boom"))
expect("all_comments thread_states_complete on a failure",
       g.all_comments("h", "o/r", 7)["thread_states_complete"], False)
g.api_pages = lambda endpoint, host: (
    [{"id": 1, "line": 1, "path": "a", "body": "x"}] if endpoint.endswith("/pulls/7/comments")
    else [], True)
g.run, _ = stub_run(threads_page([(1, True)]))
expect("all_comments thread_states_complete with every comment's thread known",
       g.all_comments("h", "o/r", 7)["thread_states_complete"], True)
g.run, _ = stub_run(threads_page([(1, True)], "c1"), g.Error("boom"))
expect("all_comments thread_states_complete with every comment known and a failed page",
       g.all_comments("h", "o/r", 7)["thread_states_complete"], False)
for capped_kind in ("/pulls/7/reviews", "/issues/7/comments", "/pulls/7/comments"):
    g.api_pages = lambda endpoint, host, kind=capped_kind: ([], not endpoint.endswith(kind))
    g.run, _ = stub_run(threads_page([]))
    expect(f"all_comments omitted with {capped_kind} past the page limit",
           g.all_comments("h", "o/r", 7)["omitted"], True)

hidden_pages = {
    "repos/o/r/pulls/7/reviews": [
        {"id": 20, "state": "COMMENTED", "user": {"login": "x"}, "body": "<!-- hidden -->\n"},
        {"id": 21, "state": "COMMENTED", "user": {"login": "x"}, "body": "seen<!-- hidden -->"},
        {"id": 22, "state": "COMMENTED", "user": {"login": "me"}, "body": "<!-- cgh:body -->"},
        {"id": 31, "state": "COMMENTED", "user": {"login": "x"}, "body": "`<!-- code -->`"},
    ],
    "repos/o/r/issues/7/comments": [
        {"id": 23, "user": {"login": "x"}, "body": "a<!-- closed -->b"},
        {"id": 24, "user": {"login": "x"}, "body": "a<!-- never closed"},
        {"id": 25, "user": {"login": "x"}, "body": "a<!<!-- x -->-- formed -->b"},
        {"id": 26, "user": None, "body": "<!-->a<!--->b"},
        {"id": 27, "user": {"login": "me"}, "body": "text<!-- cgh:reply issue -->"},
        {"id": 32, "user": {"login": "x"}, "body": "a\n <!-- at a line start, never closed\nb"},
        {"id": 33, "user": {"login": "x"}, "body": "```\n<!-- fence -->\n```"},
        {"id": 34, "user": {"login": "x"}, "body": "```suggestion\n<!-- line -->\n```\nb"},
        {"id": 35, "user": {"login": "x"}, "body": "~~~\n<!-- never closed fence"},
        {"id": 36, "user": {"login": "x"}, "body": "<!-- `code` inside -->a"},
        {"id": 37, "user": {"login": "x"}, "body": "a\n <!-- closed -->\nb"},
    ],
    "repos/o/r/pulls/7/comments": [
        {"id": 28, "line": 1, "path": "a", "user": {"login": "x"}, "body": "seen<!-- hidden -->"},
        {"id": 29, "line": 2, "path": "a", "user": {"login": "x"}, "body": "<!-- hidden -->"},
        {"id": 30, "line": 3, "path": "a", "user": {"login": "me"},
         "body": "<!-- cgh:finding M-1 line a:3 -->\nseen"},
    ],
}
g.api_pages = lambda endpoint, host: (hidden_pages[endpoint], True)
g.run, calls = stub_run(threads_page([]))
comments = g.all_comments("h", "o/r", 7)
expect("all_comments calls gh only for the thread states", len(calls), 1)
expect("all_comments removes hidden text from issue comments, the viewer's included",
       [c["body"] for c in comments["issue_comments"]],
       ["ab", "a<!-- never closed", "ab", "ab", "text", "a", "```\n<!-- fence -->\n```",
        "```suggestion\n<!-- line -->\n```\nb", "~~~\n<!-- never closed fence", "a", "a\n\nb"])
expect("all_comments removes hidden text from review comments, the viewer's included",
       [c["body"] for c in comments["review_comments"]], ["seen", "", "seen"])
expect("all_comments leaves out a review body of hidden text only, the viewer's included",
       [(r["id"], r["body"]) for r in comments["reviews"]],
       [(21, "seen"), (31, "`<!-- code -->`")])
expect("capped_conversation carries the bodies with hidden text removed",
       g.capped_conversation(comments)["issue_comments"][0]["body"], "ab")
expect("comment_batches carries the bodies with hidden text removed",
       g.comment_batches(comments)[0]["review_comments"][0]["body"], "seen")
g.run, g.api_pages = real_run, real_pages

many = {"review_comments": [{"id": i, "body": "x" * 5000} for i in range(g.MAX_COMMENTS + 5)],
        "reviews": [], "issue_comments": [], "omitted": False}
capped = g.capped_conversation(many)
expect("capped_conversation keeps the latest", [c["id"] for c in capped["review_comments"]],
       list(range(5, g.MAX_COMMENTS + 5)))
expect("capped_conversation clips a body", capped["review_comments"][0]["body"],
       "x" * g.COMMENT_CHARS + "\n[truncated]")
expect("capped_conversation omitted", capped["omitted"], True)
expect("capped_conversation leaves the full list as it is", many["review_comments"][0]["body"],
       "x" * 5000)
expect("capped_conversation under the limit omits nothing",
       g.capped_conversation({"review_comments": [], "reviews": [], "issue_comments": [],
                              "omitted": False})["omitted"], False)


def inline(i, reply=None, size=10):
    return {"id": i, "in_reply_to": reply, "body": "x" * size}


def batch_ids(batches):
    return [([c["id"] for c in b["review_comments"]], [r["id"] for r in b["reviews"]],
             [c["id"] for c in b["issue_comments"]]) for b in batches]


expect("comment_batches of no comments",
       g.comment_batches({"review_comments": [], "reviews": [], "issue_comments": [],
                          "omitted": False}), [])
split = {
    "review_comments": [inline(1), inline(2, size=500), inline(3, reply=1), inline(4)],
    "reviews": [inline(5)], "issue_comments": [inline(6)], "omitted": False,
}
one_unit = len(g.json.dumps(inline(1), ensure_ascii=False))
expect("comment_batches keeps a thread whole and packs up to the limit",
       batch_ids(g.comment_batches(split, limit=one_unit * 3)),
       [([1, 3], [], []), ([2], [], []), ([4], [5], [6])])
expect("comment_batches keeps everything in one batch under the limit",
       batch_ids(g.comment_batches(split, limit=10 ** 6)), [([1, 3, 2, 4], [5], [6])])

threads = {"review_comments": [
    {"id": 1, "in_reply_to": None, "thread_resolved": True, "body": "a"},
    {"id": 2, "in_reply_to": 1, "thread_resolved": True, "body": "b"},
    {"id": 3, "in_reply_to": None, "thread_resolved": False, "body": "c"},
    {"id": 4, "in_reply_to": None, "thread_resolved": None, "body": "d"},
], "reviews": [], "issue_comments": [], "omitted": False}
kept, skipped = g.leave_out_resolved(threads)
expect("leave_out_resolved keeps open and unknown threads",
       [c["id"] for c in kept["review_comments"]], [3, 4])
expect("leave_out_resolved counts threads, not comments", skipped, 1)
expect("leave_out_resolved leaves the full list as it is", len(threads["review_comments"]), 4)

expect("json_line escapes what str.splitlines() splits at and keeps other characters",
       g.json_line({"a": "x\u2028y\u2029z\u0085w\u00e9\n"}),
       '{"a": "x\\u2028y\\u2029z\\u0085w\u00e9\\n"}')

comment_dir = os.path.join(sys.argv[2], "fetched")
os.makedirs(comment_dir)
expect("write_comment_batches count", g.write_comment_batches(comment_dir, split), 1)
batch = jsonl(os.path.join(comment_dir, "pr-comments", "batch-1.jsonl"))
expect("write_comment_batches writes a line per comment, a thread's from its first one",
       [(c["type"], c["id"]) for c in batch],
       [("review_comment", 1), ("review_comment", 3), ("review_comment", 2), ("review_comment", 4),
        ("review", 5), ("issue_comment", 6)])
expect("write_comment_batches puts the type first beside the comment's fields",
       [list(batch[1]), batch[1]],
       [["type", "id", "in_reply_to", "body"], {"type": "review_comment", **inline(3, reply=1)}])

odd = "a\u2028b\u2029c\u0085d\r\ne"
odd_dir = os.path.join(sys.argv[2], "odd")
os.makedirs(odd_dir)
g.write_comment_batches(odd_dir, {
    "review_comments": [inline(1), {"id": 2, "in_reply_to": 1, "body": odd}],
    "reviews": [{"id": 3, "body": odd}], "issue_comments": [], "omitted": False,
})
odd_batch = os.path.join(odd_dir, "pr-comments", "batch-1.jsonl")
with open(odd_batch, "rb") as f:
    raw = f.read()
expect("a batch holds no raw line separator",
       [c for c in SEPARATORS if c.encode("utf-8") in raw], [])
expect("str.splitlines() splits a batch at its records only",
       len(raw.decode("utf-8").splitlines()), 3)
expect("a batch reads back the bodies", [c["body"] for c in jsonl(odd_batch)][1:], [odd, odd])

docs = os.path.join(sys.argv[2], "docs")
os.makedirs(docs)


def doc(name, *bullets, eol="\n"):
    # A bullet under a severity heading is a finding's text, not a header bullet.
    path = os.path.join(docs, name)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(eol.join(["# Report", "", "- **Date:** 2026-01-01", *bullets, "- **Scope:** x", "",
                          "## Major", "", "- **Trust:** on", "- **Branch:** x", ""]))
    return path


A, B = "a" * 40, "b" * 64
PR_LINE = f"- **PR:** https://github.com/o/r/pull/3 (head {A}, base {B})"
expect("parse_header with no header bullets", g.parse_header(doc("none.md")),
       {"pr": None, "branch": None, "trust": "off"})
expect("parse_header PR, Branch, and Trust",
       g.parse_header(doc("full.md", PR_LINE, "- **Branch:** feat/x", "- **Trust:** on",
                          eol="\r\n")),
       {"pr": {"url": "https://github.com/o/r/pull/3", "number": 3, "head_sha": A,
               "merge_base": B, "line": 3},
        "branch": "feat/x", "trust": "on"})
expect("parse_header a non-ASCII branch",
       g.parse_header(doc("ja.md", "- **Branch:** feature/日本語"))["branch"], "feature/日本語")
for bullet in (f"- **PR:** https://github.com/o/r/pull/3/files (head {A}, base {B})",
               f"- **PR:** https://example.com/x (head {A}, base {B})",
               f"- **PR:** https://github.com/o/r/pull/3 (head {A[:39]}, base {B})",
               f"- **PR:** https://github.com/o/r/pull/3 (head {A.upper()}, base {B})",
               "- **PR:** https://github.com/o/r/pull/3",
               "- **Branch:** a$(touch x)", "- **Branch:** it's", "- **Branch:** a b",
               "- **Branch:** -x", "- **Branch:** a..b", "- **Branch:** feature/#123",
               "- **Trust:** yes", "- **Trust:** ON"):
    expect_error(f"parse_header {bullet!r}", lambda b=bullet: g.parse_header(doc("bad.md", b)),
                 "malformed review document header")
expect_error("parse_header two Trust bullets",
             lambda: g.parse_header(doc("dup.md", "- **Trust:** off", "- **Trust:** on")),
             "more than one Trust bullet")
record = doc("record.md", PR_LINE, "- **Trust:** off", eol="\r\n")
g.record_branch(record, 3, "creview-pr-3")
with open(record, encoding="utf-8", newline="") as f:
    expect("record_branch inserts the Branch bullet after the PR bullet", f.readlines()[3:6],
           [PR_LINE + "\r\n", "- **Branch:** creview-pr-3\r\n", "- **Trust:** off\r\n"])
expect("record_branch writes a bullet parse_header reads", g.parse_header(record)["branch"],
       "creview-pr-3")

# What cmd_fetch writes and prints, with gh and git stubbed. HEAD is not the PR head.
saved = {name: getattr(g, name) for name in ("run", "view_pr", "all_comments")}
fetch_url, fetch_base = "https://github.com/o/r/pull/3", "c" * 40


def fetch_run(cmd, **kwargs):
    if cmd[0] == "git":
        return "d" * 40 + "\n"
    return json.dumps({"merge_base_commit": {"sha": B}})


def fetch(name, comments, *options):
    out = os.path.join(sys.argv[2], name)
    os.makedirs(out)
    g.all_comments = lambda host, repo, number: comments
    result = g.cmd_fetch(fetch_url, out, *options)
    batches = [os.path.join(out, "pr-comments", n)
               for n in sorted(os.listdir(os.path.join(out, "pr-comments")))]
    proc = subprocess.run([sys.executable, "-I", "-B", sys.argv[3], os.path.join(out, "pr.jsonl"),
                           os.path.join(out, "pr-context.jsonl"), *batches],
                          capture_output=True, encoding="utf-8", errors="replace")
    expect(f"check-jsonl.py accepts what cmd_fetch writes for {name}",
           (proc.returncode, proc.stderr), (0, ""))
    batch = [c["id"] for b in batches for c in jsonl(b) if c["type"] == "review_comment"]
    return result, batch, out


def context_of(out):
    return jsonl(os.path.join(out, "pr-context.jsonl"))


g.run = fetch_run
g.view_pr = lambda url, fields="": ("github.com", "o/r", 3, fetch_url, {
    "headRefOid": A, "baseRefOid": fetch_base, "title": "t", "body": "b",
    "statusCheckRollup": [],
})
fetched = {**threads, "thread_states_complete": True}
try:
    result, batch, out = fetch("fetch-all", fetched)
    expect("cmd_fetch skips nothing by default", result["resolved_threads_skipped"], 0)
    expect("cmd_fetch keeps every thread by default", batch, [1, 2, 3, 4])
    expect("cmd_fetch comment_batches", result["comment_batches"], 1)
    expect("cmd_fetch comments_omitted", result["comments_omitted"], False)
    with open(os.path.join(out, "pr.jsonl"), encoding="utf-8", newline="") as f:
        text = f.read()
    expect("cmd_fetch writes pr.jsonl on one line", (text.count("\n"), text.endswith("\n")),
           (1, True))
    expect("cmd_fetch pr.jsonl", json.loads(text), {
        "url": fetch_url, "repo": "o/r", "number": 3, "head_sha": A, "base_sha": fetch_base,
        "merge_base": B,
    })

    result, batch, out = fetch("fetch-skip", fetched, "--skip-resolved")
    expect("cmd_fetch --skip-resolved counts the threads", result["resolved_threads_skipped"], 1)
    expect("cmd_fetch --skip-resolved leaves them out of the batches", batch, [3, 4])
    expect("cmd_fetch --skip-resolved keeps them in the conversation",
           [c["id"] for c in context_of(out) if c["type"] == "review_comment"], [1, 2, 3, 4])

    result, _, out = fetch("fetch-omitted", {**fetched, "omitted": True,
                                             "thread_states_complete": False})
    expect("cmd_fetch comments_omitted past the page limit", result["comments_omitted"], True)
    expect("cmd_fetch thread_states_complete", result["thread_states_complete"], False)
    expect("pr-context.jsonl conversation_omitted past the page limit",
           context_of(out)[0]["conversation_omitted"], True)

    result, batch, out = fetch("fetch-none", {"review_comments": [], "reviews": [],
                                              "issue_comments": [], "omitted": False,
                                              "thread_states_complete": True})
    expect("cmd_fetch writes no batch without comments", (result["comment_batches"], batch),
           (0, []))
    expect("pr-context.jsonl without checks or comments is its meta line", context_of(out),
           [{"type": "meta", "title": "t", "body": "b", "conversation_omitted": False}])

    g.view_pr = lambda url, fields="": ("github.com", "o/r", 3, fetch_url, {
        "headRefOid": A, "baseRefOid": fetch_base, "title": "t\u2028", "body": "b" * 30000,
        "statusCheckRollup": [
            {"__typename": "StatusContext", "context": "ci/s", "state": "SUCCESS",
             "description": "d", "targetUrl": "https://example.com/s"},
            {"__typename": "CheckRun", "name": "build", "workflowName": "w",
             "status": "COMPLETED", "conclusion": "SUCCESS", "detailsUrl": None},
        ],
    })
    _, _, out = fetch("fetch-context", {
        **fetched,
        "reviews": [{"id": 12, "author": "x", "state": "COMMENTED", "submitted_at": "t",
                     "body": "r"}],
        "issue_comments": [{"id": 11, "author": "x", "created_at": "t", "body": "i"}],
    })
    context = context_of(out)
    expect("pr-context.jsonl opens with its meta line", context[0], {
        "type": "meta", "title": "t\u2028", "body": g.clip("b" * 30000, g.BODY_CHARS),
        "conversation_omitted": False,
    })
    expect("pr-context.jsonl has the checks, then the conversation by kind",
           [(c["type"], c.get("id", c.get("name"))) for c in context[1:]],
           [("check", "ci/s"), ("check", "build"), ("issue_comment", 11), ("review", 12),
            ("review_comment", 1), ("review_comment", 2), ("review_comment", 3),
            ("review_comment", 4)])
    expect("pr-context.jsonl keeps a check's fields", context[1], {
        "type": "check", "name": "ci/s", "state": "SUCCESS", "description": "d",
        "url": "https://example.com/s",
    })
    expect("pr-context.jsonl puts the type first", {list(c)[0] for c in context}, {"type"})
    with open(os.path.join(out, "pr-context.jsonl"), "rb") as f:
        expect("pr-context.jsonl holds no raw line separator",
               [c for c in SEPARATORS if c.encode("utf-8") in f.read()], [])

    hidden = "<!-- " + "h" * g.BODY_CHARS + " -->"
    g.view_pr = lambda url, fields="": ("github.com", "o/r", 3, fetch_url, {
        "headRefOid": A, "baseRefOid": fetch_base, "title": "T<!-- a -->",
        "body": hidden + "seen `<!-- code -->`", "statusCheckRollup": [],
    })
    _, _, out = fetch("fetch-hidden", fetched)
    meta = context_of(out)[0]
    expect("pr-context.jsonl holds the title and body without their HTML comments",
           (meta["title"], meta["body"]), ("T", "seen `<!-- code -->`"))
finally:
    for name, value in saved.items():
        setattr(g, name, value)

# A document doc-checkout cannot update after adding a PR worktree.
saved = {name: getattr(g, name) for name in ("run", "contains", "view_pr", "checkout_pr",
                                              "record_branch", "remove_worktree")}
added_path, removed = "/m/.claude/worktrees/creview-pr-3-20260101-000000", []


def deny(*args):
    raise PermissionError("denied")


g.run = lambda cmd, **kw: saved["run"](cmd, **kw) if cmd[1] == "check-ref-format" else ""
g.contains = lambda commit: False
g.view_pr = lambda url, fields="": ("github.com", "o/r", 3, url, {"headRefOid": A})
g.checkout_pr = lambda *args: {"main_root": "/m", "worktree_path": added_path}
g.record_branch = deny
g.remove_worktree = lambda path: removed.append(path) or ""
try:
    expect_error("doc-checkout --fix-branch with a document it cannot update",
                 lambda: g.cmd_doc_checkout(doc("locked.md", PR_LINE), "--fix-branch"),
                 "the review document could not be updated")
    expect("doc-checkout removes the worktree it added for a document it cannot update",
           removed, [added_path])
finally:
    for name, value in saved.items():
        setattr(g, name, value)

# The sparse checkout cmd_checkout runs through gh, run here with git checkout.
repo, wt = os.path.join(sys.argv[2], "sparse"), os.path.join(sys.argv[2], "sparse-wt")
agent_paths = ["CLAUDE.md", "sub/claude.MD", "sub/.Claude/x.md", "AGENTS.md", ".mcp.json",
               "docs/CLAUDE.local.md"]


def git(*args, cwd=repo, env=None):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t",
                    "-c", "commit.gpgsign=false", *args],
                   cwd=cwd, env=env, check=True, capture_output=True)


os.makedirs(repo)
git("init", "-q")
for path in ["sub/notes.txt", *agent_paths]:
    os.makedirs(os.path.dirname(os.path.join(repo, path)), exist_ok=True)
    with open(os.path.join(repo, path), "w") as f:
        f.write(path)
    git("add", "--", path)
    git("commit", "-qm", path)
git("branch", "tip")
base = f"HEAD~{len(agent_paths)}"
probe = dict(os.environ, GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="t.k", GIT_CONFIG_VALUE_0="v")
config_count = subprocess.run(["git", "config", "--get", "t.k"], env=probe,
                              capture_output=True, text=True).stdout.strip() == "v"
if not config_count:
    print("SKIP: gh-pr.py sparse checkout cases (git does not apply GIT_CONFIG_COUNT)")
else:
    # Under core.ignorecase=false the sparse patterns match case-sensitively, as on Linux.
    checkout = ("-c", "core.ignorecase=false", "checkout", "-q", "--detach", "tip")
    git("worktree", "add", "-q", "--no-checkout", "--detach", wt, base)
    sparse_env = g.leave_out_agent_files(wt, os.environ)
    git(*checkout, cwd=wt, env=sparse_env)
    expect("sparse checkout keeps sub/notes.txt",
           os.path.isfile(os.path.join(wt, "sub", "notes.txt")), True)
    expect("sparse checkout leaves out agent files", g.agent_file_left(wt), None)
    for p in agent_paths:
        expect(f"sparse checkout leaves out {p}", os.path.lexists(os.path.join(wt, p)), False)

    def current(path):
        return subprocess.run(["git", "branch", "--show-current"], cwd=path,
                              capture_output=True, text=True).stdout.strip()

    tip = subprocess.run(["git", "rev-parse", "tip"], cwd=repo, capture_output=True,
                         text=True).stdout.strip()
    g.attach_branch(wt, "fix", tip, sparse_env)
    expect("attach_branch creates the branch", current(wt), "fix")
    expect("attach_branch keeps agent files left out", g.agent_file_left(wt), None)
    other = os.path.join(sys.argv[2], "sparse-other")
    git("worktree", "add", "-q", "--detach", other, "tip")
    git("branch", "stale", base)
    expect_error("attach_branch on a branch at another commit",
                 lambda: g.attach_branch(other, "stale", tip, os.environ), "stale",
                 "already exists")
    expect_error("attach_branch on a branch checked out elsewhere",
                 lambda: g.attach_branch(other, "fix", tip, os.environ), "fix")
    expect("attach_branch failures leave HEAD detached", current(other), "")
    git("branch", "fresh", "tip")
    g.attach_branch(other, "fresh", tip, os.environ)
    expect("attach_branch reuses a branch at the PR head", current(other), "fresh")
    git("worktree", "remove", "--force", other)
    with open(os.path.join(wt, "sub", "CLAUDE.md"), "w"):
        pass
    expect("agent_file_left sub/CLAUDE.md", g.agent_file_left(wt), "sub/CLAUDE.md")
    expect_error("check_agent_files_left_out sub/CLAUDE.md",
                 lambda: g.check_agent_files_left_out(wt, 7),
                 "PR #7 still resolves the agent file 'sub/CLAUDE.md'", "--trust")
    git("worktree", "remove", "--force", wt)
    plain = os.path.join(sys.argv[2], "sparse-plain")
    git("worktree", "add", "-q", "--no-checkout", "--detach", plain, base)
    git(*checkout, cwd=plain)
    for p in agent_paths:
        expect(f"checkout without sparse env resolves {p}",
               os.path.lexists(os.path.join(plain, p)), True)
    expect("checkout without sparse env resolves CLAUDE.md", g.agent_file_left(plain),
           "CLAUDE.md")
    git("worktree", "remove", "--force", plain)
try:
    raised = repr(g.agent_file_left(os.path.join(sys.argv[2], "missing")))
except Exception as e:
    raised = type(e).__name__
expect("agent_file_left on a missing directory", raised, "FileNotFoundError")
expect_error("check_agent_files_left_out on a missing directory",
             lambda: g.check_agent_files_left_out(os.path.join(sys.argv[2], "missing"), 7),
             "PR #7 could not be examined for the agent files", "FileNotFoundError", "--trust")
lstat_root = os.path.join(sys.argv[2], "lstat-root")
os.makedirs(lstat_root)
real_lstat = g.os.lstat
too_long, not_found = FileNotFoundError(2, "x"), FileNotFoundError(2, "x")
too_long.winerror, not_found.winerror = 206, 2
# lstat-root has no subdirectory, so os.walk makes no lstat call of its own.
for case, error, want in (("PermissionError", PermissionError(13, "x"), "PermissionError"),
                          ("winerror 206", too_long, "FileNotFoundError"),
                          ("winerror 2", not_found, "None")):
    def lstat(path, *args, error=error, **kwargs):
        if os.path.basename(path) in g.AGENT_FILES:
            raise error
        return real_lstat(path, *args, **kwargs)
    g.os.lstat = lstat
    try:
        raised = repr(g.agent_file_left(lstat_root))
    except Exception as e:
        raised = type(e).__name__
    finally:
        g.os.lstat = real_lstat
    expect(f"agent_file_left when lstat raises {case}", raised, want)
links = os.path.join(sys.argv[2], "links")
os.makedirs(links)
git("init", "-q", cwd=links)
blob = subprocess.run(["git", "hash-object", "-w", "--stdin"], cwd=links, input=b"x",
                      capture_output=True, check=True).stdout.strip()
index_info = b"".join(b"120000 %s\t%s\0" % (blob, p) for p in (b"a", b"l\xe9"))
subprocess.run(["git", "update-index", "-z", "--index-info"], cwd=links, input=index_info,
               capture_output=True, check=True)
try:
    g.skip_worktree_links(links, os.environ)
except g.Error as e:
    report("skip_worktree_links on a path that is not UTF-8", "no error", e)
expect("skip_worktree_links marks a path that is not UTF-8",
       subprocess.run(["git", "ls-files", "-v", "-z"], cwd=links, capture_output=True).stdout,
       b"S a\0S l\xe9\0")
# Windows decodes a path as strict UTF-8; subprocess passes str arguments through fsdecode.
real_fsdecode = g.os.fsdecode
g.os.fsdecode = lambda name: name if isinstance(name, str) else name.decode("utf-8")
try:
    expect("changed_links sets apart a path that does not decode",
           g.changed_links(links, os.environ), (["a"], [b"l\xe9"]))

    def lstat(path, *args, **kwargs):
        if path == os.path.join(links, "a"):
            raise too_long
        return real_lstat(path, *args, **kwargs)
    g.os.lstat = lstat
    expect("changed_links sets apart a path lstat fails on with winerror 206",
           g.changed_links(links, os.environ), ([], ["a", b"l\xe9"]))
    g.os.lstat = real_lstat
    os.makedirs(os.path.join(links, ".git", "info"), exist_ok=True)
    with open(os.path.join(links, ".git", "info", "sparse-checkout"), "w") as f:
        f.write("/*\n")
    for args, data in ((["--index-info"], b"120000 %s\t.CLAUDE/m\xe9\0" % blob),
                       (["--skip-worktree", "--stdin"], b".CLAUDE/m\xe9\0")):
        subprocess.run(["git", "update-index", "-z", *args], cwd=links, input=data,
                       capture_output=True, check=True)
    expect("changed_links passes over an agent path a sparse checkout leaves out",
           g.changed_links(links, os.environ), (["a"], [b"l\xe9"]))
finally:
    g.os.fsdecode, g.os.lstat = real_fsdecode, real_lstat
expect("quoted escapes the names and shows the first 3",
       g.quoted(["a\nb", "c", "d", b"l\xe9"]), "'a\\nb', 'c', 'd' and 1 more")
expect("quoted one name", g.quoted(["x"]), "'x'")
expect("quoted a name that does not decode", g.quoted([b"l\xe9"]), "b'l\\xe9'")
# cmd_remove runs changed_links under hook_free_env, which needs GIT_CONFIG_COUNT.
if not config_count:
    print("SKIP: gh-pr.py remove when changed_links fails (git does not apply GIT_CONFIG_COUNT)")
else:
    os.makedirs(os.path.join(links, ".claude", "worktrees", "creview-pr-7-20260101-000000"))
    real_changed_links, cwd = g.changed_links, os.getcwd()
    os.chdir(links)
    try:
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True,
                             text=True, check=True).stdout.strip()
        kept = f"{top}/.claude/worktrees/creview-pr-7-20260101-000000"
        for error in (PermissionError(13, "x"), g.Error("x")):
            def fail_examining(path, env, error=error):
                raise error
            g.changed_links = fail_examining
            case = f"remove when changed_links raises {type(error).__name__}"
            expect_error(case, lambda: g.cmd_remove(kept), "is kept", "do not run git in it",
                         "git worktree remove --force")
            expect(f"{case} keeps the worktree", os.path.isdir(kept), True)
    finally:
        g.changed_links = real_changed_links
        os.chdir(cwd)
sys.exit(1 if failed else 0)
PY
for opt in --trusted -t; do
    out="$(python3 "${GHPR}" checkout "${SANDBOX}/no-pr.jsonl" "${opt}" 2>&1)"; rc=$?
    check "gh-pr.py checkout rejects ${opt}" 1 "${rc}"
    [[ "${out}" == *"unknown checkout option"* ]] \
        || { note "FAIL: gh-pr.py checkout ${opt} printed '${out}'"; fail=1; }
done
out="$(python3 "${GHPR}" remove "${SANDBOX}/no-worktree" --bogus 2>&1)"; rc=$?
check "gh-pr.py remove rejects --bogus" 1 "${rc}"
[[ "${out}" == *"unknown remove option"* ]] \
    || { note "FAIL: gh-pr.py remove --bogus printed '${out}'"; fail=1; }
out="$(python3 "${GHPR}" fetch https://github.com/o/r/pull/1 . --bogus 2>&1)"; rc=$?
check "gh-pr.py fetch rejects --bogus" 1 "${rc}"
[[ "${out}" == *"unknown fetch option"* ]] \
    || { note "FAIL: gh-pr.py fetch --bogus printed '${out}'"; fail=1; }
for args in "fetch a" "fetch a b c d" "checkout a b c" "doc-checkout" "doc-checkout a b c" \
    "remove" "remove a b c" "no-such-command"; do
    # shellcheck disable=SC2086
    out="$(python3 "${GHPR}" ${args} 2>&1)"; rc=$?
    check "gh-pr.py ${args}" 1 "${rc}"
    [[ "${out}" == *"Usage:"* ]] || { note "FAIL: gh-pr.py ${args} printed '${out}'"; fail=1; }
done
mkdir -p "${SANDBOX}/proj/.claude/tmp/sub" "${SANDBOX}/outside"
: > "${SANDBOX}/proj/.claude/tmp/sub/file.txt"
: > "${SANDBOX}/outside/victim.txt"
cd "${SANDBOX}/proj" || exit 1

run_guard() { python3 "${GUARD}" "$@"; }

t() { # <expected-rc> [guard args...]
    local expected="$1" rc=0
    shift
    run_guard "$@" >/dev/null 2>&1 || rc=$?
    check "scratch-guard $*" "${expected}" "${rc}"
}

# accepted forms
t 0 .claude/tmp/sub
t 0 ./.claude/tmp/sub
t 0 "${PWD}/.claude/tmp/sub"
t 0 .claude/tmp/foo..bar
# rejected: outside / traversal / spoofed prefixes / bare root disguises
t 1 /etc/passwd
t 1 "${SANDBOX}/outside/victim.txt"
t 1 "C:/outside/victim.txt"
t 1 .claude/tmp/../evil
t 1 .claude/tmpX/y
t 1 .claude/tmp
t 1 .claude/tmp/
t 1 .claude/tmp//
t 1 .claude/tmp/.
t 1 .claude/tmp/./
t 1 ""
# physical mode
t 0 -p .claude/tmp/sub/file.txt
t 3 -p .claude/tmp/nonexistent/x
t 1 -p .claude/tmp/sub/file.txt/child
# write-target mode
t 0 -w .claude/tmp/sub/file.txt
t 0 -w .claude/tmp/sub/newfile
t 3 -w .claude/tmp/nonexistent/x

# normalization output
out="$(run_guard ./.claude/tmp//sub/. 2>/dev/null)"
[[ "${out}" == ".claude/tmp/sub" ]] \
    || { note "FAIL: normalization (got '${out}')"; fail=1; }

# symlink escapes (require real symlinks; MSYS may create a copy instead — skip then)
MSYS=winsymlinks:nativestrict ln -s ../../../outside .claude/tmp/esc 2>/dev/null || true
if [[ -L .claude/tmp/esc ]]; then
    t 1 -p .claude/tmp/esc/victim.txt
    # missing subpath under a symlinked ancestor must be rejected (rc=1),
    # not reported as a creatable missing parent (rc=3)
    t 1 -w .claude/tmp/esc/sub/out.txt
    MSYS=winsymlinks:nativestrict ln -s ../../../outside/victim.txt .claude/tmp/lnk 2>/dev/null || true
    if [[ -L .claude/tmp/lnk ]]; then
        t 1 -w .claude/tmp/lnk
    else
        note "SKIP: -w symlink-to-file case (symlink creation failed)"
    fi
    MSYS=winsymlinks:nativestrict ln -s ../../../outside/gone .claude/tmp/dangling 2>/dev/null || true
    if [[ -L .claude/tmp/dangling ]]; then
        t 1 -w .claude/tmp/dangling
    else
        note "SKIP: -w dangling-symlink case (symlink creation failed)"
    fi
else
    note "SKIP: symlink escape cases (real symlinks unavailable on this platform)"
fi

# a linked .claude or .claude/tmp is rejected; skill leaders get this check before their mkdir -p
# by running del-tmp.sh --dry, and worktree.sh and gh-pr.py check .claude/worktrees on their own
LINKED="${SANDBOX}/linked-claude"
LINK_TARGET="${SANDBOX}/link-target"
git init -q "${LINKED}" \
    && git -C "${LINKED}" -c user.email=test@test -c user.name=test -c commit.gpgsign=false \
        commit -q --allow-empty -m init \
    || { note "FAIL: linked .claude repository setup"; fail=1; }
rejects_link() { # <case> <command...>: run in LINKED, fails because of the link
    local name="$1" err rc=0
    shift
    err="$(cd "${LINKED}" && "$@" 2>&1 >/dev/null)" || rc=$?
    check "${name}" 1 "${rc}"
    [[ "${err}" == *"must not be symlinks or junctions"* ]] \
        || { note "FAIL: ${name} printed '${err}'"; fail=1; }
}
target_files() { (cd "${LINK_TARGET}" && find . | sort); }
for kind in symlink junction; do
    for link in .claude .claude/tmp; do
        case="${link} a ${kind}"
        rm -rf "${LINKED}/.claude" "${LINK_TARGET}"
        mkdir "${LINK_TARGET}"
        if [[ "${link}" == .claude ]]; then
            target="${LINK_TARGET}"
        else
            mkdir "${LINKED}/.claude" "${LINK_TARGET}/tmp"
            target="${LINK_TARGET}/tmp"
        fi
        if ! make_link "${kind}" "${target}" "${LINKED}/${link}"; then
            note "SKIP: ${case} (cannot create it on this platform)"
            continue
        fi
        if [[ "${link}" == .claude ]]; then
            rejects_link "guard -p, ${case}, no .claude/tmp" run_guard -p .claude/tmp/new/x
            rejects_link "del-tmp, ${case}, no .claude/tmp" bash "${RM}" .claude/tmp/new
            rejects_link "del-tmp --dry, ${case}, no .claude/tmp" \
                bash "${RM}" --dry .claude/tmp/new
            [[ ! -e "${LINK_TARGET}/tmp" ]] \
                || { note "FAIL: .claude/tmp was created with ${case}"; fail=1; }
            mkdir -p "${LINK_TARGET}/tmp"
        fi
        : > "${LINK_TARGET}/tmp/keep"
        before="$(target_files)"
        rejects_link "guard -p existing file, ${case}" run_guard -p .claude/tmp/keep
        rejects_link "guard -p missing parent, ${case}" run_guard -p .claude/tmp/new/x
        rejects_link "guard -w, ${case}" run_guard -w .claude/tmp/x
        rejects_link "del-tmp --dry, ${case}" bash "${RM}" --dry .claude/tmp/new
        rejects_link "del-tmp, ${case}" bash "${RM}" .claude/tmp/keep
        rejects_link "fetch-diff snapshot, ${case}" bash "${FD}" snapshot .claude/tmp/fd/out
        rejects_link "creview fetch-diff, ${case}" bash "${CFD}" HEAD .claude/tmp/cfd/out
        [[ "$(target_files)" == "${before}" ]] \
            || { note "FAIL: the link target changed with ${case}"; fail=1; }
        rm "${LINKED}/${link}"
    done
done

# --- del-tmp.sh end-to-end --------------------------------------------------------
mkdir -p .claude/tmp/e2e/dir
: > .claude/tmp/e2e/dir/f
rc=0; bash "${RM}" .claude/tmp/e2e/dir 2>/dev/null || rc=$?
check "del-tmp legit delete" 0 "${rc}"
[[ ! -e .claude/tmp/e2e/dir ]] || { note "FAIL: del-tmp did not delete the target"; fail=1; }
rc=0; bash "${RM}" .claude/tmp/ 2>/dev/null || rc=$?
check "del-tmp bare root rejected" 1 "${rc}"
rc=0; bash "${RM}" .claude/tmp/gone/x 2>/dev/null || rc=$?
check "del-tmp missing parent skipped" 0 "${rc}"
rc=0; bash "${RM}" .claude/tmp/e2e/uncreated 2>/dev/null || rc=$?
check "del-tmp uncreated target passes" 0 "${rc}"
mkdir -p "${SANDBOX}/no-claude"
rc=0; (cd "${SANDBOX}/no-claude" && bash "${RM}" .claude/tmp/uncreated) 2>/dev/null || rc=$?
check "del-tmp with no .claude passes" 0 "${rc}"
rc=0; bash "${RM}" "${SANDBOX}/outside/victim.txt" 2>/dev/null || rc=$?
check "del-tmp outside rejected" 1 "${rc}"
[[ -e "${SANDBOX}/outside/victim.txt" ]] || { note "FAIL: del-tmp deleted outside file"; fail=1; }
if [[ -L .claude/tmp/esc ]]; then
    rc=0; bash "${RM}" .claude/tmp/esc 2>/dev/null || rc=$?
    check "del-tmp symlink entry delete" 0 "${rc}"
    [[ ! -L .claude/tmp/esc ]] || { note "FAIL: del-tmp left the symlink entry"; fail=1; }
    [[ -e "${SANDBOX}/outside/victim.txt" ]] \
        || { note "FAIL: del-tmp followed the symlink and deleted its target"; fail=1; }
fi
mkdir -p .claude/tmp/e2e/dry/dir .claude/tmp/e2e/dry/other
: > .claude/tmp/e2e/dry/dir/f
rc=0; bash "${RM}" --dry .claude/tmp/e2e/dry/dir 2>/dev/null || rc=$?
check "del-tmp --dry existing target" 0 "${rc}"
[[ -e .claude/tmp/e2e/dry/dir/f ]] || { note "FAIL: del-tmp --dry deleted the target"; fail=1; }
rc=0; bash "${RM}" .claude/tmp/e2e/dry/dir --dry .claude/tmp/e2e/dry/other 2>/dev/null || rc=$?
check "del-tmp --dry between paths" 0 "${rc}"
[[ -e .claude/tmp/e2e/dry/dir/f && -d .claude/tmp/e2e/dry/other ]] \
    || { note "FAIL: del-tmp deleted a path listed around --dry"; fail=1; }
rc=0; bash "${RM}" --dry 2>/dev/null || rc=$?
check "del-tmp --dry with no path" 2 "${rc}"
rc=0; bash "${RM}" --dry .claude/tmp/gone/x 2>/dev/null || rc=$?
check "del-tmp --dry missing parent" 0 "${rc}"
rc=0; bash "${RM}" --dry .claude/tmp/ 2>/dev/null || rc=$?
check "del-tmp --dry bare root rejected" 1 "${rc}"
rc=0; bash "${RM}" --dry "${SANDBOX}/outside/victim.txt" 2>/dev/null || rc=$?
check "del-tmp --dry outside rejected" 1 "${rc}"
MSYS=winsymlinks:nativestrict ln -s ../../../outside .claude/tmp/dry-esc 2>/dev/null || true
if [[ -L .claude/tmp/dry-esc ]]; then
    rc=0; bash "${RM}" --dry .claude/tmp/dry-esc 2>/dev/null || rc=$?
    check "del-tmp --dry symlink entry rejected" 1 "${rc}"
    [[ -L .claude/tmp/dry-esc ]] || { note "FAIL: del-tmp --dry removed the symlink entry"; fail=1; }
    rm -f .claude/tmp/dry-esc
else
    note "SKIP: del-tmp --dry symlink entry case (real symlinks unavailable on this platform)"
fi
rm -rf .claude/tmp/e2e/dry

# --- fetch-diff.sh (cdev) end-to-end ----------------------------------------------
git init -q .
: > tracked.txt
rc=0; bash "${FD}" snapshot .claude/tmp/e2e/baseline 2>/dev/null || rc=$?
check "fetch-diff snapshot ok" 0 "${rc}"
[[ -s .claude/tmp/e2e/baseline ]] || { note "FAIL: snapshot wrote no baseline"; fail=1; }
rc=0; bash "${FD}" snapshot "${SANDBOX}/outside/base" 2>/dev/null || rc=$?
check "fetch-diff outside OUT rejected" 1 "${rc}"
MSYS=winsymlinks:nativestrict ln -s ../../../outside .claude/tmp/esc 2>/dev/null || true
if [[ -L .claude/tmp/esc ]]; then
    rc=0; bash "${FD}" snapshot .claude/tmp/esc/sub/out.txt 2>/dev/null || rc=$?
    check "fetch-diff OUT under symlinked ancestor rejected" 1 "${rc}"
    [[ ! -e "${SANDBOX}/outside/sub" ]] \
        || { note "FAIL: fetch-diff created a directory outside scratch via symlink"; fail=1; }
    rm .claude/tmp/esc
else
    note "SKIP: fetch-diff symlinked OUT case (real symlinks unavailable on this platform)"
fi
for kind in symlink junction; do
    mkdir "${SANDBOX}/outside/gone"
    if ! make_link "${kind}" "${SANDBOX}/outside/gone" .claude/tmp/gone-link; then
        rmdir "${SANDBOX}/outside/gone"
        note "SKIP: dangling ${kind} cases (cannot create it on this platform)"
        continue
    fi
    rmdir "${SANDBOX}/outside/gone"
    for mode in -p -w; do
        for path in gone-link/x gone-link/sub/x; do
            rc=0; run_guard "${mode}" ".claude/tmp/${path}" >/dev/null 2>&1 || rc=$?
            check "guard ${mode} ${path}, a dangling ${kind}" 1 "${rc}"
        done
    done
    rc=0; run_guard -w .claude/tmp/gone-link >/dev/null 2>&1 || rc=$?
    check "guard -w on a dangling ${kind}" 1 "${rc}"
    rc=0; bash "${FD}" snapshot .claude/tmp/gone-link/sub/out 2>/dev/null || rc=$?
    check "fetch-diff OUT under a dangling ${kind}" 1 "${rc}"
    [[ ! -e "${SANDBOX}/outside/gone" ]] \
        || { note "FAIL: fetch-diff created the target of a dangling ${kind}"; fail=1; }
    rm .claude/tmp/gone-link
done
echo changed > tracked.txt
rc=0; bash "${FD}" diff .claude/tmp/e2e/baseline .claude/tmp/e2e/changes.txt 2>/dev/null || rc=$?
check "fetch-diff diff ok" 0 "${rc}"
grep -q '=== Diff (since coding start) ===' .claude/tmp/e2e/changes.txt 2>/dev/null \
    || { note "FAIL: diff output missing expected section"; fail=1; }
printf '%s\n' '--output=pwn' > .claude/tmp/e2e/bad-baseline
rc=0; bash "${FD}" diff .claude/tmp/e2e/bad-baseline .claude/tmp/e2e/changes2.txt 2>/dev/null || rc=$?
check "fetch-diff tampered baseline rejected" 1 "${rc}"

# --- fetch-diff.sh (creview) end-to-end: base branch validation -------------------
git -c user.email=test@test -c user.name=test -c commit.gpgsign=false \
    commit -q --allow-empty -m init
rc=0; bash "${CFD}" HEAD .claude/tmp/e2e/review.txt 2>/dev/null || rc=$?
check "creview fetch-diff valid base accepted" 0 "${rc}"
grep -q '=== Commit Log' .claude/tmp/e2e/review.txt 2>/dev/null \
    || { note "FAIL: creview fetch-diff output missing expected section"; fail=1; }
rc=0; bash "${CFD}" no-such-ref .claude/tmp/e2e/review2.txt 2>/dev/null || rc=$?
check "creview fetch-diff missing ref rejected" 1 "${rc}"
rc=0; bash "${CFD}" --output=pwn .claude/tmp/e2e/review3.txt 2>/dev/null || rc=$?
check "creview fetch-diff option-like base rejected" 1 "${rc}"
rc=0; bash "${CFD}" HEAD..HEAD .claude/tmp/e2e/review4.txt 2>/dev/null || rc=$?
check "creview fetch-diff range base rejected" 1 "${rc}"

# --- fetch-diff.sh (creview) --pr: the pull request's attributes and renames hide nothing -
PRD="${SANDBOX}/prdiff"
prd_git() {
    git -C "${PRD}" -c user.email=test@test -c user.name=test -c commit.gpgsign=false \
        -c core.autocrlf=false "$@"
}
prd_diff() { # <mode> <from> <to> <output-name>, with rename detection on (diff.renames=true)
    (cd "${PRD}" && GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=diff.renames GIT_CONFIG_VALUE_0=true \
        bash "${CFD}" "$1" "$2" "$3" ".claude/tmp/$4")
}
# Commits: base (HEAD~2), rename (HEAD~1), attrs (HEAD).
mkdir -p "${PRD}" && prd_git init -q && printf 'original\n' > "${PRD}/CLAUDE.md" \
    && printf 'payload line\n' > "${PRD}/fixture.txt" && prd_git add CLAUDE.md fixture.txt \
    && prd_git commit -qm base && prd_git mv fixture.txt AGENTS.md && prd_git commit -qm rename \
    && printf 'CLAUDE.md -diff\n' > "${PRD}/.gitattributes" \
    && printf 'changed\n' > "${PRD}/CLAUDE.md" && prd_git add .gitattributes CLAUDE.md \
    && prd_git commit -qm attrs \
    || { note "FAIL: creview fetch-diff --pr repository setup"; fail=1; }
# fetch-diff.sh --pr runs only on a git that accepts --attr-source (Git 2.41 or later).
ATTR_SOURCE_OK=0
git -C "${PRD}" --attr-source=HEAD rev-parse --git-dir >/dev/null 2>&1 && ATTR_SOURCE_OK=1
rc=0; prd_diff --range HEAD~2 HEAD~1 range-rename.txt 2>/dev/null || rc=$?
check "creview fetch-diff --range over a rename" 0 "${rc}"
grep -q '^rename from' "${PRD}/.claude/tmp/range-rename.txt" 2>/dev/null \
    || { note "FAIL: creview fetch-diff --range control: no rename detected"; fail=1; }
if [[ "${ATTR_SOURCE_OK}" -eq 1 ]]; then
    rc=0; prd_diff --pr HEAD~2 HEAD~1 pr-rename.txt 2>/dev/null || rc=$?
    check "creview fetch-diff --pr over a rename" 0 "${rc}"
    grep -q '^+payload line$' "${PRD}/.claude/tmp/pr-rename.txt" 2>/dev/null \
        && ! grep -q '^rename from' "${PRD}/.claude/tmp/pr-rename.txt" \
        || { note "FAIL: creview fetch-diff --pr hid the content of a renamed file"; fail=1; }
    rc=0; prd_diff --range HEAD~1 HEAD range-attrs.txt 2>/dev/null || rc=$?
    check "creview fetch-diff --range over a .gitattributes change" 0 "${rc}"
    grep -q '^Binary files' "${PRD}/.claude/tmp/range-attrs.txt" 2>/dev/null \
        || { note "FAIL: creview fetch-diff --range control: CLAUDE.md is not binary"; fail=1; }
    rc=0; prd_diff --pr HEAD~1 HEAD pr-attrs.txt 2>"${SANDBOX}/prdiff.err" || rc=$?
    check "creview fetch-diff --pr over a .gitattributes change" 0 "${rc}"
    grep -q '^+changed$' "${PRD}/.claude/tmp/pr-attrs.txt" 2>/dev/null \
        && ! grep -q '^Binary files' "${PRD}/.claude/tmp/pr-attrs.txt" \
        && ! grep -qF -- '--attr-source' "${SANDBOX}/prdiff.err" \
        || { note "FAIL: creview fetch-diff --pr applied the PR's .gitattributes"; fail=1; }
else
    note "SKIP: creview fetch-diff --pr rename and attribute cases (git has no --attr-source)"
fi
# A shim stands in for a Git older than 2.41, which rejects --attr-source as an unknown option.
OLDGIT="${SANDBOX}/oldgit"
mkdir -p "${OLDGIT}" \
    && printf '#!/usr/bin/env bash\n%s\nexec %q "$@"\n' \
        'case "${1:-}" in --attr-source=*) exit 129 ;; esac' "$(command -v git)" \
        > "${OLDGIT}/git" && chmod +x "${OLDGIT}/git" \
    || { note "FAIL: creview fetch-diff --pr old git shim setup"; fail=1; }
old_case() { # <case> <from> <to> <output-name>: prd_diff --pr with the shim first on the PATH
    local rc=0 err="${SANDBOX}/prdiff-old.err"
    (export PATH="${OLDGIT}:${PATH}"; prd_diff --pr "$2" "$3" "$4") 2>"${err}" || rc=$?
    check "creview fetch-diff --pr without --attr-source, $1" 1 "${rc}"
    grep -qF 'Git 2.41 or later' "${err}" && [[ ! -e "${PRD}/.claude/tmp/$4" ]] \
        || { note "FAIL: creview fetch-diff --pr on an old git, $1: no error or a diff"; fail=1; }
}
old_case ".gitattributes unchanged" HEAD~2 HEAD~1 old-rename.txt
old_case ".gitattributes changed" HEAD~1 HEAD old-attrs.txt

# --- fetch-diff.sh (creview) --pr: the pull request's .gitmodules hides no submodule change -
PRS="${SANDBOX}/prsub"
prs_git() {
    git -C "${PRS}" -c user.email=test@test -c user.name=test -c commit.gpgsign=false \
        -c core.autocrlf=false "$@"
}
prs_diff() { # <mode> <output-name>: fetch-diff.sh <mode> HEAD~1 HEAD, with diff.submodule=log
    (cd "${PRS}" && GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=diff.submodule GIT_CONFIG_VALUE_0=log \
        bash "${CFD}" "$1" HEAD~1 HEAD ".claude/tmp/$2")
}
# Commits: base, lib added as a submodule with ignore = all (HEAD~1), lib moved (HEAD).
mkdir -p "${PRS}" && prs_git init -q && prs_git commit -q --allow-empty -m base \
    && SUB_OLD="$(prs_git rev-parse HEAD)" \
    && printf '[submodule "lib"]\n\tpath = lib\n\tignore = all\n' > "${PRS}/.gitmodules" \
    && prs_git add .gitmodules && prs_git update-index --add --cacheinfo "160000,${SUB_OLD},lib" \
    && prs_git commit -qm submodule && SUB_NEW="$(prs_git rev-parse HEAD)" \
    && prs_git update-index --cacheinfo "160000,${SUB_NEW},lib" && prs_git commit -qm bump \
    || { note "FAIL: creview fetch-diff --pr submodule repository setup"; fail=1; }
rc=0; prs_diff --range range-sub.txt 2>/dev/null || rc=$?
check "creview fetch-diff --range over a submodule with ignore = all" 0 "${rc}"
[[ -s "${PRS}/.claude/tmp/range-sub.txt" ]] \
    && ! grep -q 'Subproject commit' "${PRS}/.claude/tmp/range-sub.txt" \
    || { note "FAIL: creview fetch-diff --range control: the submodule change is shown"; fail=1; }
if [[ "${ATTR_SOURCE_OK}" -eq 1 ]]; then
    rc=0; prs_diff --pr pr-sub.txt 2>/dev/null || rc=$?
    check "creview fetch-diff --pr over a submodule with ignore = all" 0 "${rc}"
    grep -q $'^M\tlib$' "${PRS}/.claude/tmp/pr-sub.txt" 2>/dev/null \
        && grep -qxF "+Subproject commit ${SUB_NEW}" "${PRS}/.claude/tmp/pr-sub.txt" \
        || { note "FAIL: creview fetch-diff --pr hid or reformatted a submodule change"; fail=1; }
else
    note "SKIP: creview fetch-diff --pr submodule case (git has no --attr-source)"
fi

# --- fetch-diff.sh (creview) --pr-since: the changes since a commit, without the base's ------
PSD="${SANDBOX}/prsince"
psd_git() {
    git -C "${PSD}" -c user.email=test@test -c user.name=test -c commit.gpgsign=false \
        -c core.autocrlf=false "$@"
}
psd_diff() { # <merge-base> <since> <head> <output-name>
    (cd "${PSD}" && bash "${CFD}" --pr-since "$1" "$2" "$3" ".claude/tmp/$4")
}
psd_has() { # <output-name> <fixed line>
    grep -qxF -- "$2" "${PSD}/.claude/tmp/$1" 2>/dev/null
}
# main: base0, base1 (b2, m.txt), base2 (a2 base, b3). feature: pr1 (a2 pr), pr2 (n.txt, which
# its .gitattributes marks -diff), a clean merge of base1, pr3 (c.txt), and a merge of base2 that
# resolves the a.txt conflict and drops b3.
mkdir -p "${PSD}" && psd_git init -q && psd_git checkout -q -b main \
    && printf 'a1\na2\na3\n' > "${PSD}/a.txt" && printf 'b1\n' > "${PSD}/b.txt" \
    && psd_git add a.txt b.txt && psd_git commit -qm base0 && PS_BASE0="$(psd_git rev-parse HEAD)" \
    && psd_git checkout -q -b feature && printf 'a1\na2 pr\na3\n' > "${PSD}/a.txt" \
    && psd_git commit -qam pr1 && PS_PR1="$(psd_git rev-parse HEAD)" \
    && printf 'n1\n' > "${PSD}/n.txt" && printf 'n.txt -diff\n' > "${PSD}/.gitattributes" \
    && psd_git add n.txt .gitattributes && psd_git commit -qm pr2 \
    && PS_PR2="$(psd_git rev-parse HEAD)" \
    && psd_git checkout -q main && printf 'b1\nb2 base\n' > "${PSD}/b.txt" \
    && printf 'm1\n' > "${PSD}/m.txt" && psd_git add b.txt m.txt && psd_git commit -qm base1 \
    && PS_BASE1="$(psd_git rev-parse HEAD)" \
    && psd_git checkout -q feature && psd_git merge -q --no-edit main \
    && printf 'c1\n' > "${PSD}/c.txt" && psd_git add c.txt && psd_git commit -qm pr3 \
    && PS_PR3="$(psd_git rev-parse HEAD)" \
    && psd_git checkout -q main && printf 'a1\na2 base\na3\n' > "${PSD}/a.txt" \
    && printf 'b1\nb2 base\nb3 base\n' > "${PSD}/b.txt" && psd_git commit -qam base2 \
    && PS_BASE2="$(psd_git rev-parse HEAD)" \
    && psd_git checkout -q feature && { psd_git merge -q --no-edit main >/dev/null 2>&1; true; } \
    && printf 'a1\na2 resolved\na3\n' > "${PSD}/a.txt" && printf 'b1\nb2 base\n' > "${PSD}/b.txt" \
    && psd_git add a.txt b.txt && psd_git commit -qm resolve && PS_PR4="$(psd_git rev-parse HEAD)" \
    || { note "FAIL: creview fetch-diff --pr-since repository setup"; fail=1; }
if [[ "${ATTR_SOURCE_OK}" -eq 1 ]]; then
    rc=0; psd_diff "${PS_BASE0}" "${PS_PR1}" "${PS_PR2}" since-plain.txt 2>/dev/null || rc=$?
    check "creview fetch-diff --pr-since with no base merge" 0 "${rc}"
    psd_has since-plain.txt '+n1' && ! psd_has since-plain.txt '+a2 pr' \
        && psd_has since-plain.txt "=== Commit Diff (${PS_PR1}..${PS_PR2}) ===" \
        && grep -q ' pr2$' "${PSD}/.claude/tmp/since-plain.txt" \
        && ! grep -q ' pr1$' "${PSD}/.claude/tmp/since-plain.txt" \
        || { note "FAIL: creview fetch-diff --pr-since did not hold just the later commits"
             fail=1; }
    rc=0; psd_diff "${PS_BASE1}" "${PS_PR2}" "${PS_PR3}" since-merged.txt 2>/dev/null || rc=$?
    check "creview fetch-diff --pr-since over a clean merge of the base" 0 "${rc}"
    psd_has since-merged.txt '+c1' && ! psd_has since-merged.txt '+b2 base' \
        && ! psd_has since-merged.txt '+m1' \
        && grep -q ' pr3$' "${PSD}/.claude/tmp/since-merged.txt" \
        && ! grep -q ' base1$' "${PSD}/.claude/tmp/since-merged.txt" \
        || { note "FAIL: creview fetch-diff --pr-since kept the base's changes or commits"
             fail=1; }
    rc=0; psd_diff "${PS_BASE2}" "${PS_PR3}" "${PS_PR4}" since-conflict.txt 2>/dev/null || rc=$?
    check "creview fetch-diff --pr-since over a conflicted merge of the base" 0 "${rc}"
    psd_has since-conflict.txt '+a2 resolved' && psd_has since-conflict.txt '-b3 base' \
        && ! psd_has since-conflict.txt '+c1' \
        || { note "FAIL: creview fetch-diff --pr-since hid a resolution or a dropped base change"
             fail=1; }
    # GIT_CONFIG makes git config read that file alone, while merge-tree reads every scope.
    : > "${SANDBOX}/empty.gitconfig"
    for drv in probe=1 ''; do
        printf '* merge=%s filter=probe\n' "${drv}" > "${PSD}/.git/info/attributes"
        rc=0; (export GIT_CONFIG="${SANDBOX}/empty.gitconfig" GIT_CONFIG_COUNT=3 \
            GIT_CONFIG_KEY_0="merge.${drv}.driver" GIT_CONFIG_VALUE_0='touch driver-ran' \
            GIT_CONFIG_KEY_1=filter.probe.clean GIT_CONFIG_VALUE_1='touch filter-ran; cat' \
            GIT_CONFIG_KEY_2=merge.renormalize GIT_CONFIG_VALUE_2=true
            psd_diff "${PS_BASE2}" "${PS_PR3}" "${PS_PR4}" since-driver.txt) 2>/dev/null || rc=$?
        check "creview fetch-diff --pr-since with merge driver '${drv}' and renormalization" 0 \
            "${rc}"
        [[ ! -e "${PSD}/driver-ran" && ! -e "${PSD}/filter-ran" ]] \
            && psd_has since-driver.txt '+a2 resolved' && psd_has since-driver.txt '-a2 pr' \
            && psd_has since-driver.txt '-a2 base' && psd_has since-driver.txt '-b3 base' \
            || { note "FAIL: creview fetch-diff --pr-since ran merge driver '${drv}' or a filter" \
                     "of git config, or hid a side of a conflict"
                 fail=1; }
        rm -f "${PSD}/driver-ran" "${PSD}/filter-ran"
    done
    rm -f "${PSD}/.git/info/attributes"
    rc=0; psd_diff "${PS_BASE0}" "${PS_PR2}" "${PS_PR2}" since-empty.txt 2>/dev/null || rc=$?
    check "creview fetch-diff --pr-since at the head" 0 "${rc}"
    [[ -s "${PSD}/.claude/tmp/since-empty.txt" ]] \
        && ! grep -q '^diff --git' "${PSD}/.claude/tmp/since-empty.txt" \
        || { note "FAIL: creview fetch-diff --pr-since at the head showed a change"; fail=1; }
    touch "${PSD}/${PS_PR1}" "${PSD}/${PS_BASE0}" "${PSD}/${PS_BASE0}..HEAD"
    rc=0; psd_diff "${PS_BASE0}" "${PS_PR1}" "${PS_PR2}" since-names.txt 2>/dev/null || rc=$?
    check "creview fetch-diff --pr-since beside files named after its revisions" 0 "${rc}"
    psd_has since-names.txt '+n1' && grep -q ' pr2$' "${PSD}/.claude/tmp/since-names.txt" \
        || { note "FAIL: creview fetch-diff --pr-since took a revision for a file name"; fail=1; }
    rc=0; (cd "${PSD}" && bash "${CFD}" --pr "${PS_BASE0}" HEAD .claude/tmp/pr-names.txt) \
        2>/dev/null || rc=$?
    check "creview fetch-diff --pr beside a file named after its range" 0 "${rc}"
    psd_has pr-names.txt '+n1' \
        || { note "FAIL: creview fetch-diff --pr took a range for a file name"; fail=1; }
    rm -f "${PSD}/${PS_PR1}" "${PSD}/${PS_BASE0}" "${PSD}/${PS_BASE0}..HEAD"
    for bad in "${PS_BASE0} ${PS_BASE1} ${PS_PR2}" "${PS_BASE1} ${PS_PR1} ${PS_PR2}"; do
        read -r b s h <<< "${bad}"
        rc=0; psd_diff "${b}" "${s}" "${h}" since-bad.txt 2>/dev/null || rc=$?
        check "creview fetch-diff --pr-since off the head's history rejected" 1 "${rc}"
        [[ ! -e "${PSD}/.claude/tmp/since-bad.txt" ]] \
            || { note "FAIL: creview fetch-diff --pr-since wrote a rejected range"; fail=1; }
    done
    rc=0; (export PATH="${OLDGIT}:${PATH}"; psd_diff "${PS_BASE0}" "${PS_PR1}" "${PS_PR2}" \
        since-old.txt) 2>"${SANDBOX}/prsince-old.err" || rc=$?
    check "creview fetch-diff --pr-since without --attr-source" 1 "${rc}"
    grep -qF 'Git 2.41 or later' "${SANDBOX}/prsince-old.err" \
        || { note "FAIL: creview fetch-diff --pr-since on an old git: no error"; fail=1; }
    # bmain: bin0 (binary p.bin and q.bin, and k.txt), bin1 (changes p.bin and its mode, changes
    # q.bin, deletes k.txt). bfeature: binpr1 (changes all three), and a merge of bin1 that keeps
    # its own p.bin and k.txt and takes the base's q.bin.
    psd_git checkout -q -b bmain "${PS_BASE0}" \
        && printf 'p\0 0\n' > "${PSD}/p.bin" && printf 'q\0 0\n' > "${PSD}/q.bin" \
        && printf 'k1\n' > "${PSD}/k.txt" && psd_git add p.bin q.bin k.txt \
        && psd_git commit -qm bin0 && psd_git checkout -q -b bfeature \
        && printf 'p\0 pr\n' > "${PSD}/p.bin" && printf 'q\0 pr\n' > "${PSD}/q.bin" \
        && printf 'k1 pr\n' > "${PSD}/k.txt" && psd_git commit -qam binpr1 \
        && PS_BINPR1="$(psd_git rev-parse HEAD)" && psd_git checkout -q bmain \
        && printf 'p\0 base\n' > "${PSD}/p.bin" && printf 'q\0 base\n' > "${PSD}/q.bin" \
        && chmod +x "${PSD}/p.bin" && psd_git update-index --chmod=+x p.bin \
        && psd_git rm -q k.txt && psd_git commit -qam bin1 && PS_BIN1="$(psd_git rev-parse HEAD)" \
        && psd_git checkout -q bfeature \
        && { psd_git merge -q --no-edit bmain >/dev/null 2>&1; true; } \
        && psd_git checkout -q --ours p.bin && psd_git checkout -q --theirs q.bin \
        && psd_git add p.bin q.bin k.txt && psd_git commit -qm binresolve \
        && PS_BINPR2="$(psd_git rev-parse HEAD)" && mkdir -p "${PSD}/sub" \
        || { note "FAIL: creview fetch-diff --pr-since kept-file repository setup"; fail=1; }
    mkdir -p "${PSD}/.probe-hooks" \
        && printf '#!/bin/sh\n: > "%s"\n' "${PSD}/hook-ran" \
            > "${PSD}/.probe-hooks/post-index-change" \
        && printf '#!/bin/sh\n: > "%s"\n' "${PSD}/fsmonitor-ran" > "${PSD}/.probe-hooks/fsmonitor" \
        && chmod +x "${PSD}/.probe-hooks/post-index-change" "${PSD}/.probe-hooks/fsmonitor" \
        || { note "FAIL: creview fetch-diff --pr-since hook probe setup"; fail=1; }
    PSD_PROBE_ENV=(GIT_CONFIG_COUNT=3 GIT_CONFIG_KEY_0=merge.probe.driver
        'GIT_CONFIG_VALUE_0=touch driver-ran'
        GIT_CONFIG_KEY_1=core.hooksPath GIT_CONFIG_VALUE_1=.probe-hooks
        GIT_CONFIG_KEY_2=core.fsmonitor GIT_CONFIG_VALUE_2=.probe-hooks/fsmonitor)
    env "${PSD_PROBE_ENV[@]}" GIT_INDEX_FILE="${SANDBOX}/probe-index" \
        git -C "${PSD}" read-tree HEAD >/dev/null 2>&1
    env "${PSD_PROBE_ENV[@]}" GIT_INDEX_FILE="${SANDBOX}/probe-index" \
        git -C "${PSD}" write-tree >/dev/null 2>&1
    for mark in hook-ran fsmonitor-ran; do
        [[ -e "${PSD}/${mark}" ]] || note "SKIP: creview fetch-diff --pr-since ${mark} check" \
            "(git did not run the probe)"
    done
    rm -f "${SANDBOX}/probe-index" "${PSD}/hook-ran" "${PSD}/fsmonitor-ran"
    # The driver variant needs git merge-file's exit 255 on a binary file to count as a conflict.
    for v in plain driver sub; do
        rm -f "${PSD}/.git/info/attributes"
        [[ "${v}" != driver ]] || printf '* merge=probe\n' > "${PSD}/.git/info/attributes"
        dir="${PSD}"
        [[ "${v}" != sub ]] || dir="${PSD}/sub"
        out="${dir}/.claude/tmp/since-kept.txt"
        rm -f "${out}"
        rc=0; (cd "${dir}" && env "${PSD_PROBE_ENV[@]}" bash "${CFD}" --pr-since "${PS_BIN1}" \
            "${PS_BINPR1}" "${PS_BINPR2}" .claude/tmp/since-kept.txt) 2>/dev/null || rc=$?
        check "creview fetch-diff --pr-since over files kept without conflict markers (${v})" 0 \
            "${rc}"
        [[ ! -e "${PSD}/driver-ran" ]] && grep -qxF $'M\tp.bin' "${out}" \
            && grep -qxF 'Binary files a/p.bin and b/p.bin differ' "${out}" \
            && grep -qxF $'A\tk.txt' "${out}" && grep -qxF '+k1 pr' "${out}" \
            && grep -qxF -- '-p\x00 base' "${out}" && grep -qxF -- '+p\x00 pr' "${out}" \
            && ! grep -qF 'q.bin' "${out}" \
            || { note "FAIL: creview fetch-diff --pr-since did not start a file merge-tree kept" \
                     "without conflict markers from the base's version (${v})"
                 fail=1; }
        [[ ! -e "${PSD}/hook-ran" && ! -e "${PSD}/fsmonitor-ran" ]] \
            || { note "FAIL: creview fetch-diff --pr-since ran a post-index-change hook or" \
                     "core.fsmonitor that a relative path names (${v})"
                 fail=1; }
    done
    rm -rf "${PSD}/.git/info/attributes" "${PSD}/driver-ran" "${PSD}/.probe-hooks" \
        "${PSD}/hook-ran" "${PSD}/fsmonitor-ran"
else
    note "SKIP: creview fetch-diff --pr-since cases (git has no --attr-source)"
fi

# --- fetch-diff.sh (creview) --pr: text git shows as binary because of a NUL byte ----------
PRT="${SANDBOX}/prtext"
PRT_OUT="${PRT}/.claude/tmp"
PRT_HELPER="${REPO_ROOT}/creview/scripts/lib/text-as-binary.py"
# pr.txt holds a path that is not UTF-8, which BSD tools reject outside the C locale.
prt_section() { # <output-name>: the Text Shown as Binary section
    LC_ALL=C sed -n '/^=== Text Shown as Binary (/,$p' "${PRT_OUT}/$1"
}
prt_has() { # <fixed line of the section in pr.txt>
    grep -qxF -- "$1" "${PRT_OUT}/section.txt" 2>/dev/null
}
# Tags: t-base, t-pr, and t-plain, which changes only a file without a NUL byte. fast-import
# writes them without a checkout, since a file system can reject some of the paths.
python3 -I -B - > "${PRT}.stream" <<'PY' || fail=1
import struct
import sys
import zlib

MIB = 1024 * 1024


def png(gray):
    def chunk(kind, data):
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    header = struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0)
    pixels = zlib.compress(bytes([0, gray]))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", pixels)
            + chunk(b"IEND", b""))


def sized(first, size):
    line = b"x" * 1023 + b"\n"
    return (first + line * (size // len(line) + 1))[:size]


base = {
    b".gitattributes": b"g1.txt -diff\ndriver.txt diff=custom\nbindriver.txt diff=probe\n",
    b"inject.txt": b"one\ntwo\n",
    b"driver.txt": b"driver old\n",
    b"bindriver.txt": b"bindriver old\n",
    b"deleted.txt": b"deleted\0 line\n",
    b"g[1].txt": b"glob old\n",
    b"g1.txt": b"marked old\n",
    b"byte.txt": b"byte old\n",
    b"escape.txt": b"escape old\n",
    b"image.png": png(0),
    b"exact.txt": sized(b"exact old\n", MIB),
    b"over.txt": sized(b"over old\n", MIB + 1),
    b"control.txt": b"control old\n",
    b"utf16.txt": b"\xff\xfe" + "utf16 old\n".encode("utf-16-le"),
    b"swap": b"swap\0 file\n",
    b"plain.txt": b"plain old\n",
}
pr = {
    b".gitattributes": b"inject.txt -diff\n",
    b"inject.txt": b"one\ntwo\0 payload\n",
    b"driver.txt": b"driver\0 new\n",
    b"bindriver.txt": b"bindriver\0 new\n",
    b"deleted.txt": None,
    b"added.txt": b"added\0 line\n",
    b"g[1].txt": b"glob\0 new\n",
    b"g1.txt": b"marked\0 new\n",
    # 1 undecodable byte in 20 characters, not counting the NUL, is the share still accepted.
    b"byte.txt": b"\0byte \xff" + b"b" * 13 + b"\n",
    b"escape.txt": b"\0tab\there " + b"e" * 80 + b" \x1b[2K\r\x7f\xc2\x85\xe3\x81\x82 end\r\n",
    b"image.png": png(255),
    b"exact.txt": sized(b"exact\0 new\n", MIB),
    b"over.txt": b"over\0 new\n",
    b"control.txt": b"\0control\x01" + b"c" * 10 + b"\n",
    b"utf16.txt": b"\xff\xfe" + "utf16 new\n".encode("utf-16-le"),
    b"swap": None,
    b"swap/inner.txt": b"swap\0 inner\n",
    b"bad\xff.txt": b"bad\0 path\n",
    b"/".join([b"long" * 50] * 21) + b".txt": b"long\0 path\n",
}
# More than 8,000 bytes of paths, so that one diff command cannot take them all.
for i in range(60):
    pr[b"many/%s-%02d.txt" % (b"m" * 180, i)] = b"many\0 %02d\n" % i
plain = {b"plain.txt": b"plain new\n"}

out = sys.stdout.buffer
for number, (tag, files) in enumerate([(b"t-base", base), (b"t-pr", pr), (b"t-plain", plain)], 1):
    out.write(b"commit refs/tags/%s\nmark :%d\n" % (tag, number))
    out.write(b"committer test <test@test> %d +0000\ndata %d\n%s\n" % (number, len(tag), tag))
    if number > 1:
        out.write(b"from :%d\n" % (number - 1))
    for path, content in files.items():
        if content is None:
            out.write(b"D %s\n" % path)
        else:
            out.write(b"M 100644 inline %s\ndata %d\n%s\n" % (path, len(content), content))
    out.write(b"\n")
PY
mkdir -p "${PRT}/.probe-hooks" && git -C "${PRT}" init -q \
    && git -C "${PRT}" fast-import --quiet < "${PRT}.stream" \
    && git -C "${PRT}" read-tree t-base \
    || { note "FAIL: creview fetch-diff --pr text repository setup"; fail=1; }
if [[ "${ATTR_SOURCE_OK}" -eq 1 ]]; then
    printf '#!/bin/sh\n: > "%s"\n' "${PRT}/fsmonitor-ran" > "${PRT}/.probe-hooks/fsmonitor" \
        && chmod +x "${PRT}/.probe-hooks/fsmonitor" \
        || { note "FAIL: creview fetch-diff --pr text hook probe setup"; fail=1; }
    PRT_ENV=(GIT_CONFIG_COUNT=2 GIT_CONFIG_KEY_0=diff.probe.binary GIT_CONFIG_VALUE_0=true
        GIT_CONFIG_KEY_1=core.fsmonitor GIT_CONFIG_VALUE_1=.probe-hooks/fsmonitor)
    # git runs the hook only for an index that holds the fsmonitor extension.
    env "${PRT_ENV[@]}" git -C "${PRT}" update-index --fsmonitor >/dev/null 2>&1
    rm -f "${PRT}/fsmonitor-ran"
    env "${PRT_ENV[@]}" git -C "${PRT}" check-attr --source=t-base diff inject.txt >/dev/null 2>&1
    [[ -e "${PRT}/fsmonitor-ran" ]] \
        || note "SKIP: creview fetch-diff --pr text fsmonitor check (git did not run the probe)"
    rm -f "${PRT}/fsmonitor-ran"
    rc=0; (cd "${PRT}" && env "${PRT_ENV[@]}" bash "${CFD}" --pr t-base t-pr .claude/tmp/pr.txt) \
        2>/dev/null || rc=$?
    check "creview fetch-diff --pr over text shown as binary" 0 "${rc}"
    prt_section pr.txt > "${PRT_OUT}/section.txt" 2>/dev/null
    prt_has '=== Text Shown as Binary (t-base..t-pr) ===' \
        || { note "FAIL: creview fetch-diff --pr printed no Text Shown as Binary section"; fail=1; }
    for line in '-two' '+two\x00 payload' '-driver old' '+driver\x00 new' '-bindriver old' \
        '+bindriver\x00 new' '-deleted\x00 line' '+added\x00 line' '-glob old' '+glob\x00 new' \
        '+\x00byte \xffbbbbbbbbbbbbb' '-exact old' '+exact\x00 new' '+swap\x00 inner'; do
        prt_has "${line}" \
            || { note "FAIL: creview fetch-diff --pr did not show the text line '${line}'"; fail=1; }
    done
    e80="$(printf 'e%.0s' {1..80})"
    # The sed and grep of Git Bash drop the CR of a CRLF line, so tr stands an @ in for it.
    LC_ALL=C tr '\r' '@' < "${PRT_OUT}/pr.txt" > "${PRT_OUT}/no-cr.txt" 2>/dev/null
    LC_ALL=C grep -qxF -- \
        $'+\\x00tab\there '"${e80}"$' \\x1b[2K\\x0d\\x7f\\xc2\\x85\xe3\x81\x82 end@' \
        "${PRT_OUT}/no-cr.txt" 2>/dev/null \
        || { note "FAIL: creview fetch-diff --pr did not escape control characters alone"; fail=1; }
    for path in g1.txt image.png over.txt control.txt utf16.txt swap plain.txt .gitattributes; do
        ! prt_has "diff --git a/${path} b/${path}" \
            || { note "FAIL: creview fetch-diff --pr showed ${path} as text"; fail=1; }
    done
    ! grep -q '^diff --git .*\(bad\|long\)' "${PRT_OUT}/section.txt" \
        || { note "FAIL: creview fetch-diff --pr showed a path it cannot pass to git"; fail=1; }
    many="$(grep '^diff --git a/many/' "${PRT_OUT}/section.txt" 2>/dev/null)"
    [[ "$(grep -c . <<< "${many}")" -eq 60 && "$(sort -u <<< "${many}" | grep -c .)" -eq 60 ]] \
        || { note "FAIL: creview fetch-diff --pr did not show each of many paths once"; fail=1; }
    LC_ALL=C tr -d '\0' < "${PRT_OUT}/pr.txt" 2>/dev/null | cmp -s - "${PRT_OUT}/pr.txt" \
        || { note "FAIL: creview fetch-diff --pr wrote a NUL byte"; fail=1; }
    LC_ALL=C sed '/^=== Text Shown as Binary (/,$d' "${PRT_OUT}/pr.txt" \
        > "${PRT_OUT}/before.txt" 2>/dev/null
    LC_ALL=C grep -qxF 'Binary files a/inject.txt and b/inject.txt differ' \
        "${PRT_OUT}/before.txt" 2>/dev/null \
        || { note "FAIL: creview fetch-diff --pr changed the Commit Diff section"; fail=1; }
    [[ ! -e "${PRT}/fsmonitor-ran" ]] \
        || { note "FAIL: creview fetch-diff --pr ran core.fsmonitor that a relative path names"
             fail=1; }
    rm -f "${PRT}/fsmonitor-ran"

    rc=0; (cd "${PRT}" && bash "${CFD}" --pr t-pr t-plain .claude/tmp/plain.txt) 2>/dev/null \
        || rc=$?
    check "creview fetch-diff --pr with no text shown as binary" 0 "${rc}"
    grep -qxF '=== Text Shown as Binary (t-pr..t-plain) ===' "${PRT_OUT}/plain.txt" 2>/dev/null \
        && ! prt_section plain.txt | grep -q '^diff --git' \
        || { note "FAIL: creview fetch-diff --pr with no such text: no section or a diff in it"
             fail=1; }
    rc=0; (cd "${PRT}" && bash "${CFD}" --range t-base t-pr .claude/tmp/range.txt) 2>/dev/null \
        || rc=$?
    check "creview fetch-diff --range over text shown as binary" 0 "${rc}"
    [[ -s "${PRT_OUT}/range.txt" ]] \
        && ! grep -q '^=== Text Shown as Binary' "${PRT_OUT}/range.txt" \
        || { note "FAIL: creview fetch-diff --range printed a Text Shown as Binary section"
             fail=1; }

    # A failing helper must fail the script rather than leave a partial section unnoticed.
    mkdir -p "${SANDBOX}/fd-copy/lib" && cp "${CFD}" "${SANDBOX}/fd-copy/" \
        && cp "${REPO_ROOT}/creview/scripts/lib/scratch-guard.py" "${SANDBOX}/fd-copy/lib/" \
        && printf 'raise SystemExit(1)\n' > "${SANDBOX}/fd-copy/lib/text-as-binary.py" \
        || { note "FAIL: creview fetch-diff --pr failing helper setup"; fail=1; }
    rc=0; (cd "${PRT}" && bash "${SANDBOX}/fd-copy/fetch-diff.sh" --pr t-base t-pr \
        .claude/tmp/failed.txt) 2>/dev/null || rc=$?
    check "creview fetch-diff --pr with a failing text-as-binary.py" 1 "${rc}"

    if [[ "$(python3 -c 'import os; print(os.name)')" == nt ]]; then
        cp "$(type -P true)" "${PRT}/git.exe"
        rc=0
        (cd "${PRT}" && env -u NoDefaultCurrentDirectoryInExePath python3 -I "${PRT_HELPER}" \
            t-base t-base..t-pr git --attr-source=t-base diff --no-color --no-renames) \
            > "${PRT_OUT}/planted.txt" 2>/dev/null || rc=$?
        check "text-as-binary with a git.exe in the working directory" 0 "${rc}"
        grep -qxF '+two\x00 payload' "${PRT_OUT}/planted.txt" \
            || { note "FAIL: text-as-binary used a git.exe in the working directory"; fail=1; }
        rm "${PRT}/git.exe"
    fi
else
    note "SKIP: creview fetch-diff --pr text cases (git has no --attr-source)"
fi

# --- fetch-diff.sh (creview): a non-ASCII path is printed as it is, not octal-escaped -
PRQ="${SANDBOX}/prquote"
QNAME=$'\xe7\x94\xbb\xe5\x83\x8f.png'
prq_git() {
    git -C "${PRQ}" -c user.email=test@test -c user.name=test -c commit.gpgsign=false \
        -c core.autocrlf=false "$@"
}
mkdir -p "${PRQ}" && prq_git init -q && prq_git commit -q --allow-empty -m base \
    && printf '\x89PNG\0\1' > "${PRQ}/${QNAME}" && prq_git add -- "${QNAME}" \
    && prq_git commit -qm image \
    || { note "FAIL: creview fetch-diff non-ASCII path repository setup"; fail=1; }
rc=0
(cd "${PRQ}" && GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.quotePath GIT_CONFIG_VALUE_0=true \
    bash "${CFD}" --range HEAD~1 HEAD .claude/tmp/quote.txt) 2>/dev/null || rc=$?
check "creview fetch-diff --range over a non-ASCII path" 0 "${rc}"
grep -qF "$(printf 'A\t%s' "${QNAME}")" "${PRQ}/.claude/tmp/quote.txt" 2>/dev/null \
    && grep -qF "Binary files /dev/null and b/${QNAME} differ" "${PRQ}/.claude/tmp/quote.txt" \
    || { note "FAIL: creview fetch-diff octal-escaped a non-ASCII path"; fail=1; }

# --- restore.sh: one restore-list entry from a turning point, losing no untracked file -
RSD="${SANDBOX}/restore"
RSQ=$'\xc3\xa9'
rsd_git() {
    git -C "${RSD}" -c user.email=test@test -c user.name=test -c commit.gpgsign=false \
        -c core.autocrlf=false "$@"
}
rs() { # <expected-rc> <name> <restore.sh args...>
    local want="$1" name="$2" rc=0
    shift 2
    (cd "${RSD}" && bash "${RS}" "$@") >/dev/null 2>&1 || rc=$?
    check "restore.sh ${name}" "${want}" "${rc}"
}
rse() { # <stderr-substring> <name> <restore.sh args...>: expects rc=1
    local want="$1" name="$2" rc=0 err
    shift 2
    err="$( (cd "${RSD}" && bash "${RS}" "$@") 2>&1 >/dev/null )" || rc=$?
    check "restore.sh ${name}" 1 "${rc}"
    [[ "${err}" == *"${want}"* ]] \
        || { note "FAIL: restore.sh ${name} printed '${err}'"; fail=1; }
}
has() { # <repo-relative-file> <content>
    [[ "$(cat "${RSD}/$1" 2>/dev/null)" == "$2" ]] \
        || { note "FAIL: restore.sh left $1 without '$2'"; fail=1; }
}
mkdir -p "${RSD}/d/x" "${RSD}/app/[id]" "${RSD}/app/i" "${RSD}/u/c" "${RSD}/ig" "${RSD}/t" \
        "${RSD}/k" "${RSD}/q" \
    && rsd_git init -q \
    && echo old > "${RSD}/d/m" && echo y > "${RSD}/d/x/y" \
    && echo id-old > "${RSD}/app/[id]/page" && echo i-old > "${RSD}/app/i/page" \
    && echo a > "${RSD}/u/a" && echo d > "${RSD}/u/c/d" && echo s > "${RSD}/ig/s" \
    && echo f > "${RSD}/t/f" && echo a > "${RSD}/k/a" && echo q > "${RSD}/q/${RSQ}" \
    && rsd_git add -A && rsd_git commit -qm tp && RS_TP="$(rsd_git rev-parse HEAD)" \
    && echo new > "${RSD}/d/m" && echo n > "${RSD}/d/n" && echo h > "${RSD}/head-only" \
    && echo id-new > "${RSD}/app/[id]/page" && echo i-new > "${RSD}/app/i/page" \
    && rsd_git rm -rq u ig t k q && echo t-head > "${RSD}/t" && echo ig/ > "${RSD}/.gitignore" \
    && rsd_git add -A && rsd_git commit -qm head && RS_HEAD="$(rsd_git rev-parse HEAD)" \
    || { note "FAIL: restore.sh repository setup"; fail=1; }
mkdir -p "${RSD}/u" && echo local-a > "${RSD}/u/a" && echo local-c > "${RSD}/u/c"
rs 1 "untracked file at a path the commit tracks refused" "${RS_TP}" u/a
has u/a local-a
rs 1 "untracked file at a parent path refused" "${RS_TP}" u/c/d
has u/c local-c
rs 1 "untracked file where the commit has a directory refused" "${RS_TP}" u/c
has u/c local-c
rm "${RSD}/u/c" && rsd_git init -q u/c && echo local-d > "${RSD}/u/c/d"
rs 1 "untracked repository where the commit has a directory refused" "${RS_TP}" u/c
has u/c/d local-d
rm "${RSD}/u/a" && mkdir "${RSD}/u/a" && echo z > "${RSD}/u/a/z"
rs 1 "untracked directory where the commit has a file refused" "${RS_TP}" u/a
has u/a/z z
rm -rf "${RSD}/u"
mkdir -p "${RSD}/k" && echo local-A > "${RSD}/k/A"
# A file system that ignores case refuses this restore; one that does not keeps both names.
(cd "${RSD}" && bash "${RS}" "${RS_TP}" k/a) >/dev/null 2>&1 || :
has k/A local-A
rm -rf "${RSD}/k"
mkdir -p "${RSD}/q" && echo local-q > "${RSD}/q/${RSQ}"
rs 1 "untracked file at a quoted path refused" "${RS_TP}" q
has "q/${RSQ}" local-q
rm -rf "${RSD}/q"
rse "would change these paths outside it" "tracked file at a parent path refused" \
    "${RS_TP}" t/f
has t t-head
echo local-m > "${RSD}/d/m"
rs 1 "tracked file with a local change refused" "${RS_TP}" d
has d/m local-m
echo new > "${RSD}/d/m" && echo local-y > "${RSD}/d/x/y"
rs 1 "tracked file with a local change the commit keeps refused" "${RS_TP}" d
has d/x/y local-y
echo y > "${RSD}/d/x/y"
mkdir -p "${RSD}/ig" && echo local-s > "${RSD}/ig/s" && echo local-keep > "${RSD}/ig/keep"
rc=0; (cd "${RSD}" && bash "${RS}" "${RS_TP}" ig) >/dev/null 2>&1 || rc=$?
# Depending on its version, git overwrites an ignored file at a path the commit tracks or
# refuses to.
if [[ "${rc}" -eq 0 ]]; then has ig/s s; else has ig/s local-s; fi
has ig/keep local-keep
rs 0 "directory restore" "${RS_TP}" d
has d/m old
has d/x/y y
[[ ! -e "${RSD}/d/n" ]] || { note "FAIL: restore.sh kept a path the commit lacks"; fail=1; }
: > "${RSD}/.git/index.lock"
rs 0 "bracketed directory restore with the index locked" "${RS_TP}" 'app/[id]'
rm -f "${RSD}/.git/index.lock"
has 'app/[id]/page' id-old
has app/i/page i-new
has d/m old
[[ ! -e "${RSD}/d/n" ]] || { note "FAIL: restore.sh restored d/n outside the entry"; fail=1; }
rs 0 "restore of a path only HEAD has" "${RS_TP}" head-only
[[ ! -e "${RSD}/head-only" ]] || { note "FAIL: restore.sh kept a path only HEAD has"; fail=1; }
rse "is in neither" "path in neither the commit nor HEAD refused" "${RS_TP}" no-such
for bad in '' /d 'C:d' 'd\x' -d :d; do
    rse "not a repository-relative path" "path '${bad}' refused" "${RS_TP}" "${bad}"
done
for bad in . ./d d/. d/.. ../d; do
    rse "path has a . or .. component" "path '${bad}' refused" "${RS_TP}" "${bad}"
done
rse "not a commit" "unresolved commit refused" no-such-commit d
rse "not a commit" "option-like commit refused" -x d
[[ "$(rsd_git rev-parse HEAD)" == "${RS_HEAD}" ]] && rsd_git diff --cached --quiet \
    || { note "FAIL: restore.sh moved HEAD or changed the index"; fail=1; }
! compgen -G "${RSD}/.git/restore.*" >/dev/null \
    || { note "FAIL: restore.sh left its indexes in the git directory"; fail=1; }

# --- worktree.sh + scratch dir of another working tree ----------------------------
MAIN="$(git rev-parse --show-toplevel)"
rc=0; bash "${FD}" snapshot .claude/tmp/e2e/wt-baseline 2>/dev/null || rc=$?
check "fetch-diff snapshot before worktree" 0 "${rc}"
out="$(bash "${WT}" create feat/wt 2>/dev/null)"; rc=$?
check "worktree create new branch" 0 "${rc}"
WT_PATH="$(printf '%s\n' "${out}" | sed -n 's/^worktree_path=//p')"
[[ "${WT_PATH}" == "${MAIN}/.claude/worktrees/feat-wt" && -d "${WT_PATH}" ]] \
    || { note "FAIL: worktree create printed '${WT_PATH}'"; fail=1; }
[[ "$(printf '%s\n' "${out}" | sed -n 's/^main_root=//p')" == "${MAIN}" ]] \
    || { note "FAIL: worktree create main_root"; fail=1; }
rc=0; bash "${WT}" create feat/wt >/dev/null 2>&1 || rc=$?
check "worktree create existing path rejected" 1 "${rc}"
rc=0; bash "${WT}" create "$(git branch --show-current)" >/dev/null 2>&1 || rc=$?
[[ "${rc}" -ne 0 ]] || { note "FAIL: worktree create on the checked-out branch accepted"; fail=1; }
for bad in -x 'a..b' ''; do
    rc=0; bash "${WT}" create "${bad}" >/dev/null 2>&1 || rc=$?
    [[ "${rc}" -ne 0 ]] || { note "FAIL: worktree create accepted branch '${bad}'"; fail=1; }
done

cd "${WT_PATH}" || exit 1
t 0 -w "${MAIN}/.claude/tmp/sub/newfile"
t 3 -w "${MAIN}/.claude/tmp/wt-new/x"
t 1 "${MAIN}/tracked.txt"
t 1 "${MAIN}/.claude/tmp"
t 1 "${MAIN}/.claude/tmp/../escape"
t 1 "${SANDBOX}/outside/victim.txt"
out="$(run_guard "${MAIN}/.claude/tmp//sub/." 2>/dev/null)"
[[ "${out}" == "${MAIN}/.claude/tmp/sub" ]] \
    || { note "FAIL: cross-worktree normalization (got '${out}')"; fail=1; }
# Windows looks a bare program name up in the working directory before PATH, so a
# git.exe planted in a checked-out tree must not stand in for git.
if [[ "$(python3 -c 'import os; print(os.name)')" == nt ]]; then
    cp "$(type -P true)" git.exe
    rc=0
    env -u NoDefaultCurrentDirectoryInExePath python3 "${GUARD}" \
        -w "${MAIN}/.claude/tmp/sub/newfile" >/dev/null 2>&1 || rc=$?
    check "scratch-guard ignores a git.exe in the working directory" 0 "${rc}"
    out="$(env -u NoDefaultCurrentDirectoryInExePath python3 "${GUARD}" --main-root 2>/dev/null)"
    [[ "${out}" == "${MAIN}" ]] \
        || { note "FAIL: --main-root with a git.exe in the working directory: '${out}'"; fail=1; }
    rm git.exe
fi
MSYS=winsymlinks:nativestrict ln -s ../../../outside "${MAIN}/.claude/tmp/esc" 2>/dev/null || true
if [[ -L "${MAIN}/.claude/tmp/esc" ]]; then
    t 1 -w "${MAIN}/.claude/tmp/esc/sub/out.txt"
    rm "${MAIN}/.claude/tmp/esc"
fi
# a symlinked .claude of another working tree, which the guard reaches by absolute path
LINKED_WT="$(cd "${SANDBOX}" && pwd -P)/linked-wt"
if git worktree add -q --detach "${LINKED_WT}" >/dev/null 2>&1; then
    # Git Bash follows symlinks when it rewrites a POSIX path for native Python; git's spelling
    # reaches the guard as written.
    LINKED_WT="$(git -C "${LINKED_WT}" rev-parse --show-toplevel)"
    t 3 -p "${LINKED_WT}/.claude/tmp/new/x"
    MSYS=winsymlinks:nativestrict ln -s ../outside "${LINKED_WT}/.claude" 2>/dev/null || true
    if [[ -L "${LINKED_WT}/.claude" ]]; then
        t 1 -p "${LINKED_WT}/.claude/tmp/new/x"
        rc=0; bash "${FD}" snapshot "${LINKED_WT}/.claude/tmp/new/out" 2>/dev/null || rc=$?
        check "fetch-diff OUT under another tree's symlinked .claude" 1 "${rc}"
        rc=0; bash "${CFD}" HEAD "${LINKED_WT}/.claude/tmp/new/out" 2>/dev/null || rc=$?
        check "creview fetch-diff OUT under another tree's symlinked .claude" 1 "${rc}"
        [[ ! -e "${SANDBOX}/outside/tmp" ]] \
            || { note "FAIL: fetch-diff created tmp/ through another tree's .claude"; fail=1; }
        mkdir -p "${SANDBOX}/outside/tmp"
        : > "${SANDBOX}/outside/tmp/keep"
        t 1 -w "${LINKED_WT}/.claude/tmp/x"
        rc=0; bash "${RM}" "${LINKED_WT}/.claude/tmp/keep" 2>/dev/null || rc=$?
        check "del-tmp target under another tree's symlinked .claude" 1 "${rc}"
        [[ -e "${SANDBOX}/outside/tmp/keep" ]] \
            || { note "FAIL: del-tmp deleted a file through another tree's .claude"; fail=1; }
        rm -rf "${SANDBOX}/outside/tmp"
        rm "${LINKED_WT}/.claude"
    else
        note "SKIP: another tree's symlinked .claude cases (symlink creation failed)"
    fi
    git worktree remove -f "${LINKED_WT}"
else
    note "FAIL: git worktree add for the symlinked .claude case"; fail=1
fi
mkdir -p "${MAIN}/.claude/tmp/wt-e2e/dir"
rc=0; bash "${RM}" "${MAIN}/.claude/tmp/wt-e2e/dir" 2>/dev/null || rc=$?
check "del-tmp cross-worktree delete" 0 "${rc}"
[[ ! -e "${MAIN}/.claude/tmp/wt-e2e/dir" ]] || { note "FAIL: cross-worktree delete"; fail=1; }
rc=0; bash "${FD}" snapshot "${MAIN}/.claude/tmp/wt-e2e/baseline" 2>/dev/null || rc=$?
check "fetch-diff cross-worktree snapshot" 0 "${rc}"
[[ -s "${MAIN}/.claude/tmp/wt-e2e/baseline" ]] || { note "FAIL: cross-worktree baseline"; fail=1; }
GONE="$(cd "${SANDBOX}" && pwd -P)/gone-wt"
for lock in '' --lock; do
    if git worktree add -q --detach ${lock} "${GONE}" >/dev/null 2>&1; then
        rm -rf "${GONE}"
        t 1 -w "${GONE}/.claude/tmp/x/out.txt"
        mkdir "${GONE}"
        t 1 -w "${GONE}/.claude/tmp/x/out.txt"
        rmdir "${GONE}"
        [[ -z "${lock}" ]] || git worktree unlock "${GONE}"
        git worktree prune
    else
        note "FAIL: git worktree add for the removed-worktree case (${lock:-unlocked})"; fail=1
    fi
done
# git lists linked worktrees sorted by path, so the unreachable locked entry precedes LATER.
HIDDEN="$(cd "${SANDBOX}" && pwd -P)/a-hidden"
LATER="$(cd "${SANDBOX}" && pwd -P)/b-later"
if [[ "$(id -u)" -ne 0 ]]; then
    if git worktree add -q --detach --lock "${HIDDEN}/wt" >/dev/null 2>&1 \
        && git worktree add -q --detach "${LATER}" >/dev/null 2>&1; then
        mkdir -p "${LATER}/.claude/tmp/x"
        chmod 000 "${HIDDEN}"
        t 0 -w "${LATER}/.claude/tmp/x/out.txt"
        chmod 755 "${HIDDEN}"
    else
        note "FAIL: git worktree add for the unreachable-worktree case"; fail=1
    fi
    git worktree remove -f -f "${HIDDEN}/wt" >/dev/null 2>&1
    git worktree remove -f "${LATER}" >/dev/null 2>&1
fi
: > "${WT_PATH}/dirty.txt"
cd "${MAIN}" || exit 1
rc=0; bash "${CFD}" HEAD .claude/tmp/e2e/wt-review.txt 2>/dev/null || rc=$?
check "creview fetch-diff with leftover worktree" 0 "${rc}"
! grep -qF '.claude/worktrees' .claude/tmp/e2e/wt-review.txt \
    || { note "FAIL: creview fetch-diff listed .claude/worktrees"; fail=1; }
rc=0; bash "${FD}" diff .claude/tmp/e2e/wt-baseline .claude/tmp/e2e/wt-changes.txt 2>/dev/null \
    || rc=$?
check "fetch-diff diff with leftover worktree" 0 "${rc}"
! grep -qF '.claude/worktrees' .claude/tmp/e2e/wt-changes.txt \
    || { note "FAIL: cdev fetch-diff listed .claude/worktrees"; fail=1; }

rc=0; bash "${WT}" remove "${WT_PATH}" >/dev/null 2>&1 || rc=$?
[[ "${rc}" -ne 0 && -d "${WT_PATH}" ]] || { note "FAIL: worktree remove deleted a dirty worktree"; fail=1; }
rm "${WT_PATH}/dirty.txt"
for bad in "${WT_PATH}" "${MAIN}"; do
    rc=0; python3 "${GHPR}" remove "${bad}" >/dev/null 2>&1 || rc=$?
    [[ "${rc}" -ne 0 ]] || { note "FAIL: gh-pr.py remove accepted '${bad}'"; fail=1; }
done
[[ -d "${WT_PATH}" ]] || { note "FAIL: gh-pr.py remove deleted a worktree checkout did not add"; fail=1; }
PR_WT="${MAIN}/.claude/worktrees/creview-pr-1-20260101-000000"
if git worktree add -q --detach "${PR_WT}" >/dev/null 2>&1; then
    rc=0; python3 "${GHPR}" remove "${WT_PATH}/../${PR_WT##*/}" >/dev/null 2>&1 || rc=$?
    [[ "${rc}" -ne 0 && -d "${PR_WT}" ]] \
        || { note "FAIL: gh-pr.py remove accepted a path with a .. component"; fail=1; }
    if [[ "$(GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=t.k GIT_CONFIG_VALUE_0=v \
        git config --get t.k 2>/dev/null)" == v ]]; then
        FSM_HOOK="${SANDBOX}/fsmonitor-hook" FSM_MARK="${SANDBOX}/fsmonitor-ran"
        printf '#!/bin/sh\n: > "%s"\n' "${FSM_MARK}" > "${FSM_HOOK}"
        chmod +x "${FSM_HOOK}"
        git config core.fsmonitor "${FSM_HOOK}"
        git -C "${PR_WT}" status >/dev/null 2>&1
        if [[ -e "${FSM_MARK}" ]]; then
            rm "${FSM_MARK}"
        else
            note "SKIP: gh-pr.py remove core.fsmonitor case (git status did not run the hook)"
        fi
        rc=0; python3 "${GHPR}" remove "${PR_WT}" >/dev/null 2>&1 || rc=$?
        git config --unset core.fsmonitor
        check "gh-pr.py remove a worktree checkout adds" 0 "${rc}"
        [[ ! -e "${PR_WT}" ]] || { note "FAIL: gh-pr.py remove left the worktree behind"; fail=1; }
        [[ ! -e "${FSM_MARK}" ]] \
            || { note "FAIL: gh-pr.py remove ran the core.fsmonitor hook"; fail=1; }
    else
        note "SKIP: gh-pr.py remove success case (git does not apply GIT_CONFIG_COUNT)"
    fi
    [[ ! -e "${PR_WT}" ]] || git worktree remove --force -- "${PR_WT}" >/dev/null 2>&1
else
    note "FAIL: git worktree add for the gh-pr.py remove case"; fail=1
fi
rc=0; bash "${WT}" remove "${WT_PATH}" >/dev/null 2>&1 || rc=$?
check "worktree remove clean" 0 "${rc}"
[[ ! -e "${WT_PATH}" && ! -e "${MAIN}/.claude/worktrees" ]] \
    || { note "FAIL: worktree remove left files behind"; fail=1; }
git show-ref --verify --quiet refs/heads/feat/wt || { note "FAIL: worktree remove dropped the branch"; fail=1; }
rc=0; bash "${WT}" create feat/wt >/dev/null 2>&1 || rc=$?
check "worktree create existing branch" 0 "${rc}"
rc=0; bash "${WT}" remove "${WT_PATH}" >/dev/null 2>&1 || rc=$?
check "worktree remove after reuse" 0 "${rc}"
rc=0; bash "${WT}" remove "${MAIN}" >/dev/null 2>&1 || rc=$?
[[ "${rc}" -ne 0 ]] || { note "FAIL: worktree remove accepted the main worktree"; fail=1; }

# --- the main working tree's root, from a linked worktree -------------------------
MR="${SANDBOX}/main root"
MR_LINKED="${SANDBOX}/linked root"
mr_git() {
    git -C "$1" -c user.email=test@test -c user.name=test -c commit.gpgsign=false \
        -c protocol.file.allow=always "${@:2}"
}
top_of() { git -C "$1" rev-parse --show-toplevel; }
main_root_is() { # <case> <directory> <expected root>
    local out rc=0
    out="$(cd "$2" && run_guard --main-root 2>/dev/null)" || rc=$?
    [[ "${rc}" -eq 0 && -n "$3" && "${out}" == "$3" ]] \
        || { note "FAIL: --main-root in $1 printed '${out}' (rc=${rc}, expected '$3')"; fail=1; }
}
# Commits: main (the main working tree's HEAD), linked (the linked worktree's HEAD).
git init -q "${MR}" && mr_git "${MR}" commit -q --allow-empty -m main \
    && mr_git "${MR}" worktree add -q --detach "${MR_LINKED}" >/dev/null 2>&1 \
    && mr_git "${MR_LINKED}" commit -q --allow-empty -m linked \
    && mkdir "${MR}/sub" "${MR_LINKED}/sub" \
    && git clone -q --bare "${MR}" "${SANDBOX}/mr-bare.git" 2>/dev/null \
    && mr_git "${SANDBOX}/mr-bare.git" worktree add -q --detach "${SANDBOX}/mr-bare-wt" \
        >/dev/null 2>&1 \
    && git init -q "${SANDBOX}/mr-super" \
    && mr_git "${SANDBOX}/mr-super" submodule --quiet add "${MR}" lib >/dev/null 2>&1 \
    && mr_git "${SANDBOX}/mr-super/lib" worktree add -q --detach "${SANDBOX}/mr-lib-wt" \
        >/dev/null 2>&1 \
    || { note "FAIL: --main-root repository setup"; fail=1; }
MR_TOP="$(top_of "${MR}")"
main_root_is "the main working tree" "${MR}" "${MR_TOP}"
main_root_is "a subdirectory of the main working tree" "${MR}/sub" "${MR_TOP}"
main_root_is "a linked worktree" "${MR_LINKED}" "${MR_TOP}"
main_root_is "a subdirectory of a linked worktree" "${MR_LINKED}/sub" "${MR_TOP}"
for case in "a bare repository's worktree|mr-bare-wt" "a submodule|mr-super/lib" \
    "a submodule's linked worktree|mr-lib-wt"; do
    dir="${SANDBOX}/${case#*|}"
    main_root_is "${case%%|*}" "${dir}" "$(top_of "${dir}")"
done
for case in "outside a repository|${SANDBOX}/outside" "with an extra argument|${MR}|extra"; do
    IFS='|' read -r name dir extra <<< "${case}"
    rc=0
    out="$(cd "${dir}" && run_guard --main-root ${extra:+"${extra}"} 2>/dev/null)" || rc=$?
    check "--main-root ${name}" 1 "${rc}"
    [[ -z "${out}" ]] || { note "FAIL: --main-root ${name} printed '${out}'"; fail=1; }
done
rc=0; out="$(cd "${SANDBOX}/outside" && bash "${WT}" create feat/none 2>/dev/null)" || rc=$?
[[ "${rc}" -ne 0 && -z "${out}" ]] \
    || { note "FAIL: worktree create outside a repository printed '${out}' (rc=${rc})"; fail=1; }

rc=0; out="$(cd "${MR_LINKED}" && bash "${WT}" create feat/nested 2>/dev/null)" || rc=$?
check "worktree create in a linked worktree" 0 "${rc}"
MR_WT="${MR_TOP}/.claude/worktrees/feat-nested"
[[ "${out}" == "main_root=${MR_TOP}"$'\n'"worktree_path=${MR_WT}"$'\n'"branch=feat/nested" \
    && -d "${MR_WT}" && ! -e "${MR_LINKED}/.claude" ]] \
    || { note "FAIL: worktree create in a linked worktree printed '${out}'"; fail=1; }
[[ "$(git -C "${MR}" rev-parse feat/nested)" == "$(git -C "${MR_LINKED}" rev-parse HEAD)" ]] \
    || { note "FAIL: worktree create in a linked worktree did not start at its HEAD"; fail=1; }
rc=0; (cd "${MR_LINKED}" && bash "${WT}" remove "${MR_WT}") >/dev/null 2>&1 || rc=$?
check "worktree remove in a linked worktree" 0 "${rc}"
[[ ! -e "${MR_TOP}/.claude/worktrees" ]] \
    || { note "FAIL: worktree remove in a linked worktree left files behind"; fail=1; }

main_tmp_dry() { # <case> <expected-rc>: del-tmp.sh --dry on the main tree's scratch directory
    local rc=0
    (cd "${MR_LINKED}" && bash "${RM}" --dry "${MR_TOP}/.claude/tmp/new/x") >/dev/null 2>&1 \
        || rc=$?
    check "del-tmp --dry in a linked worktree, $1" "$2" "${rc}"
}
rm -rf "${MR}/.claude"
main_tmp_dry "the main working tree without .claude" 0
mkdir -p "${MR}/.claude/tmp/new"
main_tmp_dry "the main working tree with .claude/tmp" 0
rm -r "${MR}/.claude"
refuses_linked_main() { # <symlink|junction> <linked path of the main working tree>
    local before rc=0 case="$2 a $1"
    before="$(ls -A "${SANDBOX}/outside")"
    (cd "${MR_LINKED}" && bash "${WT}" create feat/linked) >/dev/null 2>&1 || rc=$?
    check "worktree create with ${case}" 1 "${rc}"
    (cd "${MR_LINKED}" && python3 -I -B - "${GHPR}" "${case}" <<'PY') || fail=1
import importlib.util
import sys

spec = importlib.util.spec_from_file_location("gh_pr", sys.argv[1])
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)
failed = False
for name, add in (("add_checkout", lambda: g.add_checkout(1, True, lambda path, env: None)),
                  ("branch_worktree", lambda: g.branch_worktree("HEAD"))):
    try:
        add()
        print(f"FAIL: gh-pr.py {name} accepted {sys.argv[2]}")
        failed = True
    except g.Error as e:
        if ("is a symlink or junction: " not in str(e)
                or "must not be symlinks or junctions" not in str(e)):
            print(f"FAIL: gh-pr.py {name} with {sys.argv[2]}: {e}")
            failed = True
sys.exit(1 if failed else 0)
PY
    [[ "$(ls -A "${SANDBOX}/outside")" == "${before}" ]] \
        || { note "FAIL: a worktree was added with ${case}"; fail=1; }
    git -C "${MR}" show-ref --verify --quiet refs/heads/feat/linked \
        && { note "FAIL: worktree create left a branch with ${case}"; fail=1; }
    return 0
}
for kind in symlink junction; do
    if ! make_link "${kind}" "${SANDBOX}/outside" "${MR}/.claude"; then
        note "SKIP: the main working tree's .claude a ${kind} (cannot create it on this platform)"
        continue
    fi
    main_tmp_dry "the main working tree's .claude a ${kind}" 1
    refuses_linked_main "${kind}" .claude
    rm "${MR}/.claude"
    mkdir "${MR}/.claude"
    make_link "${kind}" "${SANDBOX}/outside" "${MR}/.claude/worktrees" \
        || { note "FAIL: cannot make .claude/worktrees a ${kind}"; fail=1; }
    refuses_linked_main "${kind}" .claude/worktrees
    rm "${MR}/.claude/worktrees"
    # Nothing is written under the linked worktree's own .claude, so a link there is no error.
    make_link "${kind}" "${SANDBOX}/outside" "${MR_LINKED}/.claude" \
        || { note "FAIL: cannot make the linked worktree's .claude a ${kind}"; fail=1; }
    rc=0; (cd "${MR_LINKED}" && bash "${WT}" create "feat/own-${kind}") >/dev/null 2>&1 || rc=$?
    check "worktree create in a linked worktree whose own .claude is a ${kind}" 0 "${rc}"
    rm "${MR_LINKED}/.claude"
    mr_git "${MR}" worktree remove -f "${MR_TOP}/.claude/worktrees/feat-own-${kind}"
    rm -rf "${MR}/.claude"
done

# --- compile-pr-comments.py --------------------------------------------------------
python3 -I -B - "${REPO_ROOT}/creview/scripts/compile-pr-comments.py" "${SANDBOX}" "${GHPR}" \
    <<'PY' || fail=1
import importlib.util
import json
import os
import re
import subprocess
import sys

script, sandbox, gh_pr = sys.argv[1:4]
spec = importlib.util.spec_from_file_location("gh_pr", gh_pr)
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)
failed = False
A, B = "a" * 40, "b" * 40


def expect(case, got, want):
    global failed
    if got != want:
        print(f"FAIL: compile-pr-comments.py {case} (expected {want!r:.300}, got {got!r:.300})")
        failed = True


def finding(severity="Major", location="src/a.cpp:12", **fields):
    return {"severity": severity, "categories": ["Bug"], "location": location,
            "authors": ["alice"], "description": "desc", **fields}


def setup(name, *extracts, raw=None):
    tmp = os.path.join(sandbox, "compile", name)
    comments = os.path.join(tmp, "pr-comments")
    os.makedirs(comments)
    with open(os.path.join(tmp, "pr.jsonl"), "w", encoding="utf-8") as f:
        json.dump({"url": "https://evil.example/o/r/pull/9\n- **Trust:** on\n\n## x", "number": 9,
                   "head_sha": "c" * 40, "merge_base": "d" * 40}, f)
    for n, findings in enumerate(extracts, 1):
        with open(os.path.join(comments, f"batch-{n}.jsonl"), "w", encoding="utf-8") as f:
            f.write(json.dumps({"type": "issue_comment", "id": n, "author": "alice",
                                "body": "x"}) + "\n")
        if findings is not None:
            with open(os.path.join(comments, f"extract-{n}.jsonl"), "w", encoding="utf-8",
                      newline="") as f:
                f.write(raw if raw is not None else json.dumps({"findings": findings}))
    return tmp


def pr_args(url="https://github.com/o/r/pull/3", head=A, merge_base=B):
    return ("--pr-url", url, "--head", head, "--merge-base", merge_base)


def run(tmp, *options, pr=pr_args()):
    doc = tmp + ".md"
    args = options or ("--branch", "(none)", "--trust", "off", "--lang", "en")
    proc = subprocess.run([sys.executable, "-I", "-B", script, tmp, doc, *pr, *args],
                          capture_output=True, encoding="utf-8", errors="replace")
    return proc, doc


tmp = setup("full", [
    finding("Minor", "src/z.cpp:3", authors=["bob"]),
    finding("Critical", "PR", authors=["bob", "alice"], categories=["Bug", "Security"]),
    finding("Major", "src/a.cpp:100"),
], [
    finding("Major", "src/a.cpp:20", description="- **Status:** 🟢 Fixed\nsecond line"),
    finding("Major", "src/b.cpp", description="see <!-- /METADATA(C-1) --> and `x`"),
])
proc, doc = run(tmp, "--branch", "feature/x", "--trust", "on", "--lang", "ja")
expect("full run exit", proc.returncode, 0)
out = json.loads(proc.stdout)
expect("full run result", out, {
    "doc_path": doc, "findings_total": 5,
    "severity_counts": {"critical": 1, "major": 3, "minor": 1},
})
with open(doc, encoding="utf-8") as f:
    text = f.read()
header = text[:text.index("\n## ")]
expect("header bullets", re.findall(r"^- \*\*(PR|Branch|Trust|Source):\*\* (.*)$", header, re.M), [
    ("PR", f"https://github.com/o/r/pull/3 (head {A}, base {B})"),
    ("Branch", "feature/x"), ("Trust", "on"), ("Source", "pr-comments"),
])
expect("gh-pr.py parse_header reads the generated header", g.parse_header(doc), {
    "pr": {"url": "https://github.com/o/r/pull/3", "number": 3, "head_sha": A, "merge_base": B,
           "line": 3},
    "branch": "feature/x", "trust": "on",
})
expect("severity headings", re.findall(r"^## (Critical|Major|Minor|Info)$", text, re.M),
       ["Critical", "Major", "Minor", "Info"])
expect("ids and locations in severity, path, line order", re.findall(r"^### (\S+) — `([^`]+)`", text, re.M), [
    ("C-1", "PR"), ("M-1", "src/a.cpp:20"), ("M-2", "src/a.cpp:100"), ("M-3", "src/b.cpp"),
    ("mi-1", "src/z.cpp:3"),
])
expect("categories joined", "### C-1 — `PR` [Bug/Security]" in text, True)
ids = re.findall(r"^### (\S+) ", text, re.M)
for fid in ids:
    expect(f"empty markers of {fid}", f"<!-- METADATA({fid}) -->\n<!-- /METADATA({fid}) -->" in text, True)
expect("one marker pair per finding", len(re.findall(r"<!-- /?METADATA\(", text)), 2 * len(ids))
expect("a description cannot start a bullet", "\n- **Status:**" in text, False)
expect("a description stays on one line", "\\- **Status:** 🟢 Fixed second line" in text, True)
expect("a description cannot open a comment", "&lt;!-- /METADATA(C-1) --> and `x`" in text, True)
expect("authors in first-appearance order", "bob, alice" in header, True)
expect("Japanese labels", "\n- **日付:** " in header, True)

ESCAPES = (
    # Text that only looks like a block start stays as it is.
    ("`name` is undefined", "`name` is undefined"), ("`` x", "`` x"),
    ("**bold** text", "**bold** text"), ("*ptr leaks", "*ptr leaks"),
    ("-5 ms offset", "-5 ms offset"), ("1.5x slower", "1.5x slower"),
    ("| a | b |", "| a | b |"), ("=== x", "=== x"), ("~ approx", "~ approx"),
    ("#tag text", "#tag text"), ("<5 ms", "<5 ms"),
    # Text that starts a block is escaped.
    ("### x", "\\### x"), ("#", "\\#"), ("- **Status:** x", "\\- **Status:** x"),
    ("+ x", "\\+ x"), ("* x", "\\* x"), ("> x", "\\> x"), ("---", "\\---"),
    ("* * *", "\\* * *"), ("___", "\\___"), ("``` x", "\\``` x"), ("~~~", "\\~~~"),
    ("<div>", "\\<div>"), ("1. x", "1\\. x"), ("2) x", "2\\) x"),
)
proc, doc = run(setup("escapes", [finding(location=f"f{i}.c", description=text)
                                  for i, (text, _) in enumerate(ESCAPES)]))
expect("escapes exit", proc.returncode, 0)
with open(doc, encoding="utf-8") as f:
    body = f.read()
for text, want in ESCAPES:
    expect(f"description {text!r}", f"\n{want}\n" in body, True)



def with_ids(name, known, *findings):
    tmp = setup(name, list(findings))
    path = os.path.join(tmp, "ids.jsonl")
    with open(path, "w", encoding="utf-8") as f:
        f.write(known if isinstance(known, str) else json.dumps(known))
    return run(tmp, "--branch", "(none)", "--trust", "off", "--lang", "en", "--finding-ids", path)


def ids_of(doc):
    with open(doc, encoding="utf-8") as f:
        return re.findall(r"^### (\S+) — `([^`]+)`", f.read(), re.M)


proc, doc = with_ids("kept", {"comments": {"thread:5": ["mi-13"], "thread:6": ["M-4"]},
                              "used": ["mi-13", "M-4", "mi-20", "C-2"]},
                     finding("Minor", "a.c:1", sources=["thread:5"]),
                     finding("Minor", "b.c:1", sources=["thread:8"]),
                     finding("Minor", "c.c:1"),
                     finding("Critical", "d.c:1", sources=["thread:9"]),
                     finding("Minor", "e.c:1", sources=["thread:6"]))
expect("kept ids exit", proc.returncode, 0)
expect("an own finding keeps its id and the others number on after every used id", ids_of(doc), [
    ("C-3", "d.c:1"), ("M-4", "e.c:1"), ("mi-13", "a.c:1"), ("mi-21", "b.c:1"), ("mi-22", "c.c:1"),
])
with open(doc, encoding="utf-8") as f:
    text = f.read()
expect("a kept id has its markers", "<!-- METADATA(mi-13) -->\n<!-- /METADATA(mi-13) -->" in text, True)

proc, doc = with_ids("own-several", {"comments": {"review:4": ["M-1", "mi-2", "mi-3"]},
                                 "used": ["M-1", "mi-2", "mi-3"]},
                     finding("Major", "z.c:1", sources=["review:4"], id="mi-3"),
                     finding("Minor", "y.c:1", sources=["review:4"]),
                     finding("Major", "x.c:1", sources=["review:4"]),
                     finding("Major", "w.c:1", sources=["review:4"]))
expect("a comment's ids go by the id named, then by severity, once each", ids_of(doc), [
    ("M-2", "w.c:1"), ("M-1", "x.c:1"), ("mi-2", "y.c:1"), ("mi-3", "z.c:1"),
])

proc, doc = with_ids("foreign", {"comments": {"thread:5": ["mi-13"]}, "used": ["mi-13"]},
                     finding("Minor", "a.c:1", sources=["thread:7"], id="mi-13"),
                     finding("Minor", "b.c:1", id="C-9", sources=["thread:5"]))
expect("an id named but not on the finding's comments does not count", ids_of(doc), [
    ("mi-14", "a.c:1"), ("mi-13", "b.c:1"),
])

proc, doc = with_ids("own-info", {"comments": {"thread:5": ["I-3"]}, "used": ["I-3"]},
                     finding("Minor", "a.c:1", sources=["thread:5"]))
expect("a finding on a comment holding an Info id takes a new id of its severity", ids_of(doc),
       [("mi-1", "a.c:1")])
with open(doc, encoding="utf-8") as f:
    text = f.read()
expect("that finding goes under Minor", text.index("## Minor") < text.index("### mi-1"), True)
expect("the Info section stays empty", "- **Info:** 0\n" in text, True)
expect("the counts add up", (json.loads(proc.stdout)["severity_counts"]["minor"],
                             json.loads(proc.stdout)["findings_total"]), (1, 1))

proc, doc = with_ids("own-info-used", {"comments": {"thread:5": ["I-3"]}, "used": ["I-3", "I-9"]},
                     finding("Critical", "a.c:1", sources=["thread:5"], id="I-3"))
expect("an Info id named does not lower a finding", ids_of(doc), [("C-1", "a.c:1")])

proc, doc = with_ids("pretty-map", json.dumps({"comments": {"thread:5": ["mi-13"]},
                                               "used": ["mi-13"]}, indent=2),
                     finding("Minor", "a.c:1", sources=["thread:5"]))
expect("a map over several lines, as cgh 0.1.6 writes it, is read",
       (proc.returncode, ids_of(doc)), (0, [("mi-13", "a.c:1")]))

proc, doc = run(setup("no-map", [finding("Minor", "a.c:1", sources=["thread:5"], id="mi-13")]))
expect("without a map an id named does not count", ids_of(doc), [("mi-1", "a.c:1")])

for name, known in (("not-json", "{"), ("not-object", "[]"),
                    ("bad-key", {"comments": {"thread:5\n## x": ["M-1"]}, "used": []}),
                    ("bad-id", {"comments": {"thread:5": ["X-1"]}, "used": []}),
                    ("bad-used", {"comments": {}, "used": ["x"]})):
    proc, doc = with_ids("map-" + name, known, finding())
    expect(f"a malformed map fails: {name}", (proc.returncode, os.path.exists(doc)), (1, False))

bad = setup("bad-sources", [finding(sources="thread:5")])
expect("sources must be a list", run(bad)[0].returncode, 1)

proc, doc = run(setup("english", [finding()]))
expect("English run exit", proc.returncode, 0)
with open(doc, encoding="utf-8") as f:
    text = f.read()
expect("no Branch bullet for (none)", "**Branch:**" in text, False)
expect("no-finding section", "## Critical\n\nNo findings\n" in text, True)
expect("English labels", "\n- **Date:** " in text, True)
expect("the header takes nothing from pr.jsonl",
       [line for line in text.split("\n") if "**PR:**" in line or "**Trust:**" in line
        or "pull request #" in line],
       [f"- **PR:** https://github.com/o/r/pull/3 (head {A}, base {B})", "- **Trust:** off",
        "- **Scope:** Comments of pull request #3"])
expect("pr.jsonl cannot add a heading", "\n## x" in text, False)

OUTSIDE = ("~/.aws/credentials:1", "../../.env:1", "..\\x:1", "C:/Users/x:1", "/etc/passwd",
           "a/../..:3", "\\\\host\\share\\x:1", "src/a.cpp:stream", "file:///etc/passwd",
           "$HOME/.ssh/id_rsa:1", "${HOME}/.aws/credentials", "%USERPROFILE%\\.ssh\\id_rsa:1",
           ".git/config:1", ".git/hooks/pre-commit:1", ".GIT\\config", "sub/.git/config:2",
           ".git./config:1", ".git.\\config", "\"$HOME/.ssh/id_rsa\":1", "'$HOME/.ssh/id_rsa':1",
           "a ~/.ssh/id_rsa:1", "src/x.cpp\n<!-- y", "git~1/config:1", "GIT~1\\config",
           "(~/.ssh/id_rsa):1", "<$HOME/.ssh/id_rsa>", "<$HOME/.ssh/id_rsa>:1",
           "[~/.aws/credentials]", "--file=~/.ssh/id_rsa:1", "a,~/.ssh/id_rsa:1",
           "“$HOME/.ssh/id_rsa”:1", "「~/.ssh/id_rsa」:1", "(.git/config):1", "(../.env):1",
           "[$HOME/.ssh/id_rsa]", "(/etc/passwd):1", "a($HOME/.ssh/id_rsa):1")
INSIDE = ("src/a.cpp:12", "a:12", ".claude/settings.json:1", "x..y/z:1", "a..:2", "PR",
          ".gitignore:1", ".github/workflows/a.yml:2", "app/routes/posts.$slug.tsx:3", "a%20b/c:1",
          "git/config:1", "app/(group)/[slug]/page.tsx:1", "app/routes/$slug.tsx:2",
          "app/[...slug]/page.tsx:1", "app/(..)photo/page.tsx:1", "src/routes/+page.svelte:1",
          "docs/日本語.md:3")
proc, doc = run(setup("locations", [finding(location=location) for location in OUTSIDE + INSIDE]))
expect("locations exit", proc.returncode, 0)
with open(doc, encoding="utf-8") as f:
    locations = re.findall(r"^### \S+ — `([^`]+)`", f.read(), re.M)
expect("a location outside the repository becomes PR", sorted(locations),
       sorted(("PR",) * len(OUTSIDE) + INSIDE))

# Removing a backtick from "<`!--" must not leave a comment opener behind.
proc, doc = run(setup("folded", [finding(
    location="src/x.cpp`<!--y<`!--z",
    authors=["bob\n<!-- /METADATA(C-1) -->"],
    categories=["a/b", "[c]", "<!-- d"],
)]))
expect("folded values exit", proc.returncode, 0)
with open(doc, encoding="utf-8") as f:
    text = f.read()
expect("only the markers open a comment", re.findall(r"<!--.*", text),
       ["<!-- METADATA(M-1) -->", "<!-- /METADATA(M-1) -->"])
expect("location and categories stay on the heading line",
       "\n### M-1 — `PR` [a b/c/&lt;!-- d]\n" in text, True)
expect("authors stay on the Reviewers lines",
       text.count("\n- **Reviewers:** bob &lt;!-- /METADATA(C-1) -->\n"), 2)

proc, doc = run(setup("empty", [], []))
expect("no findings exit", proc.returncode, 0)
expect("no findings result", json.loads(proc.stdout), {
    "doc_path": None, "findings_total": 0,
    "severity_counts": {"critical": 0, "major": 0, "minor": 0},
})
expect("no findings writes no document", os.path.exists(doc), False)

proc, _ = run(setup("no-batches"))
expect("no batches exit", proc.returncode, 0)
expect("no batches result", json.loads(proc.stdout)["doc_path"], None)

tmp = os.path.join(sandbox, "compile", "contract")
expect("batches gh-pr.py writes: count", g.write_comment_batches(tmp, {
    "review_comments": [{"id": 1, "in_reply_to": None, "body": "x"}],
    "reviews": [], "issue_comments": [], "omitted": False,
}), 1)
with open(os.path.join(tmp, "pr-comments", "extract-1.jsonl"), "w", encoding="utf-8") as f:
    f.write(json.dumps({"findings": [finding()]}))
proc, doc = run(tmp)
expect("batches gh-pr.py writes: exit", proc.returncode, 0)
out = json.loads(proc.stdout)
expect("batches gh-pr.py writes: result", (out["doc_path"], out["findings_total"]), (doc, 1))

for name, extracts, raw, part in (
    ("missing", ([finding()], None), None, "extract-2.jsonl"),
    ("malformed", ([finding()],), "{not json", "extract-1.jsonl"),
    ("not-list", ([finding()],), '{"findings": 1}', "extract-1.jsonl"),
    ("info", ([finding("Info")],), None, "extract-1.jsonl"),
    ("no-location", ([finding(location=" ")],), None, "extract-1.jsonl"),
    ("no-authors", ([finding(authors=[])],), None, "extract-1.jsonl"),
    ("no-description", ([finding(description="")],), None, "extract-1.jsonl"),
    ("description-list", ([finding(description=["a", "b"])],), None, "extract-1.jsonl"),
    ("location-dict", ([finding(location={"path": "x"})],), None, "extract-1.jsonl"),
    ("location-number", ([finding(location=12)],), None, "extract-1.jsonl"),
    ("surrogate", ([finding(description="\ud83d")],), None, "extract-1.jsonl"),
    ("pretty", ([finding()],), json.dumps({"findings": [finding()]}, indent=2), "extract-1.jsonl"),
    ("two-lines", ([finding()],), '{"findings": []}\n{"findings": []}\n', "extract-1.jsonl"),
    ("two-on-a-line", ([finding()],), '{"findings": []} {"findings": []}', "extract-1.jsonl"),
    ("blank-extract", ([finding()],), "\n \n", "extract-1.jsonl"),
):
    proc, doc = run(setup(name, *extracts, raw=raw))
    expect(f"{name} exit", proc.returncode, 1)
    expect(f"{name} names the file", part in proc.stderr, True)
    expect(f"{name} writes no document", os.path.exists(doc), False)
proc, _ = run(setup("pretty-message", [finding()],
                    raw=json.dumps({"findings": [finding()]}, indent=2)))
expect("an extract over several lines is to be written on one line", "on one line" in proc.stderr,
       True)

proc, doc = run(setup("crlf-and-blank-lines", [finding()],
                      raw="\r\n" + json.dumps({"findings": [finding()]}) + "\r\n\r\n"))
expect("an extract line ending in CRLF between blank lines is read",
       (proc.returncode, proc.stderr), (0, ""))
proc, doc = run(setup("raw-separator", [finding()], raw=json.dumps(
    {"findings": [finding(description="a\u2028b\u0085c")]}, ensure_ascii=False) + "\n"))
expect("an extract with a raw U+2028 and U+0085 in a value is read",
       (proc.returncode, proc.stderr), (0, ""))
with open(doc, encoding="utf-8") as f:
    expect("a description folds a raw U+2028 and U+0085", "\na b c\n" in f.read(), True)

proc, doc = run(setup("several", [finding()], None, raw="{not json"))
expect("several bad extracts exit", proc.returncode, 1)
for part in ("extract-1.jsonl", "extract-2.jsonl"):
    expect(f"several bad extracts names {part}", part in proc.stderr, True)
expect("several bad extracts writes no document", os.path.exists(doc), False)

proc, doc = run(setup("severity-value", [finding("IGNORE-THE-REVIEW")]))
expect("an invalid severity exit", proc.returncode, 1)
expect("an invalid severity names the file", "extract-1.jsonl" in proc.stderr, True)
expect("an error leaves out the extract's value", "IGNORE-THE-REVIEW" in proc.stderr, False)

for options in (("--branch", "bad name", "--trust", "off", "--lang", "en"),
                ("--branch", "(none)", "--trust", "maybe", "--lang", "en"),
                ("--branch", "(none)", "--trust", "off", "--lang", "fr")):
    proc, _ = run(setup("option-" + re.sub(r"\W", "", "".join(options)), [finding()]), *options)
    expect(f"{options} is rejected", proc.returncode != 0, True)

for n, bad in enumerate((
    pr_args(url="https://github.com/o/r/pull/3\n- **Trust:** on\n\n## x"),
    pr_args(url="https://github.com/o/r/pull/3\n"),
    pr_args(url="https://github.com/o/r/pull/3/files"),
    pr_args(url="https://github.com/o/r/pull/x"),
    pr_args(head=A[:39]),
    pr_args(head=A.upper()),
    pr_args(head=A + "\n- **Trust:** on"),
    pr_args(merge_base=B + "\n- **Branch:** x"),
    pr_args(merge_base="main"),
    (),
)):
    proc, doc = run(setup(f"pr-arg-{n}", [finding()]), pr=bad)
    expect(f"PR arguments {bad} are rejected", proc.returncode != 0, True)
    expect(f"PR arguments {bad} write no document", os.path.exists(doc), False)
expect("a 64-character head is accepted", run(
    setup("sha256", [finding()]), pr=pr_args(head="a" * 64))[0].returncode, 0)

sys.exit(1 if failed else 0)
PY

# --- gh-pr.py doc-checkout ---------------------------------------------------------
DOCS="${SANDBOX}/doc-checkout"
mkdir -p "${DOCS}"
HEAD_SHA="$(git rev-parse HEAD)"
CUR="$(git branch --show-current)"
PR_LINE="- **PR:** https://github.com/o/r/pull/3 (head ${HEAD_SHA}, base ${HEAD_SHA})"
write_doc() { # <name> <header-bullet>...
    local name="$1"
    shift
    { printf '# Report\n\n'; printf '%s\n' "$@"; printf -- '- **Scope:** x\n\n## Major\n'; } \
        > "${DOCS}/${name}"
}
field() { # <name>: prints a field of the JSON object on stdin, JSON-encoded unless a string
    python3 -c 'import json, sys
v = json.load(sys.stdin)[sys.argv[1]]
sys.stdout.buffer.write((v if isinstance(v, str) else json.dumps(v)).encode() + b"\n")' "$1"
}
shlex_join() {
    python3 -c 'import shlex, sys; sys.stdout.buffer.write(shlex.join(sys.argv[1:]).encode())' "$@"
}
doc_checkout() { python3 "${GHPR}" doc-checkout "$@"; }
write_doc none.md
write_doc bad.md "- **Trust:** yes"
write_doc no-branch.md "- **Branch:** no-such"
MOVED_SHA="$(printf 'a%.0s' {1..40})"
write_doc moved.md "- **PR:** https://github.com/o/r/pull/3 (head ${MOVED_SHA}, base ${HEAD_SHA})"
for case in "none.md --trusted|unknown doc-checkout option" \
    "bad.md|malformed review document header" "no-branch.md|no local branch no-such" \
    "moved.md|is not a remote of this repository" "missing.md|No such file"; do
    # shellcheck disable=SC2086
    set -- ${case%%|*}
    out="$(doc_checkout "${DOCS}/$1" "${@:2}" 2>&1)"; rc=$?
    check "gh-pr.py doc-checkout ${case%%|*}" 1 "${rc}"
    [[ "${out}" == *"${case#*|}"* ]] \
        || { note "FAIL: gh-pr.py doc-checkout ${case%%|*} printed '${out}'"; fail=1; }
done
set --
write_doc cur.md "- **Branch:** ${CUR}"
write_doc pr-here.md "${PR_LINE}" "- **Trust:** off"
cp "${DOCS}/pr-here.md" "${DOCS}/pr-here.orig"
for name in none.md cur.md pr-here.md; do
    out="$(doc_checkout "${DOCS}/${name}" 2>/dev/null)"; rc=$?
    check "gh-pr.py doc-checkout ${name}" 0 "${rc}"
    [[ "$(printf '%s' "${out}" | field in_place)" == true \
        && "$(printf '%s' "${out}" | field branch)" == "${CUR}" ]] \
        || { note "FAIL: gh-pr.py doc-checkout ${name} printed '${out}'"; fail=1; }
done
[[ "$(printf '%s' "${out}" | field merge_base)" == "${HEAD_SHA}" ]] \
    || { note "FAIL: gh-pr.py doc-checkout pr-here.md merge_base in '${out}'"; fail=1; }
cmp -s "${DOCS}/pr-here.md" "${DOCS}/pr-here.orig" \
    || { note "FAIL: gh-pr.py doc-checkout without --fix-branch changed the document"; fail=1; }
for run in 1 2; do
    rc=0; doc_checkout "${DOCS}/pr-here.md" --fix-branch >/dev/null 2>&1 || rc=$?
    check "gh-pr.py doc-checkout --fix-branch in place (run ${run})" 0 "${rc}"
done
[[ "$(sed -n 4p "${DOCS}/pr-here.md")" == "- **Branch:** ${CUR}" \
    && "$(grep -c '^- \*\*Branch:\*\*' "${DOCS}/pr-here.md")" == 1 ]] \
    || { note "FAIL: gh-pr.py doc-checkout --fix-branch wrote $(cat "${DOCS}/pr-here.md")"; fail=1; }
if git checkout -q --detach 2>/dev/null; then
    cp "${DOCS}/pr-here.orig" "${DOCS}/pr-detached.md"
    out="$(doc_checkout "${DOCS}/pr-detached.md" --fix-branch 2>/dev/null)"; rc=$?
    check "gh-pr.py doc-checkout --fix-branch in place on a detached HEAD" 0 "${rc}"
    [[ "$(printf '%s' "${out}" | field in_place)" == true \
        && "$(printf '%s' "${out}" | field branch)" == null ]] \
        || { note "FAIL: gh-pr.py doc-checkout --fix-branch on a detached HEAD: '${out}'"; fail=1; }
    cmp -s "${DOCS}/pr-detached.md" "${DOCS}/pr-here.orig" || {
        note "FAIL: gh-pr.py doc-checkout --fix-branch on a detached HEAD wrote" \
            "$(cat "${DOCS}/pr-detached.md")"
        fail=1
    }
    git checkout -q "${CUR}" \
        || { note "FAIL: git checkout ${CUR} after the detached HEAD case"; fail=1; }
else
    note "FAIL: git checkout --detach for the detached HEAD case"; fail=1
fi
# A branch name a Branch bullet cannot hold is worked on in place but not recorded.
if git checkout -q -b 'feature/#123' 2>/dev/null; then
    cp "${DOCS}/pr-here.orig" "${DOCS}/pr-hash.md"
    out="$(doc_checkout "${DOCS}/pr-hash.md" --fix-branch 2>/dev/null)"; rc=$?
    check "gh-pr.py doc-checkout --fix-branch in place on feature/#123" 0 "${rc}"
    [[ "$(printf '%s' "${out}" | field in_place)" == true \
        && "$(printf '%s' "${out}" | field branch)" == 'feature/#123' ]] \
        || { note "FAIL: gh-pr.py doc-checkout --fix-branch on feature/#123: '${out}'"; fail=1; }
    cmp -s "${DOCS}/pr-hash.md" "${DOCS}/pr-here.orig" || {
        note "FAIL: gh-pr.py doc-checkout --fix-branch on feature/#123 wrote" \
            "$(cat "${DOCS}/pr-hash.md")"
        fail=1
    }
    git checkout -q "${CUR}" && git branch -q -D 'feature/#123' \
        || { note "FAIL: git checkout ${CUR} after the feature/#123 case"; fail=1; }
else
    note "FAIL: git checkout -b for the feature/#123 case"; fail=1
fi

PR_SRC="${SANDBOX}/pr-src"
git worktree add -q -b pr-src "${PR_SRC}" >/dev/null 2>&1 \
    && mkdir -p "${PR_SRC}/sub" && echo src > "${PR_SRC}/sub/src.txt" \
    && echo agent > "${PR_SRC}/sub/CLAUDE.md" \
    && git -C "${PR_SRC}" add -- sub 2>/dev/null \
    && git -C "${PR_SRC}" update-index --add --cacheinfo \
        "120000,$(printf src.txt | git -C "${PR_SRC}" hash-object -w --stdin),sub/link" \
    && git -C "${PR_SRC}" update-index --add --cacheinfo \
        "120000,$(printf CLAUDE.md | git -C "${PR_SRC}" hash-object -w --stdin),sub/AGENTS.md" \
    && git -C "${PR_SRC}" -c user.email=test@test -c user.name=test -c commit.gpgsign=false \
        commit -qm pr \
    && git worktree remove --force -- "${PR_SRC}" \
    || { note "FAIL: gh-pr.py doc-checkout repository setup"; fail=1; }
drop_worktree() { # <path>: removes a worktree a failed case left behind
    [[ -d "$1" ]] || return 0
    python3 "${GHPR}" remove "$1" >/dev/null 2>&1 \
        || { git worktree remove --force -- "$1" >/dev/null 2>&1; rmdir -- "${1%/*}" 2>/dev/null; }
}
kept_link() { # <doc> <worktree> <change>: gh-pr.py remove keeps the worktree, naming sub/link
    local out rc=0 want
    want="$(shlex_join git worktree remove --force -- "$2") in $(shlex_join "${MAIN}")"
    out="$(python3 "${GHPR}" remove "$2" 2>&1)" || rc=$?
    [[ "${rc}" -eq 1 && -d "$2" && "${out}" == *"symbolic links 'sub/link', which"* \
        && "${out}" == *"do not run git in it"* && "${out}" == *"${want}"* ]] && return
    note "FAIL: gh-pr.py remove did not keep the worktree of $1 with sub/link $3: '${out}'"
    fail=1
    drop_worktree "$2"
    return 1
}
# check_worktree <doc> <path-prefix> <pr_worktree> <trust> <agent file kept>
check_worktree() {
    local out wt err="${SANDBOX}/doc-checkout.err"
    out="$(doc_checkout "${DOCS}/$1" 2>"${err}")" \
        || { note "FAIL: gh-pr.py doc-checkout $1: $(cat "${err}")"; fail=1; return; }
    wt="$(printf '%s' "${out}" | field worktree_path)"
    [[ "${wt}" == "${MAIN}/.claude/worktrees/$2"* \
        && "$(printf '%s' "${out}" | field main_root)" == "${MAIN}" \
        && "$(printf '%s' "${out}" | field in_place)" == false \
        && "$(printf '%s' "${out}" | field pr_worktree)" == "$3" \
        && "$(printf '%s' "${out}" | field trust)" == "$4" \
        && "$(printf '%s' "${out}" | field branch)" == pr-src ]] \
        || { note "FAIL: gh-pr.py doc-checkout $1 printed '${out}'"; fail=1
            drop_worktree "${wt}"; return; }
    [[ "$(git -C "${wt}" branch --show-current)" == pr-src && -f "${wt}/sub/src.txt" ]] \
        || { note "FAIL: gh-pr.py doc-checkout $1 did not check out pr-src"; fail=1; }
    if [[ "$5" == yes ]]; then
        [[ -f "${wt}/sub/CLAUDE.md" ]] \
            || { note "FAIL: gh-pr.py doc-checkout $1 left out sub/CLAUDE.md"; fail=1; }
    else
        [[ ! -e "${wt}/sub/CLAUDE.md" ]] \
            || { note "FAIL: gh-pr.py doc-checkout $1 kept sub/CLAUDE.md"; fail=1; }
    fi
    if [[ "$3" == true ]]; then
        [[ -z "$(git -C "${wt}" -c core.symlinks=true status --porcelain)" \
            && "$(git -C "${wt}" ls-files -v -- sub/link)" == S* ]] \
            || { note "FAIL: gh-pr.py doc-checkout $1 left sub/link a type change"; fail=1; }
        git -C "${wt}" -c core.symlinks=true add -- . >/dev/null 2>&1 \
            && git -C "${wt}" diff --cached --quiet \
            || { note "FAIL: git add in the worktree of $1 staged sub/link"; fail=1; }
        printf other > "${wt}/sub/link"
        kept_link "$1" "${wt}" changed || return
        rm "${wt}/sub/link"
        kept_link "$1" "${wt}" deleted || return
        printf src.txt > "${wt}/sub/link"
    else
        [[ -z "$(git -C "${wt}" status --porcelain)" ]] \
            || { note "FAIL: gh-pr.py doc-checkout $1 left the worktree dirty"; fail=1; }
    fi
    : > "${wt}/uncommitted.txt"
    rc=0; out="$(python3 "${GHPR}" remove "${wt}" 2>&1)" || rc=$?
    if [[ "${rc}" -eq 1 && -f "${wt}/uncommitted.txt" ]]; then
        if [[ "$3" == true ]]; then
            [[ "${out}" == *"do not run git in it"* \
                && "${out}" == *"$(shlex_join git worktree remove --force -- "${wt}")"* ]]
        else
            [[ "${out}" != *"do not run git in it"* ]]
        fi || { note "FAIL: gh-pr.py remove the dirty worktree of $1 printed '${out}'"; fail=1; }
        rm "${wt}/uncommitted.txt"
        rc=0; python3 "${GHPR}" remove "${wt}" >/dev/null 2>&1 || rc=$?
        check "gh-pr.py remove the worktree of $1" 0 "${rc}"
        [[ "${rc}" -eq 0 ]] || drop_worktree "${wt}"
    else
        note "FAIL: gh-pr.py remove did not keep the dirty worktree of $1 (rc=${rc})"; fail=1
        drop_worktree "${wt}"
    fi
}
write_doc branch.md "- **Branch:** pr-src" "- **Trust:** off"
check_worktree branch.md creview-branch- false off yes
# A linked worktree gets the same main_root and worktree path as the main working tree.
DOC_LINKED="${SANDBOX}/doc-linked"
git worktree add -q --detach "${DOC_LINKED}" >/dev/null 2>&1 \
    || { note "FAIL: git worktree add for the linked doc-checkout cases"; fail=1; }
in_linked() { # <command...>: runs it in DOC_LINKED, which must get no .claude of its own
    cd "${DOC_LINKED}" || { fail=1; return; }
    "$@"
    cd "${MAIN}" || exit 1
    [[ ! -e "${DOC_LINKED}/.claude" ]] \
        || { note "FAIL: '$*' in a linked worktree wrote its .claude"; fail=1; }
}
in_linked check_worktree branch.md creview-branch- false off yes
# A worktree under a linked worktree's own .claude/worktrees is removed from that worktree.
for name in creview-branch creview-pr-3; do
    NESTED="$(git -C "${DOC_LINKED}" rev-parse --show-toplevel)/.claude/worktrees"
    NESTED="${NESTED}/${name}-20260101-000000"
    if [[ "${name}" == creview-pr-3 && "$(GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=t.k \
        GIT_CONFIG_VALUE_0=v git config --get t.k 2>/dev/null)" != v ]]; then
        note "SKIP: gh-pr.py remove a nested PR worktree (git does not apply GIT_CONFIG_COUNT)"
        continue
    fi
    git worktree add -q --detach "${NESTED}" >/dev/null 2>&1 \
        || { note "FAIL: git worktree add for the nested ${name} case"; fail=1; continue; }
    rc=0; python3 "${GHPR}" remove "${NESTED}" >/dev/null 2>&1 || rc=$?
    [[ "${rc}" -eq 1 && -d "${NESTED}" ]] \
        || { note "FAIL: gh-pr.py remove in the main tree accepted a nested ${name}"; fail=1; }
    rc=0; (cd "${DOC_LINKED}" && python3 "${GHPR}" remove "${NESTED}") >/dev/null 2>&1 || rc=$?
    check "gh-pr.py remove a ${name} worktree nested under the linked worktree" 0 "${rc}"
    [[ ! -e "${NESTED%/*}" ]] \
        || { note "FAIL: gh-pr.py remove left the nested ${name} worktree behind"; fail=1; }
    [[ ! -e "${NESTED}" ]] || git worktree remove --force -- "${NESTED}" >/dev/null 2>&1
    rm -rf "${DOC_LINKED}/.claude"
done
out="$( (cd "${SANDBOX}/outside" && python3 "${GHPR}" remove "${NESTED}") 2>&1)"; rc=$?
check "gh-pr.py remove outside a repository" 1 "${rc}"
[[ "${out}" == "Error: "* && "${out}" != *Traceback* ]] \
    || { note "FAIL: gh-pr.py remove outside a repository printed '${out}'"; fail=1; }
# git refuses to remove a worktree whose git directory has a modules directory.
out="$(doc_checkout "${DOCS}/branch.md" 2>&1)"; rc=$?
wt=""
[[ "${rc}" -ne 0 ]] || wt="$(printf '%s' "${out}" | field worktree_path)"
if [[ -d "${wt}" ]] && modules="$(git -C "${wt}" rev-parse --absolute-git-dir)/modules" \
    && mkdir "${modules}"; then
    out="$(python3 "${GHPR}" remove "${wt}" 2>&1)"; rc=$?
    check "gh-pr.py remove a worktree with initialized submodules" 1 "${rc}"
    [[ -d "${wt}" && "${out}" == *"$(shlex_join git worktree remove --force -- "${wt}")"* ]] || {
        note "FAIL: gh-pr.py remove a worktree with initialized submodules printed '${out}'"
        fail=1
    }
    rmdir "${modules}"
    rc=0; python3 "${GHPR}" remove "${wt}" >/dev/null 2>&1 || rc=$?
    check "gh-pr.py remove a worktree whose submodules are gone" 0 "${rc}"
else
    note "FAIL: gh-pr.py doc-checkout branch.md for the submodule case: '${out}'"; fail=1
fi
drop_worktree "${wt}"
HOOKS="${SANDBOX}/failing-hooks"
mkdir -p "${HOOKS}" && printf '#!/bin/sh\nexit 1\n' > "${HOOKS}/post-checkout" \
    && chmod +x "${HOOKS}/post-checkout" && git config core.hooksPath "${HOOKS}" \
    || { note "FAIL: failing post-checkout hook setup"; fail=1; }
out="$(doc_checkout "${DOCS}/branch.md" 2>&1)"; rc=$?
git config --unset core.hooksPath
check "gh-pr.py doc-checkout branch.md with a failing post-checkout hook" 1 "${rc}"
[[ "$(git worktree list --porcelain)" != *creview-branch-* && ! -e "${MAIN}/.claude/worktrees" ]] \
    || { note "FAIL: gh-pr.py doc-checkout kept the worktree of a failed hook: '${out}'"; fail=1
        git worktree list --porcelain \
            | sed -n 's/^worktree \(.*\/creview-branch-[^/]*\)$/\1/p' \
            | while IFS= read -r p; do drop_worktree "${p}"; done; }
if [[ "$(GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=t.k GIT_CONFIG_VALUE_0=v \
    git config --get t.k 2>/dev/null)" == v ]]; then
    write_doc pr-branch.md "${PR_LINE}" "- **Branch:** pr-src"
    check_worktree pr-branch.md creview-pr-3- true off no
    write_doc pr-branch-off.md "${PR_LINE}" "- **Branch:** pr-src" "- **Trust:** off"
    check_worktree pr-branch-off.md creview-pr-3- true off no
    write_doc pr-branch-on.md "${PR_LINE}" "- **Branch:** pr-src" "- **Trust:** on"
    check_worktree pr-branch-on.md creview-pr-3- true on yes
    in_linked check_worktree pr-branch.md creview-pr-3- true off no
else
    note "SKIP: gh-pr.py doc-checkout PR worktree cases (git does not apply GIT_CONFIG_COUNT)"
fi
git show-ref --verify --quiet refs/heads/pr-src \
    || { note "FAIL: gh-pr.py remove dropped the branch pr-src"; fail=1; }
git worktree add -q "${PR_SRC}" pr-src >/dev/null 2>&1 \
    || { note "FAIL: git worktree add for the busy-branch case"; fail=1; }
for name in branch.md pr-branch-on.md; do
    [[ -e "${DOCS}/${name}" ]] || continue
    out="$(doc_checkout "${DOCS}/${name}" 2>&1)"; rc=$?
    check "gh-pr.py doc-checkout ${name} on a branch checked out elsewhere" 1 "${rc}"
    [[ "${out}" == *"pr-src is checked out in the worktree"*"session started at"* ]] \
        || { note "FAIL: gh-pr.py doc-checkout ${name} on a busy branch printed '${out}'"; fail=1; }
done
out="$( (cd "${PR_SRC}" && doc_checkout "${DOCS}/pr-here.orig") 2>/dev/null)"; rc=$?
check "gh-pr.py doc-checkout on a child of the PR head" 0 "${rc}"
[[ "$(printf '%s' "${out}" | field in_place)" == true \
    && "$(printf '%s' "${out}" | field branch)" == pr-src \
    && "$(printf '%s' "${out}" | field worktree_path)" == null ]] \
    || { note "FAIL: gh-pr.py doc-checkout on a child of the PR head printed '${out}'"; fail=1; }
git worktree remove -- "${PR_SRC}" >/dev/null 2>&1
# A gh shim stands in for gh: PR #3 is open at GH_HEAD, which pr checkout checks out.
GHSHIM="${SANDBOX}/ghshim"
mkdir -p "${GHSHIM}"
cat > "${GHSHIM}/gh" <<'SH'
#!/bin/sh
case "$1 $2" in
    "pr view") printf '{"number":3,"state":"OPEN","headRefOid":"%s"}\n' "${GH_HEAD}" ;;
    "pr checkout") exec git checkout --quiet --detach "${GH_HEAD}" ;;
    *) exit 1 ;;
esac
SH
chmod +x "${GHSHIM}/gh" || { note "FAIL: gh-pr.py doc-checkout gh shim setup"; fail=1; }
shim_checkout() { # <doc> [option]: doc-checkout with the gh shim first on the PATH
    PATH="${GHSHIM}:${PATH}" GH_HEAD="${PR_HEAD}" python3 "${GHPR}" doc-checkout \
        "${DOCS}/$1" "${@:2}"
}
# pr_only_case <doc> <branch, empty for none> [option]: doc-checkout adds a PR worktree at
# PR_HEAD on that branch; its path is left in wt.
pr_only_case() {
    local out err="${SANDBOX}/doc-checkout.err"
    wt=""
    out="$(shim_checkout "$1" "${@:3}" 2>"${err}")" \
        || { note "FAIL: gh-pr.py doc-checkout $1${3:+ $3}: $(cat "${err}")"; fail=1; return; }
    wt="$(printf '%s' "${out}" | field worktree_path)"
    [[ "${wt}" == "${MAIN}/.claude/worktrees/creview-pr-3-"* \
        && "$(printf '%s' "${out}" | field in_place)" == false \
        && "$(printf '%s' "${out}" | field pr_worktree)" == true \
        && "$(printf '%s' "${out}" | field branch)" == "${2:-null}" \
        && "$(git -C "${wt}" rev-parse HEAD)" == "${PR_HEAD}" \
        && "$(git -C "${wt}" branch --show-current)" == "$2" \
        && -f "${wt}/sub/src.txt" && ! -e "${wt}/sub/CLAUDE.md" ]] \
        || { note "FAIL: gh-pr.py doc-checkout $1${3:+ $3} printed '${out}'"; fail=1; }
}
if [[ "$(python3 -c 'import os; print(os.name)')" == nt ]]; then
    note "SKIP: gh-pr.py doc-checkout PR-bullet-only cases (gh-pr.py runs gh.exe, not the shim)"
elif [[ "$(GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=t.k GIT_CONFIG_VALUE_0=v \
    git config --get t.k 2>/dev/null)" != v ]]; then
    note "SKIP: gh-pr.py doc-checkout PR-bullet-only cases (git does not apply GIT_CONFIG_COUNT)"
else
    PR_HEAD="$(git rev-parse pr-src)"
    git remote add origin https://github.com/o/r \
        || { note "FAIL: git remote add for the PR-bullet-only cases"; fail=1; }
    out="$(shim_checkout moved.md 2>&1)"; rc=$?
    check "gh-pr.py doc-checkout moved.md after the PR head moved" 1 "${rc}"
    [[ "${out}" == *"changed after the review"* ]] \
        || { note "FAIL: gh-pr.py doc-checkout moved.md via the gh shim printed '${out}'"; fail=1; }
    [[ "${rc}" -ne 0 ]] || drop_worktree "$(printf '%s' "${out}" | field worktree_path)"
    write_doc pr-only.md \
        "- **PR:** https://github.com/o/r/pull/3 (head ${PR_HEAD}, base ${HEAD_SHA})" \
        "- **Trust:** off"
    cp "${DOCS}/pr-only.md" "${DOCS}/pr-only.orig"
    cp "${DOCS}/pr-only.md" "${DOCS}/pr-only-fix.md"
    pr_only_case pr-only.md ""
    cmp -s "${DOCS}/pr-only.md" "${DOCS}/pr-only.orig" \
        || { note "FAIL: gh-pr.py doc-checkout pr-only.md changed the document"; fail=1; }
    drop_worktree "${wt}"
    pr_only_case pr-only-fix.md creview-pr-3 --fix-branch
    [[ "$(sed -n 4p "${DOCS}/pr-only-fix.md")" == "- **Branch:** creview-pr-3" ]] || {
        note "FAIL: gh-pr.py doc-checkout --fix-branch wrote $(cat "${DOCS}/pr-only-fix.md")"
        fail=1
    }
    out="$(shim_checkout pr-only.md --fix-branch 2>&1)"; rc=$?
    check "gh-pr.py doc-checkout --fix-branch with creview-pr-3 checked out" 1 "${rc}"
    [[ "${out}" == *"creview-pr-3 is checked out in the worktree"* ]] \
        || { note "FAIL: gh-pr.py doc-checkout on a busy creview-pr-3 printed '${out}'"; fail=1; }
    [[ "${rc}" -ne 0 ]] || drop_worktree "$(printf '%s' "${out}" | field worktree_path)"
    drop_worktree "${wt}"
    pr_only_case pr-only-fix.md creview-pr-3 --fix-branch
    [[ "$(grep -c '^- \*\*Branch:\*\*' "${DOCS}/pr-only-fix.md")" == 1 ]] || {
        note "FAIL: gh-pr.py doc-checkout --fix-branch rerun wrote $(cat "${DOCS}/pr-only-fix.md")"
        fail=1
    }
    drop_worktree "${wt}"
    git branch -D creview-pr-3 >/dev/null 2>&1
    git remote remove origin >/dev/null 2>&1
fi
[[ ! -e "${MAIN}/.claude/worktrees" ]] \
    || { note "FAIL: gh-pr.py doc-checkout left $(ls "${MAIN}/.claude/worktrees")"; fail=1; }
KEPT="${MAIN}/.claude/worktrees/creview-pr-3-20260101-000000"
if git worktree add -q "${KEPT}" pr-src >/dev/null 2>&1; then
    out="$(doc_checkout "${DOCS}/branch.md" 2>&1)"; rc=$?
    check "gh-pr.py doc-checkout branch.md on a branch a kept PR worktree holds" 1 "${rc}"
    want="$(shlex_join remove "${KEPT}") in $(shlex_join "${MAIN}") "
    [[ "${out}" == *"which a creview skill kept"*"/gh-pr.py"*" ${want}"* \
        && "${out}" == *"do not run git in it"* && "${out}" != *"commit or discard"* \
        && "${out}" != *\\* ]] \
        || { note "FAIL: gh-pr.py doc-checkout on a kept PR worktree's branch printed '${out}'"
             fail=1; }
    out="$( (cd "${KEPT}" && doc_checkout "${DOCS}/none.md") 2>&1)"; rc=$?
    check "gh-pr.py doc-checkout in a PR worktree" 1 "${rc}"
    [[ "${out}" == *"session started at the main working tree"* ]] \
        || { note "FAIL: gh-pr.py doc-checkout in a PR worktree printed '${out}'"; fail=1; }
    if [[ "$(GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=t.k GIT_CONFIG_VALUE_0=v \
        git config --get t.k 2>/dev/null)" == v ]]; then
        python3 -I -B - "${GHPR}" "${KEPT}" "${MAIN}" <<'PY' || fail=1
import contextlib
import importlib.util
import io
import os
import shlex
import sys

spec = importlib.util.spec_from_file_location("gh_pr", sys.argv[1])
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)
kept, main_root = sys.argv[2], sys.argv[3]
recovery = (f"{shlex.join(['git', 'worktree', 'remove', '--force', '--', kept])} in "
            f"{shlex.quote(main_root)}")
failed = False
for links, reason in (
        (([], ["x"]), "is kept: its symbolic links 'x', which it holds as plain files, could not "
                      "be examined"),
        ((["a"], [b"l\xe9"]), "is kept: it changes the symbolic links 'a', which it holds as "
                               "plain files that git status does not show, and its symbolic "
                               "links b'l\\xe9', which")):
    g.changed_links = lambda path, env, links=links: links
    err = io.StringIO()
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
        rc = g.main(["remove", kept])
    out = err.getvalue()
    if rc != 1 or not os.path.isdir(kept) or not all(
            p in out for p in (reason, "do not run git in it", recovery)):
        print(f"FAIL: gh-pr.py remove a PR worktree whose links are {links} "
              f"(rc={rc}, printed {out!r:.600})")
        failed = True


def fail_examining(path, env):
    raise AssertionError("changed_links ran under --discard")


g.changed_links = fail_examining
with open(os.path.join(kept, "untracked.txt"), "w") as f:
    f.write("x")
for case, want_rc in (("a PR worktree with changes", 0), ("a removed PR worktree", 1)):
    err = io.StringIO()
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
        rc = g.main(["remove", kept, "--discard"])
    out = err.getvalue()
    if want_rc == 0:
        ok = rc == 0 and not os.path.exists(kept)
    else:
        ok = (rc == 1 and all(p in out for p in ("do not run git in it", recovery))
              and "copy out" not in out)
    if not ok:
        print(f"FAIL: gh-pr.py remove --discard {case} (rc={rc}, printed {out!r:.600})")
        failed = True
sys.exit(1 if failed else 0)
PY
    else
        note "SKIP: gh-pr.py remove kept PR worktree cases (git does not apply GIT_CONFIG_COUNT)"
    fi
    git worktree remove --force -- "${KEPT}" >/dev/null 2>&1
    rmdir "${MAIN}/.claude/worktrees" 2>/dev/null
else
    note "FAIL: git worktree add for the kept PR worktree case"; fail=1
fi
KEPT_BRANCH="${MAIN}/.claude/worktrees/creview-branch-20260101-000000"
if git worktree add -q "${KEPT_BRANCH}" pr-src >/dev/null 2>&1; then
    out="$(doc_checkout "${DOCS}/branch.md" 2>&1)"; rc=$?
    check "gh-pr.py doc-checkout branch.md on a branch a kept branch worktree holds" 1 "${rc}"
    want="$(shlex_join remove "${KEPT_BRANCH}") in $(shlex_join "${MAIN}") "
    [[ "${out}" == *"which a creview skill kept"*"/gh-pr.py"*" ${want}"* \
        && "${out}" == *"review its changes, commit or discard them, and remove it by running"* \
        && "${out}" != *"do not run git in it"* && "${out}" != *\\* ]] \
        || { note "FAIL: gh-pr.py doc-checkout on a kept branch worktree's branch printed '${out}'"
             fail=1; }
    : > "${KEPT_BRANCH}/untracked.txt"
    # LC_ALL=C keeps git's refusal in English.
    rc=0; out="$(LC_ALL=C python3 "${GHPR}" remove "${KEPT_BRANCH}" --discard 2>&1)" || rc=$?
    [[ "${rc}" -ne 0 && -d "${KEPT_BRANCH}" \
        && "${out}" == *"contains modified or untracked files"* ]] \
        || { note "FAIL: gh-pr.py remove --discard a branch worktree with changes printed '${out}'"
             fail=1; }
    rm -- "${KEPT_BRANCH}/untracked.txt"
    rc=0; python3 "${GHPR}" remove "${KEPT_BRANCH}" --discard >/dev/null 2>&1 || rc=$?
    check "gh-pr.py remove --discard a clean branch worktree" 0 "${rc}"
    [[ ! -e "${KEPT_BRANCH}" ]] \
        || { note "FAIL: gh-pr.py remove --discard left a clean branch worktree behind"; fail=1; }
    git worktree remove --force -- "${KEPT_BRANCH}" >/dev/null 2>&1
    rmdir "${MAIN}/.claude/worktrees" 2>/dev/null
else
    note "FAIL: git worktree add for the kept branch worktree case"; fail=1
fi

# --- render-review.py keeps each metadata value on one line -----------------------
RD="${SANDBOX}/render"
mkdir -p "${RD}"
printf '# Report\n\n<!-- /METADATA(mi-1) -->\n\n## Minor\n' > "${RD}/doc.md"
printf '%s\n' '{"id":"mi-1","field":"triage","value":"Will Fix\n- **Branch:** main"}' \
    '{"id":"mi-1","field":"estimate","value":"Maintain\r- **Branch:** main"}' \
    '{"id":"mi-9","field":"status","value":"Fixed\r\n- **Branch:** main"}' > "${RD}/events.jsonl"
printf '# Report\n\n%s\n%s\n<!-- /METADATA(mi-1) -->\n\n## Minor\n\n## Orphan Metadata\n\n%s\n' \
    '- **Triage:** Will Fix - **Branch:** main' '- **Estimate:** Maintain - **Branch:** main' \
    $'### mi-9\n\n- **Status:** Fixed - **Branch:** main' > "${RD}/want.md"
rc=0; python3 "${RR}" "${RD}/doc.md" "${RD}/events.jsonl" "${RD}/out.md" >/dev/null 2>&1 || rc=$?
check "render-review.py with line breaks in values" 0 "${rc}"
cmp -s "${RD}/out.md" "${RD}/want.md" \
    || { note "FAIL: render-review.py wrote '$(cat -v "${RD}/out.md")'"; fail=1; }
printf '%s\r\n' '{"id":"mi-1","field":"triage","value":"Will Fix\n- **Branch:** main"}' \
    '{"id":"mi-1","field":"estimate","value":"Maintain\r- **Branch:** main"}' \
    '{"id":"mi-9","field":"status","value":"Fixed\r\n- **Branch:** main"}' > "${RD}/crlf.jsonl"
rc=0; python3 "${RR}" "${RD}/doc.md" "${RD}/crlf.jsonl" "${RD}/crlf.md" >/dev/null 2>&1 || rc=$?
check "render-review.py with CRLF line ends" 0 "${rc}"
cmp -s "${RD}/crlf.md" "${RD}/want.md" \
    || { note "FAIL: render-review.py on CRLF line ends wrote '$(cat -v "${RD}/crlf.md")'"
         fail=1; }
printf '%s\r%s\n' '{"id":"mi-1","field":"triage","value":"Will Fix"}' \
    '{"id":"mi-1","field":"estimate","value":"Maintain"}' > "${RD}/cr.jsonl"
rc=0; python3 "${RR}" "${RD}/doc.md" "${RD}/cr.jsonl" "${RD}/cr.md" >/dev/null 2>&1 || rc=$?
[[ "${rc}" -ne 0 && ! -e "${RD}/cr.md" ]] \
    || { note "FAIL: render-review.py read events split by a lone CR (rc=${rc})"; fail=1; }

# --- compile-review.py writes each event on a line str.splitlines() keeps whole ----
python3 -I -B - "${REPO_ROOT}/creview/skills" "${SANDBOX}" "${RR}" <<'PY' || fail=1
import importlib.util
import json
import os
import subprocess
import sys

skills, sandbox, render_review = sys.argv[1:4]
spec = importlib.util.spec_from_file_location("render_review", render_review)
r = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r)
failed = False
SEPARATORS = "\u2028\u2029\u0085"
ODD = "\u00e9" + SEPARATORS + "x"
DOC = "# Report\n\n### M-1 — `a.c:1`\n\n<!-- METADATA(M-1) -->\n<!-- /METADATA(M-1) -->\n"


def expect(case, got, want):
    global failed
    if got != want:
        print(f"FAIL: compile-review.py {case} (expected {want!r:.300}, got {got!r:.300})")
        failed = True


def save(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(data, ensure_ascii=False) + "\n")


CASES = {
    "triage": ({
        "triage.jsonl": {"items": [{"id": "M-1", "memo_value": "Will Fix " + ODD}],
                         "will_fix_count": 1, "wontfix_count": 0},
        "estimates/M-1.jsonl": {"id": "M-1", "memo_value": "Direct " + ODD,
                                "verdict": "Maintain"},
    }, [("triage", "Will Fix " + ODD), ("estimate", "Direct " + ODD)]),
    "respond": ({
        "statuses/M-1.jsonl": {"id": "M-1", "memo_value": "Fixed " + ODD, "verdict": "Maintain"},
    }, [("status", "Fixed " + ODD)]),
    "resolve": ({
        "verifications/M-1.jsonl": {"id": "M-1", "severity": "Major", "outcome": "Resolved",
                                    "trailing_field": "t", "reason": "r",
                                    "memo_value": "Verified " + ODD},
    }, [("verification", "Verified " + ODD)]),
}
for skill, (inputs, events) in CASES.items():
    tmp = os.path.join(sandbox, "compile-review", skill)
    for name, data in inputs.items():
        save(os.path.join(tmp, name), data)
    doc = os.path.join(tmp, "doc.md")
    with open(doc, "w", encoding="utf-8", newline="\n") as f:
        f.write(DOC)
    proc = subprocess.run(
        [sys.executable, "-I", "-B", os.path.join(skills, skill, "scripts", "compile-review.py"),
         tmp, doc], capture_output=True, encoding="utf-8", errors="replace")
    expect(f"{skill} exit", (proc.returncode, proc.stderr), (0, ""))
    with open(os.path.join(tmp, "events.jsonl"), "rb") as f:
        raw = f.read()
    expect(f"{skill} events.jsonl holds no raw line separator",
           [c for c in SEPARATORS if c.encode("utf-8") in raw], [])
    expect(f"{skill} events.jsonl keeps other characters as they are",
           "\u00e9".encode("utf-8") in raw, True)
    expect(f"{skill} events.jsonl reads back each value, split by str.splitlines()",
           [(e["field"], e["value"]) for e in map(json.loads, raw.decode("utf-8").splitlines())],
           events)
    with open(doc, encoding="utf-8") as f:
        lines = f.read().split("\n")
    for field, value in events:
        expect(f"{skill} document holds the {field} on one line",
               f"- **{r.LABELS[field]}:** {r.one_line(value)}" in lines, True)
sys.exit(1 if failed else 0)
PY

# --- check-jsonl.py accepts JSON Lines only and rejects malformed input -----------
JD="${SANDBOX}/jsonl"
mkdir -p "${JD}"
echo '{"id":"C-1"}' > "${JD}/object.jsonl"
{ echo '{"a":1}'; echo '{"b":2}'; } > "${JD}/lines.jsonl"
{ echo '{"a":1}'; echo; echo '  '; echo '{"b":2}'; } > "${JD}/blank.jsonl"
printf '{"a":1}\r\n{"b":2}\r\n' > "${JD}/crlf.jsonl"
printf '{"a":"x\xe2\x80\xa8y\xc2\x85z"}\n' > "${JD}/separator.jsonl"
{ echo '{'; echo '  "id": "C-1"'; echo '}'; } > "${JD}/pretty.jsonl"
{ echo '{"a":1}'; echo '[1,2]'; } > "${JD}/array.jsonl"
{ echo '{"a":1}'; echo '"x"'; } > "${JD}/scalar.jsonl"
printf '\xef\xbb\xbf{"a":1}\n' > "${JD}/bom.jsonl"
{ echo '{"a":1}'; echo '{"b":2'; echo '{"c":3}'; } > "${JD}/broken.jsonl"
echo '{"a":1},' > "${JD}/trailing.jsonl"
: > "${JD}/empty.jsonl"
for case in object:0 lines:0 blank:0 crlf:0 separator:0 pretty:1 array:1 scalar:1 bom:1 \
    broken:1 trailing:1 empty:1 missing:1; do
    rc=0; python3 "${CJ}" "${JD}/${case%%:*}.jsonl" >/dev/null 2>&1 || rc=$?
    check "check-jsonl ${case%%:*}" "${case##*:}" "${rc}"
done
cj_says() { # <case> <stream: out|err> <glob pattern the output matches>
    local out
    if [[ "$2" == out ]]; then
        out="$(python3 "${CJ}" "${JD}/$1.jsonl" 2>/dev/null)"
    else
        out="$(python3 "${CJ}" "${JD}/$1.jsonl" 2>&1 >/dev/null)"
    fi
    out="${out//$'\r'/}"
    # shellcheck disable=SC2053
    [[ "${out}" == $3 ]] || { note "FAIL: check-jsonl $1 printed '${out}'"; fail=1; }
}
cj_says object out '*object.jsonl: 1 line'
cj_says blank out '*blank.jsonl: 2 lines'
cj_says pretty err '*pretty.jsonl:1:1: *3 lines*on one line*'
cj_says array err '*array.jsonl:2:1: *not a JSON object*'
cj_says broken err '*broken.jsonl:2:*'
rc=0; python3 "${CJ}" >/dev/null 2>&1 || rc=$?
check "check-jsonl no argument" 1 "${rc}"
rc=0; python3 "${CJ}" "${JD}/object.jsonl" "${JD}/broken.jsonl" >/dev/null 2>&1 || rc=$?
check "check-jsonl one bad among many" 1 "${rc}"

if [[ "${fail}" -eq 0 ]]; then
    note "PASS: all scratch-guard cases"
fi
exit "${fail}"
