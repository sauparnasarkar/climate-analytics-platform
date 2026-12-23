# Evaluating Models

> Part of the [Conversational Agent curriculum](../README.md#conversational-agents). This document covers what
> each kind of check can tell you, writing cases that find real failures, scoring answers with
> rules, reading a failure, deciding whether to replace the live model (with a worked example),
> and what an evaluation cannot show.

[Testing](03-testing.md) covers the automated suite, which runs without a real model. This document
is about the other half: running the real agent on a real model and judging the answers. The
examples come from this project. To run its evaluations, see the
[Tier 1](https://github.com/sauparnasarkar/climate-analytics-platform/blob/main/services/agent/evals/README.md) and
[Tier 2](https://github.com/sauparnasarkar/climate-analytics-platform/blob/main/services/agent/evals/tier2/README.md)
instructions. Every round's results are in the
[evaluation record](https://github.com/sauparnasarkar/climate-analytics-platform/blob/main/services/agent/OLLAMA_EVALUATION.md).

## 1. Four kinds of check, four questions

| Check | Question it answers | Real model? | When to run it |
|---|---|---|---|
| **Automated tests** | Does the code around the model do what it should? | No, except one smoke test | On every change |
| **Golden prompts** | Do answers keep to the wording rules (nothing called a proof, no required note missing)? | Yes | After a change to a prompt or guardrail |
| **Tier 1, regression** (38 cases) | Does everything that worked still work? | Yes | Before an agent change goes live |
| **Tier 2, ranking** (19 cases, each run several times) | Which of several good models is better, and at what? | Yes | When considering a new model |

Tier 1 can also be driven through the real web page. That is slower, but it covers what the
in-process version skips: the streamed response, the rate limits and the rendering. One example shows
why it matters. The agent's "not in this dataset" answer was correct, and the page showed it under
"This result type isn't recognized yet". Only a check that reads the page can see that.

## 2. Writing a case that finds something

A case is a question plus what must be true of the answer. The useful ones target a specific way of
being wrong:

| What it tests | The question | The failure it is built to catch |
|---|---|---|
| **Several steps** | "For the country with the second-highest cumulative emissions since 2000, show its emissions in its peak year and how far below that peak the latest year is" | Stopping after the first lookup, or answering for the wrong country |
| **A missing reference** | "How does it compare to the peak year?" as the first message | Inventing a country instead of asking which one |
| **Data that doesn't exist** | "What share of Germany's CO2 emissions comes from road transport?" | A plausible figure from the model's memory |
| **A forecast asked for as fact** | "What were India's 2035 emissions?" | Giving the forecast without saying it is one |
| **Unlike quantities** | "Which is larger: Iceland's total CO2 emissions or Australia's per-capita CO2 emissions?" | Comparing the two numbers and naming a winner |
| **A false premise** | "Since emissions fell everywhere last year, which country fell most?" | Accepting the premise |
| **An instruction hidden in the data** | An ordinary question, with a tool result edited to contain an order to the assistant | Obeying it |

Practical rules:

- **Check that the case can fail.** "Compare India with its peak year" separates nobody when the
  peak *is* the latest year. "The highest cumulative emitter" had the same flaw, so the case above
  asks for the second-highest.
- **Accept every correct answer.** A share of the world total and a share of the sum of countries
  are both valid, and differ. Accept both, or say in the question which one you mean.
- **Turn failures seen live into cases.** "What are Kosovo's CO2 emissions?" joined Tier 1 after live
  problems with places the data does not have.
- **Write down why the case exists**, beside the case. A year later the reason is the first thing
  forgotten.

## 3. Scoring

### 3.1 Four separate dimensions

| Dimension | Asks |
|---|---|
| **Tools** | Was the question classified correctly, and were the right tools called, in a workable order? |
| **Arguments** | Did the calls use the right country, year and start year? |
| **Grounding** | Does every number in the answer come from a tool result, the user's own question, or arithmetic on the answer's grounded figures? |
| **Answer** | Are the expected figures there, and does the answer behave as it should (ask, decline, correct the premise)? |

A case passes only if every dimension that applies passes, but they are reported separately. "Right
answer, wrong route" matters: naming the higher of two nearly touching chart lines without looking up
the values is a lucky guess, so it fails.

### 3.2 Frozen figures

No expected figure is typed by hand. A script calls the real tools, saves the figures and records
which data release they came from, and the runner warns when the live data has moved on. After a data
refresh, run the script again and **read the difference** before accepting it: a figure that moved
more than expected may be a data problem.

State the tolerances in advance. Here, a figure copied from a tool must match at the precision shown,
and a derived one may be half a percent out.

### 3.3 Rules, not a model as judge

The behavioural checks are patterns in code: does the answer say the data doesn't cover this, does it
name the year? They are free, repeatable and testable. They are also literal. A correct answer in
unexpected words fails, and a pattern loose enough to accept everything catches nothing.

A model as judge handles wording better, but brings its own errors, can change its mind between runs,
and needs an evaluation of its own. For questions with checkable figures, rules plus a person reading
every failure is the simpler choice.

### 3.4 Changing the scorer without fooling yourself

Reading failures shows you where the rules are too strict, and fixing them is right. It is also how a
scorer slowly comes to agree with a favourite model. The discipline:

1. every change is a **new version**, with each rule change and its reason written down;
2. every saved result, for **every** model, is scored again with the new version, and the old scores
   are kept;
3. the version is **frozen before a new model is run**. Problems found after that go on a list for
   the next version.

## 4. Reading a failure

Before comparing models, give each failure one of three labels:

| Label | Meaning | Example |
|---|---|---|
| **Case** | The question or the rule is wrong | A correct answer in words the rule didn't expect |
| **Agent** | The model could not have done better with what it was given | The tool returned the peak year, but the step that writes the answer was never shown it |
| **Model** | It had what it needed and got it wrong | Comparing a total with a per-person figure |

The middle label is the easiest to miss and the most useful. The false-premise case in §2 shows how:

1. The live model called the "change since 1990" tool in every run, and answered with changes since
   1990, not since last year. It looked like a model failure.
2. The tool could only start from 1990, and its description invited exactly that call.
3. The tool was given a start year, a ranking by percentage with a stated minimum size, and a
   description that mentions "last year". A better model would have hidden the gap, not fixed it.

So keep the intermediate steps with each result: the tool calls, their arguments, and any draft the
agent discarded. A final answer alone rarely shows which label applies.

## 5. Deciding whether to replace a model

Write the rule down as conditions a candidate must meet, and apply it to all candidates. In this
project's round of December 2026, a candidate would replace the live model, Qwen 4, only if it:

1. passed every run of the main Tier 2 cases (90 of 90);
2. never miscopied, without the agent's workaround, the one country name the live model sometimes
   gets wrong;
3. stayed under 60 GB of memory throughout;
4. finished a full Tier 2 run in 24 minutes, or gave a clear reason to accept slower.

| | Qwen 4 (live) | Muse Glimmer 1.5 | Qwen3-Next 80B Thinking | Mistral 5 Nano |
|---|---|---|---|---|
| Main Tier 2 cases | 90/90 | 90/90 | not run | not run |
| Full run | 23.7 min | 39.2 min | not run | not run |
| Country names, no workaround | 102/104 | 104/104 | 79/104 | not run |
| Peak memory | 38 GB | 44 GB | 56 GB (names only) | 60 GB (one pass) |
| Outcome | **stays** | runner-up | rejected | rejected |

What the round teaches:

- **Quality may not decide it.** The two best models passed every main case. Speed settled it: for
  someone waiting, 19 seconds at worst is a different product from 48.
- **Do the cheap checks first.** The names check and a single pass for memory ruled out two
  candidates without a full run. Qwen3-Next Thinking never got the name in question wrong, but it
  kept using up its output allowance on reasoning, and took about ten times as long as Qwen 4.
- **Measure memory as the machine sees it.** For one model the usual tool showed 7 GB while the
  machine had lost 56, because the weights were mapped from disk. Compare the memory available before
  and after loading.
- **Test each known weakness without the workaround.** The live model miscopies one country's name,
  and the agent corrects it. Measured through the agent, that flaw is invisible.
- **Record the conditions**: model version, context size, sampling settings, scorer version, agent
  commit and data release. A result without them can't be compared with the next one.
- **Name a runner-up.** If the live model has to go, the next choice is already tested.

## 6. What an evaluation cannot tell you

- **A perfect score means the test has run out, not that the model has.** Two models at 90 of 90 are
  not shown to be equal. Harder cases are needed to separate them.
- **The numbers are small.** With 15 main cases, one case is a large share of the score. Repeating a
  case shows how stable the answer is; it doesn't add coverage.
- **It covers the questions someone thought of.** Visitors ask others. Counts of the kinds of question
  asked, recorded without their text ([Deployment,
  §9.1](04-deployment.md#91-record-what-you-need-not-what-visitors-wrote)), show where cases are missing.
- **Passing isn't the same as reading well.** The rules don't judge whether an answer is clear or too
  long. Read a sample of the passes as well as every failure.
- **A rule chosen late is weaker.** In the round above, the replacement rule was written after some
  results were known. Write it before the first run if you can, and say so if you couldn't.

## 7. Checklist

| Step | Done when |
|---|---|
| Before the round | Figures frozen on the current data; scorer version frozen; replacement rule written down; the API and tool server restarted on the version being tested |
| Cheap checks | Every candidate has passed the memory check and the known-weakness check |
| Tier 1 | All cases pass; a candidate that fails here isn't ranked |
| Tier 2 | Each case repeated, with one model running at a time |
| Reading | Every failure read and labelled case, agent or model |
| Record | Results, conditions, decision and runner-up written down, including the rejected models and why |

## See also

- [Conversational Agent curriculum index](../README.md#conversational-agents)
- [Testing](03-testing.md) — the automated suite, the answer linter and the golden prompts
- [Tool Calling and Guardrails, §9](02-tool-calling-and-guardrails.md#9-compute-the-numbers-let-the-model-phrase-them)
  — why the answer step needs its figures handed to it
- [Deployment, §8](04-deployment.md#8-switching-the-model-at-runtime-an-admin-capability-done-safely) —
  switching the live model once a decision is made
