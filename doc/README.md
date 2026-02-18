# Documentation

This directory contains detailed documentation for video-time-guard (video streaming time restriction system).

## Document List

### [TIME_MANAGEMENT.md](TIME_MANAGEMENT.md)
**Time Management Internals**

A document explaining the detailed mechanism for calculating, storing, displaying, and controlling remaining time.

**Contents:**
- Data structure and JSON format
- Architecture overview (two components)
- Operation flow (with Mermaid diagrams)
  - Time setting flow
  - Remaining time display flow (1-second updates)
  - Automatic blocking on expiry
- Detailed code explanation
- Key points (5 design decisions)
- Timeline example
- Verification commands

**Target audience:**
- Developers who want to understand the internal behavior of the system
- Developers modifying or extending the time management feature
- Operations staff performing troubleshooting

---

## Other Documentation

The project root also contains:

- **[../README.md](../README.md)** - Project overview, quick start, usage (English)
- **[../README_JP.md](../README_JP.md)** - Project overview, quick start, usage (Japanese)
- **[../CLAUDE.md](../CLAUDE.md)** - Developer guide, architecture, development commands (English)
- **[../CLAUDE_JP.md](../CLAUDE_JP.md)** - Developer guide, architecture, development commands (Japanese)

## Document Guide

| Document | Use When |
|----------|----------|
| README.md | Learning project overview or getting started |
| CLAUDE.md | Setting up dev environment or looking up commands |
| doc/TIME_MANAGEMENT.md | Deep-diving into time management internals |

## About Mermaid Diagrams

This documentation uses Mermaid notation for diagrams. Diagrams are automatically rendered in:

- GitHub
- GitLab
- VS Code (with Markdown Preview Enhanced extension)
- Obsidian
- Many other Markdown editors

Even in environments that don't support Mermaid, each diagram is followed by a detailed bullet-point explanation so the content can still be understood.
