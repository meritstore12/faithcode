---
name: code-review
description: Review code or a diff for bugs, risks, and missing tests
---
Review the target code (or the current git diff if none is named).
1. Read the relevant files first; do not guess.
2. Report findings by severity: correctness bugs, security issues, missing tests, then style.
3. For each finding give file:line, why it matters, and a concrete fix.
4. End with a short verdict: ship / fix-first / needs discussion.
