"""Check that a pushed tree carries its review stamp: the landing gate, read at the push.

tools/review.py writes the stamp once both vendors that did not write a change have read it and every finding
is fixed or dismissed. Nothing held a push to that until this check: verify knows of no review.

One rule, `review-stamp`, at a push: the tree of HEAD has a stamp written for it, unless the push changes
only files under docs/. The stamp is keyed by the tree with docs/ left out, so both halves are one
comparison of keys, and review.standing() makes it for this check, for tools/doctor.py and for
`review.py --status` alike.

It runs at a push and not in verify because of the order, not the network: the review comes after verify
has passed, so verify always runs on a tree that has no stamp yet. The pre-push hook names the commit git
gave it in `O2_PUSHED`, and that commit is what is read here, not whatever is checked out when this runs.
A run by hand has no such name and reads HEAD.

The change is measured from the commit origin's main is at, asked of origin as `main-held` asks it: that is
what the squash lands on. On a branch that holds it, it is also where the branch left main, which is where
tools/review.py measures from, so the two agree on whether a review is owed. A branch that does not hold it
gets no hit here: `main-held` refuses that push in the same run, and what such a branch changes cannot be
told until it holds main. When origin has no main at all, the change is the whole tree: one with nothing
outside docs/ still needs no review, and any other is refused with a line that says tools/review.py has no
main to measure from either.
"""

from __future__ import annotations

import os
from collections.abc import Iterable

import commits
from core import Hit, check

# The commit being pushed, as tools/hooks/pre-push exports it.
PUSHED = "O2_PUSHED"


@check(
    "review-stamp",
    rule=(
        "A pushed tree carries the stamp tools/review.py writes once both other vendors have reviewed the change, "
        "or one has for a prose change, unless the push changes only files under docs/: the push agent merges what "
        "is pushed, so this is what "
        "holds an unreviewed change off main."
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
    elif how == review.UNSTAMPED:
        message = f"the tree of {commit[:12]} has no review stamp: `python tools/review.py` reviews it"
    else:
        message = (
            f"the review stamp is for tree {str(held['key'])[:12]}, and the tree of {commit[:12]} with "
            f"{review.UNREVIEWED}/ left out is {key[:12]}: it changed after the review, so "
            "`python tools/review.py` reads it again"
        )
    yield Hit("review-stamp", "", 0, message)
