---
name: fix-tests
description: Run the test suite, diagnose failures, and fix them
---
1. Find how tests are run (README, package.json, pyproject.toml, Makefile).
2. Run the suite with the bash tool and read the actual failures.
3. Fix the root cause in the code, not by weakening tests, unless a test is plainly wrong (say so).
4. Re-run until green, or report exactly what still fails and why.
