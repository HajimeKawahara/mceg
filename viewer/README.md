# MCEG Viewer

A small, read-only interface for humans to inspect model contracts, evidence,
scoped judgments and unfinished investigation work. English and Japanese controls
can be switched in the header. Authored scientific text retains its original
language, with optional Japanese translation of a selected explanation.

## Run the packaged Viewer

Install the independent Gateway wheel once, then run **`mceg-viewer`** from any
directory and open the printed local URL. Choose **Open graph JSON** for any
model. The standard command supports AI questions and whole-reading translation;
`mceg-viewer --no-ai` opens the same Viewer without AI. No per-model `start.sh`
or Node.js installation is needed. Follow the
[installation, startup and update guide](../ai-gateway/README.md#install-once).

## Run the frontend from source

Requires Node.js 22.12+ and npm. From this directory:

```bash
npm ci
npm run dev
```

Open the printed local URL. Choose **Explore example** to inspect the saved H₂
solubility example, or **Open graph JSON** to read your own export (up to 20 MiB).

Export from a provider environment where MCEG is installed:

```bash
mceg graph --package PACKAGE > graph.json
mceg graph --catalog path/to/mceg/index.json > graph.json
mceg graph path/to/contract.yaml > graph.json
mceg graph --case path/to/case.yaml > graph.json
```

Replace `PACKAGE` with the distribution name of a provider that supplies a
catalog. The Viewer reads exported records without importing the provider.
JSON files are read in browser memory, not uploaded or persisted.
Only the interface language is saved locally.
Reloading the page requires opening the file again. Clicking an external HTTP(S)
source link opens that site in a new tab; local paths remain recorded text.

## Save a graph as a standalone HTML page

Open a graph (or the example), then choose **Save as HTML** in the header.
Upload the downloaded `.html` file to your static web server and share its URL.
Visitors see the saved graph immediately, without choosing a JSON file or
installing MCEG. The file also opens directly in a browser without a server.

The HTML includes the viewer, its styles, **all records in the loaded graph**,
the current interface language and completed whole-reading translations.
The selected mathematical model reopens with its original/translation choice;
otherwise a graph with one explicit built-model selection opens on that model.
Other graphs open on Package overview; search, filters and the selected record
are not saved. Graph navigation, materials,
language switching and PDF printing remain available. External links and
optional citation lookup and external translation still require an internet connection; linked papers
and previously fetched citation metadata are not embedded.

Saving creates a local snapshot without uploading data. Uploading that HTML
makes its complete graph available to everyone who can access the file.
Load a fresh graph and export again to publish updates. An exported page can
also open another graph JSON and save a new HTML file.

## Optional AI analysis

The optional [local AI Gateway](../ai-gateway/README.md) serves this same Viewer
with an AI question panel. Install the separate Gateway distribution and open
the local URL it prints. MCEG Core and Node.js are not required when using a
Gateway wheel with the Viewer bundled. An OpenAI API key and API billing are
needed only for AI requests; ordinary graph inspection and standalone HTML
remain available without them.

Open a Graph JSON file, select a mathematical model, component, equation,
quantity, relation or Claim, and enable AI explicitly. The panel previews the exact context and identifies
its nodes and sources before sending a question. It includes the selected
structure's quantities, roles, units, equations and mappings, contract-wide
assumptions/domains/limitations, and explicitly linked analysis records. It does
not crawl source URLs, read local files named by records, or send an entire
catalog implicitly. A component context includes its parent model record to
explain mappings but does not expand sibling structures. Equation questions
include the authoritative equation, declared symbol-to-quantity mappings and
local roles, the authored model reading, and related Claims with their evidence
and conditions. Reading references and analysis remain within their declared
source; an incompatible selection is rejected instead of silently switching
to the whole model. The context is a
selection from an untrusted graph snapshot, not a new validation of its contents.

Use the question presets for an overview, assumptions/limits, or component
comparison. They fill an editable question and select the **whole current model**,
including sibling components when starting inside one component. They do not
send a request. Review the context and click **Ask AI** explicitly. The scope
selector also allows returning to the currently selected record. Selecting
another record restores selection scope without submitting a question.
The Gateway sends the MCEG reference records and the user's question as separate
user messages, with the question last and the response language explicit.
For model input it shortens generated IDs and repeated definitions using exact
references, retaining every selected equation, role, constraint and evidence
text. Answer citations are restored to the original graph IDs locally. The
configured input-token guard still applies after this compaction.

Choose **Save graph JSON** in a standalone Viewer to move its graph into the
Gateway's Viewer. The Gateway serves only its bundled Viewer; it does not serve
third-party HTML or accept AI requests from `file://` pages. Older HTML without
this button needs the original Graph JSON. Existing HTML still works offline.

Each question is independent: previous questions and answers are not silently
included. Answers are reading aids, labelled as AI interpretations rather than
verification. Node citations navigate to records in the submitted snapshot;
unknown citations stay unresolved. Markdown uses the existing safe renderer,
with LaTeX in fenced `math` or `latex` blocks. Raw HTML and remote images are not
executed or loaded. The original graph and its scientific judgments are unchanged.

The panel reports tokens, estimated cost, and Gateway budget usage. The Gateway
reserves an estimated upper cost before calling OpenAI, disables automatic retries,
and preserves reservations when a request's outcome is unknown. Its limits cover
this Gateway's ledger, not other API use or a provider-enforced billing cap.
See the Gateway documentation for prices, limits, and data retention. The API key
stays in the Gateway process; session tokens and analysis questions/answers are kept in
browser memory and are excluded from saved HTML and Graph JSON.

Failed requests show a fixed diagnostic code and, when available, the provider's
HTTP status. `provider_authentication` points to the Gateway API key, its
project/organization, or missing Responses API write permission;
`provider_permission` points to restricted-key permissions, project/model access,
or Responses API access; `provider_quota` points to API billing, credits, or
project/organization usage caps. `provider_rate_limit` can require a smaller
component or paragraph and a check of project token/request limits; waiting
alone may not help a large input.
The Viewer never displays the raw provider exception or request content. Check
the recorded usage and reservations before making another request.

## Static hosting

Build on your computer, starting from the MCEG repository root:

```bash
cd viewer
npm ci
npm run build
```

Upload **the entire contents of `viewer/dist/`** to a public directory on an
HTTP(S) server, preserving the directory structure:

```text
mceg-viewer/
├── index.html
├── viewer-export.json
├── assets/
│   ├── index-<hash>.js
│   └── style-<hash>.css
└── example-graph.json
```

Open the corresponding URL, for example `https://example.org/mceg-viewer/`.
Relative asset paths support hosting in a subdirectory. Upload the complete
new build when updating, including the hashed files in `assets/`.

The server only serves static files; it needs no PHP, Node.js, Python or MCEG
installation. Node.js is required on the build machine. The UI, graph inspection,
language switching and PDF printing run in the visitor's browser. Optional
Crossref citation lookup still uses the external API after a click.

To preview the production build locally, run `npm run preview` from `viewer/`
and open the printed URL. This is a local check; a deployed static site does
not require a running Vite process.

The build includes the H₂ example. Visitors use **Open graph JSON** to read
their own files locally; a graph previously opened during development is not
embedded in the build. To publish a specific graph as the initial view, use
**Save as HTML** as described above. `viewer-export.json` contains the bundled
viewer code and styles used by this button; include it when hosting `dist/`.

## How to investigate

### Inspect a mathematical model

A graph with one explicit built-model selection opens its **Model view**
automatically, including in standalone HTML. Otherwise choose **Model view**,
then select a model and revision. The initial overview shows its component uses,
relations added by the parent, and quantities connecting those parts. The
containment tree and the shared-quantity diagram are separate: membership in a
model is different from mathematical coupling. Connections are undirected
incidence, not a calculation order or a predicted direction of response.

When the owning contract has a Model description, **About the whole model** shows
that authored text above the diagram. Authors can lead with a question, scoped
answer and short explanation, then link directly to Claims, conditions, equations
and evidence. Each heading, paragraph and table can be translated independently,
with navigation retained in the translation. Links resolve within that source
snapshot; the viewer does not infer an answer from the connections or change
scientific support. See the [analysis specification](../docs/en/analysis_records.md).

A Model description can instead provide a continuous reading with headings,
explanatory paragraphs and references to existing Equation records:

````markdown
## Source equilibrium

The source minimizes the selected Gibbs energy subject to elemental balance.

```equation
#equation/source-equilibrium@1
```
````

The `equation` fence requires one exact ID and revision from the same source
snapshot. It displays that record's formula, an expandable symbol/meaning/unit
table, and a link to the full record. Missing or ambiguous references remain
explicit; no external source is fetched and no formula is copied into the prose.
These references also work in embedded Evidence readings. Formula numbering
follows the authored reading order, including repeated references; it does not
assign new Equation identities or infer a solve order.

When a Model description contains equation fences, **Reading** opens by default
with all sections and formulas in one document and a heading-based contents
list. **Read record** opens details beside the current reading position; on
small screens the details appear in a bottom panel. **Structure** returns to
the existing component and quantity views. Descriptions without these fences
keep the existing overview. Paragraph translation, record navigation, and
offline standalone HTML remain available.

In Japanese Reading, **Translate the whole reading with OpenAI** previews one
request containing the headings/body, referenced equation descriptions, and
symbol meanings (including collapsed symbol tables). Identical descriptions
are sent once, with one optional model context. After sending, the translated
text appears in its original locations and the contents list uses the translated
headings. **Show original** / **Show saved translation** reuse the in-memory
result without another API call. Individual translation remains available in
the original view. Switching between **Reading** and **Structure** retains the
translation, original/translation choice and usage receipt; loading a graph
again clears them.

Choose **Save as HTML** after a whole-reading translation to keep the body,
equation descriptions and symbol meanings in the standalone file. It opens
offline with the saved display choice; original/translation switching and
re-saving need no API request. Saved translations remain labeled as AI output
and are stored separately from the unchanged scientific graph. Graph JSON
exports contain only the original records. Individual paragraph translations,
usage receipts and Gateway credentials are not included in HTML.

Equations, code and link destinations are protected; symbol notation and units
are not translated. Protected link destinations keep valid Markdown brackets
in the sent text. A response-wide Markdown fence or code wrappers around exact
known tokens are removed before validation; missing or altered token identities
are never guessed. Each token must still belong to its original text segment.
Missing, reordered or incomplete translation segments reject
the whole result and retain the original text, while usage remains visible.
Rejected responses can be inspected as escaped text without another API request.
Long readings need sufficient output allowance. The standard `mceg-viewer`
command allows 16,384 output tokens; with `mceg-ai-gateway`, add
`--max-output-tokens 16384` to override its 2,048-token default.
This is the shared Gateway output cap, reflected in all request cost estimates
and reservations. No automatic retry or splitting into extra requests occurs.

Select a component to inspect its relations, or a quantity to read its role and
definition. Component cards show their recorded description and adopted equation
descriptions directly, with scope available in the same card. The card title
opens its relations. The breadcrumb returns to the overview. Lists of all quantities,
model metadata and the full quantity–relation graph are available on demand;
private quantities are omitted only from the initial overview. The full graph
preserves every incidence, highlights the selected record's connections and
scrolls without shrinking labels or imposing an eight-neighbor limit.

Use **Quantity order** in the diagram or **All quantities** to group by the
assembled model's declared roles, starting with inputs, unknowns, parameters,
coordinates or derived quantities. Each option shows its quantity count. The
list adds role headings and has its own ordering control. The diagram defaults
to the existing connection layout; sorting leaves the displayed quantities and
connections intact. The full incidence view also supports role ordering.
**Default order** restores the original sequence, and saved HTML starts with
the default ordering. No role or scientific record is changed by sorting.

For a composed model, include the checked build map when exporting:

```bash
mceg graph contract.yaml --build-map build-map.json > graph.json
```

The tree then groups relation instances by their recorded component uses and
shows local-to-parent quantity mappings. Inspect a component's adopted definition
and scope, or select a relation/quantity to read its definition in the existing
record panel. Following definitions, evidence and
assessments keeps the chosen model visible. Root quantity roles are the roles
in the assembled model; component roles are not substituted for them.

An export without build provenance still supports Model view. It displays the
declared flat model and explicitly reports the absent composition hierarchy.
Neither view infers unrecorded model coverage or transfers scientific support.
The Python exporter checks a supplied build map; the browser inspects the
exported snapshot and does not re-run the build. Model view controls and quantity
roles follow the interface language; authored labels and text retain their source
language.

Formulas render locally with KaTeX and accessible MathML. Fonts are embedded in
saved HTML, so mathematical displays also work offline. Invalid TeX remains
readable as source. The Python exporter derives displays for SymPy equations
without changing their source records or pinned identities.

### Read analysis from a model input

**Inputs with analysis** lists inputs whose quantity definitions have explicit
`Claim.quantities` references. Selecting one opens its related claims and their
own assessments, conditions, evaluated implementations, equations and evidence.
The links are resolved within the source snapshot; shared upstream citations do
not pull unrelated claims into the panel. No support status is inferred from a
quantity connection or an explanation.

Optional `Evidence.content` carries an authored Markdown reading snapshot.
The Viewer displays tables, links and fenced `math` or `latex` expressions;
other code blocks retain their source text. Raw HTML is disabled and image
references become explicit links rather than automatic network requests.
Links such as `#evidence/report`, `#quantity/temperature@1` and
`#equation/equilibrium@1` navigate to uniquely identified records in the same
contract snapshot. Missing or ambiguous references stay visibly unresolved.
Saved HTML includes these readings with their graph records, so their text and
internal navigation remain available offline. External source files and figures
are still links.

### Read an explanation in Japanese

With Japanese controls selected, click the small **日本語訳** button on a component
or added-relation card, or in a record's details. It uses the browser's optional
[Translator API](https://developer.chrome.com/docs/ai/translator-api) after a
click. Supported browsers may download language models on first use; translation
then runs on the device. Availability depends on the browser and environment.
Card explanations are translated in place, including a component's recorded scope;
**原文** restores the original text. Card sizes and connections adjust to the text.

To use the LLM instead, choose the adjacent **OpenAIで翻訳** control in the
Gateway's Viewer. This opens a preview and connects the shared Gateway session;
it does not yet call OpenAI. Review the original text, the exact protected text
to be sent, the configured model, estimated cost, and budget usage, then click
**この文章をOpenAIへ送信**. When a model or record is available, the preview also
offers a checked option to include its MCEG descriptions, scope, components and
direct definitions for terminology. Inspect those exact reference records or
uncheck the option to send only the text. This small projection excludes the full
graph and conversation. Context is used to disambiguate the translation, not to
add scientific claims to the original prose. Its bytes count toward the cost
estimate and Gateway budget; oversized context is rejected without truncation.
The header's language control still changes only
interface labels. Browser translation and OpenAI translation remain explicit
choices; neither automatically falls back to the other.

LLM translation shares the analysis panel's authentication, limits and usage
ledger. Fenced mathematics/code, inline code, and link destinations use the
existing checked placeholders. A truncated response, changed placeholder, or
active HTML markup leaves the original text displayed and reports the failure
and available usage. Valid translations use the existing safe renderer and can
be toggled back to the original. There is no automatic continuation or retry.
The translation and session exist only in browser memory, not in saved HTML.
As with analysis, `store=False` does not eliminate all provider data retention.

If local translation is unavailable or fails, **Google翻訳で開く** opens the
selected explanation in Google Translate. Clicking
it sends that text to Google; longer explanations use a 4,500-character excerpt.
**原文をコピー** provides the whole explanation for another translation tool.
Neither option sends the complete graph, equations, bindings or provenance.
Record translation extracts authored titles, descriptions and scope text. Embedded
readings provide a separate button for each heading, paragraph, table, list or
quotation, rather than submitting a complete report at once. Conditions and
assessment reasons can also be translated individually. Each item retains its
own original/translation toggle and failure state. Fenced code and mathematics
stay in their original form; inline code and link destinations are preserved
through checked placeholders. If a translator
changes a protected placeholder, the original reading remains available and the
translation reports failure. Translated readings use the same safe renderer.
Machine translations are labelled as reading aids and do not replace records,
change graph labels or enter saved HTML. No translation request runs automatically.

### Inspect evidence and investigation records

Imports with one explicit built-model selection open that model's tree. Other
imports open **Package overview**, listing contracts and counts of records and
open/completed FollowUps. Multiple built models require an explicit selection.
Choose a contract card or use search and the record filters; **Package overview**
returns to the collection, and **Back** restores the prior record/source view.
Contract cards are paged six at a time. Their counts describe the whole source
snapshot, while search/filtering determines which cards match.

Choosing a catalog source such as `index.json` also shows a collection view.
Catalogs have selections rather than record nodes: the viewer follows their
explicit `catalog_record` selections to the referenced contract snapshots and
lists the corresponding records. Catalog entries remain individually inspectable
even when multiple entries select the same contract. Index version, provider,
distribution and hash remain accessible.

After selecting a record, read **About this contract** above the graph. It shows
the selected record's owning Model name and authored description, including
comparison tables and evidence links when the author supplies them. Open
**Judgments & next steps** for one excerpt each for recorded support, contradiction, unknown
judgments/domains and pending FollowUps. Expand each group for the remaining
records; click an excerpt to inspect its authored record and evidence.
Completed FollowUps, assumptions/domains/limitations
and catalog summaries are available in separate disclosures.

This overview uses only the selected source snapshot, including when browsing a
multi-contract catalog. Choosing a contract/source also opens its Model; following
a link to another contract updates the overview. Excerpts are authored text, not
generated conclusions. Historical assessments are kept individually, completed
FollowUps are excluded from next steps, and an empty group does not imply that
the science is settled. Catalog summaries remain separate for each explicit
catalog selection. As elsewhere, changing UI language does not translate records.

### Resume work on one Claim

Select a Claim with assessments or open work to see **Judgments & next steps**
below its statement and scope. The view follows the selected revision within
one source snapshot. It shows assessment reasons by subject and context,
Decisions citing those assessments and open FollowUps targeting the Claim,
its assessments or directly linked evidence. A recorded resolution removes a
FollowUp from this list.

The first two judgments and at least one of each outcome stay visible. Expand
the remaining records or click an excerpt to read the full entry. Multiple
Decisions are grouped together so their order implies no priority. **Related
analysis** opens the supporting material. The view uses recorded links and
requires no personal bookmarks or comprehension ratings.

### Author a useful investigation brief

The existing `model.description` is the entry point for a human reader. A generic
workflow sentence (for example, “separate numerical and physical validation”)
does not explain the particular investigation. Record, in this order:

1. The question and the exact alternatives: species/isomer, dataset/revision,
   energy anchor, thermal functions and reported versus verified source identity.
2. The discrepancy: quantity, numerator/denominator, units, conditions and sample
   coverage. Keep equilibrium-constant and abundance differences separate; name
   whether the solver is shared. Do not turn database agreement into accuracy.
3. The source documents and saved comparison records, with links to Evidence.
4. What is unresolved, including hypotheses that have not been established.

Descriptions can be ordinary text or Markdown with tables. For example:

```yaml
model:
  # Other required Model fields omitted here.
  description: |
    Why do these two inputs disagree under the recorded conditions?

    | Input | Source and scope |
    | --- | --- |
    | Dataset A, pinned revision | Producer-reported source; input not reconstructed |
    | Dataset B, pinned revision | Inspected reference; not assumed physical truth |

    See the [source audit](#evidence/source_audit) for inspected source versions
    and the remaining uncertainty.
```

`#evidence/ID` is a Viewer navigation convention pointing to the Evidence's local
ID in the same source snapshot (URL-encode the ID if needed). It does not add a
scientific support/provenance edge. Keep formal references in the existing
Evidence/Assessment records. Unresolved links are marked visibly. HTTP(S) links
open only when clicked; embedded images and HTML are not loaded or executed.
Rendering uses [react-markdown](https://github.com/remarkjs/react-markdown) with
GFM tables, no raw HTML, and explicit link handling.

The viewer cannot recover a comparison brief from missing records or external
artifact contents. It displays the authored text without synthesizing one from
IDs or status counts. This requires no MCEG schema extension or Viewer dependency
in the provider. After editing a provider contract, regenerate its packaged
catalog and export a fresh graph so the description and source hashes agree.

1. Search for a species (for example `HCN`), record ID, or phrase. Optionally
   filter by contract/source. Search includes record bodies and references.
2. Inspect **Recorded judgments** and **Unknown judgments** to read the stated
   outcome, reasons, and connected target revision, Subject and Context.
3. Open **Open follow-ups** to see next actions, required material and completion
   criteria. **Completed work** shows FollowUps with an explicit Resolution edge
   and Resolution records themselves.
4. Click neighboring nodes or the detail panel's connection buttons to trace
   evidence, comparisons, and upstream sources. **Back** returns to the previous
   record. Nodes and edges also open with Enter or Space when keyboard focused.
5. Expand **Source snapshot** for the provider, path, SHA-256 and RFC 6901 JSON
   Pointer. Expand **Full record JSON** to inspect every field, including fields
   not given a dedicated presentation. **Explicit selections** preserves catalog
   and case choices separately.

### Find literature for pending and completed work

The detail panel's **Papers & materials** button jumps to
source locators, citation lookup and Google/Google Scholar searches. FollowUp
sources are visible without opening raw JSON. Evidence and Resolution records
provide the same entry point, including recorded artifact locators.

For pending FollowUps the viewer follows the exact target, incoming assessments
of that target revision, their cited evidence and upstream `derived_from` links.
For completed FollowUps and Resolutions it follows the explicit completion
evidence and upstream sources; it does not expand the resolved target's other
assessments. It does not expand model containment, shared Subjects/Contexts, or
sideways from shared evidence into other investigations. A trace back to the
selected record is available for every linked material. Related materials are
paged three at a time.

Each record retains its own inspection status, page/equation location, scope,
retrieval notes and source URLs. An old failed retrieval and a later supplied
paper remain distinct records. A recorded PDF URL is not a guarantee that it is
currently accessible; a supplied-file SHA-256 URN is not a public download link.
For supplements, inspect the record's description/location to distinguish the
supplement from the main article. A shared DOI alone does not equate these files.

Every DOI shows **Inspection recorded in MCEG**, with download guidance:

- **Not inspected**: obtain the specified article or supplement if needed and
  not already available, then inspect the recorded scope.
- **Partially inspected**: inspect the remaining scope; obtain missing material.
- **Inspected (recorded scope)**: no new download is required for that recorded
  inspection. Obtain it to verify the document yourself or extend the inquiry.
- **Inspection not recorded**: check whether the material has been read before
  deciding what to obtain. A citation or inspected implementation is not itself
  a literature inspection.

These states come from literature Evidence `provenance.inspection`. DOI entries
also link to other literature records for the same DOI **within the same source
snapshot**. For a FollowUp citation this is labelled as related inspection, not
as the task's own status. If inspected or partially inspected scopes exist,
download guidance asks the reader to compare those scopes first. This discovery
does not imply a provenance edge, a shared scope, or completion of a task. Older
not-inspected records keep their original state, including when a later supplied
document has been inspected. The viewer cannot determine which PDFs are on the
reader's computer.

Open **Materials list** in the top navigation to browse these
states across the package or a selected contract/catalog. The list includes
literature Evidence and otherwise uncovered DOI citations. Filter by inspection
state or search DOI, description and scope; four records appear per page. Counts
refer to records, not unique papers or outstanding downloads. Main articles,
supplements, historical attempts and records without inspection metadata remain
separate. Open a record to inspect its graph; **Back** returns to the list with
its filters and search preserved.

### Save a linked materials PDF

In **Materials list**, choose the source, search and inspection filter, then
click **Save as PDF**. Select **Save as PDF** in the browser's print dialog
(tested with Chrome). The report contains **all matching records**, including
rows on other pages. Clear the filters to export the whole package. The report
uses the current interface language; authored text stays in its original language.

The A4 report includes a linked contents list, inspection states, scope, reading
locations, notes, download guidance, source paths, JSON Pointers and snapshot
hashes. DOI, PDF/web and Google/Scholar links remain clickable. Related reviews
of the same DOI outside the selected filters appear in a separate appendix, so
a historical failed retrieval does not hide a later inspected document. Internal
links jump between those records within the PDF. Counts describe selected
records; appendix records are listed separately. If an appendix record cites
another DOI, its review context is included as well, within the same contract
snapshot.

Citation metadata already retrieved in this browser session is included. PDF
export does not fetch metadata, download papers or upload graph data. Local paths
and SHA-256 URNs stay plain text; referenced documents are not embedded in the
PDF. Saving or cancelling printing preserves the list's filters and page.

Graph snapshots often contain DOIs without full titles/authors. **Look up
citation** fetches title, authors, publication year and journal information from
the [Crossref REST API](https://www.crossref.org/documentation/retrieve-metadata/rest-api/)
only after a click, sending just that DOI. Results are checked against the
requested DOI and kept in browser memory; they are labelled external metadata,
not source inspection or a new scientific assessment. DOI and Google/Scholar
links remain usable if Crossref has no record or the lookup fails. Search links
send the displayed DOI/citation to the selected search engine when clicked.
Nothing is fetched automatically and no provider files or project text are sent
by citation lookup. Bibliographic data is not written back into the graph.

If required literature is not recorded, the viewer indicates that the provider
must add it; it does not infer a missing source.

Record lists, connections and graph neighbors are paged in groups of eight.
The graph shows one selected record and up to eight immediate neighbors; the
neighbor pager exposes the rest. Search and source filters affect the list,
not the selected record's graph: following a link can cross those filters.
The graph is a local relationship view, not an automatically inferred
investigation scope. Two records citing the same source need not answer the
same question.

## Interpretation boundaries

- Recorded support, numerical execution results, membership classifications and
  source inspection states retain separate labels. No overall validity score is
  calculated. An absent judgment is not automatically called `unknown`.
- **Contradicted judgments** selects only support Assessments explicitly recorded
  as `status: contradicted`. A failed execution result does not imply this judgment.
- **Unknown judgments** selects explicit top-level `status: unknown` or
  `classification: unknown`. Other gaps, including unknown Model domains, remain
  visible in the original fields and searchable text; this is not an exhaustive
  scientific gap detector.
- Completing a FollowUp does not promote a Claim or an Assessment to supported.
  Counts describe records, not independent findings. The sidebar's completed
  record count includes resolved FollowUps and Resolution records. Package and
  contract cards count completed FollowUps once and label that distinction.
- Historical and differently scoped Assessments remain separate. The viewer
  does not select the latest revision or combine catalog/case selections.
- Hashes identify saved source bytes; the viewer does not reopen local files,
  reverify hashes, fetch papers, or rerun scientific calculations. Export a new
  snapshot after changing a provider's records.
- Node and edge IDs are opaque snapshot identities. Unfamiliar types remain
  available with their original names and JSON. Relationships preserve their
  direction, data and origins, including parallel edges.

## Architecture and UI choice

`viewer/` is a standalone npm project with its own source, lockfile, example,
tests and build output. It can be copied into a separate repository. Its only
MCEG runtime contract is `mceg_graph_v1`; it has no Python dependency, no imports
from `../src`, no backend, and no root npm workspace requirement. The Python
package does not depend on or package the viewer.

React + Vite + React Flow provide a compact, static client. React Flow was chosen
for clickable records, pan/zoom, React detail panels and
[keyboard accessibility](https://reactflow.dev/learn/advanced-use/accessibility).
[Cytoscape.js](https://js.cytoscape.org/) is a useful alternative if future work
needs large-network analysis and graph algorithms. This first version prioritizes
reading a small neighborhood, so a deterministic two-column neighborhood layout
avoids introducing an additional layout engine. Model view starts with a separate
component overview and offers the complete quantity–relation layout on demand.
The Viewer leaves investigation planning to the project. A whole-contract
evidence-network overview, edits and live synchronization are deferred
pending feedback from users.

The lavender, mint, rose and cream palette distinguishes record types without
using color as the sole status indicator. On smaller screens the list, graph
and detail panel stack vertically. Long record bodies and raw JSON are revealed
on demand.

## Build and test

```bash
npm test
npm run build
npm run preview
```

`dist/` is a static site with relative asset paths; serve it over HTTP. All
dependencies and CSS are bundled locally; no external font or asset CDN is used.

Browser checks (first install a browser, or use an existing Chrome executable):

```bash
npx playwright install chromium
npm run test:browser
# Linux alternative using installed Chrome:
MCEG_VIEWER_CHROME=/usr/bin/google-chrome npm run test:browser
```

Tests cover Graph API compatibility, malformed imports, completion semantics,
bounded navigation, unsafe source locators, file loading, bilingual controls,
keyboard navigation and mobile overflow. Model checks cover cyclic incidence,
shared quantities, component origins, flat-model fallback, full model coverage
beyond eight neighbors and retaining model context during detail navigation.
Browser screenshots go to ignored
`test-results/`.

The bundled `public/example-graph.json` is generated from MCEG's existing
`examples/v02/h2_solubility.yaml`, not a fictional HCN investigation. To regenerate
it from an MCEG checkout (not required to build or use the viewer):

```bash
PYTHONPATH=src python -m mceg graph examples/v02/h2_solubility.yaml --provider mceg > viewer/public/example-graph.json
```

Run that command from the checkout root. The source path/hash in the snapshot
records its provenance. The viewer and bundled example use the repository's
MIT license (a copy is included in this directory for future extraction).
