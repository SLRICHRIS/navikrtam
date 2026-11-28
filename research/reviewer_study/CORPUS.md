# Corpus and attribution

This fixed study uses 24 English questions and their original Wikipedia contexts from the **training partition of SQuAD 2.0**. The question, paragraph, span offsets and answerability label come from SQuAD's crowdsourced annotations. The 24 articles are distinct. Twelve questions have an answer in their supplied paragraph and twelve do not. Each reviewer sees each article once.

## Credit and license

The case data and derived passage orders in `cases.json` and `key.json` are distributed under **Creative Commons Attribution-ShareAlike 4.0 International**. Credit the SQuAD contributors, Pranav Rajpurkar, Robin Jia and Percy Liang for SQuAD 2.0, and the contributors to the English Wikipedia articles below for the source text. The authors of the SQuAD 1.1 questions incorporated into SQuAD 2.0 include Pranav Rajpurkar, Jian Zhang, Konstantin Lopyrev and Percy Liang. [SQuAD and dataset license](https://rajpurkar.github.io/SQuAD-explorer/) · [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) · [SQuAD 2.0 paper](https://aclanthology.org/P18-2124/) · [SQuAD 1.1 paper](https://aclanthology.org/D16-1264/)

The adaptation selects questions, trims outer question whitespace, partitions each entire source paragraph into five consecutive snippets, assigns study IDs and supplies two possible display orders. The credited upstream authors did not produce these orders or conduct this study. The source archive and SQuAD question ID in the scoring key identify the exact sampled text. The Wikipedia links below identify contributing articles and author histories. The SQuAD archive does not supply a Wikipedia revision ID for these paragraphs. [Official SQuAD 2.0 training file](https://rajpurkar.github.io/SQuAD-explorer/dataset/train-v2.0.json)

## Case construction and scoring

The generator requires a paragraph with exactly five usable consecutive units, each containing 8–65 whitespace-delimited words. It protects common abbreviations and initials and rejects paragraphs ending in an incomplete snippet. SQuAD labels apply to the original, complete paragraph. The same five snippets are visible in either order, including the annotated passage on every supported item. Reviewers may use the other snippets to resolve context. On a supported item they receive credit for identifying a snippet containing an accepted answer with a verified original span. On an unsupported item the correct choice is **Insufficient evidence**. The study scores evidence within the paragraph supplied. It makes no claim about whether an answer could be found elsewhere in a Wikipedia article.

The generator samples in a deterministic hash order and balances upstream answerability. It excludes duplicate questions, any repeated article title, and titles matching the pinned Natural Questions project extract or prior Wikipedia evaluation corpora after normalization. All 1,931 rows of the released Natural Questions extract, across splits, were considered. Twelve of the 442 SQuAD training titles intersected the extract. No normalized question text intersected. These exclusions cover measured title and exact normalized question overlap; semantic paraphrases or different Wikipedia titles can cover related subjects. The cases form a fixed, screened benchmark and are unsuitable for estimating the prevalence of answerability or question difficulty in everyday use.

For an answerable question, all reference answer spans must match their original offsets and fit wholly within individual snippets. Every such snippet is admissible in the scoring key. The generator rejects an item when another, unannotated snippet contains the same normalized reference answer. Before enrollment, a separate content review examined all 24 questions and their full five-snippet contexts to screen for plausible alternative support and ambiguous upstream labels. Source-question exclusions and reasons are recorded in `generate.py`. No exclusions use reviewer responses, model accuracy or which order wins. Each of the 12 final supported cases has one annotated answer-bearing snippet. The study has no independently double-coded human adjudication of these adaptations.

## What the two orders measure

Both algorithms receive the same question, five snippets in source order, and an empty optional article title. The learned order uses the released article retriever's `retrieve` function. The deployed Streamlit article route takes its five results in order and passes them to the neural selector. Under the default **Retriever** setting the evidence-review pane retains that order. The alternative uses the repository's stable BM25 order from `pool_features` with k1 = 1.5 and b = 0.75. Its title term is zero because the optional title is empty. Source position resolves score ties. [Pinned deployment entry point](https://github.com/SLRICHRIS/navikrtam/blob/800523a8d70a43a613d68d9f36d963baeeda6296/streamlit_app.py#L127-L160) · [Default evidence-review order](https://github.com/SLRICHRIS/navikrtam/blob/800523a8d70a43a613d68d9f36d963baeeda6296/streamlit_app.py#L204-L216) · [Retrieval and BM25 implementation](https://github.com/SLRICHRIS/navikrtam/blob/800523a8d70a43a613d68d9f36d963baeeda6296/pool_retrieval.py)

All 24 frozen learned orders were checked against actual rendered source labels after submitting each case to the pinned Streamlit entry point locally. The two orders differ on 20 of 24 cases. The annotated snippet's position changes on 5 of 12 supported cases. This contrast isolates reordering for a reviewer given the same five snippets; it cannot measure end-to-end retrieval recall from a longer article, neural selection accuracy, or the optional experimental reranker. These counts describe task exposure, not human performance.

## Reproduction

From the repository root in the project Python environment, download the official training file and regenerate the study data. Input digests pin all three project evaluation manifests, the article retriever, feature code and tree weights. The generator requires no web access after the source download.

```sh
curl --fail --location --output train-v2.0.json https://rajpurkar.github.io/SQuAD-explorer/dataset/train-v2.0.json
python research/reviewer_study/generate.py --squad train-v2.0.json --out /tmp/reviewer-study-rebuilt
cmp research/reviewer_study/cases.json /tmp/reviewer-study-rebuilt/cases.json
cmp research/reviewer_study/key.json /tmp/reviewer-study-rebuilt/key.json
```

The frozen cross-corpus overlap list is sufficient for reproduction. To audit the list independently, add `--nq /path/to/nq-observed.json.gz` using the original model source bundle's `reproduction/project/training_data/nq-observed.json.gz` extract. The generator checks its digest and recomputes both intersections.

| Artifact | SHA-256 |
| --- | --- |
| Official SQuAD 2.0 training file | `68dcfbb971bd3e96d5b46c7177b16c1a4e7d4bdef19fb204502738552dede002` |
| Natural Questions project extract | `957002f8d754430db15fffea687a56bee1782380d44cce0948a7f3eb0c63d46e` |
| Frozen cases | `50ff08ae7b6268152b054a1d9fbf14f187f615ceceb085d0f0073325e13fc67e` |
| Frozen scoring key | `9ff4c564acd1a44f56b8ac3f1b9340fbdbb9bbc466522273db1a93cf7c87053d` |

## Source articles

Each excerpt is credited to the contributors listed in its article history. This list is alphabetical and omits question-to-article mappings. The scoring key contains source IDs for researchers.

| Article | Contributors |
| --- | --- |
| [Affirmative action in the United States](https://en.wikipedia.org/wiki/Affirmative_action_in_the_United_States) | [Edit history](https://en.wikipedia.org/w/index.php?title=Affirmative_action_in_the_United_States&action=history) |
| [Alaska](https://en.wikipedia.org/wiki/Alaska) | [Edit history](https://en.wikipedia.org/w/index.php?title=Alaska&action=history) |
| [Ann Arbor, Michigan](https://en.wikipedia.org/wiki/Ann_Arbor,_Michigan) | [Edit history](https://en.wikipedia.org/w/index.php?title=Ann_Arbor,_Michigan&action=history) |
| [Anti-aircraft warfare](https://en.wikipedia.org/wiki/Anti-aircraft_warfare) | [Edit history](https://en.wikipedia.org/w/index.php?title=Anti-aircraft_warfare&action=history) |
| [Arsenal F.C.](https://en.wikipedia.org/wiki/Arsenal_F.C.) | [Edit history](https://en.wikipedia.org/w/index.php?title=Arsenal_F.C.&action=history) |
| [Atlantic City, New Jersey](https://en.wikipedia.org/wiki/Atlantic_City,_New_Jersey) | [Edit history](https://en.wikipedia.org/w/index.php?title=Atlantic_City,_New_Jersey&action=history) |
| [Bacteria](https://en.wikipedia.org/wiki/Bacteria) | [Edit history](https://en.wikipedia.org/w/index.php?title=Bacteria&action=history) |
| [Comprehensive school](https://en.wikipedia.org/wiki/Comprehensive_school) | [Edit history](https://en.wikipedia.org/w/index.php?title=Comprehensive_school&action=history) |
| [Gamal Abdel Nasser](https://en.wikipedia.org/wiki/Gamal_Abdel_Nasser) | [Edit history](https://en.wikipedia.org/w/index.php?title=Gamal_Abdel_Nasser&action=history) |
| [Incandescent light bulb](https://en.wikipedia.org/wiki/Incandescent_light_bulb) | [Edit history](https://en.wikipedia.org/w/index.php?title=Incandescent_light_bulb&action=history) |
| [Institute of technology](https://en.wikipedia.org/wiki/Institute_of_technology) | [Edit history](https://en.wikipedia.org/w/index.php?title=Institute_of_technology&action=history) |
| [LaserDisc](https://en.wikipedia.org/wiki/LaserDisc) | [Edit history](https://en.wikipedia.org/w/index.php?title=LaserDisc&action=history) |
| [Nintendo Entertainment System](https://en.wikipedia.org/wiki/Nintendo_Entertainment_System) | [Edit history](https://en.wikipedia.org/w/index.php?title=Nintendo_Entertainment_System&action=history) |
| [Phonology](https://en.wikipedia.org/wiki/Phonology) | [Edit history](https://en.wikipedia.org/w/index.php?title=Phonology&action=history) |
| [Portugal](https://en.wikipedia.org/wiki/Portugal) | [Edit history](https://en.wikipedia.org/w/index.php?title=Portugal&action=history) |
| [Printed circuit board](https://en.wikipedia.org/wiki/Printed_circuit_board) | [Edit history](https://en.wikipedia.org/w/index.php?title=Printed_circuit_board&action=history) |
| [Professional wrestling](https://en.wikipedia.org/wiki/Professional_wrestling) | [Edit history](https://en.wikipedia.org/w/index.php?title=Professional_wrestling&action=history) |
| [Punjab, Pakistan](https://en.wikipedia.org/wiki/Punjab,_Pakistan) | [Edit history](https://en.wikipedia.org/w/index.php?title=Punjab,_Pakistan&action=history) |
| [Quran](https://en.wikipedia.org/wiki/Quran) | [Edit history](https://en.wikipedia.org/w/index.php?title=Quran&action=history) |
| [Race (human categorization)](https://en.wikipedia.org/wiki/Race_%28human_categorization%29) | [Edit history](https://en.wikipedia.org/w/index.php?title=Race_%28human_categorization%29&action=history) |
| [Republic of the Congo](https://en.wikipedia.org/wiki/Republic_of_the_Congo) | [Edit history](https://en.wikipedia.org/w/index.php?title=Republic_of_the_Congo&action=history) |
| [Richard Feynman](https://en.wikipedia.org/wiki/Richard_Feynman) | [Edit history](https://en.wikipedia.org/w/index.php?title=Richard_Feynman&action=history) |
| [San Diego](https://en.wikipedia.org/wiki/San_Diego) | [Edit history](https://en.wikipedia.org/w/index.php?title=San_Diego&action=history) |
| [Wood](https://en.wikipedia.org/wiki/Wood) | [Edit history](https://en.wikipedia.org/w/index.php?title=Wood&action=history) |
