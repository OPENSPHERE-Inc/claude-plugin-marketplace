#!/usr/bin/env python3
"""gh-review.py — read and post the GitHub reviews of the cgh skills.

Usage:
    python3 gh-review.py own <pr_url> <tmp_dir>
    python3 gh-review.py ids <pr_url> <tmp_dir>
    python3 gh-review.py collect <pr_url> <tmp_dir> --kind review|gate
    python3 gh-review.py prior <pr_url> <tmp_dir> --kind review|gate --document <path>
        [--trust]
    python3 gh-review.py since <pr_url>
    python3 gh-review.py merge <pr_url> <first> <second> <output>
    python3 gh-review.py draft <pr_url> <tmp_dir> <document> --kind review|gate --lang en|ja
        [--prior-doc <path>] [--blocking <path>] [--force-comment] [--since <commit>]
    python3 gh-review.py history <pr_url> <tmp_dir>
    python3 gh-review.py divergence <pr_url> <tmp_dir>
    python3 gh-review.py redesign <pr_url> <tmp_dir> (--spec <path> | --undo <id>)
    python3 gh-review.py wording <pr_url> <json_path>
    python3 gh-review.py comments <pr_url> <tmp_dir>
    python3 gh-review.py raised <pr_url> <tmp_dir> [--discussion]
    python3 gh-review.py discussions <pr_url> <tmp_dir>
    python3 gh-review.py participants <pr_url>
    python3 gh-review.py fixes <pr_url> <tmp_dir> <document>
    python3 gh-review.py pushed <pr_url> <fix_commits_json>
    python3 gh-review.py replies <pr_url> <tmp_dir> <document> --lang en|ja
    python3 gh-review.py preview <pr_url> <json_path>
    python3 gh-review.py post <pr_url> <json_path> [--commits <fix_commits_json>]

What each subcommand does; the docstring of its cmd_ function gives the files it reads and writes:

    own           lists the user's own comments, for the extraction of the finding IDs they use
    ids           checks what was extracted and records the IDs in <tmp_dir>/finding-ids.jsonl
    collect       lists the user's comments that may hold findings, for a judgment of each
    prior         turns that judgment into the earlier findings and a document to verify them by
    since         finds the commit of the user's latest gate review
    merge         makes one review document of two
    draft         makes the draft of a review from a review document
    history       gathers the findings of all gate runs and the changes between the runs
    divergence    finds in them the findings that the fixes for earlier ones keep causing
    redesign      puts one redesign finding in a gate draft in place of others, or takes it out
    wording       merges the wording written for people into a draft or a replies file
    comments      writes the pull request's comments
    raised        lists the comments already on the pull request, by place
    discussions   checks the list of discussions made from raised --discussion
    participants  prints the user, the author, and the assignees
    fixes         lists the local commits past the head a review document names
    pushed        says whether the pull request contains those commits
    replies       makes the replies that give the results of a verification
    preview       writes what post would send
    post          sends what the last preview showed, and nothing else

Every subcommand prints a JSON object, or exits 1 with an error message on stderr. Each refuses a
pull request whose repository on its host is not a remote of this clone, before it calls gh.

The pull request's title, description, and comments, whoever wrote them, go through
without_comments, a best-effort removal of HTML comments, before this script hands them on. What a
comment means, finding IDs included, is judged by whoever reads the files this script writes, from
the text the removal leaves, called visible text here. Text it posts goes out as written, and code,
such as the patches of history, is handed on as it is.

Every .jsonl file is JSON Lines in one of two layouts. A single-object file is one line that holds
the whole object. A record file holds one record a line, so that it can be read in parts by line
ranges: first the metadata line, {"type": "meta", ...}, with the fields outside its lists, and then
{"type": <record type>, ...} for each entry of its lists.

An error over files a sub-agent wrote names each one that is missing or malformed, and a malformed
one is removed, so that the sub-agent can be run again to write it.
"""

import argparse
import datetime
import glob
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from collections import Counter, namedtuple

# A remote URL names its host and ends with the owner and repository, in URL form
# (https://host/o/r.git, ssh://git@host:22/o/r) or scp form (git@host:o/r.git).
# A local path has no host, and a file:// URL is left out by its scheme.
REMOTE_URL_RE = re.compile(
    r"(?:(?P<scheme>[A-Za-z][A-Za-z0-9+.-]*)://(?:[^@/]*@)?(?P<host>[^/@:]+)(?::[0-9]*)?/"
    r"|(?:[^@/:]+@)?(?P<scp_host>[^/@:]{2,}):(?!//))"
    r"(?:.*/)?(?P<owner>[^/]+)/(?P<repo>[^/]+?)(?:\.git)?/*"
)
SSH_SCHEMES = {"ssh", "git+ssh", "ssh+git"}
PR_URL_RE = re.compile(
    r"https://([A-Za-z0-9.-]+(?::[0-9]+)?)/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)"
    r"/pull/([0-9]+)(?:[/?#].*)?"
)
PR_BULLET_RE = re.compile(r"- \*\*PR:\*\* (\S+) \(head ([0-9a-f]+), base ([0-9a-f]+)\)")
BRANCH_BULLET_RE = re.compile(r"- \*\*Branch:\*\* ([\w./+@-]+)")
TRUST_BULLET_RE = re.compile(r"- \*\*Trust:\*\* (on|off)")
SECTION_RE = re.compile(r"## (Critical|Major|Minor|Info)\s*")
COUNT_LINE_RE = re.compile(r"(- \*\*(Critical|Major|Minor|Info):\*\*\s*)[0-9]+(.*)")
BRANCH_NAME_RE = re.compile(r"\w[\w./+@-]*")
COMMIT_RE = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")
FINDING_ID = r"(?:C|M|mi|I)-[0-9]+"
FINDING_ID_RE = re.compile(FINDING_ID)
HEADING_RE = re.compile(rf"### ({FINDING_ID})\s+[—-]\s+`?([^`]*?)`?(?:\s+\[(.*)\])?\s*")
FINDING_HEADING_RE = re.compile(rf"###\s+{FINDING_ID}")
METADATA_OPEN_RE = re.compile(rf"<!-- METADATA\(({FINDING_ID})\) -->")
METADATA_RE = re.compile(r"- \*\*(Triage|Estimate|Status|Verification):\*\* (.*)")
ADR_SEGMENT_RE = re.compile(r"( — ADR: )(\S+)\Z")
ADR_NAME_RE = re.compile(r"[^/\\:]+-adr-[^/\\:]+\.md")
ADR_OWNER_RE = re.compile(rf"(.+)-adr-({FINDING_ID})\.md")
LABEL_LINE_RE = re.compile(r"\*\*[^*]+[:：]\*\*\s*")
PLAN_ITEM_RE = re.compile(r"(?:^|\s)\([0-9]+\)\s+")
LOCATION_RE = re.compile(r"(.+?):([0-9]+)(?:[-–,].*)?")
HUNK_RE = re.compile(r"@@ -[0-9]+(?:,[0-9]+)? \+([0-9]+)(?:,[0-9]+)? @@")
# What starts a Markdown block at the beginning of a paragraph of a review document.
BLOCK_START_RE = re.compile(r"#{1,6}(?:\s|$)|[-+*](?:\s|$)|>|`{3}|~{3}|<[A-Za-z/!?]")
# A fixed approximation, not GitHub's rendering. A comment is <!--> or <!---> alone, one that starts
# a line, which crosses blank lines and, never closed, runs to the end, or one opened mid-line and
# closed before a blank line. A code span closes before a blank line or a list item. The scan goes
# from the left, so of code and a comment, the one that starts first wins.
# PIECE_RE matches code or a comment whole, or only what opens a code span or a mid-line comment.
PIECE_RE = re.compile(
    r"(?P<fenced>^ {0,3}(?P<fence>`{3,}(?=[^`\n]*$)|~{3,}).*?"
    r"(?:^ {0,3}(?P=fence)[`~]*[ \t]*\r?$|\Z))"
    r"|(?<![`\\])(?P<span>`+)"
    r"|^ {0,3}<!--(?:-?>|.*?-->|.*\Z)"
    r"|<!---?>"
    r"|(?P<open><!--)",
    re.S | re.M,
)
BACKTICKS_RE = re.compile(r"`+")
SPAN_STOP_RE = re.compile(r"\n[ \t]*\r?\n|\n {0,3}[-+*][ \t]")
BLANK_LINE_RE = re.compile(r"\n[ \t]*\r?\n")
COMMENT_CLOSE_RE = re.compile(r"-->")
# The most characters one removal reads, summed over its passes: whoever writes the text decides how
# many passes it takes.
MAX_REMOVAL_CHARS = 20 * 65536
PRIOR_VERIFIED = "✅ Verified — Verified at an earlier commit"
POSTED_STATES = ("open", "declined", "verified", "withdrawn")
# The states of a prior record of a draft; an undecided one was judged withdrawn, was not found
# resolved, and waits for the user's decision.
PRIOR_STATES = ("verified", "open", "undecided", "waived")
SKIP_REASONS = ("other_kind", "no_problem")
DISCUSSION_FIELDS = ("raised_by", "location", "problem", "answers", "conclusion", "reason",
                     "reason_by", "tracked", "tracked_by", "tracked_role")
CONCLUSIONS = ("agreed", "promised", "declined", "none")
# A reference to an issue or a pull request, as #123, owner/repo#123, or a URL.
TRACKED_RE = re.compile(r"#[0-9]|https?://")
COMMENT_LANG_RE = re.compile(r"[a-z]{2,3}(?:-[A-Za-z0-9]+)*")
FINDING_WORDING = ("summary", "text", "note", "post_text", "post_summary", "post_categories",
                   "post_note")
OVERVIEW_WORDING = ("overview", "post_overview")
REPLY_WORDING = ("body", "post_body")
SEVERITIES = {"C": "Critical", "M": "Major", "mi": "Minor", "I": "Info"}
SERIOUS = ("Critical", "Major")
VERDICTS = ("PASS", "BLOCK")
ATTENTION = "⚠️"
SCRATCH_EXCLUDES = [":(top,exclude).claude/tmp", ":(top,exclude).claude/worktrees"]
REPLY_KINDS = ("thread", "review", "issue_comment", "issue")
# The fragment of a pull request URL that opens a comment of each target kind.
ANCHORS = {"thread": "discussion_r", "review": "pullrequestreview-",
           "issue_comment": "issuecomment-"}
SHORT_SHA = 10
PAGE_SIZE = 100
MAX_PAGES = 100
BODY_LIMIT = 65000
CONTEXT_LIMIT = 1000
QUOTE_LIMIT = 200
OPENING_LIMIT = 300
BATCH_CHARS = 40000
# The most files GitHub's compare API returns.
COMPARE_FILES = 300
PATCH_LIMIT = 12000
CHANGES_LIMIT = 200000
BLOB_BATCH = 20
HEAD_FILES_LIMIT = 100
HEAD_FILE_CHARS = 200000
HEAD_TOTAL_CHARS = 2000000
# How the text of a finding that asks to settle a discussion starts.
DISCUSSION_PREFIX = "Unsettled discussion:"
# The lists of each record file, in line order, each with the type of its records.
OWN_BATCH = (("comments", "comment"), ("others", "other"), ("own_outside", "own_outside"))
POSTED_BATCH = (("items", "item"), ("thread_roots", "thread_root"), ("replies", "reply"),
                ("conversation", "conversation"))
RAISED_BATCH = (("comments", "comment"),)
CONVERSATION = (("conversation", "conversation"),)
COMMENTS = (("review_comments", "review_comment"), ("reviews", "review"),
            ("issue_comments", "issue_comment"))
FIX_COMMITS = (("commits", "commit"),)
DRAFT = (("findings", "finding"), ("prior", "prior"), ("waived", "waived"))
REPLIES = (("replies", "reply"),)
HISTORY = (("runs", "run"), ("findings", "finding"), ("replies", "reply"), ("checks", "check"))
CHANGES = (("pairs", "pair"), ("files", "file"))
HEAD_FILES = (("files", "head_file"),)
DIVERGENCES = (("divergences", "divergence"),)
# The fields of a draft or a replies file that record what was done with it, not what goes out.
PROGRESS = ("review_id", "previewed")
LINE_SEPARATORS = {"\u2028": "\\u2028", "\u2029": "\\u2029", "\u0085": "\\u0085"}
# GraphQL error types that refuse the caller rather than what the call asked for.
CALLER_ERRORS = {"RATE_LIMITED", "FORBIDDEN", "INSUFFICIENT_SCOPES"}
MERGEABLE_TRIES = 5
MERGEABLE_WAIT = 3
# post_review checks the base before adding the threads, so submitted_at trails that check.
BASE_CHANGE_MARGIN = datetime.timedelta(minutes=10)
TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
PR_QUERY = """
query($owner: String!, $name: String!, $number: Int!) {
  viewer { login }
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      id number state title body headRefOid headRefName baseRefOid mergeable
      author { __typename login }
      assignees(first: 100) { nodes { login } }
      headRepository { nameWithOwner }
    }
  }
}
"""
ADD_REVIEW = """
mutation($input: AddPullRequestReviewInput!) {
  addPullRequestReview(input: $input) { pullRequestReview { id } }
}
"""
ADD_THREAD = """
mutation($input: AddPullRequestReviewThreadInput!) {
  addPullRequestReviewThread(input: $input) { thread { id } }
}
"""
ADD_REPLY = """
mutation($input: AddPullRequestReviewThreadReplyInput!) {
  addPullRequestReviewThreadReply(input: $input) { comment { id } }
}
"""
SUBMIT_REVIEW = """
mutation($input: SubmitPullRequestReviewInput!) {
  submitPullRequestReview(input: $input) { pullRequestReview { url } }
}
"""
REVIEW_STATE = """
query($id: ID!) {
  node(id: $id) { ... on PullRequestReview { state url body comments { totalCount } } }
}
"""
SUBMITTED_STATES = {"COMMENT": "COMMENTED", "REQUEST_CHANGES": "CHANGES_REQUESTED"}
REVIEW_THREADS = """
query($owner: String!, $name: String!, $number: Int!, $cursor: String) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      reviewThreads(first: 100, after: $cursor) {
        nodes { id isResolved comments(first: 100) { nodes { databaseId } } }
        pageInfo { hasNextPage endCursor }
      }
    }
  }
}
"""
BASE_CHANGES = """
query($owner: String!, $name: String!, $number: Int!) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      timelineItems(first: 100, itemTypes: [BASE_REF_CHANGED_EVENT, BASE_REF_FORCE_PUSHED_EVENT,
                                            BASE_REF_DELETED_EVENT,
                                            AUTOMATIC_BASE_CHANGE_SUCCEEDED_EVENT]) {
        nodes {
          ... on BaseRefChangedEvent { createdAt }
          ... on BaseRefForcePushedEvent { createdAt }
          ... on BaseRefDeletedEvent { createdAt }
          ... on AutomaticBaseChangeSucceededEvent { createdAt }
        }
        pageInfo { hasNextPage }
      }
    }
  }
}
"""
BLOBS = """
query($owner: String!, $name: String!) {
  repository(owner: $owner, name: $name) { %s }
}
fragment content on GitObject { ... on Blob { text isBinary isTruncated } }
"""
DELETE_REVIEW = """
mutation($input: DeletePullRequestReviewInput!) {
  deletePullRequestReview(input: $input) { clientMutationId }
}
"""
LABELS = {
    "en": {
        "recommendation": "Recommendation",
        "findings": "Findings",
        "blocking": "blocking",
        "non_blocking": "non-blocking",
        "out_of_diff": "Findings outside the diff",
        "gate": "Merge gate",
        "conflict": "The pull request has merge conflicts.",
        "since": ("This run reviewed the code only for the changes since {sha}, which an earlier"
                  " run reviewed; the title, description, CI results, and conversation were"
                  " checked against the whole diff."),
        "prior": "Earlier findings",
        "resolved": "resolved",
        "unresolved": "not resolved",
        "not_verified": "not verified",
        "waived": "waived by the reviewer",
        "thread_link": "thread",
        "comment_link": "comment",
        "confirmed": "Confirmed at {sha}.",
        "not_resolved": "Not resolved at {sha}.",
        "event": "Event",
        "own_pr": "GitHub refuses Request Changes on your own pull request: sent as Comment.",
        "body": "Review body",
        "inline": "Inline comments",
        "file": "File-level comments",
        "excluded": "Not posted",
        "replies": "Replies",
        "not_triaged": "not triaged",
        "comment_lang": "Comments go out in",
        "waived_earlier": "Waived in an earlier run, code not checked",
        "withdrawal_unconfirmed": "withdrawal not confirmed",
        "waived_result": "Waived by the reviewer at {sha}.",
        "undecided": "Judged withdrawn but not resolved: your decision",
        "withdrawal_basis": "Basis of the withdrawal",
        "check_note": "What the check found",
        "undecided_gate": ("Unless you waive such a finding or say it is not withdrawn, the review"
                           " body shows it as \"withdrawal not confirmed\", its thread gets no"
                           " reply, it counts toward the verdict like an open finding, and the next"
                           " run asks again."),
        "undecided_reply": ("Undecided: unless you waive it or say it is not withdrawn, it gets no"
                            " reply and stays as it is, and the next run asks again. The reply if"
                            " it is not withdrawn:"),
        "redesign": "Redesign",
        "covered_by": "covered by the redesign finding {id}",
    },
    "ja": {
        "recommendation": "推奨",
        "findings": "指摘",
        "blocking": "ブロッキング",
        "non_blocking": "非ブロッキング",
        "out_of_diff": "差分外の指摘",
        "gate": "マージゲート",
        "conflict": "プルリクエストにマージコンフリクトがあります。",
        "since": ("この回のコードのレビューは、以前のゲート実行がレビューした {sha} 以降の変更のみを"
                  "対象とし、タイトル、説明、CI の結果、会話は差分全体に照らして確認しました。"),
        "prior": "前回までの指摘",
        "resolved": "解決済み",
        "unresolved": "未解決",
        "not_verified": "未確認",
        "waived": "レビュアー判断により取り下げ",
        "thread_link": "スレッド",
        "comment_link": "コメント",
        "confirmed": "{sha} で対応を確認しました。",
        "not_resolved": "{sha} では未解決です。",
        "event": "イベント",
        "own_pr": "自分の PR には Request Changes を送れないため、Comment として送ります。",
        "body": "レビュー本文",
        "inline": "インラインコメント",
        "file": "ファイルレベルコメント",
        "excluded": "投稿しない指摘",
        "replies": "返信",
        "not_triaged": "未トリアージ",
        "comment_lang": "投稿する言語",
        "waived_earlier": "以前の実行で取り下げ済みの指摘（コードは未確認）",
        "withdrawal_unconfirmed": "取り下げ未確定",
        "waived_result": "{sha} の時点で、レビュアー判断により取り下げました。",
        "undecided": "取り下げと判定されたが未解決の指摘（要判断）",
        "withdrawal_basis": "取り下げと判定した根拠",
        "check_note": "検証の結果",
        "undecided_gate": ("取り下げるか、取り下げていないかを決めない指摘は、レビュー本文に"
                           "「取り下げ未確定」と示します。スレッドには返信せず、未解決の指摘と同じく"
                           "判定に数え、次回の実行で再び確認します。"),
        "undecided_reply": ("未決定: 取り下げるか、取り下げていないかを決めない限り、返信せずそのまま"
                            "残し、次回の実行で再び確認します。取り下げていない場合の返信:"),
        "redesign": "再設計",
        "covered_by": "再設計の指摘 {id} に統合",
    },
}
# The results with 💬 of a run that did not find the finding open.
NOT_FOUND_OPEN = tuple(labels[name] for labels in LABELS.values()
                       for name in ("not_verified", "withdrawal_unconfirmed"))
BLOCKING_WORDS = {labels[name]: name == "blocking" for labels in LABELS.values()
                  for name in ("blocking", "non_blocking")}
# The verdict heading review_body writes at the start of a gate review's body.
GATE_HEADINGS = tuple(f"## {labels['gate']}:" for labels in LABELS.values())
# The headings review_body writes over the result lines and over the finding blocks.
RESULTS_HEADINGS = tuple(f"### {labels['prior']}" for labels in LABELS.values())
RAISED_HEADINGS = tuple(f"### {labels['out_of_diff']}" for labels in LABELS.values())
# What finding_block and the result lines of review_body write at the start of a line. It matches
# every line RAISED_MARK_RE or RESULT_MARK_RE does, so that no mark that would be read goes out.
BLOCKING_MARK_RE = re.compile(
    rf"^(?:\*\*(?:{'|'.join(SEVERITIES.values())}) |- [✅💬➖] \*\*)({FINDING_ID})\*\* · "
    rf"({'|'.join(map(re.escape, BLOCKING_WORDS))})(?=[\s:]|\Z)",
    re.M,
)
# The whole start of a finding heading with a mark, up to its end, its categories, or its place.
RAISED_MARK_RE = re.compile(
    rf"\*\*(?:{'|'.join(SEVERITIES.values())}) ({FINDING_ID})\*\* · "
    rf"({'|'.join(map(re.escape, BLOCKING_WORDS))})(?=\s*\Z| [\[`])")
RESULT_MARK_RE = re.compile(
    rf"- [✅💬➖] \*\*({FINDING_ID})\*\* · ({'|'.join(map(re.escape, BLOCKING_WORDS))}):")
# The emoji and heading that open a result in a verification reply, such as ✅ **Major M-1**.
RESULT_HEADING_RE = re.compile(
    rf"[✅💬➖]\ufe0f? \*\*(?:(?:{'|'.join(SEVERITIES.values())}) )?{FINDING_ID}\*\*")
