# Motion Standards

The rules and values the `motion-design` and `motion-review` branches share. The
repository's own motion tokens take precedence over a value here. A value neither
gives is taken from a published easing or spring set, never made up.

## Whether it moves

How often a user sees the motion decides whether it may exist:

| How often | Motion |
| --- | --- |
| Started from the keyboard (a shortcut, a command palette, arrow-key navigation), or many times an hour | None |
| Tens of times a day (hover, list navigation, a frequent toggle) | None, or a short fade or color change |
| Now and then (a dialog, a drawer, a toast, a settings panel) | Standard motion |
| Rarely or once (first run, an empty state, a finished task) | The only place for a longer or playful beat |

Motion that may exist still needs a purpose, named in one word:

- feedback: the interface shows it received the input;
- origin: where the element came from or went;
- state: a change of state made visible;
- continuity: content that would otherwise jump is bridged;
- explanation: how a feature works, on marketing or onboarding surfaces only;
- delight: only in the rarely-or-once row.

With no word, it does not move. Data the user reads or acts on (a chart, a table, a
figure) does not move for style; it moves only to show a value changing in response
to what the user did.

## Tool

Take the first that can express the motion:

1. a CSS transition, for a state the code toggles with a class or attribute;
2. `@starting-style`, for an entrance on mount without script;
3. a CSS animation, for fixed motion that must stay smooth while the page loads or
   runs script;
4. the Web Animations API (`element.animate()`), for script control without a
   library;
5. the motion library the project already uses, for springs, exits of unmounting
   elements, layout animation, and gesture-driven values.

Add no library for what CSS does. A drawer, sheet, toast, menu, or dialog is a
component, not an animation: use the project's primitive for it, and build one only
when none covers the interaction, because focus handling, dismissal, and gesture
physics come with the component.

## Properties

| Cost | Properties |
| --- | --- |
| Composite only | `transform`, `opacity` |
| Composite in Chromium, may repaint in other engines | `filter`, `clip-path` |
| Paint and composite | `box-shadow`, `border-radius`, `color`, `background-color` |
| Layout, paint, and composite | `width`, `height`, `padding`, `margin`, `top`, `left`, `border-width` |

- Animate `transform` and `opacity`. `filter` and `clip-path` are also allowed;
  measure them outside Chromium, and keep an animated `blur()` small (see Frame
  budget). `height` is allowed only for an accordion, measured in script rather than
  animated to `auto`.
- Swap down a tier: `scale()` for a size change, `translate()` for a move,
  `opacity` and then `visibility: hidden` for a show or hide, `filter:
  drop-shadow()` for an animated shadow (measure it outside Chromium).
- Name every transitioned property; `transition: all` also animates whatever
  changes next.
- An entrance starts from `scale(0.9)` to `scale(0.97)` with `opacity: 0`, never
  from `scale(0)`.
- An element anchored to a trigger (a popover, menu, select, tooltip) scales from
  the trigger: `transform-origin` at the trigger, `var(--transform-origin)` where
  the primitive supplies it. A dialog is not anchored and stays centered.
- A `translate()` percentage is relative to the element's own size, so
  `translateY(100%)` hides a drawer or toast of any height.
- Write a moving value to the moving element's own `transform`. A custom property
  set on a parent restyles every descendant on each change, and React state set per
  frame re-renders per frame.

## Easing

| Motion | Easing |
| --- | --- |
| Entering or leaving | ease-out |
| Moving or changing shape on screen | ease-in-out |
| Hover or color change | `ease` |
| Constant motion, or progress that shows time passing | `linear` |
| Anything else | ease-out |

Never ease-in on interface motion: it holds still at the moment the user is
watching. The built-in keywords are weak for ease-out and ease-in-out; use these
where the project has no tokens:

```css
:root {
  --ease-out: cubic-bezier(0.23, 1, 0.32, 1);
  --ease-in-out: cubic-bezier(0.77, 0, 0.175, 1);
  --ease-drawer: cubic-bezier(0.32, 0.72, 0, 1); /* edge-attached sheet, 500ms */
}
```

## Duration

| Element | Duration |
| --- | --- |
| Press feedback | 100-160ms |
| Tooltip, small popover | 125-200ms |
| Dropdown, select, menu | 150-250ms |
| Dialog, drawer, sheet | 200-500ms |
| Toast | up to 400ms, `ease` allowed |
| Marketing or explanatory | longer when the motion is the message |

