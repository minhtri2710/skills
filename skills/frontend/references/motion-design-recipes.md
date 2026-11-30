# Motion Design Recipes

Starting implementations for components that come up often. Each recipe is a
starting point: use the project's tokens in place of the ones here, and tune it on
a recording. The tokens are the ones in [`motion-standards.md`](motion-standards.md).
Selectors such as `[data-starting-style]` are the state attributes headless
primitives like Base UI set; use whatever the project's primitive exposes.

## Press feedback

```css
.pressable {
  transition: transform 160ms var(--ease-out);
}
.pressable:active {
  transform: scale(0.97); /* 0.95-0.98; the label and icon scale with it */
}
```

## Anchored popover, menu, or select

```css
.popup {
  transform-origin: var(--transform-origin);
  transition: opacity 200ms var(--ease-out), transform 200ms var(--ease-out);
}
.popup[data-starting-style],
.popup[data-ending-style] {
  opacity: 0;
  transform: scale(0.95);
}
```

## Tooltip

The same shape, faster. The first tooltip waits for its delay; once one is open,
neighbours open with no delay and no animation.

```css
.tooltip {
  transform-origin: var(--transform-origin);
  transition: opacity 125ms var(--ease-out), transform 125ms var(--ease-out);
}
.tooltip[data-starting-style],
.tooltip[data-ending-style] {
  opacity: 0;
  transform: scale(0.97);
}
.tooltip[data-instant] {
  transition-duration: 0ms;
}
```

## Dialog

Centered, with its backdrop on the same timing so both read as one surface.

```css
.dialog,
.dialog-backdrop {
  transition: opacity 250ms var(--ease-out), transform 250ms var(--ease-out);
}
.dialog[data-starting-style],
.dialog[data-ending-style] {
  opacity: 0;
  transform: scale(0.96);
}
.dialog-backdrop[data-starting-style],
.dialog-backdrop[data-ending-style] {
  opacity: 0;
}
```

## Drawer or sheet

```css
.sheet {
  transition: transform 500ms var(--ease-drawer);
}
.sheet[data-starting-style],
.sheet[data-ending-style] {
  transform: translateY(100%);
}
.sheet[data-swiping] {
  transition: none; /* the finger drives it during a drag */
}
```

A floating drawer clear of the screen edges uses about 200ms instead. Mark buttons
and horizontally scrolling rows inside the sheet with the primitive's ignore
attribute so pressing them does not start a drag.

## Toast

```css
.toast {
  transition: opacity 400ms ease, transform 400ms ease;
  @starting-style {
    opacity: 0;
    transform: translateY(100%);
  }
}
```

A transition, not keyframes, because a second toast arriving mid-entrance must
retarget, not restart. It leaves through the edge it entered from. Where
`@starting-style` is unsupported, set a mounted attribute after the first render and
style the start state on its absence.

## Accordion

```css
.panel {
  overflow: hidden;
  transition: height 200ms var(--ease-out), opacity 200ms var(--ease-out);
}
```

Set `height` from the measured content height (or the primitive's measured
variable), never `auto`. Keep it short: height changes layout on every frame.

## Group entrance, CSS

One-shot entrances only. Each element carries its own delay; the gaps shrink.

```html
<section class="enter">
  <h1 style="--delay: 0ms">Title</h1>
  <p style="--delay: 0ms">Lead paragraph, same beat as the title</p>
  <p style="--delay: 120ms">Supporting paragraph</p>
  <div style="--delay: 200ms">Actions</div>
</section>
```

```css
.enter > * {
  animation: rise 0.6s var(--ease-out) both;
  animation-delay: var(--delay, 0ms);
}
@keyframes rise {
  from { opacity: 0; transform: translateY(10px); }
}
@media (prefers-reduced-motion: reduce) {
  .enter > * { animation-name: appear; animation-delay: 0ms; }
}
@keyframes appear {
  from { opacity: 0; }
}
```

`both` keeps the first frame applied during the delay, so a later item does not show
its final state first. The 0.6s and 120ms steps are first-visit marketing values; in
product interface keep to the group rules in the standards.

## Group entrance, Motion