# A result heading that starts a line, after any indent or list marker.
RESULT_LINE_RE = re.compile(
    rf"^[ \t]*(?:[-+*][ \t]+|[0-9]+[.)][ \t]+)?({RESULT_HEADING_RE.pattern})", re.M)

PullRequest = namedtuple("PullRequest", "host repo owner name number url")


class Error(Exception):
    stdout = ""


class Rejected(Error):
    """GitHub refused what a GraphQL call asked for, so the call changed nothing."""


def executable(name):
    # Windows looks a bare program name up in the working directory before PATH.
    if os.name == "nt" and not name.lower().endswith(".exe"):
        name += ".exe"
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        entry = entry.strip('"')
        path = os.path.join(entry, name)
        if os.path.isabs(entry) and os.path.isfile(path) and os.access(path, os.X_OK):
            return path
    return None


def run(cmd, input=None):
    program = executable(cmd[0])
    if program is None:
        raise Error(f"{cmd[0]} not found on PATH")
    proc = subprocess.run([program, *cmd[1:]], input=input, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        error = Error(proc.stderr.strip() or f"{' '.join(cmd[:2])} exited with {proc.returncode}")
        error.stdout = proc.stdout
        raise error
    return proc.stdout


def parse_pr_url(url):
    m = PR_URL_RE.fullmatch(url)
    if not m:
        raise Error(f"not a pull request URL: {url}")
    host, owner, name, number = m.group(1).lower(), m.group(2), m.group(3), int(m.group(4))
    return PullRequest(host, f"{owner}/{name}", owner, name, number,
                       f"https://{host}/{owner}/{name}/pull/{number}")


def normalize_host(host):
    # gh treats every *.github.com host, such as ssh.github.com, as github.com.
    host = host.lower()
    return "github.com" if host.endswith(".github.com") else host


def remote_repos():
    try:
        names = run(["git", "remote"]).splitlines()
    except Error:
        return set()
    repos = set()
    for name in names:
        try:
            url = run(["git", "remote", "get-url", "--", name]).strip()
        except Error:
            continue
        m = REMOTE_URL_RE.fullmatch(url)
        scheme = (m.group("scheme") or "").lower() if m else ""
        if not m or scheme == "file":
            continue
        ssh = scheme in SSH_SCHEMES or m.group("scp_host") is not None
        host = (m.group("host") or m.group("scp_host")).lower()
        repos.add((host, m.group("owner").lower(), m.group("repo").lower(), ssh))
    return repos


def ssh_hostname(alias):
    if alias.startswith("-"):
        return alias
    try:
        config = run(["ssh", "-G", alias])
    except Error:
        return alias
    for line in config.splitlines():
        key, _, value = line.partition(" ")
        if key == "hostname" and value.strip():
            return value.strip()
    return alias


def is_remote(host, owner, name):
    want = normalize_host(host.partition(":")[0])
    for r_host, r_owner, r_name, ssh in remote_repos():
        if (r_owner, r_name) != (owner.lower(), name.lower()):
            continue
        if normalize_host(r_host) == want:
            return True
        if ssh and normalize_host(ssh_hostname(r_host)) == want:
            return True
    return False


def checked_pr(url):
    pr = parse_pr_url(url)
    if not is_remote(pr.host, pr.owner, pr.name):
        raise Error(f"{pr.repo} on {pr.host} is not a remote of this repository")
    return pr


def rejection(error):
    """The Rejected of a failed gh api graphql, which prints GitHub's answer on stdout. An error
    with no type may not be a refusal: GitHub also answers so when its own execution fails.
    """
    try:
        types = {entry["type"] for entry in json.loads(error.stdout)["errors"]}
    except (ValueError, KeyError, TypeError):
        return None
    return Rejected(str(error)) if types and not types & CALLER_ERRORS else None


def graphql(pr, query, **variables):
    body = json.dumps({"query": query, "variables": variables})
    try:
        answer = run(["gh", "api", "graphql", "--hostname", pr.host, "--input", "-"], input=body)
    except Error as e:
        raise rejection(e) or e
    return json.loads(answer)["data"]


def rest_get(pr, path):
    return json.loads(run(["gh", "api", "--hostname", pr.host, path]))


def rest_pages(pr, path):
    items = []
    for page in range(1, MAX_PAGES + 1):
        batch = rest_get(pr, f"{path}?per_page={PAGE_SIZE}&page={page}")
        items.extend(batch)
        if len(batch) < PAGE_SIZE:
            break
    return items


def view_pr(pr, require_open=True):
    data = graphql(pr, PR_QUERY, owner=pr.owner, name=pr.name, number=pr.number)
    view = (data.get("repository") or {}).get("pullRequest")
    if not view or view.get("number") != pr.number:
        raise Error(f"gh did not return PR #{pr.number}")
    if require_open and view.get("state") != "OPEN":
        raise Error(f"PR #{pr.number} is not open")
    view["viewer"] = data["viewer"]["login"]
    return view


def participants(pr, view):
    author = view.get("author") or {}
    if author.get("__typename") == "Bot":
        # GraphQL spells a bot author's login unlike REST, which the comments' authors come from.
        author = rest_get(pr, f"repos/{pr.repo}/pulls/{pr.number}").get("user") or {}
    assignees = (view.get("assignees") or {}).get("nodes") or []
    return {"viewer": view["viewer"], "author": author.get("login"),
            "assignees": [a["login"] for a in assignees]}


def settled_view(pr):
    """The pull request once GitHub, which computes mergeable lazily, has settled it."""
    for attempt in range(MERGEABLE_TRIES):
        if attempt:
            time.sleep(MERGEABLE_WAIT)
        view = view_pr(pr)
        if view.get("mergeable") != "UNKNOWN":
            return view
    raise Error(f"GitHub has not computed whether PR #{pr.number} merges; try again shortly")


def view_for_draft(pr, draft):
    return settled_view(pr) if draft.get("kind") == "gate" else view_pr(pr)


def json_line(value):
    """The value as one line of JSON, with no line separator a reader could split it at."""
    line = json.dumps(value, ensure_ascii=False)
    for char, escaped in LINE_SEPARATORS.items():
        line = line.replace(char, escaped)
    return line


def write_lines(path, values):
    partial = path + ".tmp"
    try:
        with open(partial, "w", encoding="utf-8", newline="\n") as f:
            f.writelines(json_line(value) + "\n" for value in values)
        os.replace(partial, path)
    except BaseException:
        discard(partial)
        raise


def write_json(path, data):
    write_lines(path, [data])


def record_lines(data, layout):
    listed = {key for key, _ in layout}
    meta = {"type": "meta", **{key: value for key, value in data.items() if key not in listed}}
    return [meta, *({"type": kind, **entry} for key, kind in layout for entry in data.get(key, []))]


def write_records(path, data, layout):
    write_lines(path, record_lines(data, layout))


def is_draft(data):
    return "kind" in data


def post_lines(data):
    return record_lines(data, DRAFT if is_draft(data) else REPLIES)


def write_post_file(path, data):
    write_lines(path, post_lines(data))


def json_lines(path):
    """The line number and object of each line that is not blank."""
    try:
        with open(path, encoding="utf-8", newline="") as f:
            text = f.read()
    except (OSError, ValueError) as e:
        raise Error(f"cannot read {path}: {e}") from None
    lines = [(n, line[:-1] if line.endswith("\r") else line)
             for n, line in enumerate(text.split("\n"), 1)]
    lines = [(n, line) for n, line in lines if line.strip()]
    if not lines:
        raise Error(f"{path}:1: the file is empty")
    values = []
    for n, line in lines:
        try:
            value = json.loads(line)
        except ValueError as e:
            if len(lines) > 1 and is_json(text):
                raise Error(f"{path}:{lines[0][0]}: one JSON value spans {len(lines)} lines; "
                            "write it on one line") from None
            raise Error(f"{path}:{n}:{getattr(e, 'colno', 1)}: {getattr(e, 'msg', e)}") from None
        if not isinstance(value, dict):
            raise Error(f"{path}:{n}: the line is not a JSON object")
        values.append((n, value))
    return values


def is_json(text):
    try:
        json.loads(text)
    except ValueError:
        return False
    return True


def read_json(path):
    lines = json_lines(path)
    if len(lines) > 1:
        raise Error(f"{path}:{lines[1][0]}: a file of one object holds a second line; write the "
                    "object on one line")
    return lines[0][1]


def records_of(path, lines, layout):
    number, meta = lines[0]
    if meta.get("type") != "meta":
        raise Error(f'{path}:{number}: the first line is not the metadata line {{"type": "meta"}}')
    of_type = {kind: key for key, kind in layout}
    held = set(of_type.values()) & set(meta)
    if held:
        raise Error(f"{path}:{number}: the metadata line holds {', '.join(sorted(held))}, which "
                    "its records hold")
    data = {key: value for key, value in meta.items() if key != "type"}
    data.update((key, []) for key, _ in layout)
    for number, record in lines[1:]:
        kind = record.get("type")
        if not isinstance(kind, str) or kind not in of_type:
            raise Error(f"{path}:{number}: a record of type {kind!r}, not one of "
                        f"{', '.join(of_type)}")
        data[of_type[kind]].append({key: value for key, value in record.items() if key != "type"})
    return data


def read_records(path, layout):
    return records_of(path, json_lines(path), layout)


def read_post_file(path):
    """A draft, whose metadata line holds kind, or a replies file, whose metadata line has none."""
    lines = json_lines(path)
    return records_of(path, lines, DRAFT if is_draft(lines[0][1]) else REPLIES)


def severity_of(fid):
    return SEVERITIES[fid.rpartition("-")[0]]


def has_label(value, label):
    """Whether a metadata value starts with the label, past the emoji and spaces before it."""
    return re.match(rf"[^\w\s]*\s*{re.escape(label)}\b", value) is not None


def labels_for(lang):
    return LABELS.get(lang, LABELS["en"])


def write_pr_body(tmp_dir, view):
    path = os.path.join(tmp_dir, "pr-body.jsonl")
    write_json(path, {
        "title": without_comments(view.get("title") or "", "the pull request's title"),
        "body": without_comments(view.get("body") or "", "the pull request's description"),
    })
    return path


def diff_lines(patch):
    """The line numbers of the new file that a pull request comment can anchor at."""
    lines, current = set(), None
    for line in (patch or "").split("\n"):
        hunk = HUNK_RE.match(line)
        if hunk:
            current = int(hunk.group(1))
        elif current is not None and not line.startswith("-") and not line.startswith("\\"):
            lines.add(current)
            current += 1
    return lines


def split_location(location):
    m = LOCATION_RE.fullmatch(location)
    path, line = (m.group(1), int(m.group(2))) if m else (location, None)
    path = path.replace("\\", "/")
    return (path[2:] if path.startswith("./") else path), line


def parse_document(path):
    try:
        with open(path, encoding="utf-8") as f:
            lines = [line.rstrip() for line in f.read().split("\n")]
    except OSError as e:
        raise Error(f"cannot read {path}: {e}") from None
    header, findings, current, state = {}, [], None, None
    for index, line in enumerate(lines):
        if not findings and current is None:
            bullet = PR_BULLET_RE.fullmatch(line)
            if bullet:
                header.update(url=bullet.group(1), head_sha=bullet.group(2),
                              merge_base=bullet.group(3))
            branch = BRANCH_BULLET_RE.fullmatch(line)
            if branch:
                header["branch"] = branch.group(1)
        if line.startswith("## Orphan") and state != "text":
            break
        # A finding's text runs to its metadata block, so a heading before the block is quoted.
        quoted = state == "text" and f"<!-- METADATA({current['id']}) -->" in lines[index + 1:]
        heading = None if quoted else HEADING_RE.fullmatch(line)
        if not heading and not quoted and FINDING_HEADING_RE.match(line):
            raise Error(f"{path} has a malformed finding heading: {line}")
        opened = METADATA_OPEN_RE.fullmatch(line)
        if opened and (current is None or opened.group(1) != current["id"]):
            raise Error(f"{path} has a metadata block under no heading of its ID: {line}")
        if heading:
            current = {"id": heading.group(1), "severity": severity_of(heading.group(1)),
                       "location": heading.group(2).strip(),
                       "categories": (heading.group(3) or "").strip(), "text": [], "metadata": {}}
            findings.append(current)
            state = "text"
        elif current is None:
            continue
        elif line == f"<!-- METADATA({current['id']}) -->":
            state = "metadata"
        elif line == f"<!-- /METADATA({current['id']}) -->":
            state = None
        elif state == "metadata":
            field = METADATA_RE.fullmatch(line)
            if field:
                current["metadata"][field.group(1)] = field.group(2)
        elif state == "text":
            current["text"].append(line)
    for finding in findings:
        finding["text"] = finding_text(finding["text"])
    return header, findings


def finding_text(lines):
    while lines and (not lines[0].strip() or lines[0].startswith("- **")):
        lines = lines[1:]
    if lines:
        lines = [LABEL_LINE_RE.sub("", lines[0], count=1)] + lines[1:]
    return "\n".join(lines).strip()


def recommendation(finding):
    estimate = finding["metadata"].get("Estimate", "")
    if not estimate:
        return []
    _, marker, plan = estimate.partition(" — Plan: ")
    if marker:
        return [item.strip() for item in PLAN_ITEM_RE.split(plan) if item.strip()]
    if has_label(estimate, "Downgrade"):
        return [estimate.rsplit(" — ", 1)[-1].strip()]
    return []


def default_selection(finding, labels, blocking=False):
    """Whether a finding goes out by default and, when not, why. Downgrade leaves out only a Minor
    finding that does not block: any other stays a real problem.
    """
    meta = finding["metadata"]
    triage, estimate = meta.get("Triage", ""), meta.get("Estimate", "")
    if finding["severity"] == "Info":
        return False, "Info"
    if not has_label(triage, "Will Fix"):
        return False, triage.rsplit(" — ", 1)[-1].strip() or labels["not_triaged"]
    if has_label(estimate, "Downgrade") and finding["severity"] not in SERIOUS and not blocking:
        return False, estimate.rsplit(" — ", 1)[-1].strip()
    return True, None


def blocking_mark(blocking, labels):
    return f" · {labels['blocking' if blocking else 'non_blocking']}"


def finding_block(finding, lang, with_location):
    labels = labels_for(lang)
    location = finding["location"]
    head = f"**{severity_of(finding['id'])} {finding['id']}**"
    if "blocking" in finding:
        head += blocking_mark(finding["blocking"], labels)
    categories = labels["redesign"] if finding.get("redesign") else finding.get("categories")
    if categories:
        head += f" [{categories}]"
    if with_location and location != "PR":
        head += f" `{location.replace('`', '')}`"
    parts = [head, "", finding["text"]]
    items = finding.get("recommendation") or []
    if items:
        parts += ["", f"**{labels['recommendation']}**", ""]
        if len(items) == 1:
            parts.append(items[0])
        else:
            parts += [f"{n}. {item}" for n, item in enumerate(items, 1)]
    return "\n".join(parts)


def comment_view(finding, post):
    """The finding as the preview (post False) or the pull request (post True) shows it."""
    text = (post and finding.get("post_text")) or finding["text"]
    summary = (post and finding.get("post_summary")) or finding.get("summary")
    categories = (post and finding.get("post_categories")) or finding.get("categories")
    return {**finding, "text": text, "categories": categories,
            "recommendation": [summary] if summary else finding.get("recommendation") or []}


def comment_author(comment):
    return (comment.get("user") or {}).get("login") or "ghost"


def replace_pieces(text, replace):
    """The text with each piece of code and each HTML comment replaced by what
    replace(piece, is_code) returns for it.
    """
    next_alike, seen, ahead = {}, {}, {}
    for run in reversed(list(BACKTICKS_RE.finditer(text))):
        next_alike[run.start()] = seen.get(run.group())
        seen[run.group()] = run.start()

    def following(pattern, pos):
        # The positions asked for only grow, so a match found earlier that is still ahead is the
        # next one, and each pattern reads the text once.
        if ahead.get(pattern, -1) < pos:
            m = pattern.search(text, pos)
            ahead[pattern] = m.start() if m else len(text)
        return ahead[pattern]

    out, done, pos = [], 0, 0
    while True:
        m = PIECE_RE.search(text, pos)
        if m is None:
            return "".join(out) + text[done:]
        pos = end = m.end()
        if m.group("span"):
            close = next_alike[m.start()]
            if close is None or close > following(SPAN_STOP_RE, end):
                continue
            end = close + len(m.group("span"))
        elif m.group("open"):
            close = following(COMMENT_CLOSE_RE, end)
            if close == len(text) or close > following(BLANK_LINE_RE, end):
                continue
            end = close + len("-->")
        is_code = bool(m.group("fenced") or m.group("span"))
        out += [text[done:m.start()], replace(text[m.start():end], is_code)]
        done = pos = end


def without_comments(text, source="the text"):
    """The text with HTML comments removed, including those the removal itself would form. An error
    over a text that nests them too deeply calls it by source.
    """
    read = 0
    while True:
        read += len(text)
        if read > MAX_REMOVAL_CHARS:
            raise Error(f"{source} has HTML comments nested too deeply to remove; "
                        "remove them there and run this again")
        stripped = replace_pieces(text, lambda piece, is_code: piece if is_code else "")
        if stripped == text:
            return text
        text = stripped


def visible_body(comment):
    source = comment.get("html_url") or f"the comment or review {comment.get('id')}"
    return without_comments(comment.get("body") or "", source).strip()


def comment_time(entry):
    return entry.get("created_at") or entry.get("submitted_at") or ""


def by_time(entries):
    return sorted(entries, key=comment_time)


def batched(units, size_of):
    batches, size = [[]], 0
    for unit in units:
        length = size_of(unit)
        if batches[-1] and size + length > BATCH_CHARS:
            batches.append([])
            size = 0
        batches[-1].append(unit)
        size += length
    return batches if batches[0] else []


def visible_comments(pr):
    """Reviews, review comments, and issue comments, without those of pending reviews."""
    reviews = rest_pages(pr, f"repos/{pr.repo}/pulls/{pr.number}/reviews")
    comments = rest_pages(pr, f"repos/{pr.repo}/pulls/{pr.number}/comments")
    issue_comments = rest_pages(pr, f"repos/{pr.repo}/issues/{pr.number}/comments")
    pending = {r.get("id") for r in reviews if r.get("state") == "PENDING"}
    return ([r for r in reviews if r.get("id") not in pending],
            [c for c in comments if c.get("pull_request_review_id") not in pending],
            issue_comments)


def cmd_own(pr_url, tmp_dir):
    """Writes, in <tmp_dir>/own, keys.jsonl, the single object {"batches": n}, and
    batch-<n>.jsonl, record files with viewer in the metadata line and these records:

        comment      a comment of the viewer, dismissed reviews included: key, location, text
        other        another person's review body or issue comment: key, author, text
        own_outside  a review body or an issue comment of the viewer: key, text

    The last two are only in a batch with a comment outside threads. A key is review:<id>,
    thread:<id of the thread's first comment>, or issue_comment:<id>.
    """
    pr = checked_pr(pr_url)
    viewer = view_pr(pr, require_open=False)["viewer"]
    reviews, comments, issue_comments = visible_comments(pr)
    in_reviews = [(f"review:{r.get('id')}", r) for r in reviews]
    in_threads = [(f"thread:{c.get('in_reply_to_id') or c.get('id')}", c) for c in comments]
    in_issue = [(f"issue_comment:{c.get('id')}", c) for c in issue_comments]
    own = [{"key": key, "location": comment_place(entry) if key.startswith("thread:") else "PR",
            "text": visible_body(entry)}
           for key, entry in [*in_reviews, *in_threads, *in_issue]
           if comment_author(entry) == viewer and visible_body(entry)]
    others = [{"key": key, "author": comment_author(entry), "text": visible_body(entry)}
              for key, entry in [*in_reviews, *in_issue]
              if comment_author(entry) != viewer and visible_body(entry)]
    own_outside = [{"key": c["key"], "text": c["text"]} for c in own
                   if not c["key"].startswith("thread:")]
    batches = batched(own, lambda c: len(c["text"]))
    directory = os.path.join(tmp_dir, "own")
    os.makedirs(directory, exist_ok=True)
    write_json(os.path.join(directory, "keys.jsonl"), {"batches": len(batches)})
    for n, batch in enumerate(batches, 1):
        data = {"viewer": viewer, "comments": batch}
        if any(not c["key"].startswith("thread:") for c in batch):
            data["others"] = others
            data["own_outside"] = own_outside
        write_records(os.path.join(directory, f"batch-{n}.jsonl"), data, OWN_BATCH)
    return {"directory": directory, "batches": len(batches)}


def discard(path):
    """Removes a malformed file, which a writer run again could not overwrite unread."""
    try:
        os.remove(path)
    except OSError:
        pass


def described(path, error):
    return f"{path} ({error})" if isinstance(error, Error) else path


def read_own_extracts(directory, batches):
    """The IDs by key and the IDs used in each batch's extract, naming any file that is missing or
    malformed.
    """
    comments, used, bad = {}, set(), []
    for n in range(1, batches + 1):
        name = os.path.join(directory, f"extract-{n}.jsonl")
        try:
            batch = read_records(os.path.join(directory, f"batch-{n}.jsonl"), OWN_BATCH)
            keys = {c["key"] for group, _ in OWN_BATCH for c in batch[group]}
            extract = read_json(name)
            if not finding_ids_only(extract["used"]):
                raise ValueError(extract["used"])
            used.update(extract["used"])
            for entry in extract["findings"]:
                if entry["key"] not in keys or not finding_ids_only(entry["ids"]):
                    raise ValueError(entry)
                used.update(entry["ids"])
                if entry["ids"]:
                    held = comments.setdefault(entry["key"], [])
                    held.extend(fid for fid in entry["ids"] if fid not in held)
        except (Error, OSError, AttributeError, KeyError, TypeError, ValueError) as e:
            discard(name)
            bad.append(described(name, e))
    if bad:
        raise Error(f"missing or malformed: {', '.join(bad)}")
    return comments, used


def cmd_ids(pr_url, tmp_dir):
    """Reads what each batch of own comes to from <tmp_dir>/own/extract-<n>.jsonl, the single object
    {"findings": [{"key", "ids"}], "used": [id]}, with keys of that batch. Writes
    <tmp_dir>/finding-ids.jsonl, the single object {"comments": {key: [id]}, "used": [id]}, which
    creview's compile-pr-comments.py reads too.
    """
    checked_pr(pr_url)
    directory = os.path.join(tmp_dir, "own")
    try:
        batches = read_json(os.path.join(directory, "keys.jsonl"))["batches"]
    except (Error, KeyError, TypeError):
        raise Error(f"run own first: no comments listed in {directory}") from None
    comments, used = read_own_extracts(directory, batches)
    path = os.path.join(tmp_dir, "finding-ids.jsonl")
    write_json(path, {"comments": comments, "used": sorted(used)})
    return {"path": path, "comments": len(comments)}


def known_ids(tmp_dir):
    """The IDs by key and the IDs used, from what ids wrote."""
    path = os.path.join(tmp_dir, "finding-ids.jsonl")
    try:
        known = read_json(path)
        comments, used = known["comments"], known["used"]
        if not finding_ids_only(used) or not all(map(finding_ids_only, comments.values())):
            raise ValueError(known)
    except (Error, AttributeError, KeyError, TypeError, ValueError):
        raise Error(f"run ids first: no finding IDs in {path}") from None
    return comments, used


def spoken(comment, viewer):
    return {"author": comment_author(comment), "own": comment_author(comment) == viewer,
            "created_at": comment.get("created_at") or comment.get("submitted_at"),
            "text": visible_body(comment)}


def review_key(comment):
    """The key of the review that holds a review comment."""
    return f"review:{comment.get('pull_request_review_id')}"


def own_item(comment, target, key, location, replies, earlier_ids, holder):
    """A comment of the viewer, with `holder` the key of the review or comment that holds it."""
    return {"key": key, "id": None, "severity": None, "location": location,
            "text": visible_body(comment), "recommendation": [], "target": target,
            "replies": replies, "earlier_ids": earlier_ids, "holder": holder}


def comment_place(comment):
    line = comment.get("line") or comment.get("original_line")
    return f"{comment.get('path')}:{line}" if line else comment.get("path")


def without_code(text):
    """The visible text with a placeholder for each piece of code."""
    # Only code still matches in visible text; the placeholder keeps what follows a code span off
    # the start of a line.
    return replace_pieces(without_comments(text).strip(), lambda piece, is_code: "`")


def is_gate_review(review):
    """Whether a review's visible body opens with the verdict heading of a gate review."""
    return visible_body(review).startswith(GATE_HEADINGS)


def marks_in(text):
    """The finding ID and blocking word of each mark a comment's text shows outside code, in
    order.
    """
    return BLOCKING_MARK_RE.findall(without_code(text))


def raised_mark(text):
    """The finding ID and blocking word of the finding heading a comment opens with, as a list of
    that pair or an empty one.
    """
    mark = RAISED_MARK_RE.match(without_code(text).split("\n", 1)[0])
    return [mark.groups()] if mark else []


def review_sections(body):
    """The lines of a gate review's body outside code in the section of its result lines and in that
    of its finding blocks, as two lists.
    """
    results, raised = [], []
    section = None
    for line in without_code(body).split("\n"):
        heading = line.rstrip()
        if heading in RAISED_HEADINGS:
            section = raised
        elif heading in RESULTS_HEADINGS and section is None:
            section = results
        elif section is not None:
            section.append(line)
    return results, raised


def review_marks(body):
    """The finding ID and blocking word of each result line and of each finding heading in their
    sections of a gate review's body, as two lists.
    """
    return tuple([mark.groups() for mark in map(pattern.match, lines) if mark]
                 for pattern, lines in zip((RESULT_MARK_RE, RAISED_MARK_RE), review_sections(body)))


def shown_results(text, gate):
    """The finding ID and icon of each result a text shows, in order: the result lines in their
    section of a gate review's body, as `gate` says it is, or those of a verification result, a text
    that opens with one.
    """
    if gate:
        text = "\n".join(review_sections(text)[0])
    else:
        text = without_code(text)
        if not RESULT_LINE_RE.match(text):
            return []
    return [(FINDING_ID_RE.search(heading).group(), heading[0])
            for heading in RESULT_LINE_RE.findall(text)]


def waived_ids(gates, others):
    """The sorted IDs of the findings that the last result shown for them, in the viewer's gate
    reviews and in `others`, the viewer's other reviews and comments, shows as waived. A result line
    the viewer wrote by hand counts as well.
    """
    posted = [(entry, True) for entry in gates] + [(entry, False) for entry in others]
    last = {}
    for entry, gate in sorted(posted, key=lambda pair: comment_time(pair[0])):
        last.update(shown_results(visible_body(entry), gate))
    return sorted(fid for fid, icon in last.items() if icon == "➖")


def blocking_marks(gates, roots):
    """Whether each finding ID blocks, by the marks in the viewer's gate reviews and in `roots`, the
    viewer's comments that start a thread. A finding heading is written when the finding is first
    posted, so one quoted later changes nothing.

    Known limits, with no hidden marker to tell them apart: a line of a mark's form counts in a
    place marks are read from even when the viewer wrote it there by hand, and a mark an edit put
    out of form does not count.
    """
    marks = {}
    for review in by_time(gates):
        results, raised = review_marks(review.get("body") or "")
        inline = [mark for root in roots if root.get("pull_request_review_id") == review.get("id")
                  for mark in raised_mark(root.get("body") or "")]
        for fid, word in inline + raised:
            marks.setdefault(fid, BLOCKING_WORDS[word])
        # Reversed, so that the first line for an ID is the one kept.
        marks.update((fid, BLOCKING_WORDS[word]) for fid, word in reversed(results))
    return marks


def posted_items(pr, viewer, earlier):
    """The viewer's comments with the replies in their threads and `earlier`, the finding IDs by
    key, on each comment, the conversation outside threads, the marks of their findings, and their
    waived_ids. A thread the viewer started in a review dismissed since is left out whole, its
    replies in other reviews included. A reply in one of the viewer's own threads, or one that a
    gate review holds, is no item.
    """
    reviews, comments, issue_comments = visible_comments(pr)
    dismissed = {r.get("id") for r in reviews if r.get("state") == "DISMISSED"}
    own_dismissed = {c.get("id") for c in comments if comment_author(c) == viewer
                     and c.get("pull_request_review_id") in dismissed}
    live = [c for c in comments if c.get("pull_request_review_id") not in dismissed
            and c.get("in_reply_to_id") not in own_dismissed]
    standing = [r for r in reviews if r.get("id") not in dismissed]
    review_of = {r.get("id"): r for r in reviews}
    threads = {}
    for comment in by_time(c for c in live if c.get("in_reply_to_id")):
        threads.setdefault(comment["in_reply_to_id"], []).append(comment)

    def own(entry):
        return comment_author(entry) == viewer and visible_body(entry)

    gates = {r.get("id") for r in reviews if own(r) and is_gate_review(r)}
    own_roots = {c.get("id") for c in live if own(c) and not c.get("in_reply_to_id")}
    by_id = {c.get("id"): c for c in live}
    items = []
    for review in filter(own, standing):
        key = f"review:{review.get('id')}"
        items.append(own_item(review, {"kind": "review", "id": review.get("id")}, key, "PR", [],
                              earlier.get(key, []), key))
    for comment in filter(own, live):
        cid, root = comment.get("id"), comment.get("in_reply_to_id")
        rid = comment.get("pull_request_review_id")
        if root in own_roots or (root and rid in gates):
            continue
        replies = [c for c in threads.get(root or cid, []) if c is not comment]
        item = own_item(comment, {"kind": "thread", "id": cid}, f"thread:{cid}",
                        comment_place(comment),
                        [{**spoken(c, viewer), "holder": review_key(c)} for c in replies],
                        earlier.get(f"thread:{root or cid}", []), review_key(comment))
        item["review_opening"] = visible_body(review_of.get(rid, {}))[:OPENING_LIMIT]
        if root in by_id:
            item["thread_root"] = spoken(by_id[root], viewer)
        items.append(item)
    for comment in filter(own, issue_comments):
        cid, key = comment.get("id"), f"issue_comment:{comment.get('id')}"
        items.append(own_item(comment, {"kind": "issue_comment", "id": cid}, key, "PR", [],
                              earlier.get(key, []), key))
    outside = [{"key": f"review:{r.get('id')}", **spoken(r, viewer)} for r in reviews]
    outside += [{"key": f"issue_comment:{c.get('id')}", **spoken(c, viewer)}
                for c in issue_comments]
    own_gates = [r for r in standing if r.get("id") in gates]
    marks = blocking_marks(own_gates, [c for c in live if c.get("id") in own_roots])
    waived = waived_ids(own_gates, [*(r for r in filter(own, standing) if r.get("id") not in gates),
                                    *filter(own, live), *filter(own, issue_comments)])
    return items, by_time(entry for entry in outside if entry["text"]), marks, waived


def reply_shown(reply):
    """A reply of an item without the review that holds it."""
    return {key: value for key, value in reply.items() if key != "holder"}


def cmd_collect(pr_url, tmp_dir, kind):
    """Writes, in <tmp_dir>/posted, items.jsonl, the single object {"items", "batches", "marks",
    "waived_ids"} that prior reads, and batch-<n>.jsonl, record files for whoever judges which items
    hold findings of `kind`. Their metadata line holds viewer, author, assignees, and kind, and
    their records are:

        item          key, earlier_ids, location, text, and, in a thread, review_opening
        thread_root   the first comment of the thread of an item that replies in someone else's:
                      item, the key of that item, author, own, created_at, text
        reply         a reply in an item's thread, in the same form, oldest first
        conversation  an entry outside threads: key, author, own, created_at, text; only for a gate
                      or in a batch with an item outside threads

    An item's key is review:<id>, thread:<its own id>, or issue_comment:<id>. In items.jsonl,
    marks is what blocking_marks gives, and waived_ids what waived_ids gives.
    """
    pr = checked_pr(pr_url)
    earlier, _ = known_ids(tmp_dir)
    people = participants(pr, view_pr(pr, require_open=False))
    items, outside, marks, waived = posted_items(pr, people["viewer"], earlier)
    directory = os.path.join(tmp_dir, "posted")
    os.makedirs(directory, exist_ok=True)
    batches = batched(items, lambda i: (len(i["text"]) + sum(len(r["text"]) for r in i["replies"])
                                        + len(i.get("thread_root", {}).get("text", ""))))
    write_json(os.path.join(directory, "items.jsonl"),
               {"items": items, "batches": len(batches), "marks": marks, "waived_ids": waived})
    shown = ("key", "earlier_ids", "location", "text", "review_opening")
    for n, batch in enumerate(batches, 1):
        data = {**people, "kind": kind,
                "items": [{k: item[k] for k in shown if k in item} for item in batch],
                "thread_roots": [{"item": item["key"], **item["thread_root"]}
                                 for item in batch if "thread_root" in item],
                "replies": [{"item": item["key"], **reply_shown(reply)}
                            for item in batch for reply in item["replies"]]}
        if kind == "gate" or any(item["target"]["kind"] != "thread" for item in batch):
            data["conversation"] = outside
        write_records(os.path.join(directory, f"batch-{n}.jsonl"), data, POSTED_BATCH)
    return {"directory": directory, "batches": len(batches), "items": len(items)}


def read_judgments(directory, batches, items):
    """Each batch's judgment by item key and its skips by key, naming any file that is missing or
    malformed.
    """
    keys = {item["key"]: item for item in items}
    judged, skipped, bad = {}, {}, []
    for n in range(1, batches + 1):
        name = os.path.join(directory, f"extract-{n}.jsonl")
        try:
            batch = read_records(os.path.join(directory, f"batch-{n}.jsonl"), POSTED_BATCH)
            own_keys = {listed["key"] for listed in batch["items"]}
            extract = read_json(name)
            entries = extract["findings"]
            for skip in extract.get("skipped", []):
                if (skip["key"] not in own_keys or skip["reason"] not in SKIP_REASONS
                        or not isinstance(skip.get("why"), (str, type(None)))):
                    raise ValueError(skip)
                skipped[skip["key"]] = skip
            for entry in entries:
                if entry["key"] not in own_keys:
                    raise ValueError(entry)
                item = keys[entry["key"]]
                if entry["state"] not in POSTED_STATES:
                    raise ValueError(entry["state"])
                if any(not isinstance(entry.get(field), (str, type(None)))
                       for field in ("reason", "context", "location", "recommendation")):
                    raise ValueError(entry)
                if not isinstance(entry.get("redesign", False), bool):
                    raise ValueError(entry)
                siblings = judged.setdefault(entry["key"], [])
                fid = entry.get("id")
                if (entry.get("severity") not in SEVERITIES.values()
                        or not isinstance(entry.get("text"), str)
                        or not entry["text"].strip()
                        or (fid is not None and fid not in item["earlier_ids"])
                        or (fid is not None and fid in [e.get("id") for e in siblings])):
                    raise ValueError(entry)
                siblings.append(entry)
        except (Error, OSError, KeyError, TypeError, ValueError) as e:
            discard(name)
            bad.append(described(name, e))
    if bad:
        raise Error(f"missing or malformed: {', '.join(bad)}")
    return judged, skipped


def settled_findings(items, judged, used, marks):
    """The findings with their judgment. Each takes the earlier ID the judgment names, the only
    earlier ID when its comment holds one finding, or else the next free number. An ID an earlier
    finding took counts as none. An ID gives the severity, which its prefix carries, and the
    blocking mark.
    """
    numbers = next_numbers(used)
    prefixes = {name: prefix for prefix, name in SEVERITIES.items()}
    findings, taken = [], set()
    for item in items:
        entries = judged.get(item["key"], [])
        earlier = item["earlier_ids"]
        for entry in entries:
            fid = entry.get("id")
            if fid in taken:
                fid = None
            if not fid and len(entries) == 1 and len(earlier) == 1 and earlier[0] not in taken:
                fid = earlier[0]
            if not fid:
                prefix = prefixes[entry["severity"]]
                numbers[prefix] = numbers.get(prefix, 0) + 1
                fid = f"{prefix}-{numbers[prefix]}"
            taken.add(fid)
            recommended = (entry.get("recommendation") or "").strip()
            findings.append({
                **item, "id": fid, "severity": severity_of(fid), "text": entry["text"],
                "location": entry.get("location") or item["location"],
                "state": entry["state"], "reason": entry.get("reason"),
                "context": entry.get("context"), "blocking": marks.get(fid),
                "redesign": entry.get("redesign", False),
                "recommendation": [recommended] if recommended else []})
    for finding in findings:
        finding["verified"] = finding["state"] == "verified"
        if finding["state"] == "declined" and not finding.get("reason"):
            finding["state"] = "open"
        if finding["state"] not in ("declined", "verified", "withdrawn"):
            finding.pop("reason", None)
    return findings


def next_id(severity, ids):
    """The ID of a new finding of the severity, numbered after every one of ids."""
    prefix = next(prefix for prefix, name in SEVERITIES.items() if name == severity)
    return f"{prefix}-{next_numbers(ids).get(prefix, 0) + 1}"


def next_numbers(ids):
    numbers = {}
    for fid in ids:
        prefix, _, n = fid.rpartition("-")
        numbers[prefix] = max(numbers.get(prefix, 0), int(n))
    return numbers


def local_state(head_sha):
    head = run(["git", "rev-parse", "HEAD"]).strip()
    if head == head_sha:
        return "head"
    try:
        run(["git", "merge-base", "--is-ancestor", head_sha, "HEAD"])
    except Error:
        return "elsewhere"
    return "ahead"


def document_text(text):
    text = " ".join(text.split()).replace("<!--", "&lt;!--")
    return "\\" + text if BLOCK_START_RE.match(text) else text


def document_location(location):
    return " ".join(location.split()).replace("`", "").replace("<!--", "&lt;!--")


def waived_line(finding):
    line = (f"- **{finding['id']}** `{document_location(finding['location'])}`: "
            f"{document_text(finding['text'])}")
    return f"{line} — {document_text(finding['reason'])}" if finding.get("reason") else line


def write_prior_document(path, pr, view, merge_base, viewer, findings, state, trust, waived):
    branch = None
    if state == "head":
        name = run(["git", "branch", "--show-current"]).strip()
        branch = name if BRANCH_NAME_RE.fullmatch(name) else None
    lines = ["# Posted Review Findings", "",
             f"- **Date:** {datetime.date.today().isoformat()}",
             f"- **PR:** {pr.url} (head {view['headRefOid']}, base {merge_base})"]
    if branch:
        lines.append(f"- **Branch:** {branch}")
    lines += [f"- **Trust:** {'on' if trust or state == 'head' else 'off'}",
              "- **Source:** pr-comments",
              f"- **Scope:** Findings posted to pull request #{pr.number}",
              f"- **Reviewers:** {viewer}", ""]
    for severity in ("Critical", "Major", "Minor", "Info"):
        lines += [f"## {severity}", ""]
        for f in (f for f in findings if f["severity"] == severity):
            text = document_text(f["text"])
            if f["recommendation"]:
                plan = " ".join(f"({n}) {item}" for n, item in enumerate(f["recommendation"], 1))
                text += " " + document_text(f"Recommended fix: {plan}")
            if f.get("context"):
                text += " " + document_text(f"Conversation: {f['context'][:CONTEXT_LIMIT]}")
            location = document_location(f["location"])
            lines += [f"### {f['id']} — `{location}`", "", f"- **Reviewers:** {viewer}", "",
                      "**Finding:**", "", text, "", f"<!-- METADATA({f['id']}) -->"]
            if f.get("reason"):
                lines.append(f"- **Triage:** 🚫 Won't Fix — {document_text(f['reason'])}")
            if f["verified"]:
                lines.append(f"- **Verification:** {PRIOR_VERIFIED}")
            lines += [f"<!-- /METADATA({f['id']}) -->", "", "---", ""]
    if waived:
        lines += ["## Waived Findings", "",
                  "The viewer waived these findings in an earlier result; the code was not "
                  "checked.", ""]
        lines += [waived_line(f) for f in waived] + [""]
    with open(path, "w", encoding="utf-8", newline="\n") as out:
        out.write("\n".join(lines))


def write_waived_document(path, pr, findings):
    lines = ["# Waived Findings", "",
             f"The viewer waived these findings of pull request #{pr.number} in an earlier result; "
             "the code was not checked.", ""]
    for f in findings:
        lines += [f"## {f['id']} — `{document_location(f['location'])}`", "",
                  document_text(f["text"]), ""]
        if f.get("reason"):
            lines += [f"Basis: {document_text(f['reason'])}", ""]
    with open(path, "w", encoding="utf-8", newline="\n") as out:
        out.write("\n".join(lines))


def merge_base_of(pr, view):
    compare = rest_get(
        pr, f"repos/{pr.repo}/compare/{view['baseRefOid']}...{view['headRefOid']}")
    return (compare.get("merge_base_commit") or {}).get("sha")


def cmd_prior(pr_url, tmp_dir, kind, document, trust=False):
    """Reads the judgment of each batch of collect from <tmp_dir>/posted/extract-<n>.jsonl, a single
    object in the form skills/resolve/templates/posted-extract.md gives. Writes:

        <tmp_dir>/prior.jsonl  the single object {"findings", "waived"}. findings leaves out Info,
                               which creview's verification skips. withdrawal holds the basis
                               of the judgment of one judged withdrawn, or else null.
        document               a review document of those findings for creview's verification, when
                               there are any. One judged verified is in it to be checked again.
        waived_document        the findings judged withdrawn that the viewer's last result shows as
                               waived, when there are any. With no document it goes next to where
                               that would be, so that it outlasts tmp_dir.

    Any other finding judged withdrawn is verified like an open one and is in both open and
    withdrawn of the output: the user decides on it when it is not resolved. Stops when there are
    findings and the working tree holds what the pull request does not.
    """
    pr = checked_pr(pr_url)
    view = view_pr(pr)
    directory = os.path.join(tmp_dir, "posted")
    try:
        collected = read_json(os.path.join(directory, "items.jsonl"))
    except (Error, OSError):
        raise Error(f"run collect first: no findings collected in {directory}") from None
    judged, skipped = read_judgments(directory, collected["batches"], collected["items"])
    unsettled = [i for i in collected["items"] if i["earlier_ids"] and i["key"] not in judged]
    skip_of = [(i, skipped.get(i["key"], {})) for i in unsettled]
    settled = settled_findings(collected["items"], judged, known_ids(tmp_dir)[1],
                               collected.get("marks", {}))
    waived, findings = [], []
    for finding in settled:
        finding["withdrawal"] = None
        if finding["state"] == "withdrawn":
            if finding["id"] in collected.get("waived_ids", []):
                waived.append(finding)
                continue
            # A reason would reach the document as a triage, which can settle the finding.
            reason = finding.pop("reason")
            finding.update(state="open", withdrawal=(reason or "").strip())
        if finding["severity"] != "Info":
            findings.append(finding)
    write_json(os.path.join(tmp_dir, "prior.jsonl"), {
        "findings": findings,
        "waived": [{k: f.get(k) for k in ("id", "location", "text", "reason")} for f in waived]})
    state = local_state(view["headRefOid"])
    written = None
    if findings:
        if state == "ahead":
            raise Error("HEAD holds commits the pull request does not have; push them, or run "
                        "this from a checkout at the pull request's head")
        if state == "head" and run(["git", "status", "--porcelain", "--untracked-files=no", "--",
                                    *SCRATCH_EXCLUDES]).strip():
            raise Error("the working tree is at the pull request's head but has uncommitted "
                        "changes; commit or stash them first")
        write_prior_document(document, pr, view, merge_base_of(pr, view), view["viewer"],
                             findings, state, trust, waived)
        written = document
    waived_document = None
    if waived:
        waived_document = (os.path.join(tmp_dir, "waived.md") if written
                           else f"{os.path.splitext(document)[0]}-waived.md")
        write_waived_document(waived_document, pr, waived)
    return {
        "url": pr.url, "number": pr.number, "head_sha": view["headRefOid"],
        "pr_body_path": write_pr_body(tmp_dir, view),
        "open": [f["id"] for f in findings if not f["verified"]],
        "verified": [f["id"] for f in findings if f["verified"]],
        "waived": [f["id"] for f in waived],
        "withdrawn": [f["id"] for f in findings if f["withdrawal"] is not None],
        "document": written, "waived_document": waived_document,
        "unjudged": [{"key": i["key"], "ids": i["earlier_ids"]} for i, skip in skip_of if not skip],
        "other_kind": sum(skip.get("reason") == "other_kind" for _, skip in skip_of),
        "no_problem": [{"key": i["key"], "ids": i["earlier_ids"], "why": skip.get("why")}
                       for i, skip in skip_of if skip.get("reason") == "no_problem"],
    }


def cmd_since(pr_url):
    pr = checked_pr(pr_url)
    return since_state(pr, view_pr(pr))


def gate_reviews(pr, viewer):
    """The viewer's gate reviews outside pending and dismissed reviews, oldest first."""
    reviews = rest_pages(pr, f"repos/{pr.repo}/pulls/{pr.number}/reviews")
    return by_time(r for r in reviews if comment_author(r) == viewer
                   and r.get("state") not in ("PENDING", "DISMISSED") and is_gate_review(r))


def known_commit(review):
    """The commit GitHub records the review was made at, or None with no full SHA."""
    commit = review.get("commit_id") or ""
    return commit if COMMIT_RE.fullmatch(commit) else None


def since_state(pr, view):
    """The commit of the viewer's latest gate review, as GitHub records it, not the SHA its editable
    body shows, and since, that commit or None. fallback says why it is None: none, with no gate
    review; not_ancestor, as after a force push or a rebase; or base_changed, when the diff may
    hold commits no gate run reviewed.
    """
    gates = [r for r in gate_reviews(pr, view["viewer"]) if known_commit(r)]
    head = view["headRefOid"]
    if not gates:
        return {"since": None, "commit": None, "review_url": None, "head_sha": head,
                "fallback": "none"}
    latest = gates[-1]
    commit = latest["commit_id"]
    fallback = None
    if not commit_on_pr(pr, commit, head):
        fallback = "not_ancestor"
    elif base_changed_after(pr, base_check_time(latest.get("submitted_at"))):
        fallback = "base_changed"
    return {"since": None if fallback else commit, "commit": commit,
            "review_url": latest.get("html_url"), "head_sha": head, "fallback": fallback}


def base_check_time(submitted_at):
    """BASE_CHANGE_MARGIN before submitted_at, in its ISO 8601 UTC form, or "" when it has no
    such form.
    """
    try:
        moment = datetime.datetime.strptime(submitted_at or "", TIME_FORMAT)
    except ValueError:
        return ""
    return (moment - BASE_CHANGE_MARGIN).strftime(TIME_FORMAT)


def base_moved(pr, view, merge_base, since):
    now = merge_base_of(pr, view)
    if now != merge_base:
        return f"its merge base moved from {merge_base} to {now}"
    if since and since_state(pr, view)["since"] != since:
        return f"the base branch changed after the gate review at {since}"
    return None


def base_moved_error(reason):
    return Error(f"the pull request's base changed since the review: {reason}; run the skill again")


def changed_files(pr):
    return {f["filename"]: diff_lines(f.get("patch"))
            for f in rest_pages(pr, f"repos/{pr.repo}/pulls/{pr.number}/files")}


def placement(location, files):
    path, line = split_location(location)
    if path not in files:
        return "body"
    return "inline" if line in files[path] else "file"


def checked_document(pr, document):
    header, findings = parse_document(document)
    if (header.get("url") or "").casefold() != pr.url.casefold():
        raise Error(f"{document} is not a review document of {pr.url}")
    return header, findings


def earlier_findings(tmp_dir):
    """The findings of prior.jsonl by ID."""
    path = os.path.join(tmp_dir, "prior.jsonl")
    if not os.path.exists(path):
        return {}
    return {f["id"]: f for f in read_json(path)["findings"]}


def earlier_waived(tmp_dir):
    path = os.path.join(tmp_dir, "prior.jsonl")
    return read_json(path).get("waived", []) if os.path.exists(path) else []


def read_blocking(path, ids, tmp_dir):
    """The blocking judgment by finding ID."""
    expected = os.path.join(tmp_dir, "blocking.jsonl")
    if os.path.normcase(os.path.abspath(path)) != os.path.normcase(os.path.abspath(expected)):
        raise Error(f"--blocking must be {expected}, not {path}")
    try:
        entries = read_json(path)["findings"]
        judged = {entry["id"]: entry["blocking"] for entry in entries}
        if (not all(isinstance(value, bool) for value in judged.values()) or set(judged) - ids
                or len(judged) != len(entries)):
            raise ValueError(judged)
    except (Error, KeyError, TypeError, ValueError) as e:
        discard(path)
        raise Error(f"missing or malformed: {described(path, e)}") from None
    return judged


def prior_states(pr, prior_doc, head, earlier):
    """The prior records of the findings in prior_doc, with `earlier`, the findings of prior.jsonl
    by ID, and the IDs left out as unchanged.
    """
    if not prior_doc:
        return [], []
    header, findings = checked_document(pr, prior_doc)
    if header.get("head_sha") != head:
        raise Error(f"{prior_doc} was verified at {header.get('head_sha')}, but the pull request "
                    f"is at {head}; run /cgh:gate again")
    prior, unchanged = [], []
    for f in findings:
        result = verification_of(f["metadata"].get("Verification", ""))
        verified, note = result or (False, "")
        source = earlier.get(f["id"], {})
        if verified and source.get("verified"):
            unchanged.append(f["id"])
            continue
        marked = source.get("blocking")
        undecided = not verified and source.get("withdrawal") is not None
        shown = {k: source[k] for k in ("withdrawal", "location", "text")} if undecided else {}
        prior.append({"id": f["id"], "severity": f["severity"],
                      "blocking": f["severity"] in SERIOUS if marked is None else marked,
                      "state": ("verified" if verified else "undecided" if undecided else "open"),
                      "checked": result is not None, "note": note, "target": source.get("target"),
                      **shown})
    return prior, unchanged


def cmd_draft(pr_url, tmp_dir, document, kind, lang, prior_doc, blocking_path=None,
              force_comment=False, since=None):
    """Writes <tmp_dir>/draft.jsonl, the draft redesign, wording, preview, and post work on. Its
    metadata line holds url, head_sha, kind, and lang; for a gate, merge_base, verdict_labels,
    the word shown for each verdict, optionally post_verdict_labels, the same for what goes out,
    and since, the commit since which the changes to the code were reviewed; and force_comment,
    when it must go out as Comment. Its records are:

        finding  id, numbered after every ID used on the pull request, doc_id, its ID in
                 document, severity, location, categories, placement (inline: a line of the diff;
                 file: a file of the diff; body: anywhere else), selected, excluded_reason, text,
                 recommendation, and, for a gate, blocking
        prior    an earlier finding, from the verification in prior_doc: id, severity, blocking,
                 state (one of PRIOR_STATES, waived only by a later edit), checked, whether the
                 verification gave a result, note, and target, the comment that raised it, or null;
                 for an undecided one also withdrawal, the basis of the judgment, location, and text
        waived   a finding prior recorded as waived, which the preview lists and nothing posts

    blocking_path must be <tmp_dir>/blocking.jsonl, the single object
    {"findings": [{"id", "blocking"}]} by the IDs of document. A finding it does not name blocks.
    """
    pr = checked_pr(pr_url)
    if since is not None and (kind != "gate" or not COMMIT_RE.fullmatch(since)):
        raise Error(f"--since takes the full SHA of a commit, for a gate draft only: {since}")
    header, findings = checked_document(pr, document)
    view = view_pr(pr)
    if view["headRefOid"] != header.get("head_sha"):
        raise Error(f"the pull request moved past the reviewed head {header.get('head_sha')} "
                    f"to {view['headRefOid']}; run the skill again")
    gate = kind == "gate"
    moved = gate and base_moved(pr, view, header.get("merge_base"), since)
    if moved:
        raise base_moved_error(moved)
    _, used = known_ids(tmp_dir)
    earlier = earlier_findings(tmp_dir)
    prior, unchanged = prior_states(pr, prior_doc, view["headRefOid"], earlier)
    judged = (read_blocking(blocking_path, {f["id"] for f in findings}, tmp_dir)
              if blocking_path else {})
    waived = earlier_waived(tmp_dir)
    numbers = next_numbers([*used, *earlier, *(f["id"] for f in waived),
                            *(p["id"] for p in prior)])
    files = changed_files(pr)
    entries = []
    labels = labels_for(lang)
    for finding in findings:
        prefix, _, n = finding["id"].rpartition("-")
        base = numbers.get(prefix, 0)
        blocking = {"blocking": judged.get(finding["id"], True)} if gate else {}
        selected, reason = default_selection(finding, labels, blocking.get("blocking", False))
        entries.append({
            **blocking,
            "id": f"{prefix}-{base + int(n)}", "doc_id": finding["id"],
            "severity": finding["severity"], "location": finding["location"],
            "categories": finding["categories"],
            "placement": placement(finding["location"], files), "selected": selected,
            "excluded_reason": reason, "text": finding["text"],
            "recommendation": recommendation(finding),
        })
    write_post_file(os.path.join(tmp_dir, "draft.jsonl"), {
        "url": pr.url, "head_sha": view["headRefOid"], "kind": kind, "lang": lang,
        **({"merge_base": header.get("merge_base")} if gate else {}),
        **({"verdict_labels": {v: v for v in VERDICTS}} if gate else {}),
        **({"force_comment": True} if force_comment else {}),
        **({"since": since} if since else {}),
        "findings": entries, "prior": prior, "waived": waived,
    })
    selected = [e for e in entries if e["selected"]]
    return {
        "path": os.path.join(tmp_dir, "draft.jsonl"), "total": len(entries),
        "selected": len(selected),
        "selected_ids": [e["id"] for e in selected],
        "blocking_unjudged": [e["id"] for e in selected
                              if gate and e["doc_id"] not in judged],
        "blocking_fallback": [p["id"] for p in prior if p["state"] in ("open", "undecided")
                              and earlier.get(p["id"], {}).get("blocking") is None],
        "prior_ids": [p["id"] for p in prior], "unchanged": unchanged,
        "pr_body_path": write_pr_body(tmp_dir, view),
        "by_placement": {p: sum(e["placement"] == p for e in selected)
                         for p in ("inline", "file", "body")},
    }


def is_discussion(finding):
    return finding["text"].startswith(DISCUSSION_PREFIX)


def gate_draft(path):
    draft = read_post_file(path)
    if draft.get("kind") != "gate":
        raise Error(f"{path} is not a gate draft")
    return draft


def undecided_ids(draft):
    return [p["id"] for p in draft["prior"] if p["state"] == "undecided"]


def location_path(finding):
    """The path of the file a finding is at, or None for one outside the files."""
    path = split_location(finding["location"] or "PR")[0]
    return None if path == "PR" else path


def cmd_history(pr_url, tmp_dir):
    """Writes, in <tmp_dir>/divergence, what the detection of a divergence works from. A run is a
    gate review of the viewer, numbered from 1 in the order submitted, and the draft is the last
    run. A finding belongs to the run whose review first posted it. needed is false, and nothing
    is written, when no finding of the last run can follow from one of an earlier run; reason
    says why. An undecided finding is left out whole.

    history.jsonl, with run, the last run, and head_sha in the metadata line:
        run      run, commit (null when GitHub records none), submitted_at, url
        finding  what history_finding gives, oldest run first
        reply    a reply to a finding: finding, author, own, created_at, text
        check    what a run that left a finding open found left of it: finding, run, text
    changes.jsonl:
        pair     the commits of a run and the next: from_run, to_run, from_commit, to_commit,
                 comparable, why (no_commit or not_ancestor), complete, false when the changed files
                 may not all be there, and others, the changed files with no file record
        file     a changed file the findings concern: from_run, to_run, path, previous_path, status,
                 patch, truncated, and why the patch is null (no_patch or limit)
    head-files.jsonl:
        head_file  a file the pull request changes: path, copy, the absolute path of a file of its
                   content at the head, and why that is null (removed, binary, unreadable, or limit)
    """
    pr = checked_pr(pr_url)
    draft = gate_draft(os.path.join(tmp_dir, "draft.jsonl"))
    directory = os.path.join(tmp_dir, "divergence")
    paths = {f"{name}_path": None for name in ("history", "changes", "head_files")}
    not_needed = {"needed": False, "directory": directory, **paths}
    current = [f for f in draft["findings"] if f["selected"] and not is_discussion(f)]
    undecided = undecided_ids(draft)
    known = {fid: f for fid, f in earlier_findings(tmp_dir).items()
             if fid not in undecided and not is_discussion(f)}
    left = {p["id"]: p["note"] for p in draft["prior"]
            if p["id"] in known and p["state"] == "open" and p["checked"] and p["note"]}
    if not current and not left:
        return {**not_needed, "reason": "no_finding", "runs": None}
    reviews = gate_reviews(pr, view_pr(pr, require_open=False)["viewer"])
    run_of = {f"review:{r.get('id')}": n for n, r in enumerate(reviews, 1)}
    earlier = [f for f in known.values() if f.get("holder") in run_of]
    last = len(reviews) + 1
    if not earlier:
        return {**not_needed, "reason": "no_earlier_finding" if reviews else "no_earlier_run",
                "runs": last}
    if not current and not any(f["id"] in left for f in earlier):
        return {**not_needed, "reason": "no_finding", "runs": last}
    runs = [{"run": n, "commit": known_commit(r), "submitted_at": r.get("submitted_at"),
             "url": r.get("html_url")} for n, r in enumerate(reviews, 1)]
    runs.append({"run": last, "commit": draft["head_sha"], "submitted_at": None, "url": None})
    earlier.sort(key=lambda f: run_of[f["holder"]])
    states = {p["id"]: p for p in draft["prior"]}
    findings = [history_finding(f, run_of[f["holder"]], pr, states.get(f["id"], {}))
                for f in earlier]
    findings += [history_finding(f, last, pr) for f in current]
    replies = [{"finding": f["id"], **{k: r[k] for k in ("author", "own", "created_at")},
                "text": r["text"][:CONTEXT_LIMIT]} for f in earlier for r in f["replies"]]
    checks = [c for f in earlier for c in earlier_checks(f, reviews, run_of)]
    checks += [{"finding": f["id"], "run": last, "text": left[f["id"]]}
               for f in earlier if f["id"] in left]
    checks.sort(key=lambda c: c["run"])
    pairs, files = changes_between(pr, runs, findings, checks)
    os.makedirs(directory, exist_ok=True)
    head_files = copy_head_files(pr, findings, directory)
    paths = {"history_path": os.path.join(directory, "history.jsonl"),
             "changes_path": os.path.join(directory, "changes.jsonl"),
             "head_files_path": os.path.join(directory, "head-files.jsonl")}
    write_records(paths["history_path"], {"run": last, "head_sha": draft["head_sha"], "runs": runs,
                                          "findings": findings, "replies": replies,
                                          "checks": checks}, HISTORY)
    write_records(paths["changes_path"], {"pairs": pairs, "files": files}, CHANGES)
    write_records(paths["head_files_path"], {"files": head_files}, HEAD_FILES)
    return {"needed": True, "reason": None, "directory": directory, **paths, "runs": last}


def earlier_checks(finding, reviews, run_of):
    """The check records of an earlier finding: what each later run that is a review found left of
    it, one for each run, as that run posted it in the finding's thread or, for one outside
    threads, in its review body.
    """
    first, texts = run_of[finding["holder"]], {}
    for reply in finding["replies"]:
        number = run_of.get(reply.get("holder"), 0)
        if reply["own"] and number > first and shows_open(reply["text"], finding["id"]):
            texts[number] = reply["text"][:CONTEXT_LIMIT]
    if finding["target"]["kind"] != "thread":
        for number, review in enumerate(reviews[first:], first + 1):
            for line in visible_body(review).split("\n"):
                if shows_open(line, finding["id"]):
                    texts[number] = line[:CONTEXT_LIMIT]
    return [{"finding": finding["id"], "run": number, "text": texts[number]}
            for number in sorted(texts)]


def shows_open(text, fid):
    """Whether a text opens with the result heading of a finding that was found not resolved."""
    heading = RESULT_LINE_RE.match(text)
    if heading is None or not heading.group(1).startswith("💬"):
        return False
    result = text[heading.end():].partition(": ")[2]
    return (FINDING_ID_RE.search(heading.group(1)).group() == fid
            and not result.startswith(NOT_FOUND_OPEN))


def history_finding(finding, run_number, pr, prior=None):
    """The history record of a finding, with `prior`, for an earlier one, its prior record of the
    draft, empty when the draft leaves it out as still verified.
    """
    entry = {"id": finding["id"], "run": run_number, "severity": finding["severity"],
             "location": finding["location"], "text": finding["text"],
             "recommendation": finding["recommendation"],
             "redesign": finding.get("redesign", False), "state": "new", "note": None,
             "reason": None, "context": None, "url": None}
    if prior is not None:
        entry.update(state=prior.get("state", "verified"), note=prior.get("note"),
                     reason=finding.get("reason"), context=finding.get("context"),
                     url=comment_url(pr.url, finding["target"]))
    return entry


def changes_between(pr, runs, findings, checks):
    """The pair and file records of the changes between each run's commit and the next's, in the
    files that findings raised or left open by a later run are at or that what is left names, under
    any name a file had. The newest pair goes first, so that it has the room first.
    """
    pairs, files, wanted, texts, room = [], [], set(), [], CHANGES_LIMIT
    compared = [(before, after, *compared_files(pr, before["commit"], after["commit"]))
                for before, after in zip(runs, runs[1:])]
    names = file_names(file for *_, changed in compared for file in changed)
    for before, after, why, changed in reversed(compared):
        left = [c for c in checks if c["run"] == after["run"]]
        texts += [c["text"] for c in left]
        at = {f["id"] for f in findings if f["run"] == after["run"]} | {c["finding"] for c in left}
        for path in {location_path(f) for f in findings if f["id"] in at} - {None}:
            wanted |= names.get(path, {path})
        between = {"from_run": before["run"], "to_run": after["run"]}
        shown, others = [], []
        for file in changed:
            called = names[file["filename"]]
            if not called & wanted and not any(name in text for name in called for text in texts):
                others.append(file["filename"])
                continue
            patch, cut, missing = cut_patch(file.get("patch"))
            if patch is not None and len(patch) > room:
                patch, cut, missing = None, False, "limit"
            room -= len(patch or "")
            shown.append({**between, "path": file["filename"],
                          "previous_path": file.get("previous_filename"),
                          "status": file.get("status"), "patch": patch, "truncated": cut,
                          "why": missing})
        pairs.insert(0, {**between, "from_commit": before["commit"],
                         "to_commit": after["commit"], "comparable": why is None, "why": why,
                         "complete": why is None and len(changed) < COMPARE_FILES,
                         "others": others})
        files = shown + files
    return pairs, files


def file_names(changed):
    """The set of names each changed file had across its renames, by each of those names."""
    names = {}
    for file in changed:
        joined = {file["filename"]}
        for name in {file["filename"], file.get("previous_filename")} - {None}:
            joined |= names.get(name, {name})
        names.update(dict.fromkeys(joined, joined))
    return names


def compared_files(pr, before, after):
    """Why two commits cannot be compared, or None, and the files changed between them."""
    if not before or not after:
        return "no_commit", []
    if before == after:
        return None, []
    compare = comparison(pr, before, after)
    if not contains_base(compare):
        return "not_ancestor", []
    return None, compare.get("files") or []


def cut_patch(patch):
    """The patch as shown, whether it was cut to PATCH_LIMIT, and why it is missing, or None."""
    if patch is None:
        return None, False, "no_patch"
    if len(patch) <= PATCH_LIMIT:
        return patch, False, None
    end = patch.rfind("\n@@ ", 0, PATCH_LIMIT + len("\n@@ "))
    if end < 0:
        end = max(patch.rfind("\n", 0, PATCH_LIMIT + 1), 0)
    return patch[:end], True, None


def copy_head_files(pr, findings, directory):
    """The head_file records of the pull request's files, those with findings first, each copied
    under a number, since its path is text from the pull request.
    """
    at = {location_path(f) for f in findings}
    listed = rest_pages(pr, f"repos/{pr.repo}/pulls/{pr.number}/files")
    listed.sort(key=lambda f: f["filename"] not in at)
    why = {}
    for file in listed:
        if file.get("status") == "removed":
            why[file["filename"]] = "removed"
        elif not COMMIT_RE.fullmatch(file.get("sha") or ""):
            why[file["filename"]] = "unreadable"
    readable = [f for f in listed if f["filename"] not in why]
    why.update((f["filename"], "limit") for f in readable[HEAD_FILES_LIMIT:])
    readable = readable[:HEAD_FILES_LIMIT]
    copies, room = {}, HEAD_TOTAL_CHARS
    folder = os.path.abspath(os.path.join(directory, "head"))
    os.makedirs(folder, exist_ok=True)
    for start in range(0, len(readable), BLOB_BATCH):
        batch = readable[start:start + BLOB_BATCH]
        for file, blob in zip(batch, read_blobs(pr, [f["sha"] for f in batch])):
            missing = blob_problem(blob, room)
            if missing:
                why[file["filename"]] = missing
                continue
            copy = os.path.join(folder, f"{len(copies) + 1}.txt")
            with open(copy, "w", encoding="utf-8", newline="") as f:
                f.write(blob["text"])
            copies[file["filename"]] = copy
            room -= len(blob["text"])
    return [{"path": f["filename"], "copy": copies.get(f["filename"]),
             "why": why.get(f["filename"])} for f in listed]


def read_blobs(pr, shas):
    """What GitHub gives for each blob: None or an object without text for one it cannot show."""
    asked = " ".join(f'f{n}: object(oid: "{sha}") {{ ...content }}' for n, sha in enumerate(shas))
    answer = graphql(pr, BLOBS % asked, owner=pr.owner, name=pr.name)["repository"]
    return [answer.get(f"f{n}") for n in range(len(shas))]


def blob_problem(blob, room):
    """Why a blob is not copied, with `room` the characters left for copies, or None."""
    if blob and blob.get("isBinary"):
        return "binary"
    if blob and blob.get("isTruncated"):
        return "limit"
    if not blob or blob.get("text") is None:
        return "unreadable"
    return "limit" if len(blob["text"]) > min(HEAD_FILE_CHARS, room) else None


def cmd_divergence(pr_url, tmp_dir):
    """Finds the divergences in what history wrote. A divergence is an oscillation, a finding of the
    last run that asks to revert an earlier fix, or a chain, findings across three or more runs
    each caused by the fix for the one before, that ends in the last run while the links do not
    decrease.

    Reads <tmp_dir>/divergence/links.jsonl, the single object {"links", "left"}:
        links  for each finding from run 2 on, {"id", "cause", "fix", "reverts"}, cause being the
               earlier finding whose fix caused it, or null alone; for a redesign finding,
               {"id", "replaces"}
        left   for each check record, {"id", "run", "cause", "fix"}, or {"id", "run", "same_as"},
               the finding of that run with the same problem, so that the problem counts once

    Writes divergences.jsonl next to it, with run, links, the number of links in the last run, and
    preceding_links, that of the run before, in the metadata line:
        divergence  id (D-1, ...), kind (oscillation or chain), findings, from the origin on, each
                    with its run, text, and link, and coverable, the IDs of those new or open
    """
    checked_pr(pr_url)
    directory = os.path.join(tmp_dir, "divergence")
    history_path = os.path.join(directory, "history.jsonl")
    try:
        history = read_records(history_path, HISTORY)
    except Error as e:
        raise Error(f"run history first: {e}") from None
    findings, checks, last = history["findings"], history["checks"], history["run"]
    links_path = os.path.join(directory, "links.jsonl")
    try:
        links = read_json(links_path)
        causes, replaced = read_links(links["links"], findings)
        left_causes, same = read_left(links.get("left") if checks else [], findings, checks)
    except (Error, KeyError, TypeError, ValueError) as e:
        discard(links_path)
        raise Error(f"missing or malformed: {described(links_path, e)}") from None
    causes.update(left_causes)
    parents = parents_of(findings, causes, same)
    cut_replaced(findings, parents, same, replaced)
    linked = Counter(number for _, number in parents)
    divergences = divergences_of(findings, checks, causes, parents, same, last,
                                 linked[last] >= linked[last - 1])
    path = os.path.join(directory, "divergences.jsonl")
    counts = {"links": linked[last], "preceding_links": linked[last - 1]}
    write_records(path, {"run": last, **counts, "divergences": divergences}, DIVERGENCES)
    return {"path": path, "divergences": len(divergences), "ids": [d["id"] for d in divergences],
            **counts}


def read_links(entries, findings):
    """The link of each finding that has a cause, by the finding's ID and run, and the findings
    each redesign finding replaced, by its ID.
    """
    if not isinstance(entries, list) or not all(isinstance(e, dict) for e in entries):
        raise Error("links is not a list of objects")
    by_id = {f["id"]: f for f in findings}
    expected = sorted(f["id"] for f in findings if f["run"] > 1)
    named = [entry.get("id") for entry in entries]
    if not all(isinstance(fid, str) for fid in named) or sorted(named) != expected:
        raise Error(f"links names {named}, not each finding from run 2 on once: {expected}")
    causes, replaced = {}, {}
    for entry in entries:
        finding = by_id[entry["id"]]
        earlier = [f["id"] for f in findings if f["run"] < finding["run"]]
        if finding["redesign"]:
            replaces = entry.get("replaces")
            if (not isinstance(replaces, list) or any(fid not in earlier for fid in replaces)
                    or len(set(replaces)) != len(replaces)):
                raise Error(f"{entry['id']} is a redesign finding, whose replaces lists findings "
                            f"of earlier runs, each once: {entry!r}")
            replaced[entry["id"]] = replaces
            continue
        if "cause" not in entry:
            raise Error(f"{entry['id']} has no cause: {entry!r}")
        if entry["cause"] is None:
            continue
        if entry["cause"] not in earlier:
            raise Error(f"the cause of {entry['id']} is no finding of an earlier run: {entry!r}")
        if (not isinstance(entry.get("fix"), str) or not entry["fix"].strip()
                or not isinstance(entry.get("reverts"), bool)):
            raise Error(f"{entry['id']} has a cause but no fix or no reverts: {entry!r}")
        causes[entry["id"], finding["run"]] = {
            key: entry[key] for key in ("cause", "fix", "reverts")}
    return causes, replaced


def read_left(entries, findings, checks):
    """The link of each check whose problem a fix caused, and, for each check whose problem another
    finding of its run has, that finding, all given as a finding's ID and a run.
    """
    if not isinstance(entries, list) or not all(isinstance(e, dict) for e in entries):
        raise Error(f"left is not a list of objects: {entries!r}")
    run_of = {f["id"]: f["run"] for f in findings}
    expected = sorted((c["finding"], c["run"]) for c in checks)
    named = [(entry.get("id"), entry.get("run")) for entry in entries]
    if (not all(isinstance(fid, str) and type(number) is int for fid, number in named)
            or sorted(named) != expected):
        raise Error(f"left names {named}, not each check once: {expected}")
    causes, same = {}, {}
    for (fid, number), entry in zip(named, entries):
        if ("cause" in entry) == ("same_as" in entry):
            raise Error(f"{fid} of run {number} needs one of cause and same_as: {entry!r}")
        if "same_as" in entry:
            if not isinstance(entry["same_as"], str):
                raise Error(f"same_as is no finding ID: {entry!r}")
            same[fid, number] = (entry["same_as"], number)
        elif entry["cause"] is not None:
            if run_of.get(entry["cause"], number) >= number:
                raise Error(f"the cause of {fid} is no finding of a run before {number}: "
                            f"{entry!r}")
            if not isinstance(entry.get("fix"), str) or not entry["fix"].strip():
                raise Error(f"{fid} of run {number} has a cause but no fix: {entry!r}")
            causes[fid, number] = {"cause": entry["cause"], "fix": entry["fix"], "reverts": False}
    for node, other in same.items():
        if other in same or (other not in named and run_of.get(other[0]) != other[1]):
            raise Error(f"{node[0]} of run {node[1]} is the same as {other[0]}, which is neither a "
                        "finding that run raised nor one with a cause of its own there")
    return causes, same


def parents_of(findings, causes, same):
    """What each link leads to: its cause where a run before that of the link last left it open
    with a link, its own or that of the finding with the same problem, or else where it was raised.
    """
    raised = {f["id"]: (f["id"], f["run"]) for f in findings}
    parents = {}
    for (fid, number), link in causes.items():
        cause = link["cause"]
        stood = {at: same.get((cause, at), (cause, at))
                 for held, at in [*causes, *same] if held == cause and at < number}
        latest = max((at for at, node in stood.items() if node in causes), default=None)
        parents[fid, number] = raised[cause] if latest is None else stood[latest]
    return parents


def chain_to(node, parents):
    """The findings, each with its run, from the origin of a finding in a run to it."""
    chain = [node]
    while chain[-1] in parents:
        chain.append(parents[chain[-1]])
    return chain[::-1]


def cut_replaced(findings, parents, same, replaced):
    """Removes from parents the links that pass over a redesign finding, from a finding before it
    in a chain it replaced to a finding after it, so that chains are counted anew from it.
    """
    run_of = {f["id"]: f["run"] for f in findings}
    nodes = {*run_of.items(), *parents}
    origins = {node: chain_to(node, parents)[0] for node in nodes}
    taken = {redesign: {origins.get(same.get(node, node)) for node in {*nodes, *same}
                        if node[0] in replaces and node[1] < run_of[redesign]}
             for redesign, replaces in replaced.items()}
    passing = [node for node, parent in parents.items()
               if any(parent[1] < run_of[redesign] < node[1] and origins[node] in held
                      for redesign, held in taken.items())]
    for node in passing:
        del parents[node]


def divergences_of(findings, checks, causes, parents, same, last, not_shrinking):
    """The oscillations and, when this run has no fewer links than the one before, the chains
    across three or more runs, that end in the last run, one divergence for each origin.
    """
    by_id = {f["id"]: f for f in findings}
    order = {f["id"]: n for n, f in enumerate(findings)}
    texts = {(c["finding"], c["run"]): c["text"] for c in checks}

    def place(node):
        return node[1], node in texts, order[node[0]]

    found = {}
    for node in parents:
        if node[1] != last:
            continue
        chain = chain_to(node, parents)
        reverts = causes[node]["reverts"]
        # A link leads to an earlier run, so the runs of a chain are distinct.
        if reverts or (len(chain) >= 3 and not_shrinking):
            held = found.setdefault(chain[0], {"nodes": set(), "reverts": False})
            held["nodes"].update(chain, (left for left, other in same.items() if other == node))
            held["reverts"] = held["reverts"] or reverts
    no_link = {"cause": None, "fix": None, "reverts": False}
    shown = ("id", "severity", "location", "state", "redesign", "url")
    divergences = []
    for n, origin in enumerate(sorted(found, key=place), 1):
        members = sorted(found[origin]["nodes"], key=place)
        ids = {fid for fid, _ in members}
        divergences.append({
            "id": f"D-{n}", "kind": "oscillation" if found[origin]["reverts"] else "chain",
            "findings": [{**{key: by_id[node[0]][key] for key in shown}, "run": node[1],
                          "text": texts.get(node, by_id[node[0]]["text"]), "left": node in texts,
                          "same_as": same[node][0] if node in same else None,
                          **(causes[node] if node in parents else no_link)}
                         for node in members],
            "coverable": [f["id"] for f in findings
                          if f["id"] in ids and f["state"] in ("new", "open")]})
    return divergences


def cmd_redesign(pr_url, tmp_dir, spec_path, undo):
    """Changes the gate draft <tmp_dir>/draft.jsonl. The spec is the single object {"covers",
    "text", "approach", "location_of" | "location"}: covers lists the findings it takes the place
    of, approach is its recommendation, location_of names the covered finding of this run whose
    place it takes, and location gives the place when covers holds earlier findings alone.
    """
    pr = checked_pr(pr_url)
    path = os.path.join(tmp_dir, "draft.jsonl")
    draft = gate_draft(path)
    if draft.get("review_id"):
        raise Error(f"the post of {path} already started, so it cannot be changed")
    result = (add_redesign(pr, draft, tmp_dir, spec_path) if undo is None
              else undo_redesign(draft, undo))
    write_post_file(path, draft)
    return {"path": path, **result,
            "selected_ids": [f["id"] for f in draft["findings"] if f["selected"]],
            "prior_ids": [p["id"] for p in draft["prior"]]}


def redesign_place(pr, spec_path, spec, findings):
    """The location and placement of a redesign finding: those of the finding of this run that
    location_of names, or, when it covers earlier findings alone, the location the spec gives.
    """
    named, location = spec.get("location_of"), spec.get("location")
    if findings:
        if named not in findings or location is not None:
            raise Error(f"{spec_path}: location_of must name one of the findings of this run that "
                        f"covers holds, with no location: {named!r}")
        return findings[named]["location"], findings[named]["placement"]
    if named is not None or not isinstance(location, str) or not location.strip():
        raise Error(f"{spec_path}: covers holds no finding of this run, so location must give the "
                    f"place at the head, with no location_of: {location!r}")
    files = changed_files(pr)
    if location != "PR" and split_location(location)[0] not in files:
        raise Error(f"{spec_path}: location names no file the pull request changes: {location!r}")
    return location, placement(location, files)


def add_redesign(pr, draft, tmp_dir, spec_path):
    """Puts the redesign finding of the spec in the draft, in place of the findings it covers."""
    earlier = earlier_findings(tmp_dir)
    spec = read_json(spec_path)
    covers, texts = spec.get("covers"), [spec.get("text"), spec.get("approach")]
    if not all(isinstance(text, str) and text.strip() for text in texts):
        raise Error(f"{spec_path}: text and approach must be strings that are not blank")
    if not finding_ids_only(covers) or len(set(covers)) != len(covers):
        raise Error(f"{spec_path}: covers must list finding IDs, each once: {covers!r}")
    undecided = [fid for fid in undecided_ids(draft) if fid in covers]
    if undecided:
        raise Error(f"{spec_path}: {', '.join(undecided)} was judged withdrawn, so the user must "
                    "first decide whether it is; a redesign can cover it once its state is open")
    findings = {f["id"]: f for f in draft["findings"] if f["id"] in covers and f["selected"]
                and not f.get("redesign") and not f.get("covered_by")}
    prior = {p["id"]: p for p in draft["prior"] if p["id"] in covers and p["state"] == "open"}
    refused = [fid for fid in covers if fid not in findings and fid not in prior]
    if refused:
        raise Error(f"{spec_path}: {', '.join(refused)} is neither a selected finding, outside "
                    "redesign findings, nor an earlier finding still open")
    discussions = [fid for fid in covers
                   if is_discussion(findings.get(fid) or earlier.get(fid) or {"text": ""})]
    if discussions:
        raise Error(f"{spec_path}: {', '.join(discussions)} is an unsettled discussion, which a "
                    "redesign cannot cover")
    if not covers:
        raise Error(f"{spec_path}: covers holds no finding")
    location, placed = redesign_place(pr, spec_path, spec, findings)
    covered = [*findings.values(), *prior.values()]
    severity = min((r["severity"] for r in covered), key=list(SEVERITIES.values()).index)
    fid = next_id(severity, [*known_ids(tmp_dir)[1], *earlier,
                             *(f["id"] for f in earlier_waived(tmp_dir)),
                             *(r["id"] for key, _ in DRAFT for r in draft[key])])
    reason = labels_for(draft["lang"])["covered_by"].format(id=fid)
    for record in findings.values():
        record.update(selected=False, excluded_reason=reason, covered_by=fid)
    for record in prior.values():
        record.update(state="waived", covered_by=fid)
    blocking = any(r["blocking"] for r in covered)
    draft["findings"].append({
        "blocking": blocking, "id": fid, "doc_id": None, "severity": severity,
        "location": location, "categories": "", "placement": placed,
        "selected": True, "excluded_reason": None, "text": spec["text"],
        "recommendation": [spec["approach"]], "redesign": True, "covers": covers})
    return {"id": fid, "severity": severity, "blocking": blocking, "covers": covers}


def undo_redesign(draft, fid):
    """Takes a redesign finding out of the draft and puts back the findings it covers."""
    kept = [f for f in draft["findings"] if f["id"] != fid or not f.get("redesign")]
    if len(kept) == len(draft["findings"]):
        raise Error(f"the draft holds no redesign finding {fid}")
    draft["findings"] = kept
    restored = []
    for key, state in (("findings", {"selected": True, "excluded_reason": None}),
                       ("prior", {"state": "open"})):
        for record in draft[key]:
            if record.get("covered_by") == fid:
                del record["covered_by"]
                record.update(state)
                restored.append(record["id"])
    return {"undone": fid, "restored": restored}


def check_states(draft):
    """Refuses a state the verdict would not count."""
    unknown = [f"{p['id']} ({p['state']!r})" for p in draft["prior"]
               if p["state"] not in PRIOR_STATES]
    if unknown:
        raise Error(f"the state of {', '.join(unknown)} is none of {', '.join(PRIOR_STATES)}")


def check_covers(draft):
    """Refuses a draft in which a finding a redesign finding covers would go out or count beside
    it, or would go out nowhere because the redesign finding does not.
    """
    covered = {}
    for record in [*draft["findings"], *draft["prior"]]:
        if record.get("covered_by"):
            covered.setdefault(record["covered_by"], []).append(record)
    redesigns = {f["id"]: f for f in draft["findings"] if f.get("redesign")}
    for fid, records in covered.items():
        ids = ", ".join(r["id"] for r in records)
        if fid not in redesigns:
            raise Error(f"{ids} is marked as covered by the redesign finding {fid}, which the "
                        "draft does not hold: run draft again")
        stands = any(r["selected"] if "selected" in r else r["state"] != "waived" for r in records)
        if stands or not redesigns[fid]["selected"]:
            raise Error(f"the redesign finding {fid} and what it covers, {ids}, disagree: it must "
                        "be selected, and they neither selected nor open. To take it back, run "
                        f"redesign --undo {fid}")


def document_parts(path):
    """A review document's header lines, finding blocks and other text by severity, and tail."""
    try:
        with open(path, encoding="utf-8") as f:
            lines = [line.rstrip() for line in f.read().split("\n")]
    except OSError as e:
        raise Error(f"cannot read {path}: {e}") from None
    header, tail = [], []
    blocks = {severity: [] for severity in SEVERITIES.values()}
    others = {severity: [] for severity in SEVERITIES.values()}
    last_open = {}
    for index, line in enumerate(lines):
        opened = METADATA_OPEN_RE.fullmatch(line)
        if opened:
            last_open[opened.group(1)] = index
    section, block, block_id = None, None, None
    for index, line in enumerate(lines):
        if block is not None:
            block.append(line)
            # An end marker before the last start marker of its ID is quoted in the text.
            if (line == f"<!-- /METADATA({block_id}) -->"
                    and index > last_open.get(block_id, -1)):
                blocks[section].append((block_id, block))
                block = None
            continue
        if line.startswith("## "):
            named = SECTION_RE.fullmatch(line)
            section = named.group(1) if named else "tail"
        if section is None:
            header.append(line)
        elif section == "tail":
            tail.append(line)
        elif not line.startswith("## "):
            heading = HEADING_RE.fullmatch(line)
            if heading:
                block_id = heading.group(1)
                if severity_of(block_id) != section:
                    raise Error(f"{path}: {block_id} is under {section}")
                block = [line]
            elif line.strip() and line.strip() != "---":
                others[section].append(line)
    if block is not None:
        raise Error(f"{path}: {block_id} has no end of its metadata block")
    return header, blocks, others, tail


def renamed_block(block, old, new):
    lines = [f"### {new}{block[0][len(f'### {old}'):]}"]
    for line in block[1:]:
        if line == f"<!-- METADATA({old}) -->":
            line = f"<!-- METADATA({new}) -->"
        elif line == f"<!-- /METADATA({old}) -->":
            line = f"<!-- /METADATA({new}) -->"
        lines.append(line)
    return lines


def adr_renamed(block, document, old, new, stem, adrs, owners):
    """The block with the ADR its estimate names before the plan renamed, noted in adrs.

    The ADR takes the new ID of the finding its file name names when owners, the merged findings
    by their document and former ID, have it, else that of the first finding that names it.
    """
    start = max((i for i, line in enumerate(block) if line == f"<!-- METADATA({new}) -->"),
                default=len(block))

    def renamed(match):
        name = match.group(2)
        source = os.path.join(os.path.dirname(os.path.abspath(document)), name)
        key = os.path.normcase(source)
        if key not in adrs:
            if (not ADR_NAME_RE.fullmatch(name) or os.path.islink(source)
                    or not os.path.isfile(source)):
                raise Error(f"{document}: {old} names the ADR {name}, which is not a file next "
                            "to it")
            named = ADR_OWNER_RE.fullmatch(name)
            owner = named and owners.get((os.path.normcase(os.path.join(
                os.path.dirname(source), f"{named.group(1)}.md")), named.group(2)))
            owner = owner or {"id": new, "document": document, "was": old}
            adr = {"source": source, "name": f"{stem}-adr-{owner['id']}.md", **owner}
            if any(other["name"] == adr["name"] for other in adrs.values()):
                raise Error(f"{document}: {old} names the ADR {name}, whose copy would take the "
                            f"name {adr['name']} of another ADR's copy")
            adrs[key] = adr
        return match.group(1) + adrs[key]["name"]

    def estimate(line):
        head, plan, rest = line.partition(" — Plan: ")
        return ADR_SEGMENT_RE.sub(renamed, head, count=1) + plan + rest if plan else line

    return [*block[:start], *(estimate(line) if line.startswith("- **Estimate:** ") else line
                              for line in block[start:])]


def copied_adr(adr, output):
    path = os.path.join(os.path.dirname(os.path.abspath(output)), adr["name"])
    try:
        with open(adr["source"], encoding="utf-8", newline="") as f:
            text = f.read()
        text = text.replace(f"# ADR: {adr['was']} — ", f"# ADR: {adr['id']} — ", 1)
        text = text.replace(f"- **Source:** {os.path.basename(adr['document'])} / {adr['was']}",
                            f"- **Source:** {os.path.basename(output)} / {adr['id']}", 1)
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(text)
    except OSError as e:
        raise Error(f"cannot copy the ADR {adr['source']} to {path}: {e}") from None
    return path


def cmd_merge(pr_url, first, second, output):
    """Writes output, a review document with the findings of first and second numbered anew and a
    copy next to it of each ADR their estimates name. Where the two differ outside the findings
    and the header, the text of first stays. ids gives the document and the former ID, was, of
    each new ID.
    """
    pr = checked_pr(pr_url)
    out = os.path.normcase(os.path.abspath(output))
    if out in {os.path.normcase(os.path.abspath(p)) for p in (first, second)}:
        raise Error(f"the output {output} must differ from the documents it merges")
    reviewed, found = [], []
    for document in (first, second):
        header, findings = checked_document(pr, document)
        found.append([f["id"] for f in findings])
        trust = [m.group(1) for m in map(TRUST_BULLET_RE.fullmatch, document_parts(document)[0])
                 if m]
        reviewed.append((header.get("head_sha"), header.get("merge_base"), header.get("branch"),
                         trust))
    if reviewed[0] != reviewed[1]:
        raise Error(f"{first} and {second} do not review the same head, merge base, branch, "
                    "and trust")
    parts = [document_parts(document) for document in (first, second)]
    for document, ids, (_, blocks, _, _) in zip((first, second), found, parts):
        lost = Counter(ids) - Counter(fid for kept in blocks.values() for fid, _ in kept)
        if lost:
            raise Error(f"{document}: {', '.join(lost)} is not under a severity section")
    header = list(parts[0][0])
    while header and not header[-1].strip():
        header.pop()
    extra = [line for line in parts[1][0] if line.startswith("- **") and line not in header
             and not (PR_BULLET_RE.fullmatch(line) or BRANCH_BULLET_RE.fullmatch(line)
                      or TRUST_BULLET_RE.fullmatch(line))]
    bullets = [i for i, line in enumerate(header) if line.startswith("- **")]
    at = bullets[-1] + 1 if bullets else len(header)
    lines = [*header[:at], *extra, *header[at:], ""]
    merged = {}
    for prefix, severity in SEVERITIES.items():
        found = [(document, fid, block)
                 for document, (_, blocks, _, _) in zip((first, second), parts)
                 for fid, block in blocks[severity]]
        merged[severity] = [(f"{prefix}-{n}", *entry) for n, entry in enumerate(found, 1)]
    ids = [{"id": new, "document": document, "was": fid}
           for found in merged.values() for new, document, fid, _ in found]
    owners = {(os.path.normcase(os.path.abspath(i["document"])), i["was"]): i for i in ids}
    adrs = {}
    stem = os.path.splitext(os.path.basename(output))[0]
    for severity, found in merged.items():
        lines += [f"## {severity}", ""]
        for new, document, fid, block in found:
            lines += [*adr_renamed(renamed_block(block, fid, new), document, fid, new, stem, adrs,
                                   owners),
                      "", "---", ""]
        if not found:
            lines += [*(parts[0][2][severity] or parts[1][2][severity]), "", "---", ""]
    for line in parts[0][3]:
        count = COUNT_LINE_RE.fullmatch(line)
        if count:
            lines.append(f"{count.group(1)}{len(merged[count.group(2)])}{count.group(3)}")
        elif line.startswith("#") or not line.strip() or line.strip() == "---":
            lines.append(line)
    with open(output, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines).rstrip("\n") + "\n")
    return {"path": output, "findings": len(ids), "ids": ids,
            "adrs": [copied_adr(adr, output) for adr in adrs.values()]}


