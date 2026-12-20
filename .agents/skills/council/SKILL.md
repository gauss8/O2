---
name: council
description: Convene three models, one each from Claude, ChatGPT and Gemini, on Tyler's topic. A full council proposes, replies and votes, nine model runs; a quick one answers once each, three runs, and you weigh the answers. Use when Tyler asks for a council or different models' views. Never convene either form unasked.
---

# Council

`tools/council.py` runs and records the seats; its docstring is the manual. You are the clerk, not a seat.

## 1. Frame the topic

- The topic is Tyler's question in his words; add nothing that leans toward an answer.
- If his words leave open what is being decided, ask him before convening.
- Facts not in the repo go in a scratch file for `--context`; three vendors read it, so nothing private.
- The form is his: a quick council only when he asks for a quick one, else the full three rounds.

Done when the topic is one question that a position can answer.

## 2. Convene

Run `python tools/council.py "<topic>"`, with `--quick` for a quick council, from the repo root in the
background. Change a seat's model or effort (`--claude mythos:medium`, likewise `--chatgpt` and `--gemini`)
only when Tyler names one.

Done when it prints its result. Report a failed run or no quorum as printed; convene again, a full council
after a quick one included, only on Tyler's word.

## 3. Report

Give Tyler, in this order:

- each seat by vendor and model, and a full council's count;
- each position in two or three lines;
- where the seats agree, and where they split and on what claim;
- a point one seat raised that no other answered, and any run or ballot that failed.

After a quick council, you weigh, not a model run: combine the proposals that fit together; name the evidence
and the assumptions each rests on; keep the strongest dissent, even from one seat; and name the smallest check,
or decision of Tyler's, that would settle the split.

A lone dissent is reported, never averaged away. Your own view goes apart, labelled, only if Tyler asks. He
decides.

Done when Tyler could decide from the report without opening the transcript.

## 4. Keep what outlasts it

`--show` prints the last council, `--tally` what each model has done. A decision Tyler takes from a council
is written where decisions live, on his word.
