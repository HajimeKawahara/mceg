"""Comparison receipts validate stored identities and only relax explicit rerun checks."""

from hashlib import sha256
from io import BytesIO
import json
import shutil

import pytest

from mceg import trial
from mceg.__main__ import main
from mceg.trial_compare import compare, Rules
from mceg.trial_store import object_path


def outputs(root, files, *, complete=True):
    work, store = root / "work", root / "archive"
    work.mkdir()
    (work / "input").write_bytes(b"input")
    expected = list(files) if complete else [*files, "missing"]
    plan = dict(study="study", scope="Test", command="unused", settings={},
                inputs=["input"], expected_outputs=expected)
    ticket = trial.begin(plan, work=work, store=store)
    for name, content in files.items():
        (work / name).parent.mkdir(exist_ok=True, parents=True)
        (work / name).write_bytes(content)
    result = trial.finish(ticket, dict(execution="completed", summary="Test"), work=work, store=store)
    return result.trial_id, work, store


def test_cli_keeps_exact_default_and_records_the_comparison_basis(tmp_path, capsys):
    name = "result/summary.json"
    original = b'{"kind":"test","values":[100,0],"flag":true}'
    key, work, store = outputs(tmp_path, {name: original, "log": b"exact"})
    folder = store / "trials" / key
    before = (folder / "finish.json").read_bytes()
    new = b'{"flag":true,"kind":"test","values":[101.01,0.01]}'
    (work / name).write_bytes(new)
    cmd = ["trial", "compare", key, "--store", str(store), "--work", str(work)]
    assert main(cmd) == 1
    assert "FAIL  exact" in capsys.readouterr().out
    rules = tmp_path / "rules.yaml"
    rules.write_text("files:\n  result/summary.json: {kind: numeric, rtol: 0.01, atol: 0.01}\n")
    cmd.extend(["--rules", str(rules), "--json"])
    assert main(cmd) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["format"] == "mceg-trial-comparison-v1" and report["trial_id"] == key
    assert report["start_sha256"] == sha256((folder / "start.json").read_bytes()).hexdigest()
    assert report["finish_sha256"] == sha256(before).hexdigest()
    log, row = report["files"]
    assert log["rule"] == {"kind": "exact"} and log["status"] == "PASS"
    assert row["expected_sha256"] == sha256(original).hexdigest()
    assert row["actual_sha256"] == sha256(new).hexdigest()
    assert row["rule"] == dict(kind="numeric", atol=0.01, rtol=0.01)
    assert row["metrics"] == dict(numbers=2, max_abs_error=1.01, outside_tolerance=0)
    (work / name).write_bytes(new.replace(b"101.01", b"101.011"))
    assert main(cmd) == 1
    assert json.loads(capsys.readouterr().out)["files"][1]["metrics"]["outside_tolerance"] == 1
    assert (folder / "finish.json").read_bytes() == before
    assert trial.verify(key, store=store)["status"] == "PASS"


def test_table_labels_shape_and_nonnumeric_values_remain_exact(tmp_path):
    key, work, store = outputs(tmp_path, {"table.csv": b'name,x\n"a,b",1.0\n', "data.tsv": b"a\t0\n"})
    rules = dict(files={name: dict(kind="numeric", atol=0.1) for name in ["table.csv", "data.tsv"]})
    (work / "table.csv").write_bytes(b'name,x\r\n"a,b",1.09\r\n')
    assert compare(key, store=store, work=work, rules=rules)["status"] == "PASS"
    for changed in [b'name,x\n"b,a",1.0\n', b'name,x\n"a,b",1.0,3\n', b'name,x\n"a,b",NaN\n',
                    b'name,x\n"a,b",inf\n', b'name,x\n"a,b",1.0\nx,0\n', b'bad,"quoting']:
        (work / "table.csv").write_bytes(changed)
        row = compare(key, store=store, work=work, rules=rules)["files"][1]
        assert row["status"] == "FAIL" and row["error"]


@pytest.mark.parametrize("new", [b'{"x":true}', b'{"y":1}', b'{"x":"1"}', b'{"x":NaN}',
                                 b'{"x":1,"x":1}', b'{"x":[]}', b'{"x":1.00000000000000000001}'])
def test_strict_json_types_keys_and_precision(tmp_path, new):
    key, work, store = outputs(tmp_path, {"a.json": b'{"x":1}'})
    (work / "a.json").write_bytes(new)
    report = compare(key, work=work, store=store, rules={"files": {"a.json": {"kind": "numeric"}}})
    assert report["status"] == "FAIL"


@pytest.mark.parametrize("rule", [dict(kind="numeric", atol=-1), dict(kind="numeric", rtol=float("inf")),
                                  dict(kind="numeric", atol=float("nan")), dict(kind="numeric", tol=1),
                                  dict(kind="image", max_channel_delta=256), dict(kind="other")])
def test_invalid_rules_are_rejected(rule):
    with pytest.raises(ValueError):
        Rules.model_validate({"files": {"a": rule}})


def test_tiny_decimal_difference_cannot_underflow_into_a_pass(tmp_path):
    key, work, store = outputs(tmp_path, {"a.json": b"0"})
    (work / "a.json").write_bytes(b"1e-1001000")
    report = compare(key, work=work, store=store, rules={"files": {"a.json": {"kind": "numeric"}}})
    assert report["status"] == "FAIL"
    assert "reporting range" in report["files"][0]["error"]


