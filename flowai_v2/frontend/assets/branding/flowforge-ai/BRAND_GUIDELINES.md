# FlowForge Brand Pack

## Files
- `wordmark.svg`: Primary full horizontal lockup.
- `lockup-compact.svg`: Compact horizontal lockup for tighter headers.
- `icon.svg`: Icon-only mark for app icons and avatar slots.
- `favicon.svg`: 64x64 simplified favicon source.
- `wordmark-mono-light.svg`: Monochrome version for light backgrounds.
- `wordmark-mono-dark.svg`: Monochrome version for dark backgrounds.

## Color Tokens
```css
:root {
  --ff-bg-deep: #0A1324;
  --ff-bg-panel: #152947;
  --ff-cyan-primary: #42E8FF;
  --ff-cyan-secondary: #27C6FF;
  --ff-amber-accent: #FFC766;
  --ff-text-primary: #53E6FF;
  --ff-text-secondary: #9FAFCC;
}
```

## Typography
- Headline/wordmark style: `Sora` (fallback `Space Grotesk`, `Avenir Next`, `Segoe UI`, sans-serif).
- Technical/supporting style: `JetBrains Mono` (fallback `IBM Plex Mono`, `Menlo`, monospace).

## Web Usage
```html
<img src="/assets/branding/flowforge-ai/wordmark.svg" alt="FlowForge" height="56" />
```

```css
.brand-mark {
  height: 56px;
  width: auto;
}

@media (max-width: 880px) {
  .brand-mark { content: url('/assets/branding/flowforge-ai/lockup-compact.svg'); }
}

@media (max-width: 560px) {
  .brand-mark { content: url('/assets/branding/flowforge-ai/icon.svg'); height: 40px; }
}
```

## Clear Space and Sizing
- Minimum clear space around logo: equal to icon chevron width.
- Minimum digital size:
  - Full wordmark: 180px width.
  - Compact lockup: 132px width.
  - Icon: 24px width.

## Notes
- Keep amber as an accent only; cyan should remain the dominant brand color.
- Prefer monochrome variants when contrast or brand color clash is likely.
