# Mobile Web

Platform rules for a web interface used in a phone browser or installed as a web
app. Most are one declaration. Apply each where its reason applies, not everywhere
out of habit.

- Gate by capability (`(hover)`, `(pointer)`, `env()`, viewport units), never by user
  agent or screen width. Touch and mouse occur together on tablets with trackpads and
  laptops with touch screens.
- Never disable zoom with `user-scalable=no` or `maximum-scale=1`. Fix what caused
  the zoom.
- Desktop device emulation reproduces none of the behaviors below.
- `python3 <this-skill>/scripts/ui_lint.py PATH...` flags the mechanical ones: zoom
  lock, ungated `:hover`, unscoped `theme-color`, `viewport-fit` without safe-area
  padding, `transition: all`, `user-select: none` on `html`/`body`, and motion without
  a reduced-motion rule.

## Fixes

| Symptom | Cause | Fix |
| --- | --- | --- |
| A hover style stays after a tap | Touch browsers apply `:hover` on tap and keep it until the next tap elsewhere | Put every `:hover` rule inside `@media (hover: hover) and (pointer: fine)`; give touch its feedback on `:active` |
| A gray or blue flash on tap | The browser's tap highlight | `html { -webkit-tap-highlight-color: transparent; }`, then an `:active` state on every tappable element |
| A full-height layout overflows, or a bottom button sits under the browser bar | `100vh` is the height with the browser bar collapsed | `100dvh` for an app shell, drawers, and bottom-pinned interface; `100svh` for a hero or first screen, which must not shift while scrolling |
| The page zooms into a focused field and stays zoomed | iOS zooms into fields whose text is under 16px | `font-size: 16px` or more on `input`, `textarea`, `select`, at least under `(pointer: coarse)` |
| Taps feel late | A double-tap wait, and feedback that fires on release | `touch-action: manipulation` on buttons, links, and controls; feedback on `:active` or `pointerdown`, 100-160ms ease-out |
| Pulling past the top refreshes the page or bounces the whole app | Overscroll chains to the page | `overscroll-behavior: none` on `html, body` in an app; `overscroll-behavior: contain` on inner scroll areas. Never a `touchmove` handler calling `preventDefault()` |
| Content stops short of the notch and home indicator, or sits under them | The page is letterboxed into the safe area, or extended without padding | Add `viewport-fit=cover` to the viewport meta only together with `env(safe-area-inset-*)` padding, with a `0px` fallback, on every region that reaches an unsafe edge: inline padding on the page's content container, which in landscape keeps in-flow navigation clear of the cutout, and separate insets on fixed or portaled headers, bottom bars, toasts, and sheets. Without that padding, leave `viewport-fit` at its default |
| A long press selects a button's label or opens a callout | Control text is selectable | `user-select: none`, `-webkit-user-select: none`, and `-webkit-touch-callout: none` on controls only; content text stays selectable |
| A carousel or drag surface fights the page scroll | The browser cannot tell which axis the element owns | `touch-action` names what the browser keeps: `pan-y pinch-zoom` on a custom horizontal carousel, `pan-x pinch-zoom` on a vertical drag handle, so a pinch that starts on the control still zooms. `none` only on a surface that must handle every axis and cannot keep native pinch zoom. For a native scroll carousel, let the browser handle both axes: `scroll-snap-type` and no gesture code |
| The status bar color clashes in one color scheme | A single `theme-color` | One `theme-color` meta per `prefers-color-scheme`, matching the top of the page, plus `<meta name="color-scheme" content="light dark">`; an installed app's manifest uses the same colors |

On fields, also set the keyboard: `inputmode="numeric"` for codes,
`inputmode="decimal"` for amounts, `type="email"` and `type="tel"` where they apply,
`autocapitalize="none"` and `autocorrect="off"` for usernames and codes, and
`enterkeyhint` naming what the return key does.

Hit targets are at least 44 by 44 CSS pixels. Grow a small visual target with an
invisible pseudo-element rather than the layout.

## Baseline

For a new interface meant for phones, before the first component:

```html
<meta name="viewport" content="width=device-width, initial-scale=1, interactive-widget=resizes-content" />
<meta name="theme-color" media="(prefers-color-scheme: light)" content="#ffffff" />
<meta name="theme-color" media="(prefers-color-scheme: dark)" content="#0a0a0a" />
<meta name="color-scheme" content="light dark" />
```

```css
html {
  -webkit-tap-highlight-color: transparent;
  -webkit-text-size-adjust: 100%;
  overscroll-behavior: none; /* drop for a document where pull-to-refresh is welcome */
}
input, textarea, select { font-size: 16px; }
button, a, [role="button"] { touch-action: manipulation; }
button, [role="button"] { user-select: none; -webkit-user-select: none; }
@media (hover: hover) and (pointer: fine) {
  /* every :hover rule */
}
```

Replace the two `theme-color` values with the colors at the top of the page. Add
`viewport-fit=cover` only with the safe-area padding in the table above.
`interactive-widget=resizes-content` makes the on-screen keyboard shrink the layout
on Android Chrome, so `100dvh` layouts and bottom-pinned fields follow it.

## On a phone

Before calling a phone surface done, run it on a real phone: serve on the local
network, open it by the machine's address, and inspect it with Safari's Web
Inspector or Chrome's remote debugging. Check with the keyboard open, once in
landscape, on a phone a few years old, and as an installed app when that is a
target. Report which of the fixes above were verified on a device and which only in
code.
