# Thinking Guides

> **Purpose**: Expand your thinking to catch things you might not have considered.

---

## Why Thinking Guides?

**Most bugs and tech debt come from "didn't think of that"**, not from lack of skill:

- Didn't think about what happens at layer boundaries → cross-layer bugs
- Didn't think about code patterns repeating → duplicated code everywhere
- Didn't think about edge cases → runtime errors
- Didn't think about future maintainers → unreadable code

These guides help you **ask the right questions before coding**.

---

## Available Guides

| Guide | Purpose | When to Use |
|-------|---------|-------------|
| [Code Reuse Thinking Guide](./code-reuse-thinking-guide.md) | Identify patterns and reduce duplication | When you notice repeated patterns |
| [Cross-Layer Thinking Guide](./cross-layer-thinking-guide.md) | Think through data flow across layers | Features spanning multiple layers |
| [Archive Retrospective Guide](./archive-retrospective-guide.md) | Preserve reusable decisions, evidence and unfinished work | Before any single-task or batch archive |
| [Private Connection Records Guide](./private-connection-records-guide.md) | Keep real SSH connection values in ignored local records | Before writing PRDs, deployment records, summaries or commit descriptions |
| [Frontend Directory Structure](../frontend/directory-structure.md) | Frontend ownership, entry points, and rules for moving code | Before modifying or moving code under `web/src` |
| [Frontend Refactor Retrospective](../../tasks/archive/2026-12/12-27-frontend-view-module-refactor/summary.md) | Implementation sources, local browser evidence, and open acceptance items | When tracing the frontend package split or its verification |
| [Settings Impact Retrospective](../../tasks/archive/2026-12/12-25-settings-impact-help/summary.md) | Field help, mixed-version rollout order and local acceptance | Before changing settings catalogue copy or field metadata |
| [Download Incremental Scan Retrospective](../../tasks/archive/2026-12/12-28-download-incremental-scan/summary.md) | Durable scan scopes, traversal-count evidence, and NAS acceptance boundary | Before changing download scan scope, coalescing, recovery, or performance checks |
| [All-task Summary and Index](../../tasks/archive/ARCHIVE-SUMMARY.md) | Current delivery, reusable decisions and remaining work across all 181 tasks | Before resuming archived work or choosing the next iteration |
| [December 21 Archive Summary](../../tasks/archive/2026-12/ARCHIVE-SUMMARY-2026-12-21.md) | 42 historical task records, production evidence, unresolved acceptance and plans | Before continuing uploads, collection, media organization or OCI operations |
| [December 10 Archive Summary](../../tasks/archive/2026-12/ARCHIVE-SUMMARY-2026-12-10.md) | 25 original tasks plus maintenance, deployment evidence, reusable contracts and unfinished acceptance | Before continuing plugin networking, media readers, collection or Instabox operations |
| [December 2026 Consolidated Summary](../../tasks/archive/2026-12/ARCHIVE-SUMMARY-2026-12-28.md) | Consolidated evidence, original task states and remaining acceptance for all 125 December tasks | Before resuming December work or selecting related follow-up |
| [November 2026 Archive Summary](../../tasks/archive/2026-11/ARCHIVE-SUMMARY.md) | Project lessons and evidence from the 50-task archive batch | Before extending existing runtime, collection, plugin or NAS work |

---

## Quick Reference: Thinking Triggers

### When to Think About Cross-Layer Issues

- [ ] Feature touches 3+ layers (API, Service, Component, Database)
- [ ] Data format changes between layers
- [ ] Multiple consumers need the same data
- [ ] You're not sure where to put some logic

→ Read [Cross-Layer Thinking Guide](./cross-layer-thinking-guide.md)

### When to Think About Code Reuse

- [ ] You're writing similar code to something that exists
- [ ] You see the same pattern repeated 3+ times
- [ ] You're adding a new field to multiple places
- [ ] **You're modifying any constant or config**
- [ ] **You're creating a new utility/helper function** ← Search first!

→ Read [Code Reuse Thinking Guide](./code-reuse-thinking-guide.md)

---

## Pre-Modification Rule (CRITICAL)

> **Before changing ANY value, ALWAYS search first!**

```bash
# Search for the value you're about to change
grep -r "value_to_change" .
```

This single habit prevents most "forgot to update X" bugs.

---

## How to Use This Directory

1. **Before coding**: Skim the relevant thinking guide
2. **During coding**: If something feels repetitive or complex, check the guides
3. **After bugs**: Add new insights to the relevant guide (learn from mistakes)

---

## Contributing

Found a new "didn't think of that" moment? Add it to the relevant guide.

---

**Core Principle**: 30 minutes of thinking saves 3 hours of debugging.