def verdict_label(draft, verdict, post=False):
    key = "post_verdict_labels" if post and "post_verdict_labels" in draft else "verdict_labels"
    labels = draft.get(key, {v: v for v in VERDICTS})
    if not isinstance(labels, dict) or not all(
            isinstance(labels.get(v), str) and len(labels[v].strip().splitlines()) == 1
            for v in VERDICTS):
        raise Error(f"malformed {key}: {labels!r}")
    return labels[verdict].strip()


def review_plan(draft, view):
    selected = [f for f in draft["findings"] if f["selected"]]
    verdict = label = post_label = None
    conflict = draft["kind"] == "gate" and view.get("mergeable") == "CONFLICTING"
    if draft["kind"] == "gate":
        open_prior = [p for p in draft["prior"]
                      if p["state"] in ("open", "undecided") and p["blocking"]]
        blocking = any(f["blocking"] for f in selected)
        verdict = "BLOCK" if blocking or open_prior or conflict else "PASS"
        label = verdict_label(draft, verdict)
        post_label = verdict_label(draft, verdict, True)
        wanted = "REQUEST_CHANGES" if verdict == "BLOCK" else "COMMENT"
    else:
        wanted = ("REQUEST_CHANGES" if any(f["severity"] in SERIOUS for f in selected)
                  else "COMMENT")
    if draft.get("force_comment"):
        wanted = "COMMENT"
    own_pr = (view.get("author") or {}).get("login") == view["viewer"]
    return {
        "event": "COMMENT" if own_pr else wanted, "wanted": wanted, "verdict": verdict,
        "label": label, "post_label": post_label, "own_pr": own_pr, "conflict": conflict,
        "selected": selected,
    }


