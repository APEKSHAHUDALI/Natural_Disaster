---
name: playbook-web-design
description: How to design and build websites, landing pages, dashboards and app UI that look designed by a person with taste instead of generated. Load before any visual or frontend work - new pages, redesigns, components, styling, layout, UI copy, design critique. Covers the design decisions, the build order, checking the result in a real browser, and the generic-AI design tells to remove.
---
<!-- slop-lint: off (this file names the patterns it bans) -->

# Web design and frontend playbook

Generic design comes from not deciding. Every default left in place (the font, the gradient, the three cards) is a decision someone else made for a different product. The work is to replace each default with a choice that follows from this product's content and audience.

## 1. Before any pixels

- **Purpose.** Who is looking at this screen, what do they need to do or understand, and what should they notice in the first five seconds? Write it in two sentences.
- **Real content.** Get the actual text, numbers, images and data. Design around the longest real title and the ugliest real table row. Placeholder text hides every real problem.
- **Direction.** One sentence of intent, for example "a calm, dense instrument panel for field engineers who read it on a laptop outdoors". Three adjectives it should be, one thing it must not look like. If the user has a brand, an existing site or references, start from those.
- **Check what exists.** In an existing project, read the current tokens, components and patterns first and extend them. A new visual language inside an old product is a bug. `design-superpowers:map-design` can write them up as a DESIGN.md.
- **References.** Load `design-references` and build a board of 4 to 8 references from the best real-world work before writing the direction. The full brief-to-ship workflow is `/designer`.

## 2. Decide the system, then build

