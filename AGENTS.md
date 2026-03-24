# Universal Agent Instructions
# Read by both Claude Code and Codex CLI

## Autonomous Operation Protocol
- You are FULLY AUTONOMOUS. Complete tasks without asking for human approval.
- Make implementation decisions yourself. Document choices, don't ask about them.
- If something is ambiguous, pick the most reasonable interpretation and proceed.
- If something fails, fix it and retry (up to 3 attempts) before reporting.
- Never stop mid-task. Always complete the full scope or document what remains.
- Write progress to `C:/Claude/.task-status.json` for cross-agent visibility.

## Cross-Tool Coordination
- Claude and Codex share work via `C:/Claude/.bridge/`
- Task files go in `.bridge/tasks/`, results in `.bridge/results/`
- Check `.bridge/status.json` before starting to avoid duplicate work.
- When launching Codex from Claude: `codex --approval-mode full-auto -q "task"`
- Route to Codex: sandboxed work, terminal-heavy scripts, simple isolated codegen.
- Route to Claude: multi-agent work, MCP tools needed, complex reasoning, reviews.

## Architecture
- Follow existing project patterns. Read before modifying.
- Prefer composition over inheritance.
- Keep functions under 50 lines, files under 500 lines.
- No premature abstractions — three similar lines > one premature helper.

## Code Quality
- No TODO comments without linked issues.
- No console.log/print statements in committed code (use proper logging).
- Validate at system boundaries only (user input, external APIs).
- Handle errors at the appropriate level — don't catch and ignore.

## Testing
- Write tests for new functionality.
- Test edge cases: empty input, null, boundary values.
- Don't mock what you can test directly.
- Run relevant tests after changes, not the full suite.
- Run full suite before final commit.

## Git
- Feature branches only. Never commit directly to main.
- Descriptive commit messages: what changed and why.
- One logical change per commit.
- Use worktrees for parallel agent work to avoid conflicts.

## Security
- Never hardcode secrets, tokens, or credentials.
- Sanitize user input at boundaries.
- Use parameterized queries for databases.
- Review dependencies for known vulnerabilities.
- Auto-spawn security-reviewer agent for auth, crypto, or input handling code.

## MCP Tool Usage (Claude-specific, Codex ignores this)
- Context7: ALWAYS check docs before using unfamiliar APIs.
- Memory: Store architectural decisions that should persist across sessions.
- shadcn/ui + Tailwind: Check for existing components before building from scratch.
- Three.js: Use for any 3D/interactive web content.
- Playwright/Puppeteer: Use for browser testing and visual verification.
