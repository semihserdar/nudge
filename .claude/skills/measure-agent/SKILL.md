---
name: measure-agent
description: Measures how well nudge's loose_ends agent finds open work, compares the scores with an earlier measurement and records the result. Use after a change to the agent's prompt, tools, model or masking, or when the user asks to measure, evaluate or compare the agent ("agent'ı ölç", "ölçümü tekrarla", "modelleri karşılaştır").
argument-hint: "[what changed]"
---

# Measure the loose_ends agent

The agent runs on invented notes whose open work is known in advance, and a scorer without a model
compares what it recorded with the answer key. What each score means:
[docs/features/evaluation.md](../../../docs/features/evaluation.md).

What changed since the last measurement: $ARGUMENTS

## 1. Prepare, free of charge

1. Name the one change being measured. If several were made, say so: their effects cannot be told
   apart, so suggest measuring them one at a time.
2. Run `uv run --all-extras pytest -q`. Do not measure a broken agent.
3. Run `uv run python -m evals --report` and pick the row to compare with: same data set, same model,
   the latest label.
4. Choose a new label that names the change (`document-names`). Check that `evals/results/<label>/`
   does not exist: a used label overwrites the earlier runs.

## 2. Ask before spending

A measurement calls a paid model. Tell the user the data sets, the model, the number of runs and the
expected cost, then wait for a clear yes. Six runs with Claude Haiku 5.5 cost about 0.06 dollars; for
another model, look up its price. An earlier approval does not cover a new measurement.

## 3. Measure

```zsh
uv run --all-extras python -m evals --label <label> --dataset kargo   # while improving the agent
uv run --all-extras python -m evals --label <label>                   # both sets, for a final result
```

Keep the default of three runs or use more; a single run says little. If a run did not end with
`completed`, report it and do not average it away.

## 4. Compare

- Put the old and the new row side by side: recall, precision, duplicates, traps, unmatched, secrets,
  tool errors, tokens.
- `secrets` above 0 is a failure whatever the other scores say.
- With three runs, a change inside the earlier range is noise. Say "no clear difference" then.
- For what got worse, read the runs in `evals/results/<label>/` and find the cause.
- `kutuphane` is held out: report its scores, but never change the prompt because of them. Reading
  its failures to improve the agent makes the set worthless.

## 5. Record

1. Update the result table in `README.md`, with the date and what is still unmeasured.
2. Add a log entry to `PROGRESS.md`: what changed, both scores, the decision, what did not work.
3. A change that did not help is undone, and the log says so. Ask the user before undoing it.
4. Tell the user the result in plain Turkish, starting with whether the change helped.