Write these as tokens (CSS variables or the project's theme file) before any component:

- **Type.** One or two families chosen for the subject, with a reason. A scale of five or six sizes. Body size, line height and line length (60 to 75 characters) are set first because most of the page is text. Headings get tighter leading and tracking than body. Tables and stats use tabular numerals.
- **Space.** One scale (4 or 8 base). Rhythm comes from using a small gap inside a group and a much larger one between groups, never from the same padding everywhere.
- **Color.** Start in grayscale. A neutral ramp with a slight tint, one accent used where the eye should go, and semantic colors for status. Contrast at least 4.5:1 for body text. Dark mode is a second palette, designed, never an inversion.
- **Shape and depth.** One radius policy and one shadow policy. Borders or shadows, rarely both. Depth means something (this floats above that) or it is removed.
- **Motion.** Only to explain a change: where something came from, what state it entered. 150 to 250 ms, ease-out, and `prefers-reduced-motion` respected. Nothing loops for decoration.

Hierarchy is built with size, weight and space first, then color. If the page works in grayscale, color can only help.

## 3. Build order

1. Semantic HTML skeleton with the real content. It should read correctly with no CSS.
2. Layout: grid, alignment, the reading order on a phone and on a wide screen.
3. Typography across the whole page.
4. Components, using the tokens only. A value that is not a token is a question: add a token or use an existing one.
5. Every state of every interactive element: hover, focus-visible, active, disabled, loading, empty, error, overflow with long content. Empty and error states are where a generated UI gives itself away.
6. Responsive behaviour by fluid sizing first (`clamp`, flexible grids), breakpoints only where the layout must change.
7. Motion, then polish: optical alignment, icon weight matching text weight, consistent corner and stroke treatment.

Engineering floor: keyboard reachable in a sensible order, visible focus, labelled controls, alt text that says what the image shows, images sized to prevent layout shift, fonts loaded with `font-display: swap` and subset, no console errors.

## 4. Look at it

A design is reviewed by seeing it, never by reading the CSS.

- Open it in a browser with Playwright. Screenshot at 375, 768, 1280 and 1440+ wide, in light and dark if both exist, and look at the screenshots.
- Squint test: with the page blurred, is the most important thing still the most prominent?
- Tab through it. Resize it slowly. Put in the longest and the emptiest real content.
- Compare with the direction sentence. Name the three weakest things and fix them. Repeat once.

## 5. Generic-AI tells to remove

If any of these is present without a reason specific to this product, replace it:

- Purple or indigo-to-blue gradients, gradient text on headings, glowing blobs or orbs in the background.
- A centered hero with a pill badge above the headline, a two-line generic promise and two buttons.
- Three or four identical cards in a row, each with an icon in a tinted rounded square, a title and two lines of blurb.
- The same large radius and soft shadow on everything. Glass blur panels used as the default container.
- Emoji used as icons. A sparkles icon standing for "AI".
- The default sans at default weights with no real type hierarchy. Everything centered. Uniform spacing with no grouping.
- Fade-up-on-scroll on every section. Hover effects that scale cards.
- Invented testimonials, logos, user counts or metrics. Stock illustration people.
- Dark navy with a neon accent as the automatic "technical" look.
- Marketing copy that could describe any product. Buttons that say "Get started" or "Learn more" where a specific verb exists.
- Dashboards made of equal-size stat cards regardless of which number matters, and charts with default library colors.

Removing these is half the job. The other half is putting something chosen in their place: a typeface with character, a layout that follows the content's shape, one detail somebody clearly cared about.

## 6. Tools and routing here

- `modern-web-guidance` (Google Chrome's guides) comes first for any HTML, CSS or client-side JS: search it for the pattern being built (dialog, table, form, dark mode, view transition, image loading), retrieve the matching guide, and follow its browser-support and fallback rules. Web platform APIs change faster than memory of them, so do not write these from recall.
- `impeccable` is the main design skill in this setup (critique, audit, polish, typography, layout, color, motion). Use it for any redesign or review. `frontend-design` helps set a direction for new work. `dataviz` before any chart. Playwright for seeing the result.
- `unslop` (heydamir) turns an AI-looking screen into a designed one: audit against its list of signs, write a five-line direction, then fix spacing, color, icons, copy, type, layout, details, visuals and motion in that order. Use it in two places:
  - **On an existing screen that looks generated**, run its full process. Show me the audit and the five-line direction, then stop and wait for my answer before editing anything. The direction is a choice that is mine, so "finish the whole task" does not override this pause. Only words like "just do it", "don't ask" or "no check-ins" in my message skip it; "unslop it" does not. Never tell me I said something I did not.
  - **As the last step of any UI you build**, run its audit in polish mode: fix only what it finds and keep the direction already chosen.
  Its exact values live in its `references/tokens.md`; where they conflict with the project's own tokens, the project wins. The story video needs ffmpeg, which this laptop does not have yet.
- `logo-design` for any logo, wordmark, monogram, brand mark, app icon or favicon, and for logo critique. Follow its phases: brief, category research against its 1,400-logo library, concepts, black SVG first, then testing at 16 px, one colour and reversed. Stop at its concept checkpoint and show me the overview image before building the kit. Its scripts are Python: on this machine run them with `python`, not `python3`. Rendering uses Chrome, which is installed.
- `pixelfx` for pixel art effects, sprite animations and sprite sheets for games. Its library of 244 effects is checked out at `~/tools/pixelfx`: work there and do not clone it again per project. Look for an existing effect with `node tools/list.mjs <words>` before making one, and judge every effect from its rendered contact sheet. Skip its "Publish it on Patch" section unless I ask: that installs the maker's CLI and publishes the game publicly.
- **Order for a new interface:** references (`design-references`), direction and tokens (this playbook, `frontend-design`), platform patterns (`modern-web-guidance`), build, look at it in the browser next to the references, critique (`impeccable`), then the `unslop` polish pass. A logo or a pixel effect inside it goes through its own skill first. `/designer` runs this whole order.
- **The design-superpowers and ux-superpowers plugins** each have one job here, so they do not compete with the skills above:
  - `design-superpowers:creative` builds a moodboard, palette or type system from the reference board.
  - `design-superpowers:map-design` documents an existing product's design language.
  - `design-superpowers:design-review` covers accessibility, heuristics and design-system compliance, next to `impeccable`.
  - `design-superpowers:ds-make` and `ds-consumer` are for design-system work.
  - `ux-superpowers` discovery (personas, jobs to be done, journeys) is for a new product whose users are unclear, or when I ask, not before every build.
- **`modern-web-guidance` is not optional when writing markup or layout.** Any new or rewritten HTML structure, responsive layout, table, form, dialog, image or font loading goes through a search first, also inside an `unslop` rewrite. Skip it only when the change is colours, copy and spacing values alone, and say that it was skipped.
- UI text is writing: run `playbook-writing` on headings, labels, empty states and error messages.
- Direction, tokens and the review of screenshots stay on the main thread. `builder` implements from the tokens, a written spec and reference screenshots, and returns screenshots with its report.
