# Optional AI gateway

This independent package serves the trusted MCEG Viewer and forwards an
explicitly submitted model question or selected text for translation to OpenAI. It does not
depend on, import, or install MCEG Core. A normal exported HTML snapshot remains
usable without this package, an API key, or AI charges.

The gateway never modifies the graph or executes model code. AI explanations
are interpretations of supplied records, not mathematical or numerical
verification. It does not retrieve source files, browse papers, run tools, or
maintain provider-side conversation history.

## Build and install

Build from a trusted checkout of the repository. Node is needed to build the
viewer, not to use an already built gateway wheel.

```sh
cd viewer
npm ci
npm run build
cd ..
python ai-gateway/tools/package_viewer.py
python -m pip install ./ai-gateway
```

The copy step places the existing viewer build in the gateway's ignored
`src/mceg_ai_gateway/_viewer/` directory. The source of the viewer remains
`viewer/`; there is no second implementation. Generated bundles, wheels, usage
databases, and execution snapshots do not belong in version control.

To distribute the independent wheel after the copy step:

```sh
python -m pip install build
python -m build ai-gateway
```

Install the resulting wheel in a separate Python environment. The wheel carries
its trusted viewer assets, so recipients do not need Node or MCEG Core.

## Use

Set `OPENAI_API_KEY` in the gateway process environment using your usual secret
management method. Do not put the key in the HTML, a URL, a configuration file,
or a repository. The gateway does not accept keys from the browser.

```sh
mceg-ai-gateway
```

Open the one-use local pairing URL printed in the terminal. It contains a
temporary gateway pairing code, not the OpenAI key; keep that URL private. The
viewer consumes and removes its fragment, and **Enable AI** exchanges the code
for a token held only in browser memory. The code expires after ten minutes;
the authenticated session lasts one hour. Restart the gateway for a new pairing
URL after refreshing or closing the authenticated page.

Load a graph JSON file, choose a mathematical model, component, or related
equation, quantity, relation or Claim, then open
**AI Analysis**, review the context and cost estimate, and submit a question. The gateway receives only
the submitted question and context. The complete graph remains in the browser
until the user selects and submits a context that includes it. The model name,
scope, token usage, estimated cost, and budget totals are visible in the panel.
Question presets fill an editable question and select the whole current model;
they never send automatically. The scope selector can return to the selected
record. Selecting an equation in the authored reading keeps the model's
explanation and explicitly linked definitions as context, without expanding
unrelated component trees. Incompatible selections require an explicit choice
of another record or whole-model scope. The Responses request keeps MCEG records in a reference message and
the actual question in a separate final user message with an explicit language.
Only the reference records are treated as untrusted data rather than commands.

Japanese Reading also offers **Translate the whole reading with OpenAI**. It
sends the body, equation descriptions and symbol meanings in one previewed
translation request with one shared optional context. Original/translation
switching reuses the result in browser memory. For a long reading such as S2,
use `mceg-ai-gateway --max-output-tokens 16384`; the default 2048-token output
cap is intended for shorter answers. The output cap applies to all AI requests
and is included in their displayed estimates and budget reservations. Incomplete
translations are rejected without automatic retry. The API and ledger protocol
are unchanged.

For a newly exported standalone HTML, use **Save graph JSON** to transfer its
data to the trusted local viewer. Older exports can use their original graph
JSON. The gateway does not serve or execute imported HTML. A third-party HTML
file is not made trustworthy by serving it from localhost.

Without `OPENAI_API_KEY`, the gateway still serves the viewer and reports that
AI is disabled. Normal standalone HTML has no connection to the gateway and
does not attempt AI calls.

## Translate an explanation

With Japanese controls selected, each existing translation control also offers
**OpenAIで翻訳**. This opens a preview and connects to the same local gateway;
it does not send a billable request. Review the text, model, cost estimate, and
budget, then explicitly submit that text. A checked option can attach a small,
previewable MCEG context: the model, its components, and the text's own record
and direct definitions, projected to authored descriptions, scope and related
terminology fields. Uncheck it to send only the prose. The complete graph and
previous conversation are not sent. The prompt uses these records only to
disambiguate terminology and explicitly forbids adding their claims to the
translation. Context contributes to the same input estimate and reservation.

Translations share the analysis session, model, concurrency limit, and usage
ledger. Existing protected placeholders preserve code, mathematics, and link
destinations. An incomplete translation or a changed placeholder leaves the
original available and reports the usage rather than silently replacing text.
There is no automatic retry or fallback to another translation service.
Translated text and credentials are not included in saved HTML or Graph JSON.

## Limits and accounting

The defaults are:

| Setting | Default |
| --- | --- |
| Listener | `127.0.0.1:8765` |
| Model | `gpt-5.4-mini` |
| Maximum request body | 512 KiB |
| Maximum question length | 4,000 characters |
| Maximum translation length | 32,768 characters |
| Optional translation context | 32 KiB, at most 128 projected records |
| Maximum output | 2,048 tokens, including reasoning tokens |
| Provider deadline | 60 seconds |
| Concurrent provider calls | 1 per ledger |
| Automatic retries | 0, including SDK retries |
| Daily budget | USD 1 |
| Monthly budget | USD 5 |
| Calendar boundaries | UTC |

