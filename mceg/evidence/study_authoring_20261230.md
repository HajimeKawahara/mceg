# Local authoring check for 0.4.0

The check used an installed wheel built from `b2372faa`, Python 3.12.2
and Pydantic 2.14.1. The external KELT-9b records were read locally on
2026-12-30. All edits were made to disposable copies. No spectra were
fit and no revised physical model was adopted.

## What can be retained?

The five existing investigation releases verified. Freezing each into
a new JSON file reproduced the saved bytes exactly. For the one-column
study, naming a model on the ray goal without supplying a mathematical
definition blocked a new freeze. Naming two models also exposed the
missing explanation of their difference.

## What has to be written?

The emission contract had SHA-256
`3591d5c72d0db8c9354583811134df68c45b0f2a5bd351da6c9fd02b50ba1edc`.
Its `emission@1` model had 24 quantities and 11 relations. In a temporary
study the `flux_split` review could close its original scoped question.
Requesting the model exposed 11 missing equation pins and 11 missing
bindings. The model pin alone did not cover these obligations.

For a synthetic change to the starting intensity, add a new revision
of the boundary equation that halves the disk term. Keep the same
quantities, symbols and units. Compare the authored inputs to make
the *same* new model using two methods.

| Input | Full flat model | Pinned variant |
| --- | ---: | ---: |
| New model declaration or recipe | 3,425 bytes | 277 bytes |
| Pair of new equation and declaration or recipe | 3,965 bytes | 817 bytes |

The variant replaced only `start`, inheriting the other ten relations.
Rebuilding the origin map succeeded. The generated model matched the
manually edited flat model exactly. Both methods left the original
assessments unchanged. The sizes use compact sorted UTF-8 JSON for this
one example. The base catalog, reviews, implementation and generated
output are excluded from both columns. An investigation alone adds no
model definition and therefore cannot supply this comparison.

## What remains open?

In 16 pairs of in-process `study_state` calls in alternating order, median
times were 43.83 ms for the original investigation and 45.00 ms for the
same selection with the incomplete model declared. The median paired
difference was 1.10 ms. These calls measured inspection of records already
written. They excluded process startup, authoring, inference and fitting.

The local input tree and timing environment are external to this package.
This is a descriptive observation. The synthetic regression fixture in
`tests/test_model_deliverables.py` exercises the variant and freeze rules
independently. Measuring scientific productivity would require matched
research tasks with an independent check of the resulting models.
