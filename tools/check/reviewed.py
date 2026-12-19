"""Check that a pushed tree carries its review stamp: the landing gate, read at the push.

tools/review.py writes the stamp once both vendors that did not write a change have read it and every finding
is fixed or dismissed. Nothing held a push to that until this check: verify knows of no review.

One rule, `review-stamp`, at a push: the tree of HEAD has a stamp written for it, from the base the push
measures it from, or carries to it across a moved base, unless the push changes only files under docs/. The
stamp is keyed by the tree with docs/ left out, and names its base's key the same way, and review.standing()
compares them for this check, for tools/doctor.py and for `review.py --status` alike. Where the keys differ it
asks review.unmoved() whether the stamp carries: the change from the new base is the one that was read, apart
from what origin/main changed since, and the new tree passed at least the focused checks.

What the check does not hold: the stamp is a file in the git directory, local as verify's record is, so nothing
on GitHub checks it, and a push with --no-verify skips the pre-push hook, and this check with it.

The stamp is required at push. The same harness rules run before review, when there is no stamp yet.
The pre-push hook names the commit git
gave it in `O2_PUSHED`, and that commit is what is read here, not whatever is checked out when this runs.
A run by hand has no such name and reads HEAD.

The change is measured from the commit origin's main is at, asked of origin as `main-held` asks it: that is
what the squash lands on. On a branch that holds it, it is also where the branch left main, which is where
tools/review.py measures from, so the two agree on whether a review is owed. Where this checkout's origin/main
is behind origin's, the review measured from an older base, and its stamp is stale here: a fetch, and then
the review, put that right. A branch that does not hold it
gets no hit here: `main-held` refuses that push in the same run, and what such a branch changes cannot be
told until it holds main. When origin has no main at all, the change is the whole tree: one with nothing
outside docs/ still needs no review, and any other is refused with a line that says tools/review.py has no
main to measure from either.
"""

from __future__ import annotations

import os
import subprocess
from collections.abc import Iterable

import commits
from core import Hit, check, git

# The commit being pushed, as tools/hooks/pre-push exports it.
PUSHED = "O2_PUSHED"


@check(
    "review-stamp",
    rule=(
        "A pushed tree carries the stamp tools/review.py writes once both other vendors have reviewed the change, "
        "or one has for a prose change, and the stamp is for that tree measured from the base the push measures "
        "it from, or carries to it across a moved base as tools/review.py's unmoved() allows, unless the push "
        "changes only files under docs/: the push agent merges what is pushed, so this "
        "is what holds an unreviewed change off main."
    ),
    at_push=True,
)
def stamped() -> Iterable[Hit]:
    """Yield a hit if the pushed commit's tree wants a review and the stamp here is not for it."""
    import review  # only here: its imports cost time that a commit and a verify run should not pay

    commit = os.environ.get(PUSHED) or "HEAD"
    main = commits.origin_main()
    if main and not commits.holds(main, commit):
        return
    key = review.key_of(commit)
    # With no main at origin, the base is the key of a tree with nothing outside docs/: the empty tree's.
    base = review.key_of(main) if main else review.git("mktree", stdin="").strip()
    how, held = review.standing(key, base)
    if how in (review.UNOWED, review.STAMPED):
        return
    if main is None:
        message = (
            f"origin has no main, so the whole tree of {commit[:12]} is the change and it has no review stamp "
            "for it; tools/review.py has no main to measure a review from either. Main is put there first, "
            "which is the dev's to do"
        )
        yield Hit("review-stamp", "", 0, message)
        return
    # tools/review.py measures from this checkout's origin/main: behind origin's, it reads from the old base, and
    # finds a stamp, or no change, that the push does not.
    try:
        behind = git("rev-parse", "--verify", "-q", f"{commits.MAIN}^{{commit}}").strip() != main
    except subprocess.CalledProcessError:
        behind = True
    fetch = f"`git fetch origin`, as {commits.MAIN} here is not where origin's main is; then " if behind else ""
    if how == review.UNSTAMPED:
        message = f"the tree of {commit[:12]} has no review stamp: {fetch}`python tools/review.py` reviews it"
    else:
        message = (
            f"the tree of {commit[:12]}, measured from origin's main, is not what the review read: "
            f"{review.stale_why(held, key, base)}. {fetch}`python tools/review.py` reads it again"
        )
    yield Hit("review-stamp", "", 0, message)
