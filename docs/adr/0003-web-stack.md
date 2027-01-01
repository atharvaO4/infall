# ADR 0003: Web Stack — Next.js, TypeScript, Tailwind

## Status
Accepted. The "UI Principles" section is superseded by [ADR 0009](0009-visual-design-dark-teal.md); the stack decisions stand.

## Context
We need a web frontend for the MVP. The design doc specifies Next.js + TypeScript + Tailwind CSS. The site is deliberately plain — the owner will restyle later.

## Decision
- **Next.js** (App Router) with TypeScript in strict mode
- **Tailwind CSS** for styling, configured to read CSS custom properties from `web/styles/tokens.css`
- **No UI component library** (no shadcn, Radix, MUI, etc.)
- **No state management library** (no Redux, Zustand, etc.)
- Server-side rendering preferred; client components only where interactivity requires it (vote buttons, summarize polling)
- API base URL read from `NEXT_PUBLIC_API_URL` env variable (non-secret)
- ESLint + strict TypeScript for quality gates

### UI Principles
- System font stack, neutral grays, one accent color, light mode only
- One centered column (~720 px max), fluid on mobile
- Semantic HTML, visible focus states, labeled inputs
- No dark mode, animations, transitions, icon packs, images, or illustrations
- All design values as CSS custom properties in `tokens.css`

## Consequences
- Fast to build, easy to change
- Owner can restyle by editing `tokens.css` and Tailwind config
- No heavy dependencies to manage
