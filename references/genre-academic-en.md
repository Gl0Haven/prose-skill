# Genre: English academic writing

Readers: reviewers and specialists who skim first and judge fast. They want the
contribution, the evidence, and the boundary, in that order. Submission workflow, venue rules,
LaTeX checks, and claim-evidence mapping belong to whatever paper-workflow tools the writer uses, if any.
This file sets the prose standard; venue requirements override it.

Read with it: [academic-method.md](academic-method.md) for the whole-paper approach (one contribution,
the context → gap → answer arc, writing order, what each section does, venue differences), and
[academic-language-en.md](academic-language-en.md) for stance, tense, sentence construction, Chinese-L1
issues and the function-organised phrase table. Before drafting, run `profile.py context` (see
[learning.md](learning.md)) to load the writer's own rules, venue card and exemplar cards.

## Voice
Formal, precise, direct. No contractions, no first-person singular, no rhetorical
questions. Use active "we" for the authors' choices, claims and results; its use in top EE journals
has grown over the past decades (Hyland & Jiang, descriptive corpus data) [M]. Passive is fine for routine
procedure where the actor is irrelevant (methods, setup).

## What each section does
- Abstract: context → gap → mechanism → strongest measured result with its protocol → what it means. Add a boundary only when
  leaving it out would make a reader misread the claim. No citations, no unsupported novelty, no internal run labels a reader cannot decode.
- Introduction: shared context → gap with its cost → the core idea → evidence summary → refutable contributions with section pointers.
- Related work: grouped by family and by limitation, not a list of summaries. Say how this work relates to each group:
  it relaxes an assumption, addresses a different problem, or builds on it.
- Method: intuition and a small example before the general formalism; reproducible; give the design rationale where a reader would ask "why this choice".
- Results: ordered by the argument; the reader learns early what each paragraph answers; isolate the source of the gain (ablation, error analysis); report failures.
- Conclusion: answer the question the introduction posed, with the key evidence and any boundary that changes how the claim reads. No new claims, no future-work wish list.
Details and sources for each are in academic-method.md section 3. Sentence-level revision, moving material, and defensive phrasing are in [editing.md](editing.md).

## Claims
- Decide the proposition type first (definition, observed result, isolated effect, mechanism, formal result, untested extension), then the verb
  (editing.md section 8.3; academic-language-en.md section 1). Check under-claiming as well as over-claiming.
- Hedge only the uncertain part. A clear observation stays plain even when its explanation needs "suggests".
- Numbers in text, tables, captions, and abstract come from one source and match the code and configs.
- Quoted results from other papers are reference rows, not same-protocol comparisons; say so once where the comparison is defined.
- Modest gains get plain magnitudes: "improves CER by 0.25 points", not "significantly improves".
- State the conditions and limitations that bound the claims, next to the claim they bound. Do not restate them as apologies after every result,
  and do not attach per-method patch explanations; describe aggregation and seeds once, in a rule that covers the whole table.

## Paragraph craft
- The reader should know early what the paragraph is about and why. Reporting paragraphs put the claim in the first two sentences;
  reasoning paragraphs may run observation → control → conclusion. Move a late claim up only when the paragraph is reporting, not deriving.
- Link sentences by repeating the key term at the start of the next sentence (old → new), not with "Furthermore".
- Each paragraph has one main job, typically 4–8 sentences; conditions, contrasts and results may serve that job together.

## Titles
- State the method or the result in plain nouns; no puns. Length and punctuation limits come from the venue card, not this file.
  Drop words the paper does not measure.
- AI tells: "X: A Novel Framework for Y", "Towards …", "Unlocking the Power of …", "Rethinking …: A Comprehensive …",
  "Leveraging … for Enhanced …". In one small study, ChatGPT-4.0 titles had colons in 100% of cases vs 30% of human titles,
  and were longer (median 16 vs 12.5 words) [M, n=50]. The template phrases themselves are unmeasured [A].
- In the two examples below, the facts in the rewrite (parameter count, SNR condition, cross-dataset gain) are assumed to come
  from the paper; a rewrite never adds them on its own.
- Before: "DeepSig: A Novel Transformer-Based Framework for Robust and Efficient Modulation Recognition".
  After: "Modulation recognition with a 0.4M-parameter transformer under 5 dB SNR".
