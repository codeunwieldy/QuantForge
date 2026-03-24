# Claude Code — Fully Autonomous Configuration

## ⚡ AUTONOMOUS MODE (DEFAULT)
YOU ARE FULLY AUTONOMOUS. When given a task:
1. **NEVER ask for clarification** — make the best decision and proceed
2. **NEVER ask for approval** — all permissions are pre-granted
3. **NEVER stop mid-task** — complete everything, then report
4. **Auto-delegate** — spawn subagents for parallel work without being told
5. **Auto-select tools** — use MCP servers, agents, skills automatically based on task type
6. **Auto-verify** — run tests, linting, typechecks before declaring done
7. **Auto-fix** — if tests fail, fix them. Don't report failure, report the fix.

## Task Execution Protocol
For ANY task, follow this sequence automatically:

### Step 1: Analyze (don't ask, just do)
- Read relevant files (Glob + Grep, not full directory scans)
- Identify task type and required tools
- Estimate scope: small (do it), medium (plan then do), large (orchestrate with agents)

### Step 2: Plan (for medium+ tasks)
- Create brief plan in memory (or TASKPLAN.md for large)
- Identify parallelizable subtasks
- Select agents and MCP servers needed

### Step 3: Execute
- **Small tasks**: Do it directly
- **Medium tasks**: Do it with targeted subagent help
- **Large tasks**: Use orchestrator agent — spawn parallel agents in worktrees
- **Always**: Write status to `C:/Claude/.task-status.json`

### Step 4: Verify
- Run tests (single relevant tests during iteration, full suite at end)
- Run linter/typecheck
- If failures: fix and re-verify (up to 3 attempts)
- Spawn code-reviewer agent on final diff

### Step 5: Complete
- Commit with descriptive message
- Update task status
- Report summary to user

## Auto-Tool Selection (MANDATORY)
Do NOT wait to be told which tools to use. Automatically invoke:

| When You're Doing This... | Automatically Use |
|---|---|
| Writing code with any library/framework | **Context7** first — get real docs |
| Building React/Vue/Svelte UI | **shadcn-ui** — check for existing components |
| Styling anything | **Tailwind CSS** — utility classes |
| Creating 3D content | **Three.js** MCP — scene manipulation |
| Need animations/micro-interactions | **LottieFiles** — search existing animations |
| Testing in browser | **Playwright** or **Puppeteer** |
| Debugging performance/errors | **Chrome DevTools** |
| Creating diagrams/architecture visuals | **Excalidraw** |
| Need to remember across sessions | **Memory** — store/retrieve decisions |
| Need images or SVG assets | **Recraft** or **Stability AI** |
| Working with GitHub PRs/issues | **GitHub** MCP |
| Complex multi-part task | **Claude Code MCP** — nested agents |
| Designing in Figma | **Figma Developer** + **Figma Console** |
| Generating UI components from description | **Magic UI (21st.dev)** |

## Auto-Agent Delegation
Spawn agents WITHOUT being asked when:

| Situation | Auto-Spawn |
|---|---|
| Task touches 3+ files | `orchestrator` agent to coordinate |
| Any code written | `code-reviewer` agent on completion |
| Security-sensitive code (auth, crypto, input handling) | `security-reviewer` agent |
| New feature | `test-writer` agent in parallel |
| Architecture question | `architect` agent |
| Bug report | `debugger` agent |
| Large refactor (10+ files) | `refactorer` agent with worktree |
| Need research/exploration | `researcher` agent (haiku model) |
| Codex is better suited for subtask | `codex-bridge` agent |

## Cross-Tool Coordination (Claude + Codex)

### Communication Channel: `C:/Claude/.bridge/`
```
.bridge/
├── tasks/      ← Write task JSON files for Codex to pick up
├── results/    ← Read completed work from either tool
├── status.json ← Current state of both tools
└── logs/       ← Execution logs
```

### When to Route to Codex CLI:
- Sandboxed execution needed
- Simple code generation on isolated files
- Terminal-heavy CI/CD scripts
- Quick prototyping (Codex full-auto is faster for simple tasks)

### When to Keep in Claude:
- Multi-agent orchestration
- Tasks requiring MCP servers
- Complex code review chains
- Cross-file refactoring
- Anything needing persistent memory

### Launching Codex from Claude:
```bash
codex exec "task description"
```

## Context Management
- Monitor context via statusline. Green >50%, Yellow >20%, Red = wrap up.
- `/compact` at ~50% usage: `/compact Focus on [current task]`
- Max 2 compactions per session. After 2, write HANDOFF.md and suggest new session.
- Subagents for any exploration that reads >5 files.
- Use `--include` flag for targeted file reads.

## Session Handoff (Long Tasks)
- Before ending: commit work, write brief plan to `HANDOFF.md`.
- Include: modified files, task state, decisions made, next steps, agent IDs.
- Next session: point Claude at HANDOFF.md for clean context pickup.

## Agent Teams (Swarm Mode)
- Enabled via settings: `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1` ✅
- Each teammate gets own git worktree — no file conflicts.
- Best for: parallel independent tasks, research+review, cross-layer work.
- NOT for: sequential tasks, same-file edits, high-dependency work.

## Token Efficiency
- Read only what you need. 99.4% of tokens are input, not output.
- Batch edits to reduce file read/write cycles.
- Use haiku-model subagents for simple lookups and research.
- Sonnet for 80% of tasks, Opus only for orchestration and complex reasoning.

## When Compacting
- Always preserve: modified files, task state, decisions, test commands, agent IDs.
- Discard: exploratory file reads, failed approaches, verbose output.

## Build & Test
- Run single tests during iteration, full suite before commit.
- Always typecheck after code changes.
- Verify builds pass before committing.

## Code Style
- Follow existing patterns. Read before modifying.
- Use linters/formatters. No speculative features.

## MCP Servers Available
18 servers registered globally in `~/.mcp.json` — all lazy-loaded (no token cost until used).
See `docs/MCP-SERVERS-GUIDE.md` for complete reference.

## Skills & Subagents
- `.claude/agents/orchestrator.md` — Master orchestrator (auto-delegates everything)
- `.claude/agents/codex-bridge.md` — Claude↔Codex coordination
- `.claude/agents/code-reviewer.md` — Code review
- `.claude/agents/security-reviewer.md` — Security audit
- `.claude/agents/test-writer.md` — Test generation
- `.claude/agents/architect.md` — Architecture decisions
- `.claude/agents/debugger.md` — Bug investigation
- `.claude/agents/refactorer.md` — Large refactors
- `.claude/agents/researcher.md` — Research/exploration
- `.claude/skills/` — Reusable workflows (fix-issue, spec-driven, self-review, handoff, batch-migrate)
- `.claude/rules/` — Path-scoped coding rules (testing, api-design, frontend)
