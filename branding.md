# Delta Crypto Trading Skills — Branding Guide

## Logo & Wordmark

### Primary Logo Mark

```
  _   _ _     _ _     _     _ 
 | | | | |   | | |   | |   | |
 | | | | |   | | |   | |   | |
 | | | | |___| | |___| |___| |
  \_/ \_____/\____/\_____/_/
```

**Wordmark:** `Delta Crypto Trading Skills`

### Alternate Versions

**Horizontal:**
```
  _   _ _     _ _     _     _ 
 | | | | |   | | |   | |   | |
 | | | | |   | | |   | |   | |
 | | | | |___| | |___| |___| |
  \_/ \_____/\____/\_____/_/
```

**Icon-only:** A simplified version of the triangle/diamond mark at small sizes (16px favicon, 32px app icon).

## Color Palette

### Primary Colors

| Name | Hex | RGB | Usage |
|------|-----|-----|-------|
| Delta Navy | `#0a192f` | `10,25,47` | Primary background, headings |
| Delta Teal | `#0fB7C2` | `15,183,194` | Accents, highlights, links |
| Delta Charcoal | `#36454F` | `54,69,79` | Sidebar, secondary backgrounds |
| Delta Sand | `#E0E1DD` | `224,225,221` | Accent background, form fields |
| Delta White | `#FFFFFF` | `255,255,255` | Text, backgrounds |

### Secondary Colors

| Name | Hex | RGB | Usage |
|------|-----|-----|-------|
| Delta Orange | `#FF6B6B` | `255,107,107` | Alerts, warnings, errors |
| Delta Green | `#10B981` | `16,185,129` | Success states, positive R:R |
| Delta Purple | `#805AD5` | `128,90,213` | Gradients, secondary accents |
| Delta Gray | `#6B7280` | `107,114,128` | Secondary text, dividers |

### Color Usage Rules

- **Delta Navy** as primary background for cards/panels
- **Delta Teal** for interactive elements (links, buttons hover)
- **Delta Charcoal** for secondary backgrounds, alternating row colors
- **Delta White** for all body text and readable areas
- **Delta Orange** reserved for error/warning states only
- **Delta Green** for positive R:R, profit targets
- Gradients: `Delta Navy` → `Delta Charcoal` in backgrounds
- Never use Delta Orange on dark backgrounds (contrast issues)

## Typography

### Type System

| Scale | Size | Line Height | Usage |
|-------|------|-------------|-------|
| `h1` | `2rem` (32px) | `1.2` | Page titles |
| `h2` | `1.75rem` (28px) | `1.3` | Section headers |
| `h3` | `1.5rem` (24px) | `1.4` | Subsection headers |
| `body` | `1rem` (16px) | `1.6` | Base text |
| `small` | `0.875rem` (14px) | `1.4` | Captions, metadata |
| `caption` | `0.75rem` (12px) | `1.3` | Tooltips, meta info |

### Font Family

- **Primary:** `Inter`, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial
- **Fallback:** System sans-serif

### Typography Rules

- `line-height: 1.6` for all body text
- `max-width: 65ch` for article/content width
- `letter-tightening` for headings: `font-feature-settings: "kern" on`
- `text-transform: none` (never uppercase headings via styling)
- `font-weight`: 400 (regular), 500 (medium), 600 (semibold)

## Logo Clearspace

### Minimum Clearspace

The clearspace around the logo mark is equal to the height of the lowercase `x` in the wordmark font size.

**Minimum size:** 48px for the mark, 72px for the wordmark combination

### Non-Usage

- Do not distort the mark proportionally
- Do not rotate the mark beyond 15 degrees
- Do not place on busy backgrounds without clearspace
- Do not combine with other logos or text inside the mark area

## Imagery Style

### Photography

- **Subject matter:** Crypto charts, trading screens, market data, blockchain illustrations
- **Style:** Clean, high-contrast, muted color palette consistent with brand
- **People:** Diverse representation, professional trading environments, not stylized cartoons
- **Backgrounds:** Solid Delta Navy or Delta Charcoal, never busy patterns

### Icons

- Line style, 24px grid, stroke width 2px
- Consistent with brand geometry (rounded corners, triangle/diamond motifs)
- Single color: Delta Teal on Delta White, or Delta White on Delta Navy

## Voice & Tone

### Tone Matrix

| Situation | Tone |
|-----------|------|
| Explaining complex concepts | Clear, concise, educational |
| User makes a mistake | Helpful, non-judgmental |
| Showing a loss/warning | Direct, but not alarmist |
| Celebrating a win | Modest, forward-looking |
| Technical documentation | Precise, factual |

### Voice Principles

- **Plain language:** Explain complex concepts simply
- **Honest:** Admit limitations, don't oversell
- **Helpful:** Every answer should move the user forward
- **Human:** Include appropriate humanity, not corporate speak

## Brand Assets Download

### Favicon

```html
<link rel="icon" type="image/svg+xml" href="/favicon-delta-crypto.svg">
```

### CSS Variables (for design system integration)

```css
:root {
  --delta-navy: #0a192f;
  --delta-teal: #0fB7C2;
  --delta-charcoal: #36454F;
  --delta-sand: #E0E1DD;
  --delta-white: #FFFFFF;
  --delta-orange: #FF6B6B;
  --delta-green: #10B981;
  --delta-purple: #805AD5;
  --delta-gray: #6B7280;
}

@media (prefers-color-scheme: dark) {
  :root {
    --delta-navy: #0a192f;
    --delta-teal: #0fB7C2;
    --delta-charcoal: #36454F;
    --delta-sand: #1e293b;
    --delta-white: #f8fafc;
  }
}
```

### Logo Files (for designer)

- **SVG format** preferred for scalability
- **PNG** 256px × 256px for documentation
- **Favicon** 32px × 32px (`.ico` or `.svg`)
- **Apple Touch Icon** 180px × 180px

### Brand Templates

Available templates:
- [ ] Conference talk title slide
- [ ] Documentation cover page
- [ ] Meeting agenda header
- [ ] Newsletter header
- [ ] Trading journal cover

## Brand Evolution

This brand evolved from the original repo name `delta-crypto-skills` to emphasize the **trading workflow** and **master orchestrator** nature of the project. The triangle/diamond motif in the logo references both:

- Delta Exchange (the platform)
- The mathematical/technical nature of trading signals and setups
- A "master orchestrator" directing multiple sub-skills

The color palette balances the seriousness of financial tools with the accessibility needed for learning and exploration.

---

*Last updated: December 2026*
*Maintainer: Delta Crypto Trading Skills project*