Interface motion stays below 300ms; the dialog, drawer, sheet, and toast rows are
the only exceptions. A floating drawer that does not touch a screen edge takes
about 200ms; the 500ms drawer curve suits a full-width sheet. An exit is no slower
than its entrance. Timing is asymmetric where the user decides: the deliberate
phase is slow (a hold-to-confirm fill, 2s `linear`) and the system's answer is fast
(release, 200ms ease-out).

## Springs

Use a spring for a drag release, any motion a gesture can interrupt or reverse, an
element meant to feel alive, and decorative pointer-following. A spring has no
fixed duration; it settles from its parameters.

- Motion's API: `{ type: "spring", duration: 0.4, bounce: 0 }` by default. Bounce
  (0.1 to 0.3) only after a gesture that carried momentum, such as a fling or a drag
  release; the same element closed by a button settles with no bounce.
- Damping ratio and response: 1.0 and 0.4 s to move or reposition, 0.8 and 0.3 s
  for a sheet released from a drag.
- A smaller element needs more bounce to read the same as a larger one.
- A spring that wobbles or feels wrong needs more damping.

## Interruption

A CSS transition retargets from the current value; a keyframe animation restarts
from its first frame. Anything triggered in quick succession (a toast stack, a
toggle, expand and collapse) or touched by a gesture uses a transition or a spring,
never keyframes. A new animation starts from the value on screen, not from the
previous target, and no transition locks out input while it runs.

## Groups

- One entrance per container: when a panel moves in, its content is already in it.
- No stagger on anything in the first two rows of the frequency table.
- In product interface, 30-80ms between items and the whole group done in about
  300ms; items past the fifth start with the fifth. A first-visit marketing
  entrance may step 100-150ms.
- Uneven gaps (shrinking, or eased across the group) and treatment by role (the lead
  travels furthest, decoration only fades). Equal gaps read as mechanical.
- An exit runs at once for the whole group, shorter than the entrance, with no
  reverse stagger.
- An element that leaves stops taking space when its exit starts, so its siblings
  close the gap while it fades.
- Motion never blocks a control that is already visible.

## Reduced motion and input

- Under `prefers-reduced-motion: reduce`, keep opacity and color changes that help
  understanding; drop movement, scaling, bounce, parallax, and group delays, and let
  a group appear together. A step-by-step illustration jumps between its frames.
  Direct manipulation (an element following the finger) stays; the fling and the
  bounce after it go.
- Gate every hover style behind `@media (hover: hover) and (pointer: fine)`; a
  touch screen applies `:hover` on tap and leaves it applied. Press feedback goes on
  `:active` or `pointerdown`, which every input has.

## Frame budget

A frame has 16.7ms at 60Hz and 8.3ms at 120Hz, the rate of most current phones;
design against the smaller. A layout pass on a complex page can take longer than
several frames. When motion drops frames, check the causes in this order and name
the one a fix addresses:

1. a property outside the two composite tiers, `box-shadow` and `border-radius`
   included, or `filter` or `clip-path` in an engine that repaints them;
2. script-driven motion (`requestAnimationFrame`, layout animation) running while
   the page navigates, fetches, or hydrates: move it to CSS or the Web Animations
   API, which can run off the main thread;
3. React state updated in an animation frame, pointer, scroll, or drag handler;
4. cost that grows with content: an inherited custom property, or too many nodes
   moving at once;
5. a motion library path that stays on the main thread. In Motion, the `x`, `y`,
   `scale`, and `rotate` shorthands run on the main thread before version 14.2
   (use a full `transform` string there); layout animations, `onUpdate`,
   `transformTemplate`, inertia, and values driven by a motion value each frame stay
   on it in every version;
6. an animated `blur()` above 20px; 2 to 5px is enough to soften a crossfade;
7. a one-pixel shift when motion starts or ends: `will-change: transform` on the
   moving element only, and only once the shift is seen.

A fast development machine proves nothing about this. Record on a mid-range phone
over remote debugging; desktop CPU throttling does not model a weak GPU.

## Checking feel

What code cannot show is checked on the rendered result, or reported as unchecked:

- play the motion at two to five times its duration, or slowed in the browser's
  animation inspector, and step a recording frame by frame: a crossfade shows two
  objects where it should show one, and a wave and a queue differ only there;
- interrupt every animation: trigger it again mid-flight, reverse a gesture, switch
  views quickly;
- toggle reduced motion in the browser's rendering settings;
- run touch interactions on a real phone, at 120Hz where possible.
