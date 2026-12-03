# frontend/ (Next.js App Router, React 19, Tailwind 4)

Map: `docs/ARCHITECTURE_MAP.md`.

- Pages: `app/page.tsx` (home + chat), `app/learning/page.tsx`, `app/roadmap/page.tsx`. Shared UI in `app/components/`.
- Backend base URL: `NEXT_PUBLIC_API_BASE_URL`. Agent is reached only server-side via `app/proxy/` (`AGENT_INTERNAL_URL`).
- Topic links: `/roadmap#topic-<id>`; roadmap renders `id="topic-<id>"`. Keep both in sync.
- Prefer Server Components; add `"use client"` only for state, effects or browser events.
- Style: Tailwind utilities, tokens in `app/globals.css`. PascalCase components, camelCase functions, strict TS (no `any`).
- Show loading and error states; never hide a failed fetch.
- Lint/format: biome (`biome.json` at repo root). Tests: jest + Testing Library in `__tests__/`. Types: `npx tsc --noEmit`.
