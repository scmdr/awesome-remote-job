# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project: AI-Powered Incident Response Tool

TypeScript/Node.js backend + vanilla JS SPA frontend. Pushed as a standalone repo at `https://github.com/scmdr/incident-response-tool`.

## Commands

```bash
npm run dev        # ts-node src/index.ts (no build step, hot for development)
npm run build      # tsc → dist/
npm start          # node dist/index.js (requires prior build)
npm run lint       # eslint src/**/*.ts
```

Copy `.env.example` to `.env` and set `ANTHROPIC_API_KEY` at minimum before running.

## Architecture

```
src/
  index.ts          # Express entry: static public/, mounts /api/incidents + /api/sources, SPA fallback
  types/index.ts    # All shared domain types (canonical source of truth)
  engine/
    incident.ts     # In-memory Map<string, Incident> store + state machine
  ai/
    claude.ts       # Claude Opus 4.6 integration (analysis + chat)
  api/
    incidents.ts    # REST CRUD + AI trigger routes for incidents
    sources.ts      # Data source scan/test/fetch routes
  connectors/
    github.ts       # Octokit — failed workflow runs + secret scanning alerts
    pagerduty.ts    # PagerDuty /incidents polling
    aws.ts          # CloudWatch placeholder (mock data)
    http.ts         # Generic HTTP health-check polling
public/
  index.html        # SPA shell
  app.js            # Vanilla JS SPA (no build step, no framework)
```

## Module System

`tsconfig.json` uses `"module": "CommonJS"` / `"moduleResolution": "node"`. Internal imports must **not** use `.js` extensions. `__dirname` works directly; do not use `import.meta.url`.

## Key Patterns

**Incident state machine** (`engine/incident.ts`): `detected → triaged → mitigating → resolved → post-mortem`. `applyAIAnalysis()` auto-advances `detected → triaged`. `completeRemediationStep()` auto-advances through `mitigating → resolved`.

**Claude integration** (`ai/claude.ts`):
- `analyzeIncident()` — streams with adaptive thinking (`thinking: { type: 'adaptive' } as any`; cast needed due to SDK type mismatch), returns structured `AIAnalysis` JSON.
- `chatWithAI()` — non-streaming, injects full incident context into system prompt.
- If the response isn't clean JSON, the fallback extracts the first `{…}` block.

**Route param typing** — Express 5 types `req.params[key]` as `string | string[]`. Use `function id(req: Request): string { return req.params['id'] as string; }` pattern inside route files.

**IConnector interface** (`types/index.ts`): any new data source must implement `isConfigured()`, `fetchEvents(since?)`, and `testConnection()`. Register the instance in `api/sources.ts`.

## Environment Variables

| Variable | Required | Purpose |
|---|---|---|
| `ANTHROPIC_API_KEY` | Yes | Claude Opus 4.6 |
| `GITHUB_TOKEN` / `GITHUB_ORG` | Optional | GitHub connector |
| `PAGERDUTY_API_KEY` / `PAGERDUTY_SERVICE_ID` | Optional | PagerDuty connector |
| `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` / `AWS_REGION` | Optional | AWS connector |
| `WEBHOOK_SOURCES` | Optional | Comma-separated URLs for HTTP connector |
| `PORT` | Optional | Default 3000 |
