# Motion Design

Build motion for a web interface: one transition, several elements that move on the
same event, or a gesture. This skill decides whether the change moves at all, then
how, and checks the result. Rules and values are in
[`motion-standards.md`](motion-standards.md); read it before choosing any value.
Starting implementations for common components are in
[`motion-design-recipes.md`](motion-design-recipes.md); read the recipe that
matches before writing from scratch. For touch input, also apply
[`mobile-web.md`](mobile-web.md). React Native and native mobile code are outside
this skill.

## Before building

1. Find the project's motion tokens (easing, duration, spring settings), the motion
   library in use, and the component primitives. Extend the tokens; a second,
   parallel set is a defect.
2. The repository's design language decides motion first. Where it is silent,
   motion answers what the user just did. An entrance stagger, a scroll reveal, an
   idle loop, or other motion nobody triggered is built only when the request asks
   for it.
3. Run every requested motion through the frequency table and the purpose list in
   the standards. A motion that fails is not built: say which one and why, and give
   the instant alternative (a state change with no motion, a static cue). That is a
   result, not a refusal.
4. Decide; do not offer a menu of motion options. State the reason for each choice
   in one line.

## One element

Choose the tool, then the properties, then the easing and duration or the spring,
from the standards. Then:

- An element leaves along the path it entered by.
- Reduced-motion handling and hover gating ship in the same change as the motion.

## Several elements on one event

Plan the group before writing timing:

1. List every element that moves on the event, with `file:line`, and give each a
   role. The lead is the one thing the user must notice; it starts first and
   travels furthest. Support follows with less travel. Decoration only fades.
   Everything else, containers whose content moves included, is static. When two
   elements compete for lead, the hierarchy is the problem: report it instead of
   solving it with motion.
2. Relate each pair of moving elements:
   - together: they are one object or one moment, or their order means nothing.
     Same start and the same easing family; an inner motion may use a lighter curve
     of that family, never a different one;
   - overlap: the order means something (reading order, cause and effect) and both
     moving at once looks fine. This is a stagger;
   - sequence: both at once looks broken, as with two dense views in a container
     that changes width and height, one element visibly passing through another, or
     a drawing whose second stroke depends on the first. Start the second just
     before the first ends;
   - carry: the child's path cannot be controlled, as with a shared layout
     animation, so animate the parent and let the children ride with it.
3. Attach each secondary motion to a moment of the lead (its start, its impact, or
   its settle), not to a delay that looks about right. An accent lands with the
   event that caused it: a pulse on the click, not on the hover before it. A repeated
   action skips the buildup and starts earlier in its timeline.
4. Scale timing to the size of the change: derive a duration from the distance moved
   and clamp it. With a handful of states, set each transition's values by hand.
5. Direction follows the user's model: forward brings content in from the end side
   of the reading direction, back from the start side, and content opened from a
   trigger enters from the trigger's side. An exit must read the direction current
   when it starts; in Motion, pass it through `custom` on both `AnimatePresence`
   and the child.
6. Write the timeline before the code: one row per element with role, start,
   duration, motion, and relationship. Check it against the group rules in the
   standards.
7. Interruption: a new trigger stops the animations in flight before starting its
   own; a loop that resumes after a reset waits for every reset animation; fast view
   switching never leaves two views mounted, and each view has a stable, unique key.

An idle loop that invites interaction is built only when the request asks for it.
It first runs after about 2.5s, repeats about 6s apart, stops while the user
interacts, and resumes after the reset has finished.

## Gestures

Use the project's drawer or sheet primitive when it has one; build a gesture only
when no primitive covers it. A gesture has two phases, and mixing them is the usual
fault:

- While the pointer is down, the element follows it one to one from the point it was
  grabbed. No easing, spring, or transition: turn off any transition during the drag.
  Capture the pointer, ignore extra touches after the first, and wait for about 10px
  of movement before committing to an axis. Write the position to a motion value or
  directly to `transform`, never to state. A `pointercancel`, which the browser
  sends when it takes the gesture over for scrolling, or an unexpected
  `lostpointercapture` ends the drag without the release rules below: clear the
  tracked pointer and the drag state, and return the element to a valid position.
- Past an edge, the element follows with increasing resistance instead of stopping.
- When the pointer lifts, a spring seeded with the release velocity finishes the
  motion. Dismiss when the distance passes 40 to 50 percent of the travel or the
  release is fast. With snap points, project the resting point from the release
  velocity and snap to the point nearest the projection. An undecided release
  springs back quickly. Bounce only here, after momentum.
- Values that follow the gesture, such as a backdrop's opacity or the page scaling
  behind a sheet, are derived from the drag position, not animated on their own, so
  they stay in step when the user reverses.
- An element dismisses along the axis it entered on.
- A press-and-hold fills with `linear` timing and snaps back with a fast ease-out
  when released early. The fill only shows progress: a timer that restarts in full on
  every press decides the confirmation, never an animation event. The timer belongs
  to the pointer that started it and is cancelled on its release or cancel, on focus
  loss, and when that pointer's coordinates leave the control (touch sends no
  `pointerleave` while it holds capture). The fill follows the same pointer state,
  not `:active`, so a keyboard press does not animate it; keyboard activation gets an
  equivalent confirmation with no hold.
- Under reduced motion, following the finger stays; the fling, the bounce, and any
  decoration around the gesture go.

## Frame cost

Before calling the change done, check it against the frame budget in the standards.
A fix for dropped frames names the cause it addresses; `will-change` is the last
step, not the first.

## Verify

Render the change and exercise it. Run the feel checks in the standards: slowed and
frame-stepped playback, every interruption, reduced motion, and touch on a real
device where the change has touch input. When rendering or a device is not
available, say which checks did not run instead of claiming the motion feels right.

## Report

Keep it short; the code is the result.

- The gate result: frequency row and purpose for each motion, and each requested
  motion that was not built, with the reason.
- For each motion, the tool, the properties, and the easing and duration or the
  spring settings, one line each.
- For a group, the timeline, and the elements deliberately left still with the
  reason for each.
- The feel checks that ran and the ones that need a person or a device.
