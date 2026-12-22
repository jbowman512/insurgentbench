# Contributing

## Add a model run

1. Install the package with `python -m pip install -e ".[dev]"`.
2. Run the model on the official seeds with `insurgentbench run`.
3. Run `insurgentbench verify` on each summary file.
4. Copy the result files into `results/community/<provider>/<model-slug>/`.
5. Open a pull request with the summary files and their transcripts.

## File layout

Each run has two files in the same directory. The summary file is `seed-<n>.json`. The transcript file is `seed-<n>.jsonl`. The summary names the transcript in the `transcript_file` field.

The summary holds the KPI, secondary values, history, and snapshots. It also holds the echo log, cost, tokens, settings, engine version, prompt hash, state hash, and transcript name.

## What CI checks

CI runs `pytest -q` on every push and pull request. When result files exist, CI runs `insurgentbench verify` on each one. Verification replays the action log. It checks the state hash, KPI, stats, history, snapshots, echo log, tokens, tool calls, settings, and cost.

## Main table rule

The main leaderboard table lists only runs that the maintainer or repository CI made on the official seeds. Community runs get a community label. They stay out of the main table until a maintainer reruns the model.

Replay checks that the action log matches the score. Replay does not prove which model made the log. The site states this limit.