def wording_missing(draft):
    missing = [f["id"] for f in draft["findings"] if f["selected"] and not f.get("worded")]
    missing += [p["id"] for p in draft["prior"]
                if p["note"] and p["state"] != "waived" and not p.get("worded")]
    return missing + (["overview"] if draft["kind"] == "gate" and "overview" not in draft else [])


def shown_lang(draft, post):
    return draft.get("comment_lang", draft["lang"]) if post else draft["lang"]


def shown_note(record, post):
    return (post and record.get("post_note")) or record["note"]


def result_place(record):
    """Where the result of an earlier finding's verification goes out: "thread", as a reply in the
    thread that raised it, "body", in its line of the review body, or None with none to give.
    """
    if record["state"] in ("undecided", "waived") or not record["checked"]:
        return None
    return "thread" if (record["target"] or {}).get("kind") == "thread" else "body"


def comment_url(url, target):
    return f"{url}#{ANCHORS[target['kind']]}{target['id']}"


def comment_link(url, target, labels):
    """A link to the comment that raised a finding, or "" with no such comment."""
    if not target:
        return ""
    text = labels["thread_link" if target["kind"] == "thread" else "comment_link"]
    return f"[{text}]({comment_url(url, target)})"


def prior_line(draft, record, labels, post):
    """The line of the review body that shows an earlier finding's state, or the redesign finding
    that covers it, and whether it blocks, with a link to the comment that raised it while it stays
    open, and its note when its result goes out here.
    """
    icon = {"verified": "✅", "waived": "➖"}.get(record["state"], "💬")
    waived = (labels["covered_by"].format(id=record["covered_by"]) if record.get("covered_by")
              else labels["waived"])
    state = {"verified": labels["resolved"], "waived": waived,
             "undecided": labels["withdrawal_unconfirmed"]}.get(
        record["state"], labels["unresolved" if record["checked"] else "not_verified"])
    link = (comment_link(draft.get("url"), record["target"], labels)
            if record["state"] in ("open", "undecided") else "")
    note = shown_note(record, post) if result_place(record) == "body" else ""
    shown = " — ".join(part for part in (state, link, note) if part)
    return f"- {icon} **{record['id']}**{blocking_mark(record['blocking'], labels)}: {shown}"


