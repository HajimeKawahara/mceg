"""Copy a trial's archived local files into a new work directory."""

from hashlib import sha256
from pathlib import Path
import shutil

from ._paths import _local
from .trial import _records
from .trial_store import _stream, digest_file, directory, file_location


def restore(trial_id, *, store, root, outputs=False, records=None, work=None):
    """Restore verified files, reading any references from the supplied work directory."""
    store = directory(store)
    records = directory(records) if records is not None else store
    start, data, end, terminal = _records(records, trial_id)
    if outputs and (end is None or end.capture != "complete"):
        raise ValueError("Restoring outputs requires a closed trial with complete capture")
    pins = end.outputs if outputs else start.inputs
    references = end.referenced_outputs if outputs else start.referenced_inputs

    root = Path(root).absolute()
    directory(root.parent)
    destination = root.resolve()
    if any(destination.is_relative_to(folder.resolve()) for folder in (store, records)):
        raise ValueError("Restore outside the trial store and records directory")
    # Exclusive creation precedes cleanup so an existing destination is never removed.
    root.mkdir(mode=0o700)
    try:
        for name, pin in pins.items():
            base, path = file_location(store, name, pin, references, work)
            source = _local(base, path)
            target = _local(root, name)
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as stream:
                digest = _stream(source, stream)
            if digest != pin or digest_file(root, name) != pin:
                raise ValueError(f"Digest mismatch restoring {name}")
    except BaseException:
        shutil.rmtree(root)
        raise

    return dict(trial_id=trial_id, root=str(root), group="outputs" if outputs else "inputs",
                files=pins, command=start.command, external_inputs=start.external_inputs,
                start_sha256=sha256(data).hexdigest(),
                finish_sha256=sha256(terminal).hexdigest() if end else None,
                execution=end.execution if end else None, input_check=end.input_check if end else None)
