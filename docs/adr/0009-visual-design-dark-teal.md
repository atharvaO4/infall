# ADR 0009: Visual Design — Dark Teal Theme, Brand Font and Subtle Motion

## Status
Accepted. Supersedes the "UI Principles" section of [ADR 0003](0003-web-stack.md); the rest of ADR 0003 (Next.js, TypeScript, Tailwind, no UI or state libraries, server rendering) stands.

## Context
ADR 0003 made the MVP deliberately plain (system fonts, grays, light mode only, no motion) so it could be restyled later. The product is now moving from a feed people pass through to a place they read in every day: an in-site PDF reader, highlights and notes, reading streaks and an AI helper are planned. The owner chose a calm, focused, dark look, inspired by the feel of focus apps such as Opal but with InFall's own palette and identity. A clickable prototype with two palettes was reviewed; the deep-teal one was picked.

## Decision

### Palette (all values in `web/styles/tokens.css`)
- **Teal-black** is the ground: page `#050D0E` (near-black with a teal undertone), with soft teal glows and translucent cream surfaces for cards. (First shipped as `#0B2427`; darkened at the owner's request.)
- **Cream** `#F3EBDD` is the focus colour: body text, and solid cream with teal text for the main action on a screen (primary buttons, the selected filter).
- **Orange** `#F08A4B` is a hint, reserved for what belongs to the reader: their votes, progress, streaks, highlights and saved items. It is not used for ordinary links or decoration.
- Status colours are tuned for the dark ground (coral for errors, mint for success).
- Dark only. A light theme is not planned; it would mean designing every screen twice.
- Text meets WCAG AA contrast (4.5:1) on the ground and on card surfaces.

### Type
- **Plus Jakarta Sans** served from our own origin, so pages make no request to Google and no npm package is added. The system font stack stays as the fallback. *Amended 2027-01-01:* first loaded with `next/font/google`, which downloads it at build time; that crashed the Next 14 build in CI when Google returned font URLs without a file extension. The variable Latin file (weights 400–700) and its SIL Open Font License are now committed in `web/app/fonts/` and loaded with `next/font/local`, so builds need no network.
- A build therefore needs network access to fetch the font once (CI has it).

### Motion
- Subtle only: short colour and lift transitions on hover and focus, and a brief fade-in of page content.
- Everything stops when the device asks for reduced motion (`prefers-reduced-motion: reduce`), enforced globally in `globals.css`.

### Layout
- Header and footer span a wider page width (`--max-width-page`, 1120 px); reading content stays in one centered column (`--max-width-content`, 760 px). The planned PDF reader may use the full width.
- Rounded cards and pill-shaped controls; touch targets at least 40 px high.

### Unchanged
- No UI component libraries and no icon packs: small inline SVG icons only.
- Semantic HTML, visible focus states, labelled inputs, server rendering preferred.
- All design values live in `tokens.css` and are consumed through the Tailwind theme; components use theme classes, never raw colours.

## Consequences
- AGENTS.md rule 14 and `docs/CONVENTIONS.md` are updated to match.
- One restyle touches every page and component, but no behaviour changes.
- Later features (reader, notes, streaks, the AI helper) build on these tokens instead of adding their own colours.
- The font download makes a fully offline `next build` fail; an offline `make dev-web` falls back to the system font.
