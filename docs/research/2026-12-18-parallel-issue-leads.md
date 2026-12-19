# How many issue leads can O2 keep productive?

> **Provenance.** Codex, 2026-12-18. I examined 30 first-parent changes through
> [fa758f0](https://github.com/gauss8/O2/commit/fa758f09f720efc5e4f2ea332df567b36f9a0cde),
> checked file counts a second way with parent-to-child diffs, replayed their file sets, and aggregated
> local gate, review and dispatch records through 23:25:30 Eastern. I read the linked papers or their
> abstracts, engineering reports, vendor documentation, O2 code and open issues. I did not reproduce
> the outside studies, run new model teams or change a live queue. The replay measures opportunities
> for concurrent edits. It cannot establish time saved, correctness or an optimal team size.

## What I would try first

Give the main agent **two leads for independent builds and a third for a bounded experiment**.
Let that third lead own a third build when its inputs are stable and review capacity is available.
Keep one issue at a time in final integration. A fourth lead is worth testing when three have useful
work and another independent issue often waits.

The biggest opportunity in this sample comes from **when shared documents are written**.
O2 already hands over docs after review. Keep the shared edits there, let leads prepare evidence
privately while they build, and give one issue at a time write access to the shared text through
landing. Claiming those documents early can serialize unrelated builds.

With those edits deferred, the replay took **16 batches at two leads, 13 at three and 13 at four**.
When I also kept every pair with a Python name warning apart, all three configurations took
**20 batches**. The value of a third builder depends on which warnings really require waiting.

This is a proposed trial. [#106](https://github.com/gauss8/O2/issues/106) specifies two issue leads
and a waiting third. Keep that as the control. A higher cap and choosing work by likely file overlap
would extend its scope. The [worktree decision](../decisions/2026-12-13.md) concerns isolation.
It sets no maximum. There is no change here to idle starts, who approves a push or which reviews count.

## What the last 30 changes tell us

Each change named a different issue, landed December 15–18. Of the 30, 26 changed
`docs/design/harness.md`, 16 changed `docs/design/glossary.md`, 12 changed `tools/review.py`
and nine changed `tools/dispatch.py`. A task called “docs” can change code and a task called
“engine” can change harness files. Assign by the work each needs.

The table counts consecutive groups with no path in common between any two changes. Renames
count at both ends. There were 29 pairs, 28 triples and 27 groups of four.

| Paths reserved during the build | Pairs | Triples | Groups of four |
|---|---:|---:|---:|
| Every path in the eventual change | 6/29 | 0/28 | 0/27 |
| Defer only `docs/design/harness.md` | 13/29 | 4/28 | 1/27 |
| Also defer `docs/design/glossary.md` and `docs/decisions/` | 21/29 | 10/28 | 5/27 |
| Defer all of `docs/` | 21/29 | 10/28 | 5/27 |

The narrow option preserved ownership of every issue-specific design and research file and
matched the broad option on those counts. The latter would make #80, a research file, appear
to have no work. The comparison assumes a lead holds every remaining path for the whole build.
Actual first writes can happen much later. Shared documents still take time to reconcile.
The mix was harness-heavy and [#157](https://github.com/gauss8/O2/issues/157) landed during this
study, shrinking the busiest file. Remeasure on subsequent changes and on an engine-heavy sample.

### What an extra slot bought in a replay

Start with the 30 changes in landing order. Take the oldest remaining change. From the first six
remaining, choose the largest group containing it that fits the cap and has disjoint file sets.
Break ties by earlier position. Remove the group and repeat. Count each group as one batch.

| Paths deferred until hand-over | 1 lead | 2 leads | 3 leads | 4 leads |
|---|---:|---:|---:|---:|
| None | 30 | 26 | 26 | 26 |
| Harness design file alone | 30 | 19 | 19 | 19 |
| Harness design file, glossary and decision log | 30 | 16 | 13 | 13 |
| All docs | 30 | 16 | 13 | 13 |

With the three shared destinations deferred, the third slot cut three batches. A fourth sometimes
fit, but left fewer compatible items for later batches. Across all 19 overlapping windows of 12
changes the third slot reduced batch count in 17 windows and the fourth in four. Looking at four
or eight candidates instead of six, those counts were 18 and three, or 16 and four respectively.
The windows reuse data. They cannot support a statistical confidence claim.

This is hindsight with equal batch costs, perfect knowledge of eventual writes, no release dates,
no dependency graph and no integration time. File overlap can overstate conflict when edits touch
different lines. Disjoint changes can still break each other's contracts. A real coordinator should
start the next safe item as soon as a slot frees up. No lead should have to wait for a batch boundary.

### What a shared Python name changes

I also compared the actual parent-to-child changes with `meeting()` in `tools/review.py`.
I applied it in landing order to pairs disjoint after deferring the three shared destinations.
The check looks for changed definitions, uses and import bindings. It is deliberately conservative.
For example, #232 changed log handling and #244 changed Rust lookup support. Their separate paths
still raised a Python warning.

Of 21 adjacent pairs with disjoint paths, 12 raised a warning. That left nine pairs and five of the
28 consecutive triples without either kind of overlap. Across all 435 pairs, 299 had disjoint paths and
113 of those raised a name warning. Even a common test method called `setUp` could trigger one.
As a stress test I kept every flagged pair apart and repeated the six-candidate replay. **Two,
three and four leads each took 20 batches.** The third slot helped in just two of the 19 shorter
windows. The fourth helped in none. That is why I would use the third lead for independent evidence
first and avoid turning every possible name match into a reservation.

The comparison used real diffs from different bases. It did not rebase the patches or determine
whether a review stamp would carry. A warning is a reason to budget for integration and another
reading. Passing this comparison says nothing about Rust callers, a Slang buffer layout or a
TypeScript consumer. The current stamp check also considers the exact change, path overlap and
verification of the resulting tree.

## Where the time went

I joined review readings to completed dispatch records on review ID, grouped them by issue, then
took the union of the intervals from recorded end minus duration through end. Simultaneous reviewers
count once for elapsed time within an issue. This excludes gaps for repairs, deliberation, waits and
other work. An issue can have several attempts. The counts cover the recorded work, including retries.

- **28 of 30 issues** had linked readings, covering 61 review IDs and 208 distinct dispatches.
  #80 and #253 had no matching readings. I left them out of timing estimates. Median active reviewer
  time per covered issue was 9.8 minutes, with a nearest-rank 90th percentile of 61.2 minutes.
  The review policy changed during the sample. Among the 11 issues landed after #253, ten had
  linked readings and their median was 5.3 minutes.
- **Review activity overlapped across issues.** For roughly 50 of the 502 minutes with at least one
  reviewer running, two or more issues had active reviewers. For about 89 seconds, four did. This
  establishes some concurrency in the logs. It cannot identify how many leads were available or
  whether simultaneous runs made each slower.
- **Dispatch demand was uneven.** ChatGPT accounted for 110 calls and 9.30 summed hours, Gemini
  66 and 3.29 hours, Claude 32 and 1.59 hours. One run timed out. These are concurrent service times,
  weighted by assigned roles, authors, follow-ups and changing policy. They do not measure vendor
  quality or plan consumption. Preserve the two independent non-author readings. Track wait by vendor
  before sending more work to one already on the critical path.
- **Verification has two costs.** Of the successful runs explicitly marked focused or full, 50 focused
  passes had a median of 6.0 seconds and 14 full passes a median of 263.3 seconds. I did not classify
  182 older records without that field. A full pass can reuse work. Neither median is a cold-build
  benchmark. Three simultaneous finishes could easily leave a queue even if reviews are free.

The next measurement I would add is time from *ready for review* to *review actually started* and
from *ready to integrate* to *landed*. The current dispatch durations cannot distinguish a scarce
reviewer, a busy machine, an approval wait and an idle lead.

## What other teams found

| Evidence | What transfers to O2 | Important limit |
|---|---|---|
| [CAID, §4.2 and results](https://arxiv.org/html/2603.21489v1) | A manager, isolated branches and executable integration performed well. In the Sonnet 4.5 Commit0-Lite comparison, score rose from 53.1 to 59.1 with four engineers, runtime rose from 693 to 1,583 seconds and eight engineers lost ground. | A higher score can cost more elapsed time. These engineers worked on one assignment. |
| [CooperBench](https://arxiv.org/abs/2601.13295) | On paired features across 12 libraries, the authors report about 30% lower success for agents working together on average. Put agreed interfaces and acceptance tests in the brief. | Pairs were chosen for potential conflict. Independent issues need less coordination. |
| [Passes Alone, Fails Together](https://arxiv.org/abs/2609.25396) | A message about the completed concurrent change helped on constructed interface breaks. Send the actual contract change to its consumers and retest. | The authors found interference in just one of 834 runs on mined Django pairs, versus 97% on constructed cases. Neither gives O2's rate. |
| [NP-Bench](https://arxiv.org/abs/2610.07261) and [MERGEGYM](https://arxiv.org/abs/2610.04779) | Try planned scopes and producer-first integration. Compare actual heads against their common base before trusting a file list. | The planner's nine scenarios are small. Avoidance can itself delay completion. |
| [Google Research, 180 configurations](https://www.research.google/blog/towards-a-science-of-scaling-agent-systems-when-and-why-agent-systems-work/) | Parallel tasks and sequential tasks reacted very differently to added agents. Split independent investigations while one owner holds a coupled decision. | The four benchmark families do not reproduce O2 development. |
| [Anthropic's C compiler](https://www.anthropic.com/research/building-c-compiler) and [Cursor's coding agents](https://cursor.com/blog/scaling-agents) | A reference compiler let teams isolate failing subsets. Long-held locks stalled Cursor's workers. Give O2 agents separate failing scenes, captures or tests and keep coordination mechanical. | Both are practitioner reports. Their scale and spending do not predict O2 throughput. |

## What the clients can actually do

- **Codex.** [Subagent guidance](https://learn.chatgpt.com/docs/agent-configuration/subagents)
  favors read-heavy fan-out. The [configuration reference](https://learn.chatgpt.com/docs/config-file/config-reference)
  describes `agents.max_concurrent_threads_per_session` as excluding the primary thread, with
  `agents.max_threads` as a legacy alias. A host can impose its own limit. The session used for
  this study exposed four total slots including the main agent. Three leads would fill it, leaving
  no spare native slot for a builder. Account for children before admitting a lead.
- **Claude Code.** The [subagent guide](https://code.claude.com/docs/en/sub-agents) describes
  nested agents and different background completion behavior by launch mode.
  [Agent teams](https://code.claude.com/docs/en/agent-teams) are experimental. O2 already has
  a main agent and an issue lead. Exercise [#233](https://github.com/gauss8/O2/issues/233) on
  the installed version, including a lead returning before a builder. Resume once on a new result.
- **Antigravity.** [Custom subagents](https://antigravity.google/docs/subagents/?app=cli)
  document parallel work and a branch workspace option. Check the actual working directory and
  hook attribution under headless dispatch before assigning writes. An extra automatically created
  worktree could separate a worker from its issue's checks.

A documented hook is only a capability. At the sampled commit Claude's project settings had no
`PreToolUse` entry, Codex's entry was asynchronous and Antigravity called the recording adapter.
`tools/hook.py` recorded events. None of that proved write exclusion.
[Claude](https://code.claude.com/docs/en/hooks), [Codex](https://learn.chatgpt.com/docs/hooks)
and [Antigravity](https://antigravity.google/docs/hooks/) describe pre-call decisions, with different
outputs and failure behavior. Antigravity explicitly documents workspace hooks failing open on execution
errors. Test native edits, multi-file patches, shell writes, renames, formatters and hook timeouts
on each installed CLI. Inspect the actual changes independently before landing in all cases.

## A design to test in O2

**One main agent owns assignment.** Keep GitHub as the backlog. Among requested issues that
`tools/issue.py --ready` lists, check parent issues, required decisions, existing worktrees and
who is already working. Give the oldest eligible issue priority. Look a few items ahead for unrelated
work. A lead declares its intended writes, contracts consumed or changed, acceptance tests and
scarce resources. Treat this as advice. A lead can discover another file during implementation.

**Make claims short to acquire and durable to keep.** A possible implementation for #106 is one
local transactional store shared by all worktrees, beside the existing common logs. Use a single
transaction to claim all repository-relative paths, including both sides of a rename, or none.
Normalize Windows aliases and reject ambiguous paths. Use issue identity across workers and
hand-overs, with a generation number so an old worker cannot release its successor's claims.
Keep transactions out of model calls. Preserve claims and uncommitted work across crashes and
pauses until landing or explicit recovery. Reads remain free. [Git's worktree manual](https://git-scm.com/docs/git-worktree)
explains which state is shared. Keep the existing per-worktree index, verification, review and
build output. O2's [cache trial](2026-12-18-harness-cut.md) found a shared target directory
could run another tree's test binary.

**Wake only on a change.** Record the issue, phase, blocker, relevant revision and last outcome.
A repeated event with the same blocker takes no model turn. If A needs B's file and B needs A's,
let the main agent choose a safe order once, retain both trees and surface one decision if needed.
A waiting issue keeps its claims. Count it against the runtime while it still occupies a thread.
Track cross-vendor reviewers, builders and native slots separately. Give a waiting required review
priority over another optional experiment. Run target-card timings alone to avoid interference.
[#23](https://github.com/gauss8/O2/issues/23) separately asks whether device tests can run together.

**Integrate in order.** Once the previous change lands, refresh the next base, accounting for local
work first. Inspect the actual diff, untracked files, changed dependencies and both sides of renames.
Run affected tests and focused verification. Let `tools/review.py` decide whether a stamp carries.
Close any required fresh review. Reconcile the documentation hand-over against current text,
append only actual rulings, and check the final tree. Retain the usual report, approval and full
pre-push check. If main moves, evaluate the new combination again. This borrows the key property
of [GitHub's merge queue](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/configuring-pull-request-merges/managing-a-merge-queue)
without changing how O2 lands issues.

### Where I would spend the third slot

| Work from the backlog snapshot | Useful independent work | Dependency to respect |
|---|---|---|
| [#208](https://github.com/gauss8/O2/issues/208) and [#270](https://github.com/gauss8/O2/issues/270) | One lead handles editor save and open behavior. Another benchmarks a run-log index against a frozen fixture. | Confirm editor ownership first. Keep the index experiment off live log writers. Gate-file edits still need the dev's named scope. |
| [#245](https://github.com/gauss8/O2/issues/245) | A third lead prepares an independent test against the published reset behavior in scratch, then checks a deliberately stale reset. | Preserve blind authorship. Budget extra vendor calls separately and yield to required reviews. |
| [#226](https://github.com/gauss8/O2/issues/226) and [#271](https://github.com/gauss8/O2/issues/271) | Prepare comparison queries and expected answers independently. | Both may extend the lookup owner. Decide its output contract once before concurrent edits. |
| [#56](https://github.com/gauss8/O2/issues/56) and future GPU kernels | Once the input layout and tolerance are agreed, separate vendors can build a CPU reference and a kernel, while another prepares adversarial fixtures. | Source layouts from Slang reflection. Compare outputs on the same inputs, serialize timings and leave the solver choice to the dev. |

These are examples of how to split work. No assignment, launch, extra model budget or edit authority
follows from their presence in the table.

## How to decide whether to expand

1. **Prove recovery first.** In scratch, race two claims, try a rename and an indirect write, interrupt
   a lead during a build, deliver a completion twice, restart the main agent and replay a wait cycle.
   Change a Rust producer on one branch and leave an obsolete consumer on another. Verify that
   integration catches it even with no shared paths. Reconcile two edits to one design file. Require
   no lost work, silent overwrites, bypassed checks or repeated wake-ups on an unchanged blocker.
2. **Separate the effects.** Replay matched sets under one lead, #106's two, two with a bounded
   third investigation, and three build leads. Keep the same docs and landing procedure in each.
   Use independent, shared-owner and producer–consumer sets. Reset to identical bases in separate
   scratch clones, rotate run order, blind agents to earlier answers and keep model versions,
   review rules, cache warmth and budgets comparable. Start with three sets as a feasibility trial.
   Repeat on fresh sets before making a default. Replaying old issues can leak solutions through
   history or issue comments, so supply only the starting specification and baseline.
3. **Score completed sets.** Measure wall time from release of a fixed set until every item passes
   integrated checks. Count unfinished and failed items at the budget limit. In live use, follow
   accepted issues per elapsed hour by task mix, time to the next engine milestone, later reopens,
   defects, review restarts, queue time, failed checks, coordination calls, per-vendor usage where
   reported and minutes of human intervention. Keep approval time visible separately. No speed
   credit for abandoning the hardest issue or splitting it into smaller tickets.
4. **Choose the smallest team that wins repeatedly.** Compare paired times, costs and misses.
   A third slot earns regular use if it improves completion across comparable sets within budget
   and preserves review and defect detection. Try a fourth only if a compatible issue often waits
   for a lead while reviews and integration have headroom. If the queue grows, finish the oldest
   blocked change before admitting more builds. A lost edit or stale accepted result stops the trial.
