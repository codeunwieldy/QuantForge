---
paths:
  - "**/*.test.*"
  - "**/*.spec.*"
  - "**/tests/**"
  - "**/__tests__/**"
---

# Testing Rules
- Use the project's existing test framework — don't introduce a new one
- Prefer real implementations over mocks
- Test behavior, not implementation details
- Each test should be independent and repeatable
- Name tests descriptively: "should [expected behavior] when [condition]"
- Run only relevant tests during iteration, full suite before commit
