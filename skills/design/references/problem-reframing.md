# Problem Reframing

Find the established name of the problem the user describes, and the vocabulary and
known solutions that come with it, so that the work can ask for the right thing. Read
the user's files, code, and words first, not a summary of them. Change nothing: the
result is an explanation and a rewritten description.

## 1. Which problem is it

If the description could name more than one problem, list the two or three it could
be, each with the term that names it and the sign that tells it apart (for example
"rate limiting" vs "backpressure": does the excess come from many clients, or from a
slow consumer?). Check the signs against the code and the user's words, pick the most
likely, and say why. When nothing observable decides, ask the user the one question
that would.

## 2. The words

Give the terms that would most change what gets built, most important first. For each:
the term, its meaning in one plain sentence, the part of the user's description it
names, and what it lets them ask for. Give a source for a term only when you can
confirm it uses the term that way: a document you opened, or a standard or paper you
can cite exactly. Opening a web page needs network access and the user's permission;
without it, say the term is unconfirmed rather than citing from memory.

## 3. Neighbouring fields

Name one to three other fields that solved the same shape of problem under other
names. For each, say what carries over, where the analogy breaks, and which terms come
back.

## 4. Rewrite

Name what the description leaves out but the problem needs (a guarantee, a failure
mode, a measure of success), then rewrite the description with the new words. Keep
every requirement the user stated; mark each addition as a suggestion.

## Neighbours

- Whether one named mechanism is needed: `decision-premise-check`.
- Whether the whole project is the right kind of system: `architecture-premise-audit`.
- Settling open decisions with the user before a spec: `design-grilling`
  (`planning` skill).
