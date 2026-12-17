# Prompt Leverage

Preserve the user's objective, language, constraints, and tone. Add only what
would change how the task is carried out. If the prompt already works, say so
and keep the edit small.

## Upgrade the prompt

1. Identify the task, the result the user wants, and the constraints that must
   survive. If a phrase could describe different problems, name the plausible
   readings and the observation that separates them. For example, “slow export”
   could mean time waiting to start or time processing rows. Use the supplied
   evidence to narrow it; otherwise make the distinction the first check in
   the prompt instead of prescribing a fix.
2. Use [the framework](prompt-leverage-framework.md) to fill gaps. Add context or tool
   requirements only where they affect correctness. For a non-trivial task, name
   the observable check that decides when the work is done.
3. Sharpen it the way an expert in the domain would phrase it. Replace vague words
   with the precise term, the measurable target, or the failure mode an expert would
   check first. For example, "make the CSV import faster" becomes "cut the wall-clock
   time to import the largest sample file, with the same rows imported". Sharpening
   narrows the task the user asked for; it never adds a deliverable, file, feature,
   or goal they did not ask for. Each added line must pass this test: does it make
   the stated task more exact, or does it make the task bigger? If bigger, drop it
   or offer it separately as a question. Track the terms you sharpened, so the user
   can reject a reading they did not mean.
4. Return the requested form: the prompt alone, the prompt with a short rationale,
   a reusable fill-in template, or a hook specification. When the user asked for the
   prompt alone, return only the prompt: no list of sharpened terms, no rationale, no
   offers. Those go in the rationale form, or after the user asks.

For a local first pass, [augment_prompt.py](../scripts/augment_prompt.py) wraps the
original prompt, including its internal whitespace and code fences, in an
English scaffold. It uses a general profile in every language unless the caller
selects one: `--task coding`, for example, adds instructions to inspect and
validate code. Choose the profile from the user's intent; do not translate or
classify the text by keywords. Use `--help` for the supported profiles. The
helper needs no network or credentials.

## When the user asks for a hook

Specify a preprocessing step: accept the raw prompt, use the task profile
supplied by the caller (general if omitted), add the missing framework blocks,
and return the prompt for execution. If the caller needs to see what was
injected, also return a diff or short summary.
