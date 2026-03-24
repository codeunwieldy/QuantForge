---
name: fix-issue
description: Fix a GitHub issue end-to-end — read, implement, test, commit, PR
disable-model-invocation: true
user-invocable: true
argument-hint: "<issue-number>"
---

Fix GitHub issue: $ARGUMENTS

1. Run `gh issue view $ARGUMENTS` to get issue details
2. Understand the problem — search codebase for relevant code
3. Plan the fix (use plan mode if complex)
4. Implement the fix
5. Write a test that would have caught the bug
6. Run tests to verify the fix and no regressions
7. Run linter/typecheck
8. Commit with message: "fix: [description] (closes #$ARGUMENTS)"
9. Push and create PR with `gh pr create`
