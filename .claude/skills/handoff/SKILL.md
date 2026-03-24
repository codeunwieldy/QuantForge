---
name: handoff
description: Create a session handoff file for continuing work in a new session with clean context
disable-model-invocation: true
user-invocable: true
---

Create a session handoff for continuing this work:

1. Summarize what was accomplished in this session
2. Document the current state:
   - Files modified and why
   - Tests written/modified
   - Decisions made and rationale
3. Document what remains:
   - Next steps in priority order
   - Known issues or blockers
   - Open questions
4. Write to `HANDOFF.md` with clear structure

Tell the user: "Start a new session and say: Continue the work described in @HANDOFF.md"
