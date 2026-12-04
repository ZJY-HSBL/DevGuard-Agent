# DevGuard UI direction: Cobalt workbench

Design reference: [Hallmark Cobalt](https://github.com/Nutlope/hallmark/blob/main/skills/hallmark/references/themes/cobalt.md) and [Rowan example](https://github.com/Nutlope/hallmark/tree/main/site/made/cobalt-database-client), MIT. Original implementation adapted for an existing application, not a claim of passing the Hallmark linter.

- Cool near-white paper by default; optional graphite dark theme; one cobalt action accent; semantic error/success colors only where needed.
- Ruled metric ledger, contiguous three-pane editor and execution ruler, graphite source/diff surfaces, text statuses instead of generic colored badges.
- No external font downloads, generated traffic, decorative images or invented statistics. System fonts keep Chinese and offline execution usable.
- Existing routes, API contracts, input handlers, patch approval and model interfaces are retained. No real model calls added.
- Responsive layout: desktop workbench, stacked inspection pane on smaller screens, scrollable navigation on mobile. Keyboard focus and reduced-motion support.
- Validation: build and existing automated tests; browser visual review still required. No claim of Hallmark certification or actual model performance.