def review_body(draft, plan, body_findings, post):
    lang = shown_lang(draft, post)
    labels = labels_for(lang)
    lines = []
    short = draft["head_sha"][:SHORT_SHA]
    if plan["verdict"]:
        label = plan["post_label"] if post else plan["label"]
        lines += [f"## {labels['gate']}: {label}", "", short, ""]
        if draft.get("since"):
            lines += [labels["since"].format(sha=draft["since"][:SHORT_SHA]), ""]
        if plan["conflict"]:
            lines += [labels["conflict"], ""]
        overview = (post and draft.get("post_overview")) or draft.get("overview")
        if overview:
            lines += [overview, ""]
    counts = [f"{name} {sum(f['severity'] == name for f in plan['selected'])}"
              for name in ("Critical", "Major", "Minor", "Info")
              if any(f["severity"] == name for f in plan["selected"])]
    if counts and not plan["verdict"]:
        lines += [f"{labels['findings']}: {' / '.join(counts)} ({short})", ""]
    elif counts:
        lines += [f"{labels['findings']}: {' / '.join(counts)}", ""]
    if draft["prior"]:
        lines += [f"### {labels['prior']}", ""]
        lines += [prior_line(draft, p, labels, post) for p in draft["prior"]]
        lines.append("")
    if body_findings:
        lines += [f"### {labels['out_of_diff']}", ""]
        for f in body_findings:
            lines += [finding_block(comment_view(f, post), lang, True), ""]
    return "\n".join(lines).strip()