```tsx
import { motion, stagger } from "motion/react";

const ease = [0.23, 1, 0.32, 1] as const;
const group = { hidden: {}, shown: { transition: { delayChildren: stagger(0.05, { ease: "easeOut" }) } } };
const lead = { hidden: { opacity: 0, y: 12 }, shown: { opacity: 1, y: 0, transition: { duration: 0.3, ease } } };
const support = { hidden: { opacity: 0, y: 6 }, shown: { opacity: 1, y: 0, transition: { duration: 0.25, ease } } };
const decoration = { hidden: { opacity: 0 }, shown: { opacity: 1, transition: { duration: 0.2 } } };

<motion.section variants={group} initial="hidden" animate="shown">
  <motion.span variants={decoration}>New</motion.span>
  <motion.h2 variants={lead}>Title</motion.h2>
  <motion.p variants={support}>Summary</motion.p>
</motion.section>;
```

Each role has its own travel and duration; the stagger sets only when each starts.
Older Motion versions take `staggerChildren` in place of `delayChildren: stagger()`.

## An item leaves and its siblings close the gap

```tsx
<AnimatePresence mode="popLayout" initial={false}>
  {items.map((item) => (
    <motion.li
      key={item.id}
      layout
      exit={{ opacity: 0, scale: 0.95 }}
      transition={{ duration: 0.2, ease: [0.23, 1, 0.32, 1] }}
    >
      {item.label}
    </motion.li>
  ))}
</AnimatePresence>
```

`popLayout` takes the leaving item out of the flow when its exit starts. Without a
library, set the leaving element to `position: absolute` at its current offset
(inside a positioned parent) before animating it out.

## Views swapped in a container that resizes

The container's height and the content swap are one object: the height eases with
the strong ease-out, the content fades with a lighter ease-out, and the fade's
duration grows with the height change.

```tsx
const [ref, { height }] = useMeasure();
const previous = useRef(height);
const fade = Math.min(Math.max(Math.abs(height - previous.current) / 500, 0.15), 0.27);
useEffect(() => { previous.current = height; }, [height]);

<motion.div animate={{ height }} transition={{ duration: 0.27, ease: [0.23, 1, 0.32, 1] }} style={{ overflow: "hidden" }}>
  <div ref={ref}>
    <AnimatePresence mode="popLayout" initial={false}>
      <motion.div
        key={view}
        initial={{ opacity: 0, scale: 0.96 }}
        animate={{ opacity: 1, scale: 1 }}
        exit={{ opacity: 0, scale: 0.96 }}
        transition={{ duration: fade, ease: "easeOut" }}
      >
        {content}
      </motion.div>
    </AnimatePresence>
  </div>
</motion.div>;
```

`useMeasure` stands for whatever the project uses to observe an element's size. A
missing or unstable `key` is the first thing to check when an exit does not play.

## Steps with direction

```tsx
const [[step, direction], setStep] = useState([0, 0]);
const go = (d: 1 | -1) => setStep(([s]) => [s + d, d]);
const slide = {
  enter: (d: number) => ({ x: `${100 * d}%`, opacity: 0 }),
  center: { x: "0%", opacity: 1 },
  leave: (d: number) => ({ x: `${-100 * d}%`, opacity: 0 }),
};

<AnimatePresence mode="popLayout" initial={false} custom={direction}>
  <motion.div
    key={step}
    custom={direction}
    variants={slide}
    initial="enter"
    animate="center"
    exit="leave"
    transition={{ type: "spring", duration: 0.4, bounce: 0 }}
  />
</AnimatePresence>;
```

`custom` on `AnimatePresence` is what gives the leaving step the current direction.
For small containers, a crossfade with an 8px shift replaces the full slide.

## Two strokes in sequence

```css
.box, .tick {
  stroke-dasharray: 100;
  stroke-dashoffset: 100;
  animation: draw var(--ease-in-out) forwards;
}
.box  { animation-duration: 0.6s; }
.tick { animation-duration: 0.4s; animation-delay: 0.5s; } /* starts just before the box ends */
@keyframes draw {
  to { stroke-dashoffset: 0; }
}
```

