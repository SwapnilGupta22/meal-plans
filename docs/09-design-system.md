# Design System Notes

**Mode:** Operate (the user is in a task, not being persuaded).
**Council ruling:** Option B - moderate refinement, capped at eight reversible CSS/markup steps.
**Skills applied:** `design-taste-frontend`, `impeccable` (including its `colorize` reference),
`apple-design`. `vercel-react-best-practices` does not apply to this vanilla stack; only its
framework-agnostic performance principles were carried over (deferred script, minimal client JS,
no request waterfalls).

## Principles

1. The tool disappears into the task: familiar product patterns, no invented affordances.
2. One system: one icon family, one radius scale, one elevation rule, one button vocabulary.
3. Food and portion lead; nutrition is supporting information with honest labels.
4. Restraint over decoration: the accent is for action, selection and brand only.
5. Motion communicates state, never choreography.

## Colour roles

Defined in `dietmixer/static/app.css` `:root`.

| Role | Token | Notes |
|---|---|---|
| Canvas | `--bg` | warm off-white |
| Default surface | `--surface` | cards, bars |
| Raised content | `--surface-raised` | nested meal/review blocks |
| Recessed | `--surface-2` | secondary fills |
| Primary text | `--ink` | 14.65:1 on canvas |
| Secondary text | `--muted` | 5.11:1 on canvas, 5.60:1 on surface |
| Separator | `--line` | decorative only |
| Control border | `--line-strong` | 3.61:1 on field (AA non-text) |
| Brand | `--accent` | tomato; brand mark and decorative accents |
| Action | `--action` | 4.82:1 with `--accent-ink` (AA) |
| Action hover | `--action-hover` | 6.04:1 |
| Focus | `--focus` | 5.69:1 on canvas |
| Success | `--green` / `--ok-soft` | 5.21:1 |
| Warning | `--amber` / `--warn-soft` | 5.13:1 |
| Error | `--red` / `--danger-soft` | 5.93:1 |
| Info | `#394f7a` / `--info-soft` | 7.26:1 |

Contrast was computed with the WCAG relative-luminance formula, not judged by eye. Status is
always communicated by text + icon as well as colour.

## Type

System sans (appropriate for product UI; no font download, no layout shift).

Scale: `.75 / .875 / 1 / 1.125 / 1.25 / 1.5 / 1.75 rem`.
Headings use negative tracking (-0.02em), body sits at 1.5 line-height, numerals in data
contexts use `font-variant-numeric: tabular-nums`.

## Spacing and shape

4 px rhythm (`--space-1` … `--space-6`). Card radius 16 px, control radius 10 px.
Elevation is declared once: cards use a 1 px border, never a border plus a wide shadow.

## Components and states

Every control has hover, focus-visible, active and disabled states. Press feedback is a 0.97
scale on pointer-down; focus is a 3 px accent ring with offset. Forms use native constraint
validation plus `:user-invalid` styling. Empty states explain the next action.

Browser surfaces are themed too: `::selection`, caret colour, thin scrollbars, placeholder
contrast, and `color-scheme: light`.

## Motion

State transitions are 100-180 ms. One authored moment: notices enter with a short 180 ms
fade/translate. No page-load orchestration, no parallax, no scroll reveals. A global
`prefers-reduced-motion` block removes it all; `prefers-reduced-transparency` solidifies the
sticky header; `prefers-contrast: more` strengthens text and borders.

## What was deliberately not done

- No marketing hero, shader, decorative imagery or glass effects in the app shell.
- No new fonts, build step, framework or runtime dependency.
- No gradient text, kicker labels, emoji iconography or dual-elevation cards.
- No heavier motion or spring physics outside gesture-driven interactions.

## Verification

- `python3 -m unittest discover -s tests` - all tests pass.
- WCAG contrast computed for every foreground/background pair above.
- Rendered DOM checked in a live browser: one `h1` per page, four SVG nav icons, border-only
  cards, AA action colour, no horizontal overflow at the available viewport, `lang="en"`.