def messages(draft, plan, post):
    """Each text a draft sends, in the preview's wording or, with post, in the one that goes out:
    the comment of each selected finding and the reply to each earlier one, by ID, and then the
    review body, as body, which holds the findings with no comment of their own.
    """
    lang = shown_lang(draft, post)
    in_body = [f for f in plan["selected"] if f["placement"] == "body"]
    comments = {f["id"]: finding_block(comment_view(f, post), lang, f["placement"] == "file")
                for f in plan["selected"] if f["placement"] != "body"}
    return {**comments, **gate_replies(draft, post),
            "body": review_body(draft, plan, in_body, post)}


def checked_size(text, what):
    if len(text) > BODY_LIMIT:
        raise Error(f"{what} is {len(text)} characters, past GitHub's limit; leave some "
                    "out or shorten the text")
    return text


def undecided_section(draft, labels):
    """The lines of the preview that put the undecided findings to the user, if any."""
    records = [p for p in draft["prior"] if p["state"] == "undecided"]
    if not records:
        return []
    lines = [f"## {labels['undecided']}", ""]
    for p in records:
        lines += [f"- **{p['id']}**{blocking_mark(p['blocking'], labels)} "
                  f"`{document_location(p['location'])}`: {document_text(p['text'])}",
                  f"  - {basis_line(p, labels)}"]
        if p["note"]:
            lines.append(f"  - {labels['check_note']}: {document_text(p['note'])}")
    return [*lines, "", labels["undecided_gate"], ""]


def basis_line(record, labels):
    return f"{labels['withdrawal_basis']}: {document_text(record['withdrawal']) or '—'}"


def preview_review(draft, plan, post):
    labels = labels_for(shown_lang(draft, post))
    texts = messages(draft, plan, post)
    lines = []
    if plan["verdict"]:
        label = plan["post_label"] if post else plan["label"]
        lines += [f"**{labels['gate']}: {label}**", ""]
    lines += [f"**{labels['event']}:** {plan['event']}", ""]
    if plan["own_pr"] and plan["wanted"] != plan["event"]:
        lines += [labels["own_pr"], ""]
    if draft.get("comment_lang"):
        lines += [f"**{labels['comment_lang']}:** {draft['comment_lang']}", ""]
    if not post:
        lines += undecided_section(draft, labels)
    lines += [f"## {labels['body']}", "", texts["body"], ""]
    for place in ("inline", "file"):
        placed = [f for f in plan["selected"] if f["placement"] == place]
        if placed:
            lines += [f"## {labels[place]}", ""]
        for f in placed:
            lines += [f"`{f['location']}`", "", texts[f["id"]], ""]
    replied = [p for p in draft["prior"] if result_place(p) == "thread"]
    if replied:
        lines += [f"## {labels['replies']}", ""]
    for p in replied:
        lines += [comment_link(draft["url"], p["target"], labels), "", texts[p["id"]], ""]
    excluded = [f for f in draft["findings"] if not f["selected"]]
    if excluded and not post:
        lines += [f"## {labels['excluded']}", ""]
        for blocking in (True, False):
            mark = f"{ATTENTION} " if blocking else ""
            lines += [f"- {mark}**{f['id']}** `{f['location']}`: {f['excluded_reason'] or ''}"
                      for f in excluded if (f["severity"] in SERIOUS) == blocking]
    if draft.get("waived") and not post:
        lines += ["", f"## {labels['waived_earlier']}", ""]
        lines += [waived_line(f) for f in draft["waived"]]
    return "\n".join(lines) + "\n", {
        "event": plan["event"], "verdict": plan["verdict"], "own_pr": plan["own_pr"],
        "selected": len(plan["selected"]), "comment_lang": draft.get("comment_lang"),
        "wording_missing": wording_missing(draft), "undecided": undecided_ids(draft),
    }


def finding_ids_only(value):
    return isinstance(value, list) and all(
        isinstance(fid, str) and FINDING_ID_RE.fullmatch(fid) for fid in value)


def validated_replies(data):
    replies = data["replies"]
    for entry in replies:
        if not isinstance(entry, dict) or entry.get("kind") not in REPLY_KINDS:
            raise Error(f"malformed reply: {entry!r}")
        target = entry.get("target_id")
        valid_target = target is None if entry["kind"] == "issue" else (
            isinstance(target, int) and not isinstance(target, bool))
        body = entry.get("body")
        if not valid_target or not isinstance(body, str) or not body.strip():
            raise Error(f"malformed reply: {entry!r}")
        entry.setdefault("selected", True)
        ids = entry.setdefault("finding_ids", [])
        verified = entry.setdefault("verified", [])
        if (not finding_ids_only(ids) or not finding_ids_only(verified) or set(verified) - set(ids)
                or not valid_results(entry) or not valid_withdrawal(data, entry)):
            raise Error(f"malformed reply: {entry!r}")
    unsent = [reply_name(index, entry) for index, entry in enumerate(replies)
              if entry.get("waived") and not entry["selected"]]
    if unsent:
        raise Error(f"{', '.join(unsent)} would not go out, so nothing would record that the "
                    "finding is waived: set selected to true as well, or waived back to false")
    return replies


def valid_withdrawal(data, entry):
    """Whether a reply that asks the user about a withdrawal, if it is one, holds what its waived
    text is made of: one finding, not verified, its result, and the language of the preview.
    """
    if "withdrawal" not in entry and "waived" not in entry:
        return True
    return (isinstance(entry.get("withdrawal"), str) and isinstance(entry.get("waived"), bool)
            and "results" in entry and len(entry["finding_ids"]) == 1 and not entry["verified"]
            and data.get("lang") in LABELS)


def valid_results(entry):
    """Whether the results replies recorded, if any, name the reply's findings in order, each with
    its heading, a result sentence that names the commit, and a quote or null; the results of
    findings taken out of finding_ids are not checked.
    """
    if "results" not in entry:
        return True
    commit, results = entry.get("commit"), entry["results"]
    if not (isinstance(commit, str) and re.fullmatch(r"[0-9a-f]+", commit)
            and isinstance(results, list) and all(isinstance(r, dict) for r in results)):
        return False
    current = current_results(entry)
    if [r["id"] for r in current] != entry["finding_ids"]:
        return False
    return all(
        isinstance(r.get("head"), str) and RESULT_HEADING_RE.fullmatch(r["head"])
        and r["head"].endswith(f"**{severity_of(r['id'])} {r['id']}**")
        and isinstance(r.get("result"), str) and commit in r["result"]
        and (r.get("quote") is None or isinstance(r["quote"], str) and r["quote"].strip() != "")
        for r in current)


def current_results(entry):
    """The results of the findings the reply still names, in order."""
    return [r for r in entry["results"] if r.get("id") in entry["finding_ids"]]


def masked_code(visible):
    """Visible text with each piece of code replaced by as many backticks, which keeps the offsets
    and leaves no line start inside code.
    """
    # Only code still matches in visible text.
    return replace_pieces(visible, lambda piece, is_code: "`" * len(piece))


def quote_line(text):
    """The last line of a text that is a quote outside code, or None."""
    visible = without_comments(text).replace("\r\n", "\n")
    starts = [m.start() for m in re.finditer(r"^> .*\S", masked_code(visible), re.M)]
    return visible[starts[-1]:].split("\n", 1)[0].rstrip() if starts else None


def waived_text(data, entry, post):
    """The result that records that the user waived the finding of a reply. Its quote tells later
    runs which problem it speaks of when the comment that raised the finding shows no ID.
    """
    labels = labels_for(shown_lang(data, post))
    fid, result = entry["finding_ids"][0], current_results(entry)[0]
    quote = (post and quote_line(entry.get("post_body") or "")) or result["quote"]
    text = (f"➖ **{severity_of(fid)} {fid}**: "
            f"{labels['waived_result'].format(sha=entry['commit'])}")
    return f"{text}\n\n{quote}" if quote else text


def reply_text(data, entry, post):
    if entry.get("waived"):
        return waived_text(data, entry, post)
    return (post and entry.get("post_body")) or entry["body"]


def shown_reply(data, entry, post):
    """The reply's wording, with a heading for each finding ID it does not show."""
    text = reply_text(data, entry, post)
    headings = [f"**{severity_of(fid)} {fid}**" for fid in dict.fromkeys(entry["finding_ids"])]
    missing = [heading for heading in headings if heading not in text]
    return f"{', '.join(missing)}: {text}" if missing else text


def reply_marks(data, reply):
    """The IDs of the blocking marks the reply would show, previewed or posted, and the fields of
    its wording that hold them.
    """
    ids, fields = [], []
    for field, post in (("body", False), ("post_body", True)):
        if post and not reply.get("post_body"):
            continue
        shown = marks_in(shown_reply(data, reply, post))
        if shown:
            fields.append(field)
            ids += [fid for fid, _ in shown]
    return list(dict.fromkeys(ids)), fields


def reply_name(index, reply):
    target = "" if reply["target_id"] is None else f" {reply['target_id']}"
    return f"reply {index} ({reply['kind']}{target})"


def check_reply_marks(data):
    """Refuses replies of which one that would go out shows a blocking mark, naming them all."""
    refused = []
    for index, reply in enumerate(validated_replies(data)):
        ids, fields = reply_marks(data, reply) if reply["selected"] else ([], [])
        if ids:
            refused.append(f"{reply_name(index, reply)} would show blocking marks for "
                           f"{', '.join(ids)} in its {', '.join(fields)}")
    if refused:
        raise Error(f"{'; '.join(refused)}: reword them or put the marks in backticks")


def preview_replies(pr, data, viewer, post):
    replies = validated_replies(data)
    undecided = [e for e in replies if "withdrawal" in e and not e["selected"]]
    lines = []
    for entry in replies:
        state = "" if entry["selected"] else " (not selected)"
        target = "" if entry["target_id"] is None else f" {entry['target_id']}"
        ids = ", ".join(entry["finding_ids"])
        lines += [f"## {entry['kind']}{target}{state}", "", f"Findings: {ids}", ""]
        if "withdrawal" in entry and not post:
            labels = labels_for(data["lang"])
            lines += [basis_line(entry, labels), ""]
            if entry in undecided:
                lines += [labels["undecided_reply"], ""]
        if entry["verified"]:
            lines += [f"Verified: {', '.join(entry['verified'])}", ""]
        author = reply_author(pr, entry, viewer) if entry["selected"] else None
        if author:
            lines += [f"Mentions: @{author}", ""]
        lines += [shown_reply(data, entry, post), ""]
    return "\n".join(lines), {"replies": sum(e["selected"] for e in replies),
                              "comment_lang": data.get("comment_lang"),
                              "undecided": [e["finding_ids"][0] for e in undecided]}


def post_differs(data, plan=None):
    """The names messages gives, for a draft, or the IDs, for a replies file, of what goes out, or
    would once the user decides, in other wording than the preview's.
    """
    if is_draft(data):
        shown, sent = messages(data, plan, False), messages(data, plan, True)
        return [name for name, text in shown.items() if sent[name] != text]
    ids = []
    for entry in data["replies"]:
        if ((entry["selected"] or "withdrawal" in entry)
                and reply_text(data, entry, True) != reply_text(data, entry, False)):
            ids += entry["finding_ids"] or [f"{entry['kind']} {entry['target_id']}"]
    return list(dict.fromkeys(ids))


def content_digest(data, plan=None):
    """The SHA-256 of all that decides what goes out: every field of the file but PROGRESS and, for
    a draft, what its plan takes from the pull request.
    """
    content = [{key: value for key, value in line.items() if key not in PROGRESS}
               for line in post_lines(data)]
    if plan:
        content.append({key: plan[key] for key in ("event", "verdict", "conflict")})
    return hashlib.sha256(json.dumps(content, sort_keys=True).encode("utf-8")).hexdigest()


def refuse_unpreviewed(data, plan=None):
    if data.get("previewed") != content_digest(data, plan):
        raise Error("what post would send is not what the last preview showed: preview it again")