The 512 KiB request limit accommodates the existing S2 assembled-model context
with its authored explanations and bindings. It is a byte limit for request
size, not a tokenizer or a guarantee that every configured model accepts the
input. Oversized contexts are rejected; they are not silently truncated.

Analysis uses a compact reading projection that preserves authored records,
scoped reference IDs/parents/revisions, source hashes and all connections.
Repeated source identifiers become short keys; identical reference and label
fields inherit their recorded values. Nested quantities and relations may refer
to their exact standalone records. Edges use named columns, with source pointers
relative to an existing node where shorter. No evidence text or equation is
summarized or removed.

Generated node IDs become request-local aliases in model input; their full-ID
correspondence stays in the Gateway and restores answer citations before the
browser sees them. Generated edge IDs are omitted. Unfamiliar export fields
fall back to the original representation. The graph and Viewer record preview
remain unchanged, and citations still open the original selected records.

For large inputs, the Gateway calls OpenAI's
[input-token counting endpoint](https://developers.openai.com/api/docs/guides/token-counting)
with the exact messages and instructions before generating an answer. A counting
failure stops generation without retrying. Known preflight failures release only
that request's reservation. Generation uses `truncation="disabled"`. If reported
input usage is less than half the count, the Gateway hides the answer and keeps
the reservation because that response cannot establish the charge reliably.

A [firsthand report of GPT-5.4 mini input loss](https://community.openai.com/t/gpt-5-4-mini-responses-api-intermittently-returns-usage-input-tokens-0-and-ignores-instructions-tools-on-the-first-turn/1418987)
describes ignored large inputs and very low reported input usage. This is not an
officially confirmed cause. As a temporary mitigation, the Gateway rejects
`gpt-5.4-mini` inputs above 64,000 counted tokens before generation. This is a
local safeguard, not the model's advertised context limit. Other models do not
inherit that limit; the Gateway never switches models automatically.

The configured prices for `gpt-5.4-mini`, checked on 2026-11-29, are USD 0.75
per million input tokens, USD 0.075 per million cached input tokens, and USD
4.50 per million output tokens. Check the current
[official model pricing](https://developers.openai.com/api/docs/models/gpt-5.4-mini)
before changing the model or relying on an estimate. Override all three prices
when using a different model:

```sh
mceg-ai-gateway --model YOUR_MODEL \
  --input-price INPUT_USD_PER_MILLION \
  --cached-input-price CACHED_USD_PER_MILLION \
  --output-price OUTPUT_USD_PER_MILLION
```

For example, GPT-5.4 can be selected with its
[standard prices](https://developers.openai.com/api/docs/models/gpt-5.4), checked
on 2026-11-30. Stop the previous Gateway, then run:

```sh
python -m mceg_ai_gateway --model gpt-5.4 \
  --input-price 2.50 --cached-input-price 0.25 --output-price 15.00 \
  --daily-budget 1 --monthly-budget 5
```

This reuses the existing ledger and retains its outstanding reservations. It
does not send a question until the user submits one in the Viewer. The GPT-5.4
alias and dated snapshots are limited to 272,000 counted input tokens so that
the standard prices apply; this Gateway does not implement its long-context
surcharge. Changing models does not itself guarantee a correct answer.

`--daily-budget`, `--monthly-budget`, `--max-input-bytes`,
`--max-output-tokens`, `--port`, and `--ledger` are also configurable. The
provider endpoint is fixed to OpenAI; arbitrary API base URLs from environment
variables are not used.

Before sending a request, the gateway reserves an intentionally conservative
estimate: UTF-8 bytes of the serialized local request (including the citation
correspondence) and fixed instructions,
plus 2,048 tokens of framing headroom, charged at the uncached input rate, plus
the maximum output cost. This estimate is often much higher than actual input
tokens. The panel's estimate uses the complete browser request body before
compaction and can be substantially higher. A request is rejected when either budget cannot
cover completed usage, outstanding reservations, and the new reservation.

Completed calls are settled using reported token usage. Cached input is priced
separately; reasoning tokens are already included in output usage and are not
counted twice. A nonempty partial answer is shown as incomplete, with its
reported usage, and is never retried automatically.

If a request times out, is cancelled, loses its provider response, or survives a
process crash before usage is recorded, its charge may be unknown. The reservation
stays in the ledger, including across UTC calendar boundaries. Reusing its request
ID never sends it again.
This deliberately favors avoiding unexpected spending over reclaiming unused
budget. There is no automatic reconciliation or reset command in this MVP;
retain the ledger and check provider usage before any manual reconciliation.

The default ledger is
`$XDG_STATE_HOME/mceg-ai-gateway/usage.sqlite3`, or
`~/.local/state/mceg-ai-gateway/usage.sqlite3` when the variable is absent. One
gateway owns a ledger at a time. A second instance using it fails at startup.
The ledger stores request IDs, UTC timestamps, models, states, token counts,
reservations, and estimated costs. It does not store questions, answers, graph
content, or API keys. The AI panel is transient and excluded from HTML exports.

These are local estimated limits, not an OpenAI billing cap. Other applications
or ledgers using the same key, pricing changes, and differences between the
estimate and provider accounting are outside this gateway's control.

## Diagnose a failed request

The Viewer displays a fixed diagnostic code and, when OpenAI returned one, the
numeric HTTP status. It never displays raw provider messages, response bodies,
headers, or API keys. A fast failure alone does not identify its cause.

Version 0.1.2 requests uncompressed responses with `Accept-Encoding: identity`
for both questions and translations. This avoids response-decoding failures
caused by incompatible optional compression libraries in an existing Python
environment. For example, an older Brotli decoder can raise a local `TypeError`
instead of an OpenAI HTTP error; version 0.1.1 reports that as `provider_error`.
The fixed header also overrides case variants in `OPENAI_CUSTOM_HEADERS`.
An offline check with an uncompressed mock response does not test this path.

| Diagnostic | What to check before another request |
| --- | --- |
| `provider_authentication` (401) | API key validity, project/organization, and the restricted key's Responses write permission |
| `provider_permission` (403) | Permission to use Responses and the configured model, including project restrictions |
| `provider_quota` (429) | API credits and project/organization spending or usage limits |
| `provider_rate_limit` (429) | Request/token limits; a large graph can exceed a token limit even for one short question |
| `provider_context_length` (400) | The selected model's context limit; choose a smaller component |
| `provider_model` | Availability of the configured model to this API project |
| `provider_rejected` | Compatibility of the selected model and request settings |
| `provider_connection` / `provider_timeout` | Network, proxy, certificates, and provider availability |
| `provider_unavailable` | A provider-side service failure |
| `provider_invalid_response` | An incompatible response, missing usage, or a response that cannot be associated with this request |
| `provider_input_limit` | No generation was sent: the counted input exceeds the temporary mini limit or GPT-5.4's standard pricing tier |
| `provider_input_mismatch` | Reported generation input is far below the preflight count; the answer is hidden and the reservation retained |

See the [official error guide](https://developers.openai.com/api/docs/guides/error-codes).
Share only the displayed code and HTTP number when reporting a problem. The
original generic error from version 0.1.0 cannot reveal which upstream error
occurred; its body was deliberately not stored. Upgrading does not resubmit the
question or remove existing unknown reservations. The improved diagnostics also
retain reservations when usage is unknown, and do not automatically retry.

## Security boundary

The service binds only to IPv4 loopback. It validates the exact `Host` and POST
`Origin`, rejects `Origin: null`, requires a session token for AI/status calls,
and enables no CORS access. Only a fixed trusted asset bundle is served; local
paths, directories, source URLs, and arbitrary HTML cannot be requested through
the gateway. The browser cannot choose the provider, endpoint, system prompt,
prices, or token limits.

The hosted viewer disallows foreign scripts and framing. Crossref remains an
explicitly allowed destination for the existing user-initiated literature
lookup. AI output cannot initiate that lookup. Markdown raw HTML is skipped,
remote images are not loaded, and KaTeX uses `trust: false` with bounded macro
expansion. Citation links resolve only against IDs in the submitted context.

OpenAI generation requests use `store=False`, no tools, no conversation ID, and no previous
response ID. `store=False` does not itself provide zero data retention; consult
[OpenAI data controls](https://platform.openai.com/docs/guides/your-data) for
provider retention behavior. Sending is always an explicit user action.

Each request includes a fresh random ID in API metadata. The response must echo
that ID and the fixed instructions before its answer is displayed or its usage
settles the reservation. A mismatch retains the reservation without retrying;
the returned usage might belong to a different request. This check associates
the response with the request; it does not verify the model's interpretation or
prove that every supplied record was processed.

Gateway access logs are disabled and provider exception bodies are not returned
to the browser. Session tokens and the OpenAI key are never included in status
responses or exported snapshots. The boundary protects against unrelated web
pages and untrusted graph content; it does not protect against a compromised
local user account or a modified gateway/viewer installation.
The configured API key takes precedence over an ambient `Authorization` entry
in `OPENAI_CUSTOM_HEADERS`; header case variants cannot replace it.

## Development checks

```sh
python -m pip install './ai-gateway[test]'
python -m pytest ai-gateway/tests
```

Tests inject a fake provider. They cover Host/Origin/authentication, session
expiry, static-path restrictions, request bounds, duplicate and concurrent
requests, budget boundaries, pricing, timeout/cancellation recovery, persistent
unknown reservations, partial responses, and absence of content in the usage
ledger. Transport tests also exercise the real OpenAI SDK through an in-memory
HTTP mock, including authentication, quota, malformed responses, and translation.
Wire tests verify that reference records and the final user task remain separate
and that the selected translation context is included in accounting. They also
reject missing or mismatched response metadata, changed instructions, and a
previous response replayed for a later request without releasing its reservation.
Compression regression tests reproduce an incompatible optional Brotli decoder
and verify that both endpoints request uncompressed responses without retries.
No API key or billable API calls are required. Viewer tests separately
cover context selection, safe answer rendering, and offline HTML exports.
