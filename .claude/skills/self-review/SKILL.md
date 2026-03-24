---
name: self-review
description: Review your own changes before committing — catch bugs, security issues, and quality problems
disable-model-invocation: true
user-invocable: true
---

Review all uncommitted changes in this session:

1. Run `git diff` to see all changes
2. For each changed file, check:
   - Logic correctness and edge cases
   - Security vulnerabilities (OWASP top 10)
   - Error handling completeness
   - Performance implications
   - Test coverage
3. Run the test suite
4. Run linter/typecheck
5. Report:
   - Issues found (with severity)
   - Suggested fixes
   - Overall quality assessment
   - Recommendation: ready to commit or needs work