def cmd_preview(pr_url, path):
    """Writes <path minus .jsonl>-preview.md, what post would send in the preview's language, and
    <path minus .jsonl>-post.md, the same in the wording that goes out, which post_differs
    compares. undecided lists the findings judged withdrawn that wait for the user's decision.
    Records in the file, as previewed, the digest by which post refuses to send anything else.
    """
    pr = checked_pr(pr_url)
    data = read_post_file(path)
    if data.get("review_id"):
        raise Error(f"this post already started: check {pr.url} and run the skill again from the "
                    "start")
    plan = None
    if is_draft(data):
        check_states(data)
        check_covers(data)
        if not wording_missing(data):
            check_marks(data)
        plan = review_plan(data, view_for_draft(pr, data))
        text, summary = preview_review(data, plan, False)
        post_text, _ = preview_review(data, plan, True)
    else:
        check_reply_marks(data)
        viewer = view_pr(pr, require_open=False)["viewer"]
        text, summary = preview_replies(pr, data, viewer, False)
        post_text, _ = preview_replies(pr, data, viewer, True)
    stem = re.sub(r"\.jsonl$", "", path)
    paths = {"preview_path": stem + "-preview.md", "post_preview_path": stem + "-post.md"}
    for name, content in (("preview_path", text), ("post_preview_path", post_text)):
        with open(paths[name], "w", encoding="utf-8", newline="\n") as f:
            f.write(content)
    data["previewed"] = content_digest(data, plan)
    write_post_file(path, data)
    return {**paths, **summary, "post_differs": post_differs(data, plan)}


def merge_wording(data, wording):
    overview = {k: wording[k] for k in OVERVIEW_WORDING if k in wording}
    if overview and data["kind"] != "gate":
        raise Error("an overview is only for a gate draft")
    if not all(isinstance(v, str) for v in overview.values()):
        raise Error(f"malformed overview: {overview!r}")
    for entry in wording.get("findings", []):
        if not isinstance(entry, dict):
            raise Error(f"malformed wording: {entry!r}")
        known = [(kind, e) for kind in ("findings", "prior") for e in data[kind]
                 if e["id"] == entry.get("id")]
        values = {k: entry[k] for k in FINDING_WORDING if k in entry}
        if not known or not all(isinstance(v, str) for v in values.values()):
            raise Error(f"malformed wording: {entry!r}")
        kind, record = known[0]
        for field in ("text", "note"):
            if field in values and field != replaceable(kind, record):
                raise Error(f"malformed wording: {record['id']} has no {field} to replace: "
                            f"{entry!r}")
            if field in values and not values[field].strip():
                raise Error(f"malformed wording: {field} is blank: {entry!r}")
        # A result line holds note and post_note, and a heading post_categories.
        for field in ("note", "post_note", "post_categories"):
            if field in values and ("\n" in values[field] or "\r" in values[field]):
                raise Error(f"malformed wording: {field} holds a line break: {entry!r}")
        record.update(values, worded=True)
    data.update(overview)
    check_marks(data)


def check_marks(draft):
    """Refuses wording under which a comment or the review body, previewed or posted, would show, or
    have blocking_marks read, other blocking marks than the draft's, with every selected finding in
    the body, or a verification reply of a gate draft would show any.
    """
    selected = [f for f in draft["findings"] if f["selected"]]
    plan = {"verdict": "PASS" if draft["kind"] == "gate" else None, "label": "PASS",
            "post_label": "PASS", "conflict": False, "selected": selected}
    for post in (False, True):
        lang = shown_lang(draft, post)
        labels = labels_for(lang)
        for f in selected:
            for with_location in (False, True):
                block = finding_block(comment_view(f, post), lang, with_location)
                for found in (marks_in(block), raised_mark(block)):
                    refuse_marks(found, drafted_marks([f], labels), f"the comment of {f['id']}",
                                 post)
        results = drafted_marks(draft["prior"], labels, True)
        raised = drafted_marks(selected, labels)
        body = review_body(draft, plan, selected, post)
        read_results, read_raised = review_marks(body)
        for found, expected in ((marks_in(body), results + raised), (read_results, results),
                                (read_raised, raised)):
            refuse_marks(found, expected, "the review body", post)
        for fid, reply in gate_replies(draft, post).items():
            refuse_marks(marks_in(reply), [], f"the reply to {fid}", post)


def drafted_marks(records, labels, always=False):
    """The marks the records' blocking puts in what goes out, in order; a finding without blocking
    shows none, unless always.
    """
    return [(r["id"], labels["blocking" if r["blocking"] else "non_blocking"])
            for r in records if always or "blocking" in r]


def refuse_marks(found, expected, where, post):
    if found == expected:
        return
    extra, lacking = Counter(found) - Counter(expected), Counter(expected) - Counter(found)
    ids = list(dict.fromkeys(fid for fid, _ in [*extra, *lacking])) or [fid for fid, _ in found]
    raise Error(f"malformed wording: {where}, as {'posted' if post else 'previewed'}, would show "
                f"other blocking marks than the draft's for {', '.join(ids)}")


def replaceable(kind, record):
    """The field of a draft's findings or prior record that wording may replace, if any."""
    if kind == "findings":
        return "text"
    return "note" if record["note"] else None


def merge_reply_wording(data, wording):
    replies = validated_replies(data)
    for entry in wording.get("replies", []):
        index = entry.get("index") if isinstance(entry, dict) else None
        valid = type(index) is int and 0 <= index < len(replies)
        values = {k: entry[k] for k in REPLY_WORDING if k in entry} if valid else {}
        if not values or not all(isinstance(v, str) for v in values.values()):
            raise Error(f"malformed wording: {entry!r}")
        if "body" in values and not values["body"].strip():
            raise Error(f"malformed wording: body is blank: {entry!r}")
        reply = replies[index]
        if "results" in reply:
            for field, text in values.items():
                check_results(reply, index, field, text)
        reply.update(values)
        ids, _ = reply_marks(data, reply)
        if ids:
            raise Error(f"malformed wording: reply {index} would show blocking marks for "
                        f"{', '.join(ids)}")


def check_results(reply, index, field, text):
    """Refuses a rewrite of a verification reply that drops what replies wrote of a result: body
    keeps each heading with its result sentence at the start of a line, and each quote, and
    post_body, which may be translated, each heading and the commit, and a quote when the reply has
    a withdrawal, which waived_text takes it from. Either shows the headings in order, with no
    other, counting only those that start a line outside code, after any indent or list marker.
    """
    visible = without_comments(text).replace("\r\n", "\n")
    masked = masked_code(visible)
    results = current_results(reply)
    found = list(RESULT_LINE_RE.finditer(masked))
    heads = [r["head"] for r in results]
    if [m.group(1) for m in found] != heads:
        raise Error(f"malformed wording: the {field} of reply {index} shows the result headings "
                    f"{[m.group(1) for m in found]}, not {heads}")
    starts = [m.start(1) for m in found] + [len(visible)]
    for result, start, end in zip(results, starts, starts[1:]):
        segment = visible[start:end]
        quote = result.get("quote") and without_comments(result["quote"]).rstrip()
        if field == "post_body":
            lost = None if reply["commit"] in segment else f"the commit {reply['commit']}"
            if quote and "withdrawal" in reply and not quote_line(text):
                lost = lost or "its quote"
        elif f"\n{result['head']}: {result['result']}" not in f"\n{visible}":
            lost = "its result sentence at the start of a line"
        elif quote and f"\n{quote}" not in f"\n{segment}":
            lost = "its quote"
        else:
            lost = None
        if lost:
            raise Error(f"malformed wording: the {field} of reply {index} drops {lost} for "
                        f"{result['id']}")


def merge_wording_file(data, name):
    wording = read_json(name)
    lang = wording.get("comment_lang") if isinstance(wording, dict) else None
    if not isinstance(lang, str) or not COMMENT_LANG_RE.fullmatch(lang):
        raise Error(f"{name} has no valid comment_lang")
    if data.get("comment_lang", lang) != lang:
        raise Error(f"{name} names another comment language than {data['comment_lang']}")
    data["comment_lang"] = lang
    for key in ("findings", "replies"):
        if not isinstance(wording.get(key, []), list):
            raise Error(f"malformed wording in {name}: {key} is not a list")
    if is_draft(data):
        merge_wording(data, wording)
    else:
        merge_reply_wording(data, wording)


def cmd_wording(pr_url, path):
    """Merges every wording-*.jsonl next to path into the draft or the replies file at path, all or
    none, and removes them, so that a later run cannot undo an edit to the file. Each is a single
    object:

        comment_lang  the language comments go out in
        findings      [{"id", ...}] with summary, the recommendation for people, text, and, for an
                      earlier finding with a note, note, in the preview's language, and post_text,
                      post_summary, post_categories, and post_note, the wording that goes out when
                      it differs from the preview's
        overview, post_overview
                      for a gate draft, what the review body shows after the verdict
        replies       [{"index", "body", "post_body"}], by the index among the reply records

    missing names what no wording has covered yet.
    """
    checked_pr(pr_url)
    data = read_post_file(path)
    if not is_draft(data):
        validated_replies(data)
    directory = glob.escape(os.path.dirname(path) or ".")
    names = sorted(glob.glob(os.path.join(directory, "wording-*.jsonl")))
    for name in names:
        try:
            merge_wording_file(data, name)
        except Error as e:
            os.remove(name)
            raise Error(f"{os.path.basename(name)}: {e}") from None
    write_post_file(path, data)
    for name in names:
        os.remove(name)
    missing = wording_missing(data) if is_draft(data) else []
    return {"path": path, "comment_lang": data.get("comment_lang"), "missing": missing}


def add_reply(pr, review_id, thread, body):
    graphql(pr, ADD_REPLY, input={"pullRequestReviewId": review_id,
                                  "pullRequestReviewThreadId": thread, "body": body})


def add_thread(pr, review_id, finding, draft, as_file):
    body = finding_block(comment_view(finding, True), draft["comment_lang"], as_file)
    path, line = split_location(finding["location"])
    fields = {"pullRequestReviewId": review_id, "path": path, "body": body}
    if as_file:
        fields["subjectType"] = "FILE"
    else:
        fields.update(subjectType="LINE", line=line, side="RIGHT")
    graphql(pr, ADD_THREAD, input=fields)


def settle_review(pr, path, data):
    """What came of the review the data records: its URL when it went out, or None when it was
    pending, now deleted and dropped from the data. Raises when neither is sure, as when GitHub
    does not find it.
    """
    review_id = data["review_id"]
    try:
        node = graphql(pr, REVIEW_STATE, id=review_id)["node"] or {}
        if not node.get("state"):
            raise Error("GitHub did not report its state")
        if node["state"] != "PENDING":
            return node.get("url") or pr.url
        graphql(pr, DELETE_REVIEW, input={"pullRequestReviewId": review_id})
        del data["review_id"]
        write_post_file(path, data)
    except Exception as e:
        raise Error(f"whether the review went out is unknown ({e}): check {pr.url}, discard any "
                    "pending review left there, and run the skill again from the start") from None
    return None


def same_text(left, right):
    normalized = [(text or "").replace("\r\n", "\n").strip() for text in (left, right)]
    return normalized[0] == normalized[1]


def confirm_review(pr, review_id, url, event, body, comments):
    try:
        node = graphql(pr, REVIEW_STATE, id=review_id).get("node") or {}
    except Error as e:
        raise Error(f"the review at {url} went out but could not be read back: {e}") from None
    problems = []
    if node.get("state") != SUBMITTED_STATES.get(event):
        problems.append(f"state {node.get('state')} for {event}")
    if not same_text(node.get("body"), body):
        problems.append("another body")
    found = (node.get("comments") or {}).get("totalCount")
    if found != comments:
        problems.append(f"{found} comments of {comments}")
    if problems:
        raise Error(f"the review at {url} went out but reads back with {', '.join(problems)}")


def refuse_posted(pr, path, data):
    """Refuses a file whose review went out, and deletes a review a stopped run left pending."""
    posted = settle_review(pr, path, data) if data.get("review_id") else None
    if posted:
        raise Error(f"this review was already posted: {posted}")


def submit_review(pr, path, data, view, event, fill, commit=None):
    """Sends one review, all of it or nothing: fill adds the comments to the pending review whose ID
    it takes and returns the body and the number of comments, and submitting publishes them. The
    data holds review_id meanwhile, by which a failed call or a rerun finds out what came of the
    review. Returns its URL and the error of a failed call it went out despite, or None.
    """
    fields = {"pullRequestId": view["id"]}
    if commit:
        fields["commitOID"] = commit
    try:
        created = graphql(pr, ADD_REVIEW, input=fields)
        review_id = created["addPullRequestReview"]["pullRequestReview"]["id"]
    except Exception as e:
        raise Error(f"{e}; nothing was posted; a pending review of yours may be in the way, left "
                    "by an earlier post or one you are still writing: discard it on GitHub and "
                    "post again") from None
    try:
        data["review_id"] = review_id
        write_post_file(path, data)
        body, count = fill(review_id)
        submitted = graphql(pr, SUBMIT_REVIEW, input={
            "pullRequestReviewId": review_id, "event": event, "body": body})
        url = submitted["submitPullRequestReview"]["pullRequestReview"]["url"]
    except Exception as e:
        # GitHub can apply a submit whose response fails.
        try:
            url = settle_review(pr, path, data)
        except Error as unsettled:
            raise Error(f"{e}; {unsettled}") from None
        if not url:
            raise Error(f"{e}; nothing was posted") from None
        return url, str(e)
    confirm_review(pr, review_id, url, event, body, count)
    return url, None


def post_review(pr, path, draft):
    """Sends a draft: its findings and, for a gate draft, the replies."""
    if (draft.get("url") or "").casefold() != pr.url.casefold():
        raise Error(f"{path} is not a draft of {pr.url}")
    refuse_posted(pr, path, draft)
    view = view_for_draft(pr, draft)
    if view["headRefOid"] != draft["head_sha"]:
        raise Error(f"the pull request moved past the reviewed head {draft['head_sha']} to "
                    f"{view['headRefOid']}; run the skill again")
    moved = draft["kind"] == "gate" and base_moved(pr, view, draft.get("merge_base"),
                                                   draft.get("since"))
    if moved:
        raise base_moved_error(moved)
    plan = review_plan(draft, view)
    if not plan["selected"] and draft["kind"] != "gate":
        raise Error("no finding is selected")
    missing = wording_missing(draft)
    if not draft.get("comment_lang") or missing:
        raise Error(f"the wording is not complete, run gh-review.py wording first: {missing}")
    refuse_unpreviewed(draft, plan)
    texts = messages(draft, plan, True)
    for name, text in texts.items():
        checked_size(text, name)
    threads = reply_threads(pr, draft)
    to_body, fallbacks = [], []
    counts = {"inline": 0, "file": 0, "replies": 0}

    def fill(review_id):
        for finding in plan["selected"]:
            place = finding["placement"]
            if place == "body":
                to_body.append(finding)
                continue
            if place == "inline":
                try:
                    add_thread(pr, review_id, finding, draft, False)
                    counts["inline"] += 1
                    continue
                except Rejected:
                    fallbacks.append(finding["id"])
            try:
                add_thread(pr, review_id, finding, draft, True)
                counts["file"] += 1
            except Rejected:
                if place == "file":
                    fallbacks.append(finding["id"])
                to_body.append(finding)
        for fid, thread in threads.items():
            add_reply(pr, review_id, thread, texts[fid])
            counts["replies"] += 1
        body = checked_size(review_body(draft, plan, to_body, True), "the review body")
        return body, sum(counts.values())

    url, recovered = submit_review(pr, path, draft, view, plan["event"], fill, draft["head_sha"])
    return {
        "review_url": url,
        "event": plan["event"], "verdict": plan["verdict"], "own_pr": plan["own_pr"],
        **counts, "body": len(to_body),
        "fallbacks": fallbacks, "recovered_from": recovered, "confirmed": recovered is None,
    }


def belongs(pr, url, kind):
    tail = f"/repos/{pr.repo}/{kind}/{pr.number}"
    return (url or "").rstrip("/").casefold().endswith(tail.casefold())


def not_on_pr(pr, comment_id):
    return Error(f"comment {comment_id} is not on PR #{pr.number}; "
                 "for a renamed repository, use its current URL")


def reply_author(pr, entry, viewer):
    if entry["kind"] == "review":
        target = rest_get(pr, f"repos/{pr.repo}/pulls/{pr.number}/reviews/{entry['target_id']}")
    elif entry["kind"] == "issue_comment":
        target = rest_get(pr, f"repos/{pr.repo}/issues/comments/{entry['target_id']}")
        if not belongs(pr, target.get("issue_url"), "issues"):
            raise not_on_pr(pr, entry["target_id"])
    else:
        return None
    user = target.get("user") or {}
    login = user.get("login") or ""
    # A mention can make a bot act, and a bot's login names no account that is sure to be its own.
    if user.get("type") == "Bot" or login.endswith("[bot]"):
        return None
    return login if login and login != viewer else None


def post_replies(pr, path, data):
    """Sends the selected replies as one comment review: those to threads as its comments, and the
    others, joined in the order of the file, as its body.
    """
    refuse_posted(pr, path, data)
    replies = [(index, entry) for index, entry in enumerate(validated_replies(data))
               if entry["selected"]]
    if not replies:
        raise Error("no reply is selected")
    if not data.get("comment_lang"):
        raise Error("the wording is not complete, run gh-review.py wording first")
    refuse_unpreviewed(data)
    view = view_pr(pr, require_open=False)
    in_threads, outside = [], []
    for index, entry in replies:
        text = shown_reply(data, entry, True)
        if entry["kind"] == "thread":
            name = reply_name(index, entry)
            in_threads.append((name, entry["target_id"], checked_size(text, name)))
        else:
            author = reply_author(pr, entry, view["viewer"])
            outside.append(f"@{author} {text}" if author else text)
    body = checked_size("\n\n".join(outside), "the review body")
    threads = thread_ids(pr, [target for _, target, _ in in_threads])
    lost = [name for name, target, _ in in_threads if target not in threads]
    if lost:
        raise Error(f"no thread of {pr.url} holds the comment answered by {', '.join(lost)}; leave "
                    "them out or run the skill again")

    def fill(review_id):
        for _, target, text in in_threads:
            add_reply(pr, review_id, threads[target], text)
        return body, len(in_threads)

    url, recovered = submit_review(pr, path, data, view, "COMMENT", fill)
    return {"review_url": url, "replies": len(in_threads), "body": len(outside),
            "recovered_from": recovered, "confirmed": recovered is None}


def base_changed_after(pr, moment):
    """Whether the base branch was changed, force-pushed, or deleted at or after moment, an ISO 8601
    UTC timestamp, counting a timeline too long for one page as changed.
    """
    data = graphql(pr, BASE_CHANGES, owner=pr.owner, name=pr.name, number=pr.number)
    events = data["repository"]["pullRequest"]["timelineItems"]
    return (events["pageInfo"]["hasNextPage"]
            or any(node["createdAt"] >= moment for node in events["nodes"]))


def comparison(pr, base, head):
    """GitHub's comparison of two commits, or None when it does not find them."""
    try:
        return rest_get(pr, f"repos/{pr.repo}/compare/{base}...{head}")
    except Error as e:
        if "(HTTP 404)" not in str(e):
            raise
        return None


def contains_base(compare):
    """Whether a comparison shows that its head contains its base."""
    return compare is not None and compare.get("status") in ("ahead", "identical")


def commit_on_pr(pr, sha, head):
    return sha == head or contains_base(comparison(pr, sha, head))


def pushed_state(pr, commits_path):
    commits = read_records(commits_path, FIX_COMMITS)["commits"]
    head = view_pr(pr, require_open=False)["headRefOid"]
    tip = commits[0]["sha"] if commits else None
    return {"pushed": tip is None or commit_on_pr(pr, tip, head), "head_sha": head, "tip": tip}


def cmd_pushed(pr_url, commits_path):
    return pushed_state(checked_pr(pr_url), commits_path)


def cmd_post(pr_url, path, commits_path):
    """Sends the draft or the replies file at path as one review, all of it or nothing, and reads it
    back. confirmed is false for a review that went out although a call failed, which is not read
    back. With commits_path, what fixes wrote, nothing goes out until the pull request contains
    those commits.
    """
    pr = checked_pr(pr_url)
    data = read_post_file(path)
    if commits_path:
        if is_draft(data) or any(e["verified"] for e in validated_replies(data)):
            raise Error(f"--commits sends only replies that mark nothing verified: {path} holds "
                        "findings or a verified reply")
        if not pushed_state(pr, commits_path)["pushed"]:
            raise Error("the pull request does not contain the fix commits yet; push them first")
    return post_review(pr, path, data) if is_draft(data) else post_replies(pr, path, data)


def cmd_comments(pr_url, tmp_dir):
    """Writes <tmp_dir>/comments.jsonl, a record file with viewer in the metadata line:

        review_comment  id, in_reply_to, author, path, line, created_at, body
        review          id, author, state, submitted_at, body
        issue_comment   id, author, created_at, body
    """
    pr = checked_pr(pr_url)
    view = view_pr(pr, require_open=False)
    viewer = view["viewer"]
    reviews, comments, issue_comments = visible_comments(pr)
    path = os.path.join(tmp_dir, "comments.jsonl")
    write_records(path, {
        "viewer": viewer,
        "review_comments": [
            {"id": c.get("id"), "in_reply_to": c.get("in_reply_to_id"),
             "author": comment_author(c), "path": c.get("path"),
             "line": c.get("line") or c.get("original_line"), "created_at": c.get("created_at"),
             "body": visible_body(c)}
            for c in comments],
        "reviews": [{"id": r.get("id"), "author": comment_author(r), "state": r.get("state"),
                     "submitted_at": r.get("submitted_at"), "body": visible_body(r)}
                    for r in reviews if visible_body(r)],
        "issue_comments": [
            {"id": c.get("id"), "author": comment_author(c), "created_at": c.get("created_at"),
             "body": visible_body(c)}
            for c in issue_comments],
    }, COMMENTS)
    return {"path": path, "pr_body_path": write_pr_body(tmp_dir, view)}


