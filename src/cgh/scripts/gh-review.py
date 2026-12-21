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
    python3 gh-review.py wording <pr_url> <json_path>
    python3 gh-review.py comments <pr_url> <tmp_dir>
    python3 gh-review.py raised <pr_url> <tmp_dir> [--discussion]
    python3 gh-review.py participants <pr_url>
    python3 gh-review.py fixes <pr_url> <tmp_dir> <document>
    python3 gh-review.py pushed <pr_url> <fix_commits_json>
    python3 gh-review.py replies <pr_url> <tmp_dir> <document> --lang en|ja
    python3 gh-review.py preview <pr_url> <json_path>
    python3 gh-review.py post <pr_url> <json_path> [--commits <fix_commits_json>]

Every subcommand refuses a pull request whose repository on its host is not a remote of
this clone, before it calls gh.

Nothing this script reads is taken from HTML comments: it removes them, for everyone, from all it
hands on. What a comment means, finding IDs included, is judged from its visible text by whoever
reads the files this script writes. Text it posts goes out as written.

Every .jsonl file is JSON Lines, each line one JSON object that no line break splits, in one of two
layouts. A single-object file is one line that holds the whole object. A record file holds one
record a line, so that it can be read in parts by line ranges: its first line is the metadata line,
{"type": "meta", ...}, with the fields outside its lists, if any, and each line after it is one
entry of a list, {"type": <record type>, ...}, with that entry's fields, the lists in the order
given below. A list with no entries has no line. The script writes no U+2028, U+2029, or U+0085
unescaped. It splits a file it reads at line feeds alone, drops one carriage return at the end of
a line, skips blank lines, and refuses, with the path and the line, a file in another layout.

own: writes <tmp_dir>/own/keys.jsonl, the single object {"batches": n}, and batch-<n>.jsonl, record
files. A batch's metadata line holds viewer, the authenticated user, and its comment records are
each comment of that user with visible text, outside pending reviews and with dismissed reviews
included, with its key (review:<id>, thread:<id of the thread's first comment>, or
issue_comment:<id>), location, and text. A batch with a review body or an issue comment also holds
other records, other people's review bodies and issue comments, with key, author, and text, and
own_outside records, that user's review bodies and issue comments, with key and text.

ids: reads what each batch of own comes to from <tmp_dir>/own/extract-<n>.jsonl, the single object
{"findings": [{"key", "ids"}], "used": [...]}, and names any file that is missing or malformed: a
key must be that of a record of that batch. It removes a malformed file, so that a writer run again
can write it. Writes <tmp_dir>/finding-ids.jsonl, a single object for collect, prior, draft, and
creview's compile-pr-comments.py: comments, the finding IDs by key, and used, every ID in the
extracts.

collect: writes <tmp_dir>/posted/items.jsonl, a single object, and batch-<n>.jsonl, record files.
Each comment of the authenticated user with visible text, outside pending and dismissed reviews and
the threads that user started in a dismissed review, is an item, except that a reply in one of
that user's own threads stays a reply of that thread's item.
Which of them hold findings of --kind is judged by whoever reads the batches. An item has key
(review:<id>, thread:<own id>, or issue_comment:<id>), earlier_ids, the IDs finding-ids.jsonl gives
its comment or thread, location, text, the replies in its thread, and, when it is in a thread,
review_opening, the opening of its review's visible body, and, for a reply in someone else's thread,
thread_root, that thread's first comment in the form of a reply. A batch's metadata line holds
viewer and the pull request's author and assignees, by whom an answer is weighed, and kind. Its item
records follow, without replies and thread_root, which follow them one comment a line, each with
item, the key of its item: the thread_root records, of each item that has one, and then the reply
records, each item's replies in item order, oldest first. Then, when it holds an item with no thread
or kind is gate, come conversation records, the conversation outside threads, with the key of each
entry. items.jsonl also records backed, backed_ids, and marks. The first two come from the user's
replies in the item's thread and the review bodies and issue comments the user wrote after the
item, outside the review holding it, all with visible text and outside dismissed reviews. backed is
whether any of these is not a verification result, which is the body of a gate review or a comment
that opens with a result heading. backed_ids holds the finding IDs that the verification results
among them show as withdrawn, with ➖. marks is, by finding ID, whether the user's comments outside
dismissed reviews and those threads last showed it as blocking, in the form this script posts at
the start of a line.

prior: reads the judgment of each batch from <tmp_dir>/posted/extract-<n>.jsonl, a single object,
and names any file that is missing or malformed, removing a malformed one: a key must be an item of
that batch. Writes <tmp_dir>/prior.jsonl, a single object, with the findings not withdrawn, each
with blocking from marks or null, Info left out since creview's verification skips it, and, when
there are any, <document>: a review document creview's verification reads, with a Source:
pr-comments bullet and a Trust bullet: on at the pull request's head or with --trust, otherwise
off. A finding judged verified has a Verification line, so that the verification checks it
again; one with a reason not to change it has a Won't Fix triage. A comment the judgment left out
holds no finding. A finding keeps the earlier ID the judgment names, its comment's only earlier ID
when it is that comment's only finding, or else takes the next free number; an ID an earlier finding
took counts as none. A finding judged withdrawn stays open, printed in demoted, when its item is not
backed and backed_ids does not hold its ID.
Stops when there are findings and the working tree holds what the pull request does not: commits
past its head, or uncommitted changes at its head. A finding judged withdrawn rests on that judgment
of the comments alone, with the code unchecked, so it is recorded with its reason: in prior.jsonl's
waived, in a section of <document> no parser reads as a finding, and in the file printed as
waived_document, <tmp_dir>/waived.md, or with no <document>, <document minus .md>-waived.md, which
outlasts <tmp_dir>. Of the comments with earlier IDs and no judgment, prints in unjudged the key and
IDs of those the extracts do not skip, in other_kind the count skipped as another kind, and in
no_problem the key, IDs, and why of those skipped as raising nothing. Also writes
<tmp_dir>/pr-body.jsonl, a single object of the pull request's title and description, and prints
its path in pr_body_path.

since: finds the authenticated user's latest gate review outside pending and dismissed reviews, one
whose visible body opens with the verdict heading post writes, and prints commit, the commit GitHub
records it was made at, not a SHA its editable body shows, review_url, and head_sha. since is that
commit when the pull request's head contains it and its base has not changed since shortly before
that review, otherwise null, and fallback says why it is null: none, with no such review,
not_ancestor, when the head does not contain the commit, as after a force push or a rebase, or
base_changed, when the pull request's base branch was changed, force-pushed, or deleted after that
review or in the ten minutes before it was submitted, so that its diff may hold commits no gate run
reviewed.

merge: writes <output>, one review document from two of the pull request, <first> and <second>,
which must name the same head, merge base, branch, and trust. It has the header of <first> with
every other bullet of <second>'s header, then, in each severity, the findings of <first> and then
those of <second>, numbered anew from 1, with their text and metadata as they were. A severity
with no finding keeps <first>'s text, or else <second>'s. Of what follows the findings, it keeps
<first>'s headings and the count of each severity, made the sum of both. An ADR file a finding's
estimate names just before its plan, next to its document, is copied once next to <output> as
<output stem>-adr-<new ID>.md, with the estimates, the ADR's heading, and its Source line naming
the new file, document, and ID. The new ID is that of the finding the ADR's file name names when
that finding is merged, else that of the first finding that names it. Prints findings, the count,
ids, each new ID with the document and the ID it had there, and adrs, the ADR files it wrote.