Give both paths `pathLength="100"` so the dash values are round.

## Hold to confirm

```css
.hold .fill {
  clip-path: inset(0 100% 0 0);
  transition: clip-path 200ms var(--ease-out); /* early release: fast */
}
.hold[data-holding] .fill {
  clip-path: inset(0 0 0 0);
  transition: clip-path 2s linear; /* the hold: time passing */
}
.hold {
  transition: transform 160ms var(--ease-out);
}
.hold[data-holding] {
  transform: scale(0.97);
}
```

The fill is driven by `data-holding`, not `:active`, so only a pointer hold animates
it; a held Space key matches `:active` and would otherwise start the fill. The fill
is display only: a reversed transition is shortened, so after a quick re-press it can
look further along than the hold is. A timer decides:

```js
let timer;
let pointer = null;
let box;
function start(event) {
  if (event.button !== 0 || pointer !== null) return;
  pointer = event.pointerId;
  box = hold.getBoundingClientRect(); // before the press scale shrinks it
  hold.dataset.holding = "";
  timer = setTimeout(() => {
    cancel();
    confirmAction();
  }, 2000); // every press needs the full two seconds
}
function cancel(event) {
  if (event?.pointerId !== undefined && event.pointerId !== pointer) return;
  clearTimeout(timer);
  pointer = null;
  delete hold.dataset.holding;
}
// Touch captures the pointer implicitly and sends no pointerleave, so test the coordinates
// against the area where the press began, not the scaled button.
function moved(event) {
  if (event.pointerId !== pointer) return;
  const inside = event.clientX >= box.left && event.clientX <= box.right &&
    event.clientY >= box.top && event.clientY <= box.bottom;
  if (!inside) cancel(event);
}
hold.addEventListener("pointerdown", start);
hold.addEventListener("pointermove", moved);
for (const type of ["pointerup", "pointercancel", "pointerleave", "lostpointercapture", "blur"]) {
  hold.addEventListener(type, cancel);
}
// Keyboard activation (Enter or Space) fires click with detail 0: confirm in a plain step, no hold.
hold.addEventListener("click", (event) => {
  if (event.detail === 0) openConfirmStep();
});
```

## Drag to dismiss, Motion

```tsx
const y = useMotionValue(0);
const backdrop = useTransform(y, [0, sheetHeight], [1, 0]);

<motion.div style={{ opacity: backdrop }} className="backdrop" />;
<motion.div
  drag="y"
  style={{ y }}
  dragConstraints={{ top: 0 }}
  dragElastic={0.2}
  dragMomentum={false}
  onDragEnd={(_, info) => {
    if (info.offset.y > sheetHeight * 0.45 || info.velocity.y > 500) close(info.velocity.y);
    else animate(y, 0, { type: "spring", duration: 0.3, bounce: 0.2, velocity: info.velocity.y });
  }}
/>;
```

`dragMomentum` is off because the release is handed to its own spring. `close`
continues from the release velocity.

## Edge resistance and snap projection, without a library

```js
// Past an edge, the element moves less the further the pointer goes.
function resist(overshoot, size, c = 0.55) {
  return (overshoot * size * c) / (size + c * Math.abs(overshoot));
}

// Where a release at this velocity (px/s) would come to rest; snap to the nearest point to it.
function restingOffset(velocity, rate = 0.998) {
  return ((velocity / 1000) * rate) / (1 - rate);
}
const target = nearestSnapPoint(position + restingOffset(releaseVelocity));
```

Track position with timestamps over the last few `pointermove` events to get the
release velocity, call `setPointerCapture` on `pointerdown`, and ignore further
pointers while one is down. On `pointercancel` or an unexpected `lostpointercapture`,
clear the tracked pointer and drag state and return to a valid position without the
release logic; otherwise the next gesture is ignored.

## A crossfade that shows two objects

When tuning easing and duration does not make two overlapping states read as one,
blur them slightly during the swap:

```css
.swap {
  transition: filter 200ms ease, opacity 200ms ease;
}
.swap[data-swapping] {
  filter: blur(2px);
  opacity: 0.7;
}
```