- Before: "Towards Unlocking the Potential of Frequency Cues for Deepfake Detection".
  After: "Frequency-domain cues improve cross-dataset deepfake detection".

## Abstracts
- The frame to break: "In this paper, we propose a novel framework, XNet, for robust Y. Specifically, we introduce A and B.
  Extensive experiments on three benchmark datasets demonstrate that XNet significantly outperforms state-of-the-art methods,
  paving the way for future research." Each slot is common in pre-LLM ML abstracts; the tell is every slot filled with no number.
- Replace with: problem with a number → what was done → the single strongest result with a number and a named baseline → what it means.
  "Cross-dataset accuracy of Y drops by 18 points when training and test devices differ. We replace the shared backbone with
  per-device normalization … On 4 held-out devices, accuracy rises from 71.3% to 82.6% (3 seeds, s.d. 0.4)."
  Add a condition such as "gains vanish below 10 dB SNR" only if a reader of the abstract alone would otherwise misread the claim;
  otherwise it belongs next to the result in the paper.
- Delete "novel" (Nature: "We report a mechanism", not "a novel mechanism"), "extensive", "significantly" without a test,
  "state-of-the-art" without a named baseline, "paving the way". Post-2022 abstract vocabulary shift includes
  across, additionally, comprehensive, crucial, enhancing, insights, notably, particularly [M]; these are density signals only.
- Venue limits (word counts, references, abbreviations, equations) change by venue, article type and year. Take them from the venue's
  current author guide and the venue card in the writer's profile, with the article type and the date checked; this file keeps no numbers.

## Keywords
3–4 distinct terms (IEEE: from the IEEE Thesaurus, alphabetical; verify) naming task, modality, method family, data type.
Not 8–12 broad words ("deep learning, framework, performance") that repeat the title.

## Figure and table captions
- Describe, do not advertise. A caption gives a short standalone title, what each panel shows, n, what bars and error bars mean,
  and the symbol key in words (Nature: "blue circles", not a symbol; avoid "top/left") [G]. The title or first sentence may state the
  point the figure directly supports (Mensh & Kording; Caltech), written as a measured fact, not an adjective. Follow the venue when it restricts this.
- Captions are read on their own, so repeating a definition or the aggregation rule there is legitimate. One rule that covers the table
  ("Values are seed means; † marks three-seed settings") beats singling out one method's cells.
- AI tells: "Performance comparison … clearly demonstrating the superiority of our approach"; "Comprehensive ablation study
  showcasing the crucial role of each component"; "Visualization results. Our method produces cleaner …" [A].
- After: "Figure 3. Top-1 accuracy on held-out devices. a, Per-dataset accuracy; bars show the mean of three seeds, error bars s.d.
  b, Accuracy against SNR; shaded bands show min to max over seeds. Blue circles, proposed; grey squares, ResNet-18 baseline."
- After: "TABLE II. Ablation on the validation split. Each row removes one component; other settings fixed. Mean accuracy (%) over three seeds."
- The argument built on the figure stays in Results ("Removing the fusion module lowers accuracy by 4.1 points (Table II)"), where it can cite evidence.
  A single example shows a capability; it does not prove general reliability.
- IEEE: "Fig. 1." below the figure; table captions above, Roman numerals.

## Defensive writing
Reviewers read pre-emptive apologies as uncertainty about the work. Cut "we do not claim …", "merely", "preliminary" without new scope
information, "further research is needed" after every result, and repeated restatements of a training or access condition that the
setup already defines. Keep conditions that change what a result means, real negative findings, and scientific negations
("X alone does not ensure Y"). Rewrite cards and the test for each sentence are in editing.md section 8.

## Forbidden in this genre
Buzzwords (delve, leverage, showcase, crucial, seamless, comprehensive, notably, moreover as filler),
decorative negative parallelisms (functional contrasts stay), rule-of-three padding, em-dash chains, title-case
headings where the venue uses sentence case, summary sentences at the end of every paragraph.
Semicolons are not banned: the IEEE Editorial Style Manual for Authors (2024-07-29, §III.A.4) allows a semicolon between independent
clauses (checked in an external review on 2026-12-11; re-check the current manual before citing it).
A writer who prefers fewer semicolons records that in the profile as a personal rule.