def test_reject_incomplete_capture_bad_paths_and_changed_reference(tmp_path):
    key, work, store = outputs(tmp_path, {"data": b"same", "b": b"text"})
    with pytest.raises(ValueError, match="do not match"):
        compare(key, store=store, work=work, rules={"files": {"typo": {"kind": "numeric"}}})
    (work / "b").unlink()
    assert compare(key, store=store, work=work)["status"] == "FAIL"
    (work / "b").symlink_to(work / "data")
    pin = sha256(b"same").hexdigest()
    (store / object_path(pin)).write_bytes(b"corrupt")
    records = tmp_path / "records"
    records.mkdir()
    (store / "trials").rename(records / "trials")
    report = compare(key, store=store, work=work, records=records)
    assert report["status"] == "FAIL"
    assert "Symlinks" in report["files"][0]["error"]
    assert "Archived object" in report["files"][1]["error"]
    (records / "trials" / key / "finish.json").unlink()
    with pytest.raises(ValueError, match="closed trial"):
        compare(key, store=store, work=work, records=records)
    sub = tmp_path / "partial"
    sub.mkdir()
    key, work, store = outputs(sub, {"data": b"some"}, complete=False)
    with pytest.raises(ValueError, match="complete capture"):
        compare(key, store=store, work=work)


def test_numpy_keys_dtypes_shapes_and_finite_values(tmp_path):
    np = pytest.importorskip("numpy")
    a, b = BytesIO(), BytesIO()
    np.savez(a, x=np.array([2.0, 0.0]), flag=np.array([True]))
    np.save(b, np.array([1, 2], dtype=np.int64))
    key, work, store = outputs(tmp_path, {"a.npz": a.getvalue(), "b.npy": b.getvalue()})
    rules = dict(files={name: dict(kind="numeric", atol=0.01) for name in ("a.npz", "b.npy")})

    def run():
        return compare(key, store=store, work=work, rules=rules)

    np.savez_compressed(work / "a.npz", flag=np.array([True]), x=[2.009, 0.0])
    assert run()["status"] == "PASS"
    np.save(work / "b.npy", [1, 3])
    assert run()["files"][1]["status"] == "FAIL"
    for changed in [[2.1, 0], [2.0], [2.0, np.nan], [2.0, np.inf], [[2.0, 0.0]],
                    np.array([2.0, 0.0], dtype=np.float32), np.array(["a"], dtype=object)]:
        np.savez(work / "a.npz", flag=[True], x=changed)
        assert run()["files"][0]["status"] == "FAIL"
    np.savez(work / "a.npz", y=[2.0, 0.0], flag=[True])
    assert "names" in run()["files"][0]["error"]
    (work / "a.npz").write_bytes(b"unreadable")
    assert run()["files"][0]["status"] == "FAIL"


def test_image_metadata_ignored_but_dimensions_and_alpha_checked(tmp_path):
    image = pytest.importorskip("PIL.Image")
    png = pytest.importorskip("PIL.PngImagePlugin")

    def data(alpha=255, size=(2, 1), note="baseline"):
        result = BytesIO()
        info = png.PngInfo()
        info.add_text("Note", note)
        image.new("RGBA", size, (10, 20, 30, alpha)).save(result, "PNG", pnginfo=info)
        return result.getvalue()

    key, work, store = outputs(tmp_path, {"plot.png": data()})
    rules = dict(files={"plot.png": dict(kind="image", max_channel_delta=1)})
    for new, status in [(data(note="updated"), "PASS"), (data(254), "PASS"),
                        (data(253), "FAIL"), (data(size=(1, 2)), "FAIL")]:
        (work / "plot.png").write_bytes(new)
        report = compare(key, store=store, work=work, rules=rules)
        assert report["status"] == status
        assert report["files"][0]["expected_sha256"] != report["files"][0]["actual_sha256"]


@pytest.mark.skipif(not shutil.which("pdftoppm"), reason="PDF comparison uses pdftoppm")
def test_render_all_pdf_pages(tmp_path):
    image = pytest.importorskip("PIL.Image")

    def pdf(*colors, title="example"):
        stream = BytesIO()
        pages = [image.new("RGB", (10, 12), color) for color in colors]
        pages[0].save(stream, format="PDF", title=title, save_all=True, append_images=pages[1:])
        return stream.getvalue()

    key, work, store = outputs(tmp_path, {"note.pdf": pdf("blue", "red")})
    rules = dict(files={"note.pdf": dict(kind="image")})
    for changed, status in [(pdf("blue", "red", title="new"), "PASS"),
                            (pdf("blue", "white"), "FAIL"), (pdf("blue"), "FAIL")]:
        (work / "note.pdf").write_bytes(changed)
        row = compare(key, store=store, work=work, rules=rules)["files"][0]
        assert row["status"] == status
        if status == "PASS":
            assert row["expected_sha256"] != row["actual_sha256"]
            assert row["metrics"]["dpi"] == 144 and len(row["metrics"]["pages"]) == 2
        elif "metrics" in row:
            assert row["metrics"]["pages"][1]["max_channel_delta"] > 0
        else:
            assert "page counts" in row["error"]
