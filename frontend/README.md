# Interleave · website (React)

Vite + React 19 + TypeScript + [Motion](https://motion.dev).

```bash
npm install
npm run dev      # http://localhost:5173
npm run build    # production build to dist/
npm run preview  # serve the build
```

## What's on the page

- **Hero** (`src/components/Hero.tsx`)
  - The title letters rise in one by one with a blur-in. The intro waits for the display fonts, so you never see a fallback font flash.
  - The tagline and buttons fade up after the title.
  - The photo slowly zooms in on load, then drifts against the pointer.
  - The headline tilts slightly in 3D toward the pointer.
  - The buttons are magnetic: they lean toward the cursor, grow a little on hover and press in on click.
- **ASCII garden** (`src/components/AsciiGarden.tsx`, `src/garden/engine.ts`)
  - 10 bougainvillea clusters across 3 depths (far, mid, near), drawn on a canvas between the photo and the text.
  - Each stem is its own spring, so every flower moves on its own.
  - Idle sway; a wind gust when the pointer moves quickly; flowers bend away from the cursor as it passes; they bloom in on load; and they shift with pointer parallax.
  - Each stem is drawn once as ASCII ahead of time, so every frame is just rotated images.
  - Tune it in `LAYOUT` (position, depth, size, number of stems, spread) and `BLOOMS` / `LEAVES` (colours).
- **Accessibility:** respects reduced motion (everything holds still), keyboard focus rings, mobile layout below 640px (buttons stack with the primary on top), and the animation pauses when the tab is hidden.

## Fonts: licence warning
`public/assets/fonts/` holds **UT Bagh Display Demo** (evaluation only, no redistribution) and **Astrel Madesly** (personal use only). Don't deploy publicly or commit them to a public repo until they're licensed or swapped. Change `--font-display` and `--font-tagline` in `src/index.css` to swap.

## Not done yet
The button links are placeholders (`#report`, `#results`). The results, pipeline and limitations sections still need building, with numbers read from the repo's generated JSON and never typed by hand. See issue #19 section C.