draft: reads a review document of the pull request, with or without findings, which must
still be at the document's head and, for a gate draft, at its merge base, with --since still the
commit since picks, and writes <tmp_dir>/draft.jsonl, a record file whose metadata line holds
every field outside its lists, such as url, head_sha, kind, and lang. Its finding records are every
finding, numbered after every ID finding-ids.jsonl lists as used on the pull request, with the
categories its heading brackets, which its comment shows, whether it is selected, and where it goes
(inline: a line of the diff; file: a file of the diff; body: anywhere else).
Selected by default: a Will Fix finding other than Info, unless Downgrade leaves it at Minor;
Critical or Major with Downgrade stays a real problem. --prior-doc, which must be at the pull
request's head too, adds prior records, the verification of earlier gate findings, each with
checked, whether the verification gave a result, note, its note without a leading tag, empty for a
finding fixed as recommended, target, the comment <tmp_dir>/prior.jsonl has the finding raised in,
or null, and, when a reply outside threads is to name it, quote, its place and text. A finding
prior.jsonl has as verified earlier is left out when that still holds, and printed in
unchanged. The findings it has as waived go into the draft's waived records, which the preview
lists and nothing posts. It also writes <tmp_dir>/pr-body.jsonl, the pull request's title and
description. Under --kind gate, each finding also has blocking, whether it stops the merge, which
severity does not decide. --blocking, which must be <tmp_dir>/blocking.jsonl, reads the judgment,
the single object {"findings": [{"id", "blocking"}]} by the document's IDs, and a file it cannot
read is removed and named in the error, so that a writer run again can write it. A selected finding
it does not name counts as blocking, and is printed in blocking_unjudged. A blocking finding stays
selected through a Downgrade. An earlier finding has blocking from prior.jsonl, the latest mark in
the user's own comments, or, with none, from its severity: Critical and Major block. One still
open with no mark is printed in blocking_fallback.
A gate draft also has verdict_labels, the one-line words its verdict heading shows for PASS and
BLOCK, by default those, and may have post_verdict_labels, the same for what goes out, which
takes verdict_labels' place there. --force-comment records force_comment, under which the review
goes out as Comment, never Request Changes. --since, for a gate draft only, records since, the
full SHA of the commit the code stage covered the changes from, which a line under the verdict
names.

