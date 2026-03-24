---
name: batch-migrate
description: Batch migration across many files — generates task list and runs parallel workers
disable-model-invocation: true
user-invocable: true
argument-hint: "<migration description>"
---

Batch migration: $ARGUMENTS

## Phase 1: Discovery
1. Search the codebase to find ALL files that need migration
2. Write the file list to `migration-files.txt`
3. Show count and ask user to confirm before proceeding

## Phase 2: Test Run
1. Migrate 2-3 representative files as a test
2. Run tests to verify
3. Show results and ask for confirmation to proceed

## Phase 3: Full Migration
1. Use subagents to process files in parallel batches of 5
2. Each subagent: migrate file, verify syntax, report status
3. After all batches: run full test suite
4. Report: files migrated, failures, test results
