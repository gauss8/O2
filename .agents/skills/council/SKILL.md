---
name: council
description: Convene a council of three models, one each from Claude, ChatGPT and Gemini, that brainstorm a topic Tyler brings, answer each other and vote. Use when Tyler asks for a council or for different models' views on a question. A council is nine model runs on his plans, so never convene one unasked.
---

# Council

Three seats, one per vendor, propose alone, answer each other, then rank the final positions.
`tools/council.py` runs the rounds and records every run; its docstring is the manual. You are the clerk, not
a seat: you frame, convene and report.

## 1. Frame the topic

- The topic is Tyler's question in his words. Add nothing that leans toward an answer, your own view least
  of all.
- If his words leave open what is being decided, ask him before convening.
- Facts the seats need and cannot read in the repo go in a scratch file for `--context`.
- The topic and context go to three vendors: nothing private.

Done when the topic is one question that a position can answer.

## 2. Convene

Run `python tools/council.py "<topic>"` from the repo root, in the background: it takes ten minutes or
more, most of it Gemini's. Change a seat's model or effort (`--claude mythos:medium`, likewise `--chatgpt`
and `--gemini`) only when Tyler names one.

Done when it prints the count. On exit 1, report the failed runs as printed; convene again only on Tyler's
word.

## 3. Report

Give Tyler, in this order:

- the count, each seat by vendor and model;
- each final position in two or three lines;
- where the seats agree, and where they split and on what claim;
- a point one seat raised that no other answered;
- any run that failed or ballot that was not counted.

A lone dissent is reported, not averaged away. Keep your own view out of the report; give it apart, and
labelled, if Tyler asks. The count is a lead: the decision is his.

Done when Tyler could decide from the report without opening the transcript.

## 4. Keep what outlasts it

`python tools/council.py --show` prints the last council in full, and `--tally` what each vendor and model
has done across all of them. A decision Tyler takes from a council is written where decisions live, on his
word.
