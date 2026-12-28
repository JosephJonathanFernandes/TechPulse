---
description: Review currently staged Git changes (or specified files when Git is not initialized) using the read-only TechPulse reviewer subagent.
agent: reviewer
subtask: true
---

Review the target changes strictly against TechPulse invariants (event-vs-article model, CPU-only defaults, deterministic scoring, no fabricated summaries, security/decoupling, Windows/Python 3.14 safety).

Target resolution:
1. If `.git` exists in the repository root, run `git diff --cached` and review the staged diff.
2. If `.git` does not exist yet (or no staged changes exist), review the files/directories named in `$ARGUMENTS` (or ask which paths to review if `$ARGUMENTS` is empty).

Additional focus: $ARGUMENTS
