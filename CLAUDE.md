# Awesome Remote Job — Claude Code Project Structure

## Project Overview

A curated list of awesome remote working resources. This repository is a community-maintained markdown list with automated link validation via `awesome_bot`.

## Key Components

| Component | Purpose |
|-----------|---------|
| `README.md` | The main curated list — all remote job resources live here |
| `CONTRIBUTING.md` | Contribution guidelines for pull requests |
| `.claude/skills` | Reusable AI workflows |
| `.claude/hooks` | Guardrails & automation (e.g., session-start dependency install) |
| `.github/workflows/check.yml` | CI that validates all links with `awesome_bot` (Ruby gem) |

## Best Practices

- Keep `README.md` sorted alphabetically within each section
- Verify all links are live and point to the correct location before adding
- Keep descriptions short, objective, and under 100 characters (name + description)
- No vague marketing language — prefer greppable, factual descriptions
- One PR per suggestion; no agencies; link to career pages, not individual job posts
- Use commit message format: `Add Company Foo.io`
- New entries should have at least ~6 months of meaningful content
- Companies must have "remote DNA" — not just remote-friendly, but remote-first

## Getting Started

- Clone the repository
- Configure Claude settings via `.claude/settings.json`
- Install `awesome_bot` for local link validation: `gem install awesome_bot`
- Run link checks: `awesome_bot README.md --allow-ssl -a 302,429,502 -w xbmc/xbmc,swiftui/fruta`
- Add or update entries in `README.md`
- Submit a pull request following the guidelines in `CONTRIBUTING.md`

## Architecture Decisions

- **Single-file list**: All resources are in `README.md` for simplicity and discoverability
- **Automated link validation**: `awesome_bot` runs on every push/PR to detect dead links
- **No build system**: Pure markdown — no package managers or compiled assets
