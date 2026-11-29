---
name: frontend
description: "Build, change, or polish a user interface or its motion, or stress or review an existing one. Use when a UI change's rendered hierarchy, layout, interaction flow, responsive behavior, visual design, or phone-browser behavior is part of acceptance; when building or fixing an animation, transition, group entrance, or drag, swipe, or sheet gesture on the web; when reviewing or auditing a UI's motion, including what should animate, what should stop animating, and why it drops frames; or when the user asks to stress or break an existing screen with data, or how it copes with messy, extreme, empty, or missing real-world data. Do not use for copy-only edits, design tokens, headless UI logic, comparing design variants, load and latency, or React Native and native mobile code."
---

# Frontend

Four branches, each a complete contract. Match the work to a row (more than one can
match), read that branch's file in full before acting, and follow it. When no row
matches, this skill does not apply. After a context compaction, read the branch file
again before continuing: compaction can keep this file and drop the branch file.

In a branch file, "this skill" means that branch, a branch named there is a row of this
table, and `<this-skill>` in a command is this skill's directory.

| Branch | Use it when | Read |
| --- | --- | --- |
| `frontend-design` | Implement a UI change whose rendered hierarchy, interaction flow, responsive behavior, or domain-fit visual design is a material part of acceptance, including making a web interface behave well in a phone browser. Do not use for copy-only edits, isolated design-token changes, headless UI logic, or minor component maintenance. | `references/frontend-design.md`; for a phone surface it uses `references/mobile-web.md` |
| `motion-design` | Build or fix motion in a web UI: a transition, an entrance or exit, several elements moving on one event, a drag, swipe, sheet, or hold gesture, or motion that drops frames. Use whenever the change adds or changes motion, alongside `frontend-design` when both apply. Do not use to judge existing motion without changing it or to remove motion (motion-review), or for React Native. | `references/motion-design.md`; it uses `references/motion-standards.md`, `references/motion-design-recipes.md` and, for touch input, `references/mobile-web.md` |
| `motion-review` | Review or audit the motion a web UI already has, and report what is built wrong, what is missing, and what should go; remove motion when the user asks for that. Use for a diff that touches motion, a request to audit, tone down, or plan motion improvements, or a question of what could animate. Do not use to add or retune motion (motion-design). | `references/motion-review.md`; it uses `references/motion-standards.md` |
| `worst-case-data-review` | Review an existing screen or component against the data it can actually receive, and report where it fails. Use when the user asks to stress or break a UI with data, or asks how it copes with messy, extreme, empty or missing real-world data, and the review itself is the request. Do not use while building or changing a UI (the data check of a change being built is frontend-design's own), to fix or restyle what the review finds, to explore design variants (throwaway-prototype in the `design` skill), or for load and latency (performance-verification in the `diagnosis` skill). | `references/worst-case-data-review.md` |