wording: merges every wording-*.jsonl next to <json_path>, each a single object, into it:
comment_lang, the language comments go out in, with, per finding, summary (the recommendation for
people) and text (the finding rewritten for people), and, per earlier finding with a note, note
(the note rewritten for people), all three in the preview's language, and post_text, post_summary,
post_categories, post_note, post_quote (the wording that goes out, when it differs from the
preview's), for a gate draft only, overview, which the review body shows after the verdict, and
post_overview, or, per reply by its index among the reply records, body (the reply rewritten for
people, in the preview's language) and post_body, at least one of the two. A text, note, or body
takes the place of the one the file holds and must hold more than white space, as must a
post_quote; text is only for a finding, note only for an earlier finding with a note, and
post_quote only for one with a quote. A note, post_note, post_quote, or post_categories holds no
line break. Wording is refused when what goes out, previewed or posted, would show other blocking
marks than the draft's, the marks collect reads back from the user's comments: a selected
finding's comment shows its own, if any, and the review body, with every selected finding in it,
those of the earlier findings and then those of the selected findings; a rewritten reply and a
gate draft's verification reply show none.
A rewrite of a reply with results keeps the result headings in their order and adds no other,
counting the headings that start a line outside code, after any indent or list marker: its
body keeps each heading followed by its result sentence at the start of a line, and each quote
after its heading, and its post_body, which may be translated, keeps the commit after each
heading. It changes nothing else in the file, removes the merged files, so that a later run cannot
undo an edit to the file, and prints the selected findings and the earlier findings with a note or
a quote that no wording has covered yet, and overview when a gate draft has none. A wording file
it cannot merge is removed and named in the error, with nothing merged and the other files kept,
so that a writer run again replaces it.

comments: writes <tmp_dir>/comments.jsonl, a record file whose metadata line holds viewer, the
authenticated user, with the pull request's comments, with their IDs and times, in review_comment,
review, and issue_comment records, and <tmp_dir>/pr-body.jsonl.

raised: writes <tmp_dir>/raised/batch-<n>.jsonl, record files whose comment records are the
comments with visible text already on the pull request by author and place, split into batches with
each thread whole. Leaves out dismissed reviews, their comments, and threads resolved on GitHub.
With --discussion, it also leaves out the replies in threads those comments start, keeps the
resolved threads, each comment has created_at and, in a thread, review_opening, a comment with no
line at the head has only its path as its location, a batch's metadata line holds viewer, author,
and assignees, which otherwise holds no field, and <tmp_dir>/raised/conversation.jsonl, printed as
conversation_path, a record file whose metadata line holds no field, holds conversation records,
the review bodies and issue comments outside dismissed reviews, oldest first, in the form of a
reply. Without it, conversation_path is null.

participants: prints viewer, the authenticated user, and author and assignees, the pull
request's.

fixes: writes <tmp_dir>/fix-commits.jsonl, a record file whose metadata line holds no field, with a
commit record, with sha, subject, and files, for each commit on the document's Branch bullet, or
HEAD without one, past the document's head, newest first. Prints head_ref, the pull request's
branch, as null when its name holds a character unsafe to show in a command.

pushed: says whether the pull request's head contains the newest of those commits, the first
commit record.

replies: writes <tmp_dir>/replies.jsonl, a replies file, from the verification in <document> and
the targets in <tmp_dir>/prior.jsonl, and <tmp_dir>/pr-body.jsonl. A finding verified earlier gets
a reply only when the verification no longer holds; otherwise it is printed in unchanged. A reply
outside threads quotes each finding by its place and text, in one line of at most 200 characters
with the place in a code span. Each reply records commit, the short SHA its result sentences
name, and results, what it wrote of each finding in order: id, head, the emoji and heading such as
✅ **Major M-1**, result, the result sentence, and quote, the quote line, null in a thread.

preview: writes <json_path minus .jsonl>-preview.md, what post would send in the preview's
language, and -post.md, the same in the wording that goes out. The file is draft.jsonl, whose
metadata line holds kind, or a replies file, a record file whose metadata line holds no kind, with
reply records {kind: thread|review|issue_comment|issue, target_id, finding_ids, body, post_body,
selected (default true), verified, and, from replies, commit and results, where the results of
findings taken out of finding_ids are ignored}. For a draft,
wording_missing holds what wording would print as missing, an empty recommendation or not.
With none missing, a draft is refused, with nothing written, when what goes out would show other
blocking marks than the draft's, as wording checks, under the selection and wording it holds then.
post_differs holds the IDs of what goes out in other wording than the preview's, a reply with no
finding IDs by its kind and target, verdict_labels for the verdict heading, and overview for the
overview. Findings not posted are listed with Critical and Major first, marked. A reply shows a
heading for each of its finding IDs its text does not hold, such as **Major M-1**, and one that
post would send with a mention names its target in a Mentions line.
For a gate draft, it first waits for GitHub to compute whether the pull request merges, and
records the verdict it shows as previewed_verdict. The review body lists each earlier finding with
its state and whether it blocks, linked to its comment while it stays open. The verification
replies post would send follow under Replies, the count of those selected printed in replies, and
post_differs also holds an earlier finding whose reply goes out in other wording. Once post has
recorded reply records, the replies shown, counted, checked for blocking marks, and named in
post_differs are those of the reply records not sent yet, with their selection and wording. A gate
draft whose review went out is previewed even when the pull request is closed, as only those
replies, with previewed_verdict kept: it prints that verdict as verdict, own_pr, comment_lang, and
replies, post_differs holds only replies, and it is refused, with neither preview file written,
when a reply still to go out would show a blocking mark.
Only review_url shows that a gate draft's review went out. The state of a review the draft holds
without it, as an interrupted post leaves one, is read first, whether or not the draft is marked
posted, and nothing changes on GitHub: one that went out is recorded, and the draft counts as
posted from then on, and one pending or gone leaves a draft not marked posted to be previewed as
not sent yet. The preview is refused with nothing written when the state is unknown, or when the
draft is marked posted and the review is pending or gone, since post sends nothing from it.

post: sends it. A review needs its wording and its head unchanged, is sent as one pending
review, and cannot be sent twice. Before anything goes out, it is refused as preview refuses a
draft that would show other blocking marks. A gate draft also needs its verdict to match
previewed_verdict, its merge base unchanged, and its since still the commit since picks, and gives
BLOCK when a selected finding or an earlier finding still open is blocking, or the pull request has
merge conflicts. When a call fails, the review's state decides:
one that
went out anyway counts as posted, one still pending is deleted, and with the state
unknown the draft is marked posted with no review_url, so that a rerun cannot send the review
twice. The draft records the review once it is created. A rerun of a draft that still holds one
reads its state first: one that
went out counts as posted, one pending is deleted, one gone is forgotten, and with the state unknown
nothing goes out. Unsent replies need comment_lang, which wording records. A reply to a
review or an issue comment goes out as an issue comment that mentions its author, unless the
author is a bot. Replies sent
are marked in the file, so a rerun skips them. A reply is marked as attempted before it goes
out, and a rerun sends an attempted one only when the user has no comment with the same body on
the pull request, in the same thread for a thread reply. --commits refuses a file with findings or a
reply that marks a finding verified, and refuses to send anything until the pull request
contains those commits.

A gate draft's review is followed by a verification reply to each earlier finding that is not
waived, that the verification gave a result for, and that prior.jsonl names a comment for: in its
thread, or else in one issue comment that quotes each finding, with no mention. Before anything
goes out, it is refused when a reply's comment is not on the pull request or its body is past the
limit. The draft records the review's URL as review_url, and then the replies as reply records,
marked as a replies file's are, each with body in the preview's wording and, when it differs,
post_body in the wording that goes out. When the review went out and a reply did not, it exits 1
naming the review. A rerun of a gate draft marked posted with no review_url reads the review's
state first, whether or not a reply is left: it records the URL of one that went out, and
otherwise sends nothing, deleting one still pending. A rerun of a posted draft with replies still
to send sends only those, to an open or closed pull request. A rerun that finds the review of an
earlier run went out sends the replies too. Either refuses, with nothing sent, when a reply still
to go out would show a blocking mark, previewed or posted, and prints review_url, replies,
reply_urls, and resumed; with no reply left, a draft whose review went out is refused as already
posted.

post then reads back what it sent: a reply's body, author, and thread, or a review's state, body,
and number of comments. A difference, or a failure to read, exits 1 and names the URL, with what
was sent marked in the file, so that a rerun does not send it again. A review a failed call still
submitted is not read back. The output's confirmed says how much was.

Prints a JSON object. Exits 1 with an error message on stderr on any failure.
"""

import argparse
import datetime
import glob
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
# GitHub hides comments outside code: <!--> and <!---> are whole comments; a comment that starts a
# line crosses blank lines and, never closed, hides the rest; one opened mid-line ends at a blank
# line. Scanning from the left keeps code from hiding what a comment opened first, and a comment
# from hiding code; a code span ends at a blank line or a list item.
HTML_COMMENT_RE = re.compile(
    r"(?P<code>^ {0,3}(?P<fence>`{3,}(?=[^`\n]*$)|~{3,}).*?"
    r"(?:^ {0,3}(?P=fence)[`~]*[ \t]*\r?$|\Z)"
    r"|(?<![`\\])(?P<span>`+)(?!`)(?:(?!\n[ \t]*\r?\n|\n {0,3}[-+*][ \t]).)+?(?<!`)(?P=span)(?!`))"
    r"|^ {0,3}<!--(?:-?>|.*?-->|.*\Z)"
    r"|<!--(?:-?>|(?:(?!\n[ \t]*\r?\n).)*?-->)",
    re.S | re.M,
)
PRIOR_VERIFIED = "✅ Verified — Verified at an earlier commit"
POSTED_STATES = ("open", "declined", "verified", "withdrawn")
SKIP_REASONS = ("other_kind", "no_problem")
COMMENT_LANG_RE = re.compile(r"[a-z]{2,3}(?:-[A-Za-z0-9]+)*")
FINDING_WORDING = ("summary", "text", "note", "post_text", "post_summary", "post_categories",
                   "post_note", "post_quote")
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
# The lists of each record file, in line order, each with the type of its records.
OWN_BATCH = (("comments", "comment"), ("others", "other"), ("own_outside", "own_outside"))
POSTED_BATCH = (("items", "item"), ("thread_roots", "thread_root"), ("replies", "reply"),
                ("conversation", "conversation"))
RAISED_BATCH = (("comments", "comment"),)
CONVERSATION = (("conversation", "conversation"),)
COMMENTS = (("review_comments", "review_comment"), ("reviews", "review"),
            ("issue_comments", "issue_comment"))
FIX_COMMITS = (("commits", "commit"),)
DRAFT = (("findings", "finding"), ("prior", "prior"), ("waived", "waived"), ("replies", "reply"))
REPLIES = (("replies", "reply"),)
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
      author { login }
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
        nodes { isResolved comments(first: 1) { nodes { databaseId } } }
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
        "review_posted": "The review counts as posted: post sends only the replies left below.",
        "not_triaged": "not triaged",
        "comment_lang": "Comments go out in",
        "withdrawn": "Judged withdrawn from comments, code not checked",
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
        "review_posted": "レビューは投稿済みとして扱います。post は以下に残る返信だけを送ります。",
        "not_triaged": "未トリアージ",
        "comment_lang": "投稿する言語",
        "withdrawn": "コメントから取り下げと判定された指摘（コードは未確認）",
    },
}
BLOCKING_WORDS = {labels[name]: name == "blocking" for labels in LABELS.values()
                  for name in ("blocking", "non_blocking")}
# The verdict heading review_body writes at the start of a gate review's body.
GATE_HEADINGS = tuple(f"## {labels['gate']}:" for labels in LABELS.values())
# What finding_block and the result lines of review_body write at the start of a line.
BLOCKING_MARK_RE = re.compile(
    rf"^(?:\*\*(?:{'|'.join(SEVERITIES.values())}) |- [✅💬➖] \*\*)({FINDING_ID})\*\* · "
    rf"({'|'.join(map(re.escape, BLOCKING_WORDS))})(?=[\s:]|\Z)",
    re.M,
)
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

    def __init__(self, message, types=()):
        super().__init__(message)
        self.types = set(types)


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
    return Rejected(str(error), types) if types and not types & CALLER_ERRORS else None


def graphql(pr, query, **variables):
    body = json.dumps({"query": query, "variables": variables})
    try:
        answer = run(["gh", "api", "graphql", "--hostname", pr.host, "--input", "-"], input=body)
    except Error as e:
        raise rejection(e) or e
    return json.loads(answer)["data"]


def rest_get(pr, path):
    return json.loads(run(["gh", "api", "--hostname", pr.host, path]))


def rest_post(pr, path, body):
    return json.loads(run(["gh", "api", "--hostname", pr.host, "-X", "POST", path,
                           "--input", "-"], input=json.dumps(body)))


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


def participants(view):
    assignees = (view.get("assignees") or {}).get("nodes") or []
    return {"viewer": view["viewer"], "author": (view.get("author") or {}).get("login"),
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


def write_records(path, data, layout):
    listed = {key for key, _ in layout}
    meta = {"type": "meta", **{key: value for key, value in data.items() if key not in listed}}
    write_lines(path, [meta, *({"type": kind, **entry}
                               for key, kind in layout for entry in data.get(key, []))])


def is_draft(data):
    return "kind" in data


def write_post_file(path, data):
    write_records(path, data, DRAFT if is_draft(data) else REPLIES)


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
    write_json(path, {"title": without_comments(view.get("title") or ""),
                      "body": without_comments(view.get("body") or "")})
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
    """Whether a finding goes out by default and, when not, why."""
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
    if finding.get("categories"):
        head += f" [{finding['categories']}]"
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


def without_comments(text):
    """The text with HTML comments removed, including those the removal itself would form."""
    while True:
        stripped = HTML_COMMENT_RE.sub(lambda m: m.group("code") or "", text)
        if stripped == text:
            return text
        text = stripped


def visible_body(comment):
    return without_comments(comment.get("body") or "").strip()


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


def own_item(comment, target, key, location, replies, earlier_ids, holder):
    """A comment of the viewer, with `holder` the key of the review or comment that holds it."""
    return {"key": key, "id": None, "severity": None, "location": location,
            "text": visible_body(comment), "recommendation": [], "target": target,
            "replies": replies, "earlier_ids": earlier_ids, "holder": holder,
            "created_at": comment_time(comment)}


def comment_place(comment):
    line = comment.get("line") or comment.get("original_line")
    return f"{comment.get('path')}:{line}" if line else comment.get("path")


def without_code(text):
    """The visible text with a placeholder for each piece of code."""
    # Only code still matches in visible text; the placeholder keeps what follows a code span off
    # the start of a line.
    return HTML_COMMENT_RE.sub("`", without_comments(text).strip())


def is_gate_review(review):
    """Whether a review's visible body opens with the verdict heading of a gate review."""
    return visible_body(review).startswith(GATE_HEADINGS)


def withdrawn_ids(text, gate=False):
    """The finding IDs a verification result shows as withdrawn, with ➖ in their result headings,
    or None for a visible text that is not a verification result: neither a gate review's body, as
    `gate` says, nor one that opens with a result heading.
    """
    text = without_code(text)
    if not gate and not RESULT_LINE_RE.match(text):
        return None
    return [FINDING_ID_RE.search(m.group(1)).group() for m in RESULT_LINE_RE.finditer(text)
            if m.group(1).startswith("➖")]


def later_outside(item, own_outside):
    """The withdrawn_ids of each of the viewer's review bodies and issue comments written after
    the item, other than the one holding it: `own_outside` holds the key, time, and withdrawn_ids
    of each.
    """
    if not item["created_at"]:
        return []
    return [ids for key, when, ids in own_outside
            if key != item["holder"] and when > item["created_at"]]


def backing(item, own_outside):
    """What the viewer's replies in the item's thread and the comments later_outside takes for it
    back: whether any of them is not a verification result, which backs the withdrawal of any
    finding of the item, and the sorted IDs the verification results among them show as withdrawn.
    """
    withdrawn = later_outside(item, own_outside)
    withdrawn += [withdrawn_ids(reply["text"]) for reply in item["replies"]
                  if reply["own"] and reply["text"]]
    return None in withdrawn, sorted({fid for ids in withdrawn for fid in ids or []})


def marks_in(text):
    """The finding ID and blocking word of each mark a comment's text shows outside code, in
    order.
    """
    return BLOCKING_MARK_RE.findall(without_code(text))


def blocking_marks(comments):
    """Whether the comments, oldest first, last show each finding ID as blocking, outside code."""
    marks = {}
    for comment in comments:
        for fid, word in marks_in(comment.get("body") or ""):
            marks[fid] = BLOCKING_WORDS[word]
    return marks


def posted_items(pr, viewer, earlier):
    """The viewer's comments with the replies in their threads and `earlier`, the finding IDs by
    key, on each comment, the conversation outside threads, and the marks in those comments.
    A thread the viewer started in a review dismissed since is left out whole, its replies in
    other reviews included.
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

    own_roots = {c.get("id") for c in live if own(c) and not c.get("in_reply_to_id")}
    by_id = {c.get("id"): c for c in live}
    items = []
    for review in filter(own, standing):
        key = f"review:{review.get('id')}"
        items.append(own_item(review, {"kind": "review", "id": review.get("id")}, key, "PR", [],
                              earlier.get(key, []), key))
    for comment in filter(own, live):
        cid, root = comment.get("id"), comment.get("in_reply_to_id")
        if root in own_roots:
            continue
        rid = comment.get("pull_request_review_id")
        replies = [spoken(c, viewer) for c in threads.get(root or cid, []) if c is not comment]
        item = own_item(comment, {"kind": "thread", "id": cid}, f"thread:{cid}",
                        comment_place(comment), replies, earlier.get(f"thread:{root or cid}", []),
                        f"review:{rid}")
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
    own_outside = [(f"review:{r.get('id')}", comment_time(r),
                    withdrawn_ids(visible_body(r), is_gate_review(r)))
                   for r in filter(own, standing)]
    own_outside += [(f"issue_comment:{c.get('id')}", comment_time(c),
                     withdrawn_ids(visible_body(c)))
                    for c in filter(own, issue_comments)]
    for item in items:
        item["backed"], item["backed_ids"] = backing(item, own_outside)
    marks = blocking_marks(by_time(filter(own, [*standing, *live, *issue_comments])))
    return items, by_time(entry for entry in outside if entry["text"]), marks


def cmd_collect(pr_url, tmp_dir, kind):
    pr = checked_pr(pr_url)
    earlier, _ = known_ids(tmp_dir)
    people = participants(view_pr(pr, require_open=False))
    items, outside, marks = posted_items(pr, people["viewer"], earlier)
    directory = os.path.join(tmp_dir, "posted")
    os.makedirs(directory, exist_ok=True)
    batches = batched(items, lambda i: (len(i["text"]) + sum(len(r["text"]) for r in i["replies"])
                                        + len(i.get("thread_root", {}).get("text", ""))))
    write_json(os.path.join(directory, "items.jsonl"),
               {"items": items, "batches": len(batches), "marks": marks})
    shown = ("key", "earlier_ids", "location", "text", "review_opening")
    for n, batch in enumerate(batches, 1):
        data = {**people, "kind": kind,
                "items": [{k: item[k] for k in shown if k in item} for item in batch],
                "thread_roots": [{"item": item["key"], **item["thread_root"]}
                                 for item in batch if "thread_root" in item],
                "replies": [{"item": item["key"], **reply}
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
                "recommendation": [recommended] if recommended else []})
    for finding in findings:
        finding["verified"] = finding["state"] == "verified"
        if finding["state"] == "declined" and not finding.get("reason"):
            finding["state"] = "open"
        if finding["state"] not in ("declined", "verified", "withdrawn"):
            finding.pop("reason", None)
    return findings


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


def withdrawn_line(finding):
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
        lines += ["## Withdrawn Findings", "",
                  "Judged withdrawn from the viewer's comments; the code was not checked.", ""]
        lines += [withdrawn_line(f) for f in waived] + [""]
    with open(path, "w", encoding="utf-8", newline="\n") as out:
        out.write("\n".join(lines))


def write_waived_document(path, pr, findings):
    lines = ["# Waived Findings", "",
             f"These findings of pull request #{pr.number} were judged withdrawn from the viewer's "
             "comments; the code was not checked.", ""]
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
    demoted = [f for f in settled if f["state"] == "withdrawn" and not f["backed"]
               and f["id"] not in f["backed_ids"]]
    for finding in demoted:
        finding["state"] = "open"
        finding.pop("reason", None)
    waived = [f for f in settled if f["state"] == "withdrawn"]
    findings = [f for f in settled if f["state"] != "withdrawn" and f["severity"] != "Info"]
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
        "waived": [f["id"] for f in waived], "demoted": [f["id"] for f in demoted],
        "document": written, "waived_document": waived_document,
        "unjudged": [{"key": i["key"], "ids": i["earlier_ids"]} for i, skip in skip_of if not skip],
        "other_kind": sum(skip.get("reason") == "other_kind" for _, skip in skip_of),
        "no_problem": [{"key": i["key"], "ids": i["earlier_ids"], "why": skip.get("why")}
                       for i, skip in skip_of if skip.get("reason") == "no_problem"],
    }


def cmd_since(pr_url):
    pr = checked_pr(pr_url)
    return since_state(pr, view_pr(pr))


def since_state(pr, view):
    reviews = rest_pages(pr, f"repos/{pr.repo}/pulls/{pr.number}/reviews")
    gates = [r for r in reviews
             if comment_author(r) == view["viewer"]
             and r.get("state") not in ("PENDING", "DISMISSED")
             and is_gate_review(r)
             and COMMIT_RE.fullmatch(r.get("commit_id") or "")]
    head = view["headRefOid"]
    if not gates:
        return {"since": None, "commit": None, "review_url": None, "head_sha": head,
                "fallback": "none"}
    latest = by_time(gates)[-1]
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
        marked, target = source.get("blocking"), source.get("target")
        record = {"id": f["id"], "severity": f["severity"],
                  "blocking": f["severity"] in SERIOUS if marked is None else marked,
                  "state": "verified" if verified else "open", "checked": result is not None,
                  "note": note, "target": target}
        quote = finding_quote(source)
        if result and target and target.get("kind") != "thread" and quote:
            record["quote"] = quote
        prior.append(record)
    return prior, unchanged


def cmd_draft(pr_url, tmp_dir, document, kind, lang, prior_doc, blocking_path=None,
              force_comment=False, since=None):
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
    numbers = next_numbers([*used, *(p["id"] for p in prior)])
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
        "findings": entries, "prior": prior, "waived": earlier_waived(tmp_dir), "posted": False,
    })
    selected = [e for e in entries if e["selected"]]
    return {
        "path": os.path.join(tmp_dir, "draft.jsonl"), "total": len(entries),
        "selected": len(selected),
        "selected_ids": [e["id"] for e in selected],
        "blocking_unjudged": [e["id"] for e in selected
                              if gate and e["doc_id"] not in judged],
        "blocking_fallback": [p["id"] for p in prior if p["state"] == "open"
                              and earlier.get(p["id"], {}).get("blocking") is None],
        "prior_ids": [p["id"] for p in prior], "unchanged": unchanged,
        "pr_body_path": write_pr_body(tmp_dir, view),
        "by_placement": {p: sum(e["placement"] == p for e in selected)
                         for p in ("inline", "file", "body")},
    }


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
        open_prior = [p for p in draft["prior"] if p["state"] == "open" and p["blocking"]]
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
                if (p["note"] or p.get("quote")) and not p.get("worded")]
    return missing + (["overview"] if draft["kind"] == "gate" and "overview" not in draft else [])


def comment_link(url, target, labels):
    """A link to the comment that raised a finding, after a dash, or "" with no such comment."""
    if not target or target.get("kind") not in ANCHORS:
        return ""
    text = labels["thread_link" if target["kind"] == "thread" else "comment_link"]
    return f" — [{text}]({url}#{ANCHORS[target['kind']]}{target['id']})"


def prior_line(draft, record, labels):
    """The line of the review body that shows an earlier finding's state and whether it blocks,
    with a link to the comment that raised it while it stays open.
    """
    icon = {"verified": "✅", "waived": "➖"}.get(record["state"], "💬")
    state = {"verified": labels["resolved"], "waived": labels["waived"]}.get(
        record["state"], labels["unresolved" if record.get("checked") else "not_verified"])
    link = (comment_link(draft.get("url"), record.get("target"), labels)
            if record["state"] == "open" else "")
    return f"- {icon} **{record['id']}**{blocking_mark(record['blocking'], labels)}: {state}{link}"


def review_body(draft, plan, body_findings, post):
    lang = draft.get("comment_lang", draft["lang"]) if post else draft["lang"]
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
        lines += [prior_line(draft, p, labels) for p in draft["prior"]]
        lines.append("")
    if body_findings:
        lines += [f"### {labels['out_of_diff']}", ""]
        for f in body_findings:
            lines += [finding_block(comment_view(f, post), lang, True), ""]
    return "\n".join(lines).strip()


def checked_size(text, what):
    if len(text) > BODY_LIMIT:
        raise Error(f"{what} is {len(text)} characters, past GitHub's limit; select fewer "
                    "findings or shorten them")
    return text


def preview_review(draft, view, post):
    plan = review_plan(draft, view)
    lang = draft.get("comment_lang", draft["lang"]) if post else draft["lang"]
    labels = labels_for(lang)
    by_place = {p: [f for f in plan["selected"] if f["placement"] == p]
                for p in ("inline", "file", "body")}
    lines = []
    if plan["verdict"]:
        label = plan["post_label"] if post else plan["label"]
        lines += [f"**{labels['gate']}: {label}**", ""]
    lines += [f"**{labels['event']}:** {plan['event']}", ""]
    if plan["own_pr"] and plan["wanted"] != plan["event"]:
        lines += [labels["own_pr"], ""]
    if draft.get("comment_lang"):
        lines += [f"**{labels['comment_lang']}:** {draft['comment_lang']}", ""]
    lines += [f"## {labels['body']}", "", review_body(draft, plan, by_place["body"], post), ""]
    for place, title in (("inline", labels["inline"]), ("file", labels["file"])):
        if by_place[place]:
            lines += [f"## {title}", ""]
            for f in by_place[place]:
                block = finding_block(comment_view(f, post), lang, place == "file")
                lines += [f"`{f['location']}`", "", block, ""]
    gate = draft["kind"] == "gate"
    replies = draft_replies(draft, post) if gate else []
    lines += replies_section(replies, post, labels)
    excluded = [f for f in draft["findings"] if not f["selected"]]
    if excluded and not post:
        lines += [f"## {labels['excluded']}", ""]
        for blocking in (True, False):
            mark = f"{ATTENTION} " if blocking else ""
            lines += [f"- {mark}**{f['id']}** `{f['location']}`: {f['excluded_reason'] or ''}"
                      for f in excluded if (f["severity"] in SERIOUS) == blocking]
    if draft.get("waived") and not post:
        lines += ["", f"## {labels['withdrawn']}", ""]
        lines += [withdrawn_line(f) for f in draft["waived"]]
    return "\n".join(lines) + "\n", {
        "event": plan["event"], "verdict": plan["verdict"], "own_pr": plan["own_pr"],
        "selected": len(plan["selected"]), "comment_lang": draft.get("comment_lang"),
        "wording_missing": wording_missing(draft),
        **({"replies": selected_count(replies)} if gate else {}),
    }


def preview_posted(draft, view, post):
    """The preview of a gate draft whose review went out: the verification replies it has yet to
    send, with the verdict previewed before the review went out.
    """
    lang = draft.get("comment_lang", draft["lang"]) if post else draft["lang"]
    labels = labels_for(lang)
    replies = draft_replies(draft, post)
    refuse_reply_marks(replies, post)
    lines = [labels["review_posted"], ""]
    if draft.get("comment_lang"):
        lines += [f"**{labels['comment_lang']}:** {draft['comment_lang']}", ""]
    lines += replies_section(replies, post, labels)
    return "\n".join(lines) + "\n", {
        "verdict": draft.get("previewed_verdict"),
        "own_pr": (view.get("author") or {}).get("login") == view["viewer"],
        "comment_lang": draft.get("comment_lang"), "replies": selected_count(replies),
    }


def replies_section(replies, post, labels):
    """The lines that preview a gate draft's verification replies, if any."""
    if not replies:
        return []
    lines = [f"## {labels['replies']}", ""]
    for entry in replies:
        lines += reply_lines(entry, post, "###")
    return lines


def selected_count(replies):
    return sum(1 for entry in replies if entry.get("selected", True))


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
        entry.setdefault("posted", False)
        ids = entry.setdefault("finding_ids", [])
        verified = entry.setdefault("verified", [])
        if (not finding_ids_only(ids) or not finding_ids_only(verified) or set(verified) - set(ids)
                or not valid_results(entry)):
            raise Error(f"malformed reply: {entry!r}")
    return replies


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


def reply_text(entry, post):
    return (post and entry.get("post_body")) or entry["body"]


def shown_reply(entry, post):
    """The reply's wording, with a heading for each finding ID it does not show."""
    text = reply_text(entry, post)
    headings = [f"**{severity_of(fid)} {fid}**" for fid in dict.fromkeys(entry["finding_ids"])]
    missing = [heading for heading in headings if heading not in text]
    return f"{', '.join(missing)}: {text}" if missing else text


def reply_lines(entry, post, heading, author=None):
    """The preview of a reply under a heading of the given level, with whom it mentions."""
    state = "" if entry.get("selected", True) else " (not selected)"
    target = "" if entry["target_id"] is None else f" {entry['target_id']}"
    ids = ", ".join(entry["finding_ids"])
    lines = [f"{heading} {entry['kind']}{target}{state}", "", f"Findings: {ids}", ""]
    if entry["verified"]:
        lines += [f"Verified: {', '.join(entry['verified'])}", ""]
    if author:
        lines += [f"Mentions: @{author}", ""]
    return lines + [shown_reply(entry, post), ""]


def preview_replies(pr, data, viewer, post):
    replies = validated_replies(data)
    lines = []
    for entry in replies:
        goes_out = entry["selected"] and not entry["posted"]
        author = reply_author(pr, entry, viewer) if goes_out else None
        lines += reply_lines(entry, post, "##", author)
    return "\n".join(lines), {"replies": sum(e["selected"] and not e["posted"] for e in replies),
                              "comment_lang": data.get("comment_lang")}


def post_differs(data):
    """The IDs of what goes out in other wording than the preview's; for a gate draft whose review
    went out, of its replies only.
    """
    if not is_draft(data):
        return list(dict.fromkeys(replies_differ(data["replies"])))
    review_left = not (data["kind"] == "gate" and data.get("posted"))
    ids = [f["id"] for f in data["findings"] if review_left and f["selected"]
           and comment_view(f, True) != comment_view(f, False)]
    if data.get("replies_built"):
        ids += replies_differ(draft_replies(data, True))
    else:
        ids += [p["id"] for p in replied_prior(data)
                if any(p.get(f"post_{field}") and p[f"post_{field}"] != p.get(field)
                       for field in ("note", "quote"))]
    if not review_left:
        return list(dict.fromkeys(ids))
    verdict = data.get("previewed_verdict")
    if verdict and verdict_label(data, verdict, True) != verdict_label(data, verdict):
        ids.append("verdict_labels")
    if data.get("post_overview") and data["post_overview"] != data.get("overview"):
        ids.append("overview")
    return ids


def replies_differ(replies):
    """The finding IDs, or the kind and target of one with none, of the replies still to go out
    in other wording than the preview's.
    """
    ids = []
    for entry in replies:
        if entry["selected"] and not entry["posted"] and reply_text(entry, True) != entry["body"]:
            ids += entry["finding_ids"] or [f"{entry['kind']} {entry['target_id']}"]
    return ids


def cmd_preview(pr_url, path):
    pr = checked_pr(pr_url)
    data = read_post_file(path)
    gate = is_draft(data) and data["kind"] == "gate"
    if gate:
        settle_previewed_review(pr, path, data)
    if gate and data.get("posted"):
        view = view_pr(pr, require_open=False)
        text, summary = preview_posted(data, view, False)
        post_text, _ = preview_posted(data, view, True)
    elif is_draft(data):
        if not wording_missing(data):
            check_marks(data)
        view = view_for_draft(pr, data)
        text, summary = preview_review(data, view, False)
        post_text, _ = preview_review(data, view, True)
        if summary["verdict"]:
            data["previewed_verdict"] = summary["verdict"]
            write_post_file(path, data)
    else:
        viewer = view_pr(pr, require_open=False)["viewer"]
        text, summary = preview_replies(pr, data, viewer, False)
        post_text, _ = preview_replies(pr, data, viewer, True)
    stem = re.sub(r"\.jsonl$", "", path)
    paths = {"preview_path": stem + "-preview.md", "post_preview_path": stem + "-post.md"}
    for name, content in (("preview_path", text), ("post_preview_path", post_text)):
        with open(paths[name], "w", encoding="utf-8", newline="\n") as f:
            f.write(content)
    return {**paths, **summary, "post_differs": post_differs(data)}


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
        if "post_quote" in values:
            if kind != "prior" or not record.get("quote"):
                raise Error(f"malformed wording: {record['id']} has no quote to put in other "
                            f"words: {entry!r}")
            if not values["post_quote"].strip():
                raise Error(f"malformed wording: post_quote is blank: {entry!r}")
        # A result line of a reply holds note and post_note, a quote line post_quote, and a
        # heading post_categories.
        for field in ("note", "post_note", "post_quote", "post_categories"):
            if field in values and ("\n" in values[field] or "\r" in values[field]):
                raise Error(f"malformed wording: {field} holds a line break: {entry!r}")
        record.update(values, worded=True)
    data.update(overview)
    check_marks(data)


def check_marks(draft):
    """Refuses wording under which a comment or the review body, previewed or posted, would show
    other blocking marks than the draft's, with every selected finding in the body, or a
    verification reply of a gate draft would show any.
    """
    selected = [f for f in draft["findings"] if f["selected"]]
    plan = {"verdict": "PASS" if draft["kind"] == "gate" else None, "label": "PASS",
            "post_label": "PASS", "conflict": False, "selected": selected}
    for post in (False, True):
        lang = draft.get("comment_lang", draft["lang"]) if post else draft["lang"]
        labels = labels_for(lang)
        for f in selected:
            for with_location in (False, True):
                block = finding_block(comment_view(f, post), lang, with_location)
                refuse_marks(marks_in(block), drafted_marks([f], labels),
                             f"the comment of {f['id']}", post)
        expected = drafted_marks(draft["prior"], labels, True) + drafted_marks(selected, labels)
        refuse_marks(marks_in(review_body(draft, plan, selected, post)), expected,
                     "the review body", post)
        if draft["kind"] == "gate":
            refuse_reply_marks(draft_replies(draft, post), post)


def refuse_reply_marks(replies, post):
    """Refuses a verification reply still to go out that, previewed or posted, would show a
    blocking mark.
    """
    for entry in replies:
        if entry.get("selected", True) and not entry.get("posted"):
            refuse_marks(marks_in(shown_reply(entry, post)), [],
                         f"the reply to {', '.join(entry['finding_ids'])}", post)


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
        shown = marks_in(shown_reply(reply, False)) + marks_in(shown_reply(reply, True))
        if shown:
            ids = ", ".join(dict.fromkeys(fid for fid, _ in shown))
            raise Error(f"malformed wording: reply {index} would show blocking marks for {ids}")


def check_results(reply, index, field, text):
    """Refuses a rewrite of a verification reply that drops what replies wrote of a result: body
    keeps each heading with its result sentence at the start of a line, and each quote, and
    post_body, which may be translated, each heading and the commit. Either shows the headings
    in order, with no other, counting only those that start a line outside code, after any
    indent or list marker.
    """
    visible = without_comments(text).replace("\r\n", "\n")
    # Only code still matches in visible text; masking it keeps the offsets and leaves no line
    # start inside code.
    masked = HTML_COMMENT_RE.sub(lambda m: "`" * len(m.group(0)), visible)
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


def add_thread(pr, review_id, finding, draft, as_file):
    body = finding_block(comment_view(finding, True), draft["comment_lang"], as_file)
    path, line = split_location(finding["location"])
    fields = {"pullRequestReviewId": review_id, "path": path,
              "body": checked_size(body, f"{finding['id']}")}
    if as_file:
        fields["subjectType"] = "FILE"
    else:
        fields.update(subjectType="LINE", line=line, side="RIGHT")
    graphql(pr, ADD_THREAD, input=fields)


def settle_failed_review(pr, review_id, path, draft, error, replies):
    """Returns the URL of a review a failed call still submitted; raises otherwise, saying how
    to go on with the replies, if any, that are to follow it.
    """
    try:
        node = graphql(pr, REVIEW_STATE, id=review_id).get("node") or {}
        if not node.get("state"):
            raise Error("GitHub did not report its state")
    except Exception as e:
        draft["posted"] = True
        write_post_file(path, draft)
        advice = ("post again, which sends the replies to the earlier findings only once it reads "
                  "that the review went out" if replies
                  else f"check {pr.url} before running the skill again")
        raise Error(f"{error}; whether the review went out is unknown ({e}): {advice}") from None
    if node["state"] != "PENDING":
        return node.get("url")
    try:
        graphql(pr, DELETE_REVIEW, input={"pullRequestReviewId": review_id})
    except Error as e:
        raise Error(f"{error}; the pending review could not be deleted ({e}): submit or discard "
                    "it on GitHub before running the skill again") from None
    draft.pop("review_id", None)
    write_post_file(path, draft)
    raise error


def earlier_review_state(pr, review_id):
    """The state node of the review an earlier run of this draft created, or None when it is
    gone; raises, with nothing sent, when the state cannot be read.
    """
    try:
        node = graphql(pr, REVIEW_STATE, id=review_id).get("node")
        if node is not None and not node.get("state"):
            raise Error("GitHub did not report its state")
    except Exception as e:
        if isinstance(e, Rejected) and e.types == {"NOT_FOUND"}:
            return None
        raise Error(f"whether the review of an earlier run went out is unknown ({e}): nothing "
                    f"was sent; check {pr.url} and try again") from None
    return node


def settle_previewed_review(pr, path, draft):
    """Before a gate draft is previewed, reads the state of a review that the draft holds without
    its URL: records one that went out, and refuses a draft marked posted whose review did not,
    since post sends nothing from it. Changes nothing on GitHub.
    """
    if draft.get("review_url") or not draft.get("review_id"):
        return
    marked_posted = draft.get("posted")
    node = record_earlier_review(pr, path, draft)
    if not marked_posted or (node and node["state"] != "PENDING"):
        return
    discard = "discard its pending review on GitHub and " if node else ""
    raise Error(f"the review did not go out: nothing was previewed; {discard}run the skill again "
                "from the start")


def settle_posted_review(pr, path, draft):
    """Before post does anything else with a gate draft marked posted, reads the state of a review
    that the draft holds without its URL, as a failed call leaves one whose state was unknown:
    records the URL of one that went out, and otherwise deletes one still pending and refuses.
    """
    review_id = draft.get("review_id")
    if draft.get("review_url") or not review_id:
        return
    node = record_earlier_review(pr, path, draft)
    if node and node["state"] != "PENDING":
        return
    if node:
        try:
            graphql(pr, DELETE_REVIEW, input={"pullRequestReviewId": review_id})
        except Error as e:
            raise Error(f"the review did not go out, and its pending review could not be deleted "
                        f"({e}): nothing was sent; discard it on GitHub and run the skill again "
                        "from the start") from None
    raise Error("the review did not go out: nothing was sent; run the skill again from the start")


def record_earlier_review(pr, path, draft):
    """The state node of the review an interrupted run of this draft created, or None with no such
    review or when it is gone. Records in the draft one that went out, and changes nothing on
    GitHub.
    """
    review_id = draft.get("review_id")
    if not review_id:
        return None
    node = earlier_review_state(pr, review_id)
    if node and node["state"] != "PENDING":
        draft["posted"] = True
        if node.get("url"):
            draft["review_url"] = node["url"]
        write_post_file(path, draft)
    return node


def settle_earlier_review(pr, path, draft):
    """Settles the review an interrupted run of this draft created, before anything goes out, and
    returns its URL when it went out.
    """
    review_id = draft.get("review_id")
    if not review_id:
        return None
    node = record_earlier_review(pr, path, draft)
    if node and node["state"] != "PENDING":
        return node.get("url") or pr.url
    if node:
        try:
            graphql(pr, DELETE_REVIEW, input={"pullRequestReviewId": review_id})
        except Error as e:
            raise Error(f"the pending review of an earlier run could not be deleted ({e}): submit "
                        "or discard it on GitHub before running the skill again") from None
    draft.pop("review_id")
    write_post_file(path, draft)
    return None


def same_text(left, right):
    normalized = [(text or "").replace("\r\n", "\n").strip() for text in (left, right)]
    return normalized[0] == normalized[1]


def confirm_review(pr, review_id, url, event, body, threads):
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
    if found != threads:
        problems.append(f"{found} comments of {threads}")
    if problems:
        raise Error(f"the review at {url} went out but reads back with {', '.join(problems)}")


def replies_left(draft):
    """Whether a gate draft has verification replies not yet sent, recorded or still to build."""
    if draft["kind"] != "gate":
        return False
    if not draft.get("replies_built"):
        return bool(gate_replies(draft, True))
    return any(e.get("selected", True) and not e.get("posted") for e in draft["replies"])


def record_replies(path, draft, replies):
    draft.update(replies=replies, replies_built=True)
    validated_replies(draft)
    write_post_file(path, draft)


def check_replies(pr, replies, viewer):
    """Refuses, before any goes out, a reply whose comment is not on the pull request or whose
    body is past GitHub's limit.
    """
    for entry in replies:
        if entry.get("selected", True) and not entry.get("posted"):
            reply_request(pr, entry, viewer)


def send_gate_replies(pr, path, draft, viewer):
    """Sends the verification replies a posted gate draft records and has not sent."""
    replies = validated_replies(draft)
    for post in (False, True):
        refuse_reply_marks(replies, post)
    try:
        check_replies(pr, replies, viewer)
        return send_replies(pr, path, draft, replies, viewer)
    except Error as e:
        raise Error(f"the review at {draft.get('review_url') or pr.url} went out, but the replies "
                    f"stopped: {e}; post again to send only the replies not sent yet") from None


def resume_replies(pr, path, draft, viewer):
    """Sends the verification replies of a gate draft whose review went out earlier."""
    if not draft.get("replies_built"):
        record_replies(path, draft, built_replies(draft))
    urls = send_gate_replies(pr, path, draft, viewer)
    return {"review_url": draft.get("review_url"), "replies": len(urls), "reply_urls": urls,
            "resumed": True}


def post_review(pr, path, draft):
    if (draft.get("url") or "").casefold() != pr.url.casefold():
        raise Error(f"{path} is not a draft of {pr.url}")
    if draft.get("posted"):
        if draft["kind"] == "gate":
            settle_posted_review(pr, path, draft)
        if replies_left(draft):
            return resume_replies(pr, path, draft, view_pr(pr, require_open=False)["viewer"])
        raise Error("this review was already posted")
    earlier = settle_earlier_review(pr, path, draft)
    if earlier:
        if replies_left(draft):
            return resume_replies(pr, path, draft, view_pr(pr, require_open=False)["viewer"])
        raise Error(f"this review was already posted by an earlier run: {earlier}")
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
    check_marks(draft)
    previewed = draft.get("previewed_verdict")
    gate = draft["kind"] == "gate"
    if gate and previewed != plan["verdict"]:
        shown = f"the preview showed {previewed}" if previewed else "no preview was made"
        raise Error(f"{shown}, but the verdict is now {plan['verdict']}; preview it again")
    replies = built_replies(draft) if gate else []
    check_replies(pr, replies, view["viewer"])
    try:
        created = graphql(pr, ADD_REVIEW, input={"pullRequestId": view["id"],
                                                 "commitOID": draft["head_sha"]})
    except Error as e:
        raise Error(f"{e}; a pending review of yours may be in the way: submit or discard it on "
                    "GitHub before running the skill again") from None
    review_id = created["addPullRequestReview"]["pullRequestReview"]["id"]
    to_body, fallbacks = [], []
    counts = {"inline": 0, "file": 0}
    recovered = None
    try:
        draft["review_id"] = review_id
        write_post_file(path, draft)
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
        body = checked_size(review_body(draft, plan, to_body, True), "the review body")
        submitted = graphql(pr, SUBMIT_REVIEW, input={
            "pullRequestReviewId": review_id, "event": plan["event"], "body": body})
        url = submitted["submitPullRequestReview"]["pullRequestReview"]["url"]
    except Exception as e:
        # GitHub can apply a submit whose response fails.
        url = settle_failed_review(pr, review_id, path, draft, e, replies)
        recovered = str(e)
    draft["posted"] = True
    if url:
        draft["review_url"] = url
    write_post_file(path, draft)
    if not recovered:
        try:
            confirm_review(pr, review_id, url, plan["event"], body,
                           counts["inline"] + counts["file"])
        except Error as e:
            if not replies:
                raise
            raise Error(f"{e}; post again to send the replies to the earlier findings") from None
    result = {
        "review_url": url,
        "event": plan["event"], "verdict": plan["verdict"], "own_pr": plan["own_pr"],
        "inline": counts["inline"], "file": counts["file"], "body": len(to_body),
        "fallbacks": fallbacks, "recovered_from": recovered, "confirmed": not recovered,
    }
    if gate:
        record_replies(path, draft, replies)
        urls = send_gate_replies(pr, path, draft, view["viewer"])
        result.update(replies=len(urls), reply_urls=urls)
    return result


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


def reply_request(pr, entry, viewer):
    """Where a reply is sent, the comment it answers, the comments it joins there, and its body."""
    body = shown_reply(entry, True)
    if entry["kind"] == "thread":
        comment = rest_get(pr, f"repos/{pr.repo}/pulls/comments/{entry['target_id']}")
        if not belongs(pr, comment.get("pull_request_url"), "pulls"):
            raise not_on_pr(pr, entry["target_id"])
        answered = comment.get("in_reply_to_id") or entry["target_id"]
        collection = f"repos/{pr.repo}/pulls/{pr.number}/comments"
        path = f"{collection}/{answered}/replies"
    else:
        author = reply_author(pr, entry, viewer)
        if author:
            body = f"@{author} {body}"
        answered = entry["target_id"]
        collection = path = f"repos/{pr.repo}/issues/{pr.number}/comments"
    return path, answered, collection, checked_size(body, "a reply")


def sent_reply(pr, entry, collection, answered, body, viewer):
    """The URL of the viewer's comment with this body in the collection, in the answered thread for
    a thread reply, or None.
    """
    for comment in rest_pages(pr, collection):
        same = same_text(comment.get("body"), body)
        in_place = entry["kind"] != "thread" or comment.get("in_reply_to_id") == answered
        if same and in_place and comment_author(comment) == viewer:
            return comment.get("html_url") or pr.url
    return None


def confirm_reply(pr, entry, sent, answered, body, viewer):
    """Reads a reply back and returns its URL."""
    url = sent.get("html_url") or pr.url
    kind = "pulls" if entry["kind"] == "thread" else "issues"
    try:
        comment = rest_get(pr, f"repos/{pr.repo}/{kind}/comments/{sent.get('id')}")
    except Error as e:
        raise Error(f"the reply at {url} went out but could not be read back: {e}") from None
    problems = []
    if not same_text(comment.get("body"), body):
        problems.append("another body")
    if comment_author(comment) != viewer:
        problems.append(f"author {comment_author(comment)}")
    if entry["kind"] == "thread" and comment.get("in_reply_to_id") != answered:
        problems.append(f"thread {comment.get('in_reply_to_id')} for {answered}")
    if problems:
        raise Error(f"the reply at {url} went out but reads back with {', '.join(problems)}")
    return comment.get("html_url") or url


def post_replies(pr, path, data):
    replies = validated_replies(data)
    if not data.get("comment_lang") and any(e["selected"] and not e["posted"] for e in replies):
        raise Error("the wording is not complete, run gh-review.py wording first")
    urls = send_replies(pr, path, data, replies, view_pr(pr, require_open=False)["viewer"])
    return {"posted": len(urls), "urls": urls, "confirmed": len(urls)}


def send_replies(pr, path, data, replies, viewer):
    """Sends the selected replies not yet sent, one by one, marking each in the file at path, and
    returns their URLs.
    """
    urls = []
    for entry in replies:
        if not entry["selected"] or entry["posted"]:
            continue
        target, answered, collection, body = reply_request(pr, entry, viewer)
        # GitHub can apply a post whose response fails.
        url = None
        if entry.get("attempted"):
            url = sent_reply(pr, entry, collection, answered, body, viewer)
        sent = None
        if not url:
            entry["attempted"] = True
            write_post_file(path, data)
            sent = rest_post(pr, target, {"body": body})
        entry["posted"] = True
        write_post_file(path, data)
        urls.append(confirm_reply(pr, entry, sent, answered, body, viewer) if sent else url)
    return urls


def base_changed_after(pr, moment):
    """Whether the base branch was changed, force-pushed, or deleted at or after moment, an ISO 8601
    UTC timestamp, counting a timeline too long for one page as changed.
    """
    data = graphql(pr, BASE_CHANGES, owner=pr.owner, name=pr.name, number=pr.number)
    events = data["repository"]["pullRequest"]["timelineItems"]
    return (events["pageInfo"]["hasNextPage"]
            or any(node["createdAt"] >= moment for node in events["nodes"]))


def commit_on_pr(pr, sha, head):
    if sha == head:
        return True
    try:
        compare = rest_get(pr, f"repos/{pr.repo}/compare/{sha}...{head}")
    except Error as e:
        if "(HTTP 404)" not in str(e):
            raise
        return False
    return compare.get("status") in ("ahead", "identical")


def pushed_state(pr, commits_path):
    commits = read_records(commits_path, FIX_COMMITS)["commits"]
    head = view_pr(pr, require_open=False)["headRefOid"]
    tip = commits[0]["sha"] if commits else None
    return {"pushed": tip is None or commit_on_pr(pr, tip, head), "head_sha": head, "tip": tip}


def cmd_pushed(pr_url, commits_path):
    return pushed_state(checked_pr(pr_url), commits_path)


def cmd_post(pr_url, path, commits_path):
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


def resolved_roots(pr):
    """The IDs of the first comments of the threads resolved on GitHub."""
    roots, cursor = set(), None
    for _ in range(MAX_PAGES):
        data = graphql(pr, REVIEW_THREADS, owner=pr.owner, name=pr.name, number=pr.number,
                       cursor=cursor)
        threads = data["repository"]["pullRequest"]["reviewThreads"]
        for thread in threads["nodes"]:
            first = thread["comments"]["nodes"]
            if thread["isResolved"] and first:
                roots.add(first[0]["databaseId"])
        if not threads["pageInfo"]["hasNextPage"]:
            break
        cursor = threads["pageInfo"]["endCursor"]
    return roots


def cmd_raised(pr_url, tmp_dir, discussion=False):
    pr = checked_pr(pr_url)
    reviews, comments, issue_comments = visible_comments(pr)
    dismissed = {r.get("id") for r in reviews if r.get("state") == "DISMISSED"}
    resolved = set() if discussion else resolved_roots(pr)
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
        shared = participants(view_pr(pr, require_open=False))
        outside = [r for r in reviews if r.get("id") not in dismissed] + issue_comments
        spoken_outside = [spoken(c, shared["viewer"]) for c in outside]
        conversation_path = os.path.join(directory, "conversation.jsonl")
        write_records(conversation_path,
                      {"conversation": by_time(c for c in spoken_outside if c["text"])},
                      CONVERSATION)
    for n, batch in enumerate(batches, 1):
        write_records(os.path.join(directory, f"batch-{n}.jsonl"),
                      {**shared, "comments": [c for unit in batch for c in unit]}, RAISED_BATCH)
    return {"directory": directory, "batches": len(batches),
            "comments": sum(len(unit) for batch in batches for unit in batch),
            "conversation_path": conversation_path}


def cmd_participants(pr_url):
    return participants(view_pr(checked_pr(pr_url), require_open=False))


def cmd_fixes(pr_url, tmp_dir, document):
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


def result_of(fid, verified, note, labels, short, target, quote):
    """A finding's result in a verification reply: its heading, its result sentence, text, the two
    joined and followed by the note, the reply's target, and the quote that names the finding
    outside threads.
    """
    head = f"{'✅' if verified else '💬'} **{severity_of(fid)} {fid}**"
    result = labels["confirmed" if verified else "not_resolved"].format(sha=short)
    text = f"{head}: {result}" + (f" {note}" if note or not verified else "")
    return {"id": fid, "head": head, "result": result, "text": text, "verified": verified,
            "target": target, "quote": quote}


def reply_of(kind, target_id, results, short):
    """A reply record of the results, each quoted outside threads."""
    quotes = [f"> {r['quote']}" if kind != "thread" and r["quote"] else None for r in results]
    return {"kind": kind, "target_id": target_id, "finding_ids": [r["id"] for r in results],
            "body": "\n\n".join(r["text"] + (f"\n\n{quote}" if quote else "")
                                for r, quote in zip(results, quotes)),
            "verified": [r["id"] for r in results if r["verified"]], "commit": short,
            "results": [{"id": r["id"], "head": r["head"], "result": r["result"], "quote": quote}
                        for r, quote in zip(results, quotes)]}


def grouped_replies(results, short):
    """The replies of the results: one in the thread of each finding raised in a thread, then
    one issue comment for all the others.
    """
    replies = [reply_of("thread", r["target"]["id"], [r], short)
               for r in results if r["target"]["kind"] == "thread"]
    outside = [r for r in results if r["target"]["kind"] != "thread"]
    return replies + ([reply_of("issue", None, outside, short)] if outside else [])


def replied_prior(draft):
    """The prior records that get a verification reply."""
    return [p for p in draft["prior"]
            if p["state"] != "waived" and p.get("checked") and p.get("target")]


def gate_replies(draft, post):
    """The verification replies to the earlier findings of a gate draft, from its prior records,
    in the preview's wording or in the wording that goes out.
    """
    labels = labels_for(draft.get("comment_lang", draft["lang"]) if post else draft["lang"])
    short = draft["head_sha"][:SHORT_SHA]
    return grouped_replies([
        result_of(p["id"], p["state"] == "verified", (post and p.get("post_note")) or p["note"],
                  labels, short, p["target"], (post and p.get("post_quote")) or p.get("quote", ""))
        for p in replied_prior(draft)], short)


def built_replies(draft):
    """The reply lines post records for the verification replies of a gate draft: body in the
    preview's wording and, when it differs, post_body in the wording that goes out.
    """
    replies = gate_replies(draft, False)
    for entry, sent in zip(replies, gate_replies(draft, True)):
        if sent["body"] != entry["body"]:
            entry["post_body"] = sent["body"]
    return replies


def draft_replies(draft, post):
    """The verification replies of a gate draft not sent yet: the reply lines post recorded, once
    it has, or else those its prior records give, in the preview's wording or in the wording that
    goes out.
    """
    if draft.get("replies_built"):
        return [entry for entry in validated_replies(draft) if not entry["posted"]]
    return gate_replies(draft, post)


def cmd_replies(pr_url, tmp_dir, document, lang):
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
        results.append(result_of(fid, verified, note, labels, short, source["target"],
                                 finding_quote(source)))
    replies = grouped_replies(results, short)
    path = os.path.join(tmp_dir, "replies.jsonl")
    write_records(path, {"replies": replies}, REPLIES)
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
    command("wording", "pr_url", "path")
    command("comments", "pr_url", "tmp_dir")
    raised = command("raised", "pr_url", "tmp_dir")
    raised.add_argument("--discussion", action="store_true")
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
    if args.command == "wording":
        return cmd_wording(args.pr_url, args.path)
    if args.command == "comments":
        return cmd_comments(args.pr_url, args.tmp_dir)
    if args.command == "raised":
        return cmd_raised(args.pr_url, args.tmp_dir, args.discussion)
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
