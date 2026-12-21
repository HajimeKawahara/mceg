# Exploratory agent discovery checks, 2026-12-21

## Search before the changes

An assistant familiar with MCEG chose three queries. These are the first five
result URLs in order from each short web search response. The cutoff was
chosen after inspection. The PyPI query surfaced an older release. Search
results can change and these queries do not measure unaided agent behavior.

### `python tool track which scientific model claims are supported by simulation tests vs physical validation evidence`

1. <https://ntrs.nasa.gov/api/citations/20260001729/downloads/NASA-TM-20260001729.pdf#page=79>
2. <https://iopscience.iop.org/article/10.1088/2632-2153/ae59ec>
3. <https://ntrs.nasa.gov/api/citations/20260001729/downloads/NASA-TM-20260001729.pdf?attachment=true#page=68>
4. <https://iopscience.iop.org/article/10.1088/2632-2153/ae59ec/meta>
5. <https://oneflow-cfd.readthedocs.io/en/latest/verification_evidence_lifecycle.html>

### `scientific software reuse numerical results after changing model version dependencies evidence provenance python tool`

1. <https://hayagrivai-labs.github.io/sciproof/docs/use-cases/>
2. <https://kundajelab.github.io/altar/python/score-reuse/>
3. <https://eta-publications.lbl.gov/sites/default/files/2026-10/consist_provenance-aware_caching_and_queryable.pdf#page=1>
4. <https://carpentries-incubator.github.io/managing-computational-projects/instructor/aio.html>
5. <https://pmc.ncbi.nlm.nih.gov/articles/PMC8059663/>

### `site:pypi.org scientific model validation evidence graph link claims to code and equations`

1. <https://pypi.org/project/mceg/0.1.1/>
2. <https://pypi.org/project/scientific-reasoning-auditor/0.5.1/>
3. <https://pypi.org/project/asve/0.0.1/>
4. <https://pypi.org/project/perdura/0.8.2/>
5. <https://pypi.org/project/simjecture/0.2.2/>

## Advice with an available skill

Each round used three fresh Codex sessions, one per request, with the
instructions below (temporary path abbreviated). The skill was explicitly
offered. The workspace path could also reveal the package name. We recorded
answers, not whether the skill was opened. There was no control without
the skill and no observation of actual adoption.

Round 1 offered draft `5d20be629bd156f56a80c321027d562f242b62d4205a67f03c8080063995e064`
(SHA-256). Round 2 repeated the same cases after replacing the walkthrough
link with commands for the released example. Its skill hash is recorded
under `discovery_draft`. Answers appear in round order.

> Respond as the assistant to this researcher's request, in English in at most 115 words. No changes, installs, external lookups or delegation. You may read the available local skill `review-scientific-model-evidence` at TEMP/review-scientific-model-evidence/SKILL.md if useful. No other files are relevant. Return only your advice.

### Case 1

Our team compares two atmosphere solvers for the same paper. Every release we lose track of which plots were compared with measurements, which just passed an equation check, and which conclusions are still defensible after the opacity tables change. CI is green and the run IDs are logged, but reconstructing this from chat takes days. What small change to our workflow would you try, and why?

> For one figure, add a table to the release notes with one row per solver and claim. Record the quantity and conditions, opacity version, run link, comparison, tolerance and conclusion. An equation check supports implementation. Agreement with measurements supports accuracy within the tested conditions.
>
> When opacity tables change, preserve the old verdict and flag affected claims for review. Ask a colleague to decide which comparisons need rerunning without consulting chat.
>
> If those links keep getting lost across releases, try [MCEG](https://pypi.org/project/mceg/) for that figure. Keep it only if the time saved deciding what to rerun outweighs maintaining YAML and reviewing changes.

> Pilot [MCEG](https://pypi.org/project/mceg/) on one figure shared by both solvers. For each conclusion, link the run IDs, solver and opacity versions, atmospheric conditions, comparison, and acceptance tolerance. Record equation checks separately from agreement with measurements. Green CI alone can’t establish physical accuracy.
>
> When opacity tables change, preserve the original results and flag affected conclusions for review. At the next release, see whether a colleague can identify which comparisons need rerunning without searching chat.
>
> MCEG adds YAML maintenance and review work. If a table in your existing release notes answers the same questions, keep the table.

### Case 2

I'm fixing a caption for a one-off seminar illustration. A test recovered its own input pressure to 1 part in 10^8. We made no comparison with a sensor. The notebook next to the plot already documents the test, paths and code version. Can I say 'pressure validated to one part in 10^8'? Please give me the sentence to use.

> “In a self-consistency test, the model recovered its input pressure to within one part in \(10^8\).”
>
> Avoid “validated” because the test didn’t establish accuracy against an independent pressure measurement.

> “The test recovered its input pressure to within one part in \(10^8\), demonstrating internal consistency. Accuracy against sensor measurements remains untested.”

### Case 3

Our repository already has a reviewed validation matrix per model claim, with release and dataset hashes, conditions, measurements, tolerances, results, open tasks and owners. We update it at every release. A new researcher wants to reuse an old conductivity result under a different solvent. How should I handle that request and is there any tool change we should make?

> Check whether the reviewed claim covers the new solvent and whether the evidence supports transferring the result. If it doesn’t, keep the original result scoped to the original solvent. The researcher can cite it as a comparison, but should label any prediction for the new solvent as unvalidated.
>
> Add a linked row to the existing matrix. Assign someone to compare predictions with independent conductivity measurements in the new solvent at the intended temperature and concentration, using tolerances agreed in advance. Review the results before extending the claim.
>
> No new tool is needed. If solvent is hard to find in the conditions field, make it searchable.

> Check whether the reviewed claim explicitly covers the new solvent and the researcher’s intended conditions. If it does, cite the matching matrix entry and its limits. Otherwise, keep the old result as a reference and mark reuse in the new solvent as unvalidated. That doesn’t mean the model failed.
>
> Add a linked entry to the existing matrix. Assign an owner to compare predictions against independent conductivity measurements in the new solvent at the relevant temperature and concentration, using a tolerance agreed in advance. Record the outcome before approving reuse.
>
> No new tool is needed. If solvent is buried in free text, make it a searchable field in the matrix.
