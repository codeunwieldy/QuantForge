---
name: spec-driven
description: Interview-based spec creation — Claude asks questions, then writes a complete spec
disable-model-invocation: true
user-invocable: true
argument-hint: "<feature description>"
---

Create a specification for: $ARGUMENTS

## Phase 1: Interview
Use AskUserQuestion to interview the user about:
- Technical requirements and constraints
- UI/UX expectations (if applicable)
- Edge cases and error handling
- Performance requirements
- Integration points with existing systems
- Security considerations
- Testing strategy

Ask focused questions one at a time. Don't ask obvious questions — dig into the hard parts.

## Phase 2: Spec
Once interview is complete, write a detailed spec to `SPEC.md`:
- Feature overview
- Technical approach
- API contracts / data models
- Implementation steps (ordered)
- Test plan
- Open questions / risks

Tell the user to start a fresh session and run: `Implement the spec in @SPEC.md`
