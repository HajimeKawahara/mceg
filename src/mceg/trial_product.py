"""Export reviewed trial artifacts and verify their link to an Assessment."""

from hashlib import sha256

from pydantic import TypeAdapter

from .audit import ProductManifest, RecordedFile, _audit_product
from ._paths import LocalPath, _local
from .schema import Text
from .schema_v02 import Digest, Record
from .schema_v03 import Key
from .trial import Finish, Start, _records, validate_pair
from .trial_store import capture, directory, encode, file_location, object_path, publish, read_record


class ProductPin(Record):
    path: LocalPath
    sha256: Digest
    anchor: Key
    evidence: Text


def _write(root, name, data):
    if publish(root, name, data):
        return
    path = _local(root, name)
    if not path.is_file() or path.read_bytes() != data:
        raise ValueError(f"Conflicting file in export: {name}")


def export(trial_id, *, store, root, product, adopt, work=None):
    """Prepare one portable product. No Contract, selection or prior export is edited."""
    store = directory(store)
    start, data, end, terminal = _records(store, trial_id)
    if not end or not adopt or set(adopt.values()) - end.outputs.keys():
        raise ValueError("Select captured outputs of one closed trial")
    if len(set(adopt.values())) != len(adopt):
        raise ValueError("Select each output once")
    if any(key != key.strip() for key in adopt):
        raise ValueError("Output reference names must have no surrounding whitespace")
    product = TypeAdapter(Key).validate_python(product, strict=True)
    path = TypeAdapter(LocalPath).validate_python(f"mceg/products/{product}.json")
    base = f"mceg/trials/{trial_id}"
    references, requires, files = {}, [], dict(start.inputs)
    digest = sha256(data).hexdigest()
    for field, pins in (("inputs", start.inputs), ("external_inputs", start.external_inputs)):
        for source in sorted(pins):
            key = f"input_{len(requires) + 1}"
            if key in adopt:
                raise ValueError(f"Reserved input reference: {key}")
            requires.append(key)
            references[key] = dict(source=source, record=f"{base}/start.json",
                                   record_sha256=digest, map=f"/{field}")
    finish_digest = sha256(terminal).hexdigest()
    for key, source in adopt.items():
        references[key] = dict(source=source, record=f"{base}/finish.json",
                               record_sha256=finish_digest, map="/outputs")
        files[source] = end.outputs[source]
    manifest = ProductManifest(format="mceg-product-v1", id=product, scope=start.scope,
                               references=references, adopted=list(adopt),
                               regeneration=dict(command=start.command, requires=requires))
    root = directory(root, create=True)
    archive = directory(_local(root, "results/trial-store"), create=True)
    locations, copied = [], set()
    referenced = {**(start.referenced_inputs or {}), **(end.referenced_outputs or {})}
    for source, pin in files.items():
        source_root, source_path = file_location(store, source, pin, referenced, work)
        key = source_root, source_path, pin
        if key not in copied:
            capture(source_root, source_path, archive, expected=pin)
            copied.add(key)
        locations.append(dict(source=source, sha256=pin, stored_path=f"results/trial-store/{object_path(pin)}"))
    _write(root, f"{base}/start.json", data)
    _write(root, f"{base}/finish.json", terminal)
    _write(root, "locations.json", encode(dict(format="mceg-artifact-locations-v1", locations=locations)))
    data = encode(manifest.model_dump(exclude_none=True))
    _write(root, path, data)
    return dict(path=path, sha256=sha256(data).hexdigest(), adopted=list(adopt),
                external_inputs=start.external_inputs)


def _pinned(root, path, digest, model):
    record, _ = read_record(_local(root, path), model, expected=digest)
    return record


def _group(product, keys, fields):
    records, sources = set(), set()
    for key in keys:
        ref = product.references[key]
        if not isinstance(ref, RecordedFile) or ref.map not in fields or not ref.record_sha256:
            raise ValueError(f"Expected a pinned trial reference for {key}")
        records.add((ref.record, ref.record_sha256))
        sources.add((ref.map, ref.source))
    if len(records) != 1 or len(sources) != len(keys):
        raise ValueError("Use distinct files from one trial record per group")
    return records.pop(), sources


def check_product(pin, root, integrity, locations, *, only=None):
    """Validate the pair and dependency set before trusting a product's two groups."""
    product = _pinned(root, pin.path, pin.sha256, ProductManifest)
    if pin.anchor not in product.adopted:
        raise ValueError("Anchor is not an adopted reference")
    start_ref, inputs = _group(product, product.regeneration.requires, {"/inputs", "/external_inputs"})
    end_ref, outputs = _group(product, product.adopted, {"/outputs"})
    start = _pinned(root, *start_ref, Start)
    end = _pinned(root, *end_ref, Finish)
    validate_pair(start, start_ref[1], end)
    if (end.execution, end.capture, end.input_check) != ("completed", "complete", "matched"):
        raise ValueError("Adoption requires completed execution, complete capture and matched inputs")
    expected = {("/inputs", source) for source in start.inputs}
    expected.update(("/external_inputs", uri) for uri in start.external_inputs)
    if inputs != expected or product.regeneration.command != start.command:
        raise ValueError("Regeneration must include the trial command and all declared inputs")
    if any(source not in end.outputs for _, source in outputs):
        raise ValueError("Adopted output absent from the finish record")
    source = product.references[pin.anchor].source
    if not any(row["evidence"] == pin.evidence and row["source"] == source
               and row["expected_sha256"] == end.outputs[source] for row in integrity["artifact_hashes"]):
        raise ValueError("Anchor path and digest must match the selected Evidence")
    report = _audit_product(root / pin.path, product, root, locations, only=only)
    return dict(path=pin.path, trial_id=start.trial_id, source=source,
                groups=report["groups"], files=report["files"])