def review_threads(pr):
    """The review threads, each with its node ID and whether it is resolved, by the ID of each of
    their first 100 comments.
    """
    threads, cursor = {}, None
    for _ in range(MAX_PAGES):
        data = graphql(pr, REVIEW_THREADS, owner=pr.owner, name=pr.name, number=pr.number,
                       cursor=cursor)
        page = data["repository"]["pullRequest"]["reviewThreads"]
        for thread in page["nodes"]:
            threads.update((c["databaseId"], thread) for c in thread["comments"]["nodes"])
        if not page["pageInfo"]["hasNextPage"]:
            break
        cursor = page["pageInfo"]["endCursor"]
    return threads


def thread_ids(pr, comment_ids):
    """The node ID of the thread that holds each review comment, by comment ID. A comment that
    no thread holds is left out.
    """
    threads = review_threads(pr) if comment_ids else {}
    found = {}
    for comment_id in comment_ids:
        root = comment_id
        if root not in threads:
            try:
                comment = rest_get(pr, f"repos/{pr.repo}/pulls/comments/{comment_id}")
            except Error as e:
                if "(HTTP 404)" not in str(e):
                    raise
                continue
            if not belongs(pr, comment.get("pull_request_url"), "pulls"):
                raise not_on_pr(pr, comment_id)
            root = comment.get("in_reply_to_id")
        if root in threads:
            found[comment_id] = threads[root]["id"]
    return found


def reply_threads(pr, draft):
    """The node ID of the thread each of gate_replies goes in, by finding ID."""
    targets = {p["id"]: p["target"]["id"] for p in draft["prior"] if result_place(p) == "thread"}
    threads = thread_ids(pr, list(targets.values()))
    lost = [fid for fid, comment in targets.items() if comment not in threads]
    if lost:
        raise Error(f"no thread of {pr.url} holds the comment that raised {', '.join(lost)}; run "
                    "the skill again")
    return {fid: threads[comment] for fid, comment in targets.items()}


def cmd_raised(pr_url, tmp_dir, discussion=False):
    """Writes, in <tmp_dir>/raised, batch-<n>.jsonl, record files, each thread whole in one, whose
    comment records hold author, location, text, and, in a thread, in_reply_to. Dismissed reviews
    and threads resolved on GitHub are left out.

    With discussion, resolved threads stay, and threads a dismissed review started are left out
    whole. The metadata line holds viewer, author, and assignees. A comment also has created_at
    and, in a thread, review_opening, and only its path as its location when its line is not at
    the head. Also writes keys.jsonl, the single object {"batches": n}, and conversation.jsonl,
    whose conversation records are the review bodies and issue comments, oldest first: author,
    own, created_at, text.
    """
    pr = checked_pr(pr_url)
    reviews, comments, issue_comments = visible_comments(pr)
    dismissed = {r.get("id") for r in reviews if r.get("state") == "DISMISSED"}
    resolved = set() if discussion else {
        comment for comment, thread in review_threads(pr).items() if thread["isResolved"]}
    review_of = {r.get("id"): r for r in reviews}
    review_id_of = {c.get("id"): c.get("pull_request_review_id") for c in comments}

    def entry(comment, location, **fields):
        text = visible_body(comment)
        if not text:
            return None
        if discussion:
            fields["created_at"] = comment_time(comment)
        return {"author": comment_author(comment), "location": location, "text": text, **fields}

    units = [[entry(review, "PR")] for review in reviews if review.get("id") not in dismissed]
    threads = {}
    for comment in comments:
        root = comment.get("in_reply_to_id") or comment.get("id")
        if (comment.get("pull_request_review_id") in dismissed
                or (discussion and review_id_of.get(root) in dismissed)
                or root in resolved):
            continue
        if root not in threads:
            threads[root] = []
            units.append(threads[root])
        opening = {"review_opening": visible_body(
            review_of.get(comment.get("pull_request_review_id"), {}))[:OPENING_LIMIT]
        } if discussion else {}
        place = comment.get("path") if discussion and not comment.get("line") \
            else comment_place(comment)
        threads[root].append(entry(comment, place,
                                   in_reply_to=comment.get("in_reply_to_id"), **opening))
    units += [[entry(comment, "PR")] for comment in issue_comments]
    units = [[c for c in unit if c] for unit in units]
    batches = batched([unit for unit in units if unit],
                      lambda unit: sum(len(c["text"]) + len(c.get("review_opening", ""))
                                       for c in unit))
    directory = os.path.join(tmp_dir, "raised")
    os.makedirs(directory, exist_ok=True)
    shared, conversation_path = {}, None
    if discussion:
        shared = participants(pr, view_pr(pr, require_open=False))
        outside = [r for r in reviews if r.get("id") not in dismissed] + issue_comments
        spoken_outside = [spoken(c, shared["viewer"]) for c in outside]
        conversation_path = os.path.join(directory, "conversation.jsonl")
        write_records(conversation_path,
                      {"conversation": by_time(c for c in spoken_outside if c["text"])},
                      CONVERSATION)
        write_json(os.path.join(directory, "keys.jsonl"), {"batches": len(batches)})
    for n, batch in enumerate(batches, 1):
        write_records(os.path.join(directory, f"batch-{n}.jsonl"),
                      {**shared, "comments": [c for unit in batch for c in unit]}, RAISED_BATCH)
    return {"directory": directory, "batches": len(batches),
            "comments": sum(len(unit) for batch in batches for unit in batch),
            "conversation_path": conversation_path}


def has_text(value):
    return isinstance(value, str) and value.strip() != ""


def valid_answers(value):
    return isinstance(value, list) and all(
        isinstance(answer, dict) and set(answer) == {"by", "text"}
        and all(map(has_text, answer.values())) for answer in value)


def role_of(login, batch):
    """The first role the person has, by the metadata line of a batch, or None with none."""
    if login == batch["author"]:
        return "author"
    if login in batch["assignees"]:
        return "assignee"
    return "viewer" if login == batch["viewer"] else None


def discussion_fault(record, batch):
    """What is wrong with a discussion record of the batch, by its fields alone, with none of the
    values, which can come from pull request text, or None.
    """
    if record.get("type") != "discussion":
        return "type is not discussion"
    lacking = [field for field in DISCUSSION_FIELDS if field not in record]
    if lacking:
        return f"the record lacks {', '.join(lacking)}"
    if set(record) - {"type", *DISCUSSION_FIELDS}:
        return f"the record holds a field other than {', '.join(DISCUSSION_FIELDS)}"
    if not has_text(record["problem"]):
        return "problem is not text"
    if not any((record["raised_by"], record["location"]) == (c["author"], c["location"])
               for c in batch["comments"]):
        return "raised_by and location are not those of one comment of the batch"
    if not valid_answers(record["answers"]):
        return 'answers is not a list of {"by", "text"} with text in both'
    if record["conclusion"] not in CONCLUSIONS:
        return f"conclusion is not one of {', '.join(CONCLUSIONS)}"
    reason = [record["reason"], record["reason_by"]]
    if reason != [None] * 2 and not (record["conclusion"] == "declined"
                                     and all(map(has_text, reason))):
        return "reason and reason_by are neither both null nor both text with conclusion declined"
    tracked = [record["tracked"], record["tracked_by"], record["tracked_role"]]
    if tracked == [None] * 3:
        return None
    if not all(map(has_text, tracked)):
        return "tracked, tracked_by, and tracked_role are neither all null nor all text"
    if not TRACKED_RE.search(record["tracked"]):
        return "tracked holds neither # and a number nor a URL"
    role = role_of(record["tracked_by"], batch)
    if role is None:
        return "tracked_by is not the author, an assignee, or the viewer"
    return None if record["tracked_role"] == role else f"tracked_role is not {role}"


def count_discussions(path, batch):
    """The number of discussion records in the list at path, refused with the line of a fault."""
    (number, meta), *records = json_lines(path)
    if meta != {"type": "meta"}:
        raise Error(f'{path}:{number}: the first line is not the metadata line {{"type": "meta"}} '
                    "with no other field")
    for number, record in records:
        fault = discussion_fault(record, batch)
        if fault:
            raise Error(f"{path}:{number}: {fault}")
    return len(records)


def cmd_discussions(pr_url, tmp_dir):
    """Checks <tmp_dir>/raised/discussion-<n>.jsonl, the record file, with no field in the metadata
    line, written for each batch of raised --discussion. A discussion record holds exactly:

        raised_by, location      the author and location of one comment of the batch
        problem                  the problem it raises
        answers                  [{"by", "text"}]
        conclusion               agreed, promised, declined, or none
        reason, reason_by        why it was declined and who said so, or both null
        tracked, tracked_by, tracked_role
                                 the issue or pull request that tracks it, who named it, and that
                                 person's role_of, or all null

    Whether the comments say what a record says is not checked.
    """
    checked_pr(pr_url)
    directory = os.path.join(tmp_dir, "raised")
    try:
        batches = read_json(os.path.join(directory, "keys.jsonl"))["batches"]
    except (Error, KeyError, TypeError):
        raise Error(f"run raised --discussion first: no batches listed in {directory}") from None
    paths, count, bad = [], 0, []
    for n in range(1, batches + 1):
        path = os.path.join(directory, f"discussion-{n}.jsonl")
        paths.append(path)
        try:
            batch = read_records(os.path.join(directory, f"batch-{n}.jsonl"), RAISED_BATCH)
            count += count_discussions(path, batch)
        except (Error, OSError, AttributeError, KeyError, TypeError, ValueError) as e:
            discard(path)
            bad.append(described(path, e))
    if bad:
        raise Error(f"missing or malformed: {', '.join(bad)}")
    return {"paths": paths, "discussions": count}


def cmd_participants(pr_url):
    pr = checked_pr(pr_url)
    return participants(pr, view_pr(pr, require_open=False))


def cmd_fixes(pr_url, tmp_dir, document):
    """Writes <tmp_dir>/fix-commits.jsonl, a record file with a commit record, newest first, for
    each commit past the document's head on its branch, or on HEAD without one: sha, subject,
    files. head_ref is null when the branch's name holds a character unsafe to show in a command.
    """
    pr = checked_pr(pr_url)
    header, _ = checked_document(pr, document)
    branch = header.get("branch")
    log = run(["git", "-c", "core.quotePath=off", "log", "--format=%H%x00%s", "--name-only",
               f"{header['head_sha']}..{branch or 'HEAD'}"])
    commits = []
    for line in log.split("\n"):
        sha, separator, subject = line.partition("\x00")
        if separator:
            commits.append({"sha": sha, "subject": subject, "files": []})
        elif line.strip() and commits:
            commits[-1]["files"].append(line.strip())
    path = os.path.join(tmp_dir, "fix-commits.jsonl")
    write_records(path, {"commits": commits}, FIX_COMMITS)
    view = view_pr(pr, require_open=False)
    head_ref = view.get("headRefName") or ""
    return {
        "path": path, "commits": len(commits), "tip": commits[0]["sha"] if commits else None,
        "branch": branch, "head_ref": head_ref if BRANCH_NAME_RE.fullmatch(head_ref) else None,
        "head_repo": (view.get("headRepository") or {}).get("nameWithOwner"),
    }


def finding_quote(finding):
    """The place and text of a finding, by which a reply outside a thread names it, as one line of
    at most QUOTE_LIMIT characters, or "".
    """
    location = document_location(finding.get("location") or "")
    parts = [f"`{location[:QUOTE_LIMIT - 2]}`"] if location and location != "PR" else []
    room = QUOTE_LIMIT - sum(len(part) + 1 for part in parts)
    text = " ".join((finding.get("text") or "").split())[:room] if room > 0 else ""
    if text:
        parts.append(text)
    return " ".join(parts)


def verification_of(verification):
    """The result of a Verification line as (verified, note), or None when it gives none. The
    note loses its leading tag, and is empty for a finding fixed as recommended.
    """
    if not verification or verification == PRIOR_VERIFIED:
        return None
    note = verification.partition(" — ")[2].strip()
    verified = has_label(verification, "Verified")
    if verified and note.startswith("[as-recommended]"):
        return True, ""
    return verified, re.sub(r"^\[(?:as-recommended|differs)\]\s*", "", note)


def result_of(fid, verified, note, labels, short):
    """A finding's result in a verification reply: its heading, its result sentence, and text, the
    two joined and followed by the note.
    """
    head = f"{'✅' if verified else '💬'} **{severity_of(fid)} {fid}**"
    result = labels["confirmed" if verified else "not_resolved"].format(sha=short)
    text = f"{head}: {result}" + (f" {note}" if note or not verified else "")
    return {"id": fid, "head": head, "result": result, "text": text, "verified": verified}


def reply_of(kind, target_id, results, short, quoted):
    """A reply record of the results, each with its quote when quoted."""
    quotes = [f"> {r['quote']}" if quoted and r["quote"] else None for r in results]
    return {"kind": kind, "target_id": target_id, "finding_ids": [r["id"] for r in results],
            "body": "\n\n".join(r["text"] + (f"\n\n{quote}" if quote else "")
                                for r, quote in zip(results, quotes)),
            "verified": [r["id"] for r in results if r["verified"]], "commit": short,
            "results": [{"id": r["id"], "head": r["head"], "result": r["result"], "quote": quote}
                        for r, quote in zip(results, quotes)]}


def grouped_replies(results, short):
    """The replies of the results, each with its finding's target, quote, and withdrawal: one in the
    thread of each finding raised in a thread, then one outside threads for all the others, and last
    one for each finding judged withdrawn and not resolved, which waits for the user's decision.
    """
    asked = [r for r in results if r["withdrawal"] is not None and not r["verified"]]
    settled = [r for r in results if r not in asked]
    replies = [reply_of("thread", r["target"]["id"], [r], short, False)
               for r in settled if r["target"]["kind"] == "thread"]
    outside = [r for r in settled if r["target"]["kind"] != "thread"]
    replies += [reply_of("issue", None, outside, short, True)] if outside else []
    for r in asked:
        in_thread = r["target"]["kind"] == "thread"
        replies.append({
            **reply_of("thread" if in_thread else "issue", r["target"]["id"] if in_thread else None,
                       [r], short, True),
            "selected": False, "withdrawal": r["withdrawal"], "waived": False})
    return replies


def gate_replies(draft, post):
    """The reply that gives the result of each earlier finding raised in a thread, by ID."""
    labels = labels_for(shown_lang(draft, post))
    short = draft["head_sha"][:SHORT_SHA]
    return {p["id"]: result_of(p["id"], p["state"] == "verified", shown_note(p, post), labels,
                               short)["text"]
            for p in draft["prior"] if result_place(p) == "thread"}


def cmd_replies(pr_url, tmp_dir, document, lang):
    """Writes <tmp_dir>/replies.jsonl, a replies file, from the verification in document and the
    targets in <tmp_dir>/prior.jsonl. A replies file is a record file with no kind in its
    metadata line, which holds lang, the preview's language, when made here. Its reply records,
    whether made here or by /cgh:respond, hold:

        kind, target_id  thread, review, or issue_comment with the ID of the comment it answers, or
                         issue with null for one outside threads that answers no single comment
        finding_ids      the findings it speaks of
        body, post_body  its text in the preview's language and, when it differs, as it goes out
        selected         whether it goes out, true when left out
        verified         those of finding_ids it marks verified
        commit, results  written here alone: the short SHA, and id, head, result, and quote of each
                         finding, by which wording checks that a rewrite drops nothing
        withdrawal, waived
                         only for a finding judged withdrawn and not resolved: the basis of the
                         judgment, and whether the user waived it, which puts waived_text in place
                         of the body. Until the user decides, selected and waived are false.
    """
    pr = checked_pr(pr_url)
    header, findings = checked_document(pr, document)
    labels = labels_for(lang)
    short = header["head_sha"][:SHORT_SHA]
    posted = {f["id"]: f for f in read_json(os.path.join(tmp_dir, "prior.jsonl"))["findings"]}
    results, unverified, unchanged = [], [], []
    for finding in findings:
        fid = finding["id"]
        source = posted.get(fid)
        if not source:
            continue
        result = verification_of(finding["metadata"].get("Verification", ""))
        if result is None:
            unverified.append(fid)
            continue
        verified, note = result
        if verified and source.get("verified"):
            unchanged.append(fid)
            continue
        results.append({**result_of(fid, verified, note, labels, short),
                        "target": source["target"], "quote": finding_quote(source),
                        "withdrawal": source.get("withdrawal")})
    replies = grouped_replies(results, short)
    path = os.path.join(tmp_dir, "replies.jsonl")
    write_records(path, {"lang": lang, "replies": replies}, REPLIES)
    return {"path": path, "replies": len(replies), "unverified": unverified,
            "unchanged": unchanged,
            "pr_body_path": write_pr_body(tmp_dir, view_pr(pr, require_open=False))}


def parser():
    top = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    commands = top.add_subparsers(dest="command", required=True)

    def command(name, *positional):
        sub = commands.add_parser(name)
        for arg in positional:
            sub.add_argument(arg)
        return sub

    command("own", "pr_url", "tmp_dir")
    command("ids", "pr_url", "tmp_dir")
    collect = command("collect", "pr_url", "tmp_dir")
    collect.add_argument("--kind", required=True, choices=("review", "gate"))
    prior = command("prior", "pr_url", "tmp_dir")
    prior.add_argument("--kind", required=True, choices=("review", "gate"))
    prior.add_argument("--document", required=True)
    prior.add_argument("--trust", action="store_true")
    command("since", "pr_url")
    command("merge", "pr_url", "first", "second", "output")
    draft = command("draft", "pr_url", "tmp_dir", "document")
    draft.add_argument("--kind", required=True, choices=("review", "gate"))
    draft.add_argument("--lang", required=True, choices=sorted(LABELS))
    draft.add_argument("--prior-doc")
    draft.add_argument("--blocking")
    draft.add_argument("--force-comment", action="store_true")
    draft.add_argument("--since")
    command("history", "pr_url", "tmp_dir")
    command("divergence", "pr_url", "tmp_dir")
    redesign = command("redesign", "pr_url", "tmp_dir").add_mutually_exclusive_group(required=True)
    redesign.add_argument("--spec")
    redesign.add_argument("--undo")
    command("wording", "pr_url", "path")
    command("comments", "pr_url", "tmp_dir")
    raised = command("raised", "pr_url", "tmp_dir")
    raised.add_argument("--discussion", action="store_true")
    command("discussions", "pr_url", "tmp_dir")
    command("participants", "pr_url")
    command("fixes", "pr_url", "tmp_dir", "document")
    command("pushed", "pr_url", "commits")
    replies = command("replies", "pr_url", "tmp_dir", "document")
    replies.add_argument("--lang", required=True, choices=sorted(LABELS))
    command("preview", "pr_url", "path")
    post = command("post", "pr_url", "path")
    post.add_argument("--commits")
    return top


def dispatch(args):
    if args.command == "own":
        return cmd_own(args.pr_url, args.tmp_dir)
    if args.command == "ids":
        return cmd_ids(args.pr_url, args.tmp_dir)
    if args.command == "collect":
        return cmd_collect(args.pr_url, args.tmp_dir, args.kind)
    if args.command == "prior":
        return cmd_prior(args.pr_url, args.tmp_dir, args.kind, args.document, args.trust)
    if args.command == "since":
        return cmd_since(args.pr_url)
    if args.command == "merge":
        return cmd_merge(args.pr_url, args.first, args.second, args.output)
    if args.command == "draft":
        return cmd_draft(args.pr_url, args.tmp_dir, args.document, args.kind, args.lang,
                         args.prior_doc, args.blocking, args.force_comment, args.since)
    if args.command == "history":
        return cmd_history(args.pr_url, args.tmp_dir)
    if args.command == "divergence":
        return cmd_divergence(args.pr_url, args.tmp_dir)
    if args.command == "redesign":
        return cmd_redesign(args.pr_url, args.tmp_dir, args.spec, args.undo)
    if args.command == "wording":
        return cmd_wording(args.pr_url, args.path)
    if args.command == "comments":
        return cmd_comments(args.pr_url, args.tmp_dir)
    if args.command == "raised":
        return cmd_raised(args.pr_url, args.tmp_dir, args.discussion)
    if args.command == "discussions":
        return cmd_discussions(args.pr_url, args.tmp_dir)
    if args.command == "participants":
        return cmd_participants(args.pr_url)
    if args.command == "fixes":
        return cmd_fixes(args.pr_url, args.tmp_dir, args.document)
    if args.command == "pushed":
        return cmd_pushed(args.pr_url, args.commits)
    if args.command == "replies":
        return cmd_replies(args.pr_url, args.tmp_dir, args.document, args.lang)
    if args.command == "preview":
        return cmd_preview(args.pr_url, args.path)
    return cmd_post(args.pr_url, args.path, args.commits)


def main():
    args = parser().parse_args()
    try:
        print(json.dumps(dispatch(args)))
    except (Error, OSError, KeyError, TypeError, ValueError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
