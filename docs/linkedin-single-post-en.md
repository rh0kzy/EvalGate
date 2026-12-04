# LinkedIn: single EvalGate post (English)

Aymen Belkadi. One post only. Nothing published, no reactions invented.

## Post body

EvalGate blocked a pull request in 4 minutes 15 seconds. Here is what it does, in plain words.

A RAG is an AI system that answers questions from your documents. It works in two steps. Retrieval means finding the right source text. Generation means writing the answer from that text. EvalGate checks the two steps separately, so you can tell which one broke.

The check is a CI gate, which is an automatic check that runs before code is merged. It compares a new run with a baseline saved from the main branch. A threshold is the allowed drop before the check fails. Past that drop, the merge is blocked.

On pull request 1, three scores fell past their limits. Retrieval recall went from 1.0000 to 0.0000 with an allowed drop of 0.0500. Faithfulness, which asks whether the answer sticks to the source text, went from 1.0000 to 0.2727 with an allowed drop of 0.0300. Answer relevancy went from 0.9682 to 0.0000 with an allowed drop of 0.0300. The job exited with code 1.

The documents in this test were written by hand and published as CC0, so the corpus is synthetic. The scores are real. A real language-model judge measured them, opencode-go hy4-flash, run through the canonical OpenAI-compatible endpoint. The report records judge_mode http, adapter_mode http, synthetic false, measured true. Those are two different claims, and I did not want them blurred.

Evidence: the baseline was measured on main in this run, https://github.com/rh0kzy/EvalGate/actions/runs/47202610926, and the blocking job is recorded here, https://github.com/rh0kzy/EvalGate/actions/runs/47204629212/job/144605289881.

My question for people building RAG systems: how do you choose the allowed drop before you let a gate block a merge?

## Visual to attach

Attach `assets/evalgate-story.mp4`: a 12-second film in 5 scenes, generated from HTML/CSS/JS in `assets/evalgate-story.html`. Fallback still: `assets/evalgate-blocked.png`.

## Hashtags

#FullStackDeveloper #AIEngineer #RAG #DevOps #OpenSource #GitHubActions

## First comment

https://github.com/rh0kzy/EvalGate

## Humanizer final audit

Last pass: no emoji, no em dash, no "not X but Y" contrast, no rule-of-three padding, no slogan ending, no invented reaction or result. One observation, one honest constraint, one open question. Provenance stays explicit: synthetic documents, measured scores.
