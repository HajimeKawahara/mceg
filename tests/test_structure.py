"""Laws of dependency closure and its two existing record interpretations."""

from itertools import product
from pathlib import Path

from mceg.build import Composition, build_model
from mceg.dependencies import _closure, model_records, review_records, review_digest
from mceg.mathematical import model_graph
from mceg.validator import load_contract, read_document


def test_closure_laws_on_every_three_vertex_relation():
    vertices = range(3)
    subsets = [frozenset(i for i in vertices if mask & (1 << i)) for mask in range(8)]
    for rows in product(subsets, repeat=3):
        def close(roots):
            return frozenset(_closure(roots, rows.__getitem__))

        images = {s: close(s) for s in subsets}
        for s, reached in images.items():
            assert s <= reached
            assert images[reached] == reached
            assert _closure(s, lambda i: list(rows[i]) * 2) == reached
            for t in subsets:
                if s <= t:
                    assert reached <= images[t]
                assert images[s | t] == reached | images[t]
        for target in vertices:
            reverse = _closure([target], lambda j: (i for i in vertices if j in rows[i]))
            assert reverse == {i for i in vertices if target in images[frozenset([i])]}


def test_composition_preserves_child_definition_and_review_scope():
    root = Path(__file__).resolve().parents[1] / "mceg"
    base = load_contract(root / "contracts/mceg.mathematical_model.yaml")
    recipe = Composition.model_validate(read_document(root / "composition.yaml"))
    built, _ = build_model(base, recipe)
    model = ("declared_model_identity", "1")
    review = ("assessment", "mathematical_model_review")
    definitions = model_records(base, *model)
    basis = review_records(base, *review)
    assert model_records(built, *model) == definitions
    assert model_graph(built, *model) == model_graph(base, *model)
    assert review_records(built, *review) == basis
    assert all(row in basis for row in definitions)
    assert {row["kind"] for row in definitions} == {"quantity", "equation", "mathematical_model"}
    assert any(row["kind"] == "evidence" and row["id"] == "formulation" for row in basis)
    assert not any((ref.id, ref.revision) == (recipe.id, recipe.revision)
                   for claim in built.claims for ref in claim.mathematical_models)

    for evidence_id, changes_review in [("formulation", True), ("document_and_display", False)]:
        changed = built.model_copy(deep=True)
        next(e for e in changed.evidence if e.id == evidence_id).summary += " (edited)"
        assert model_records(changed, *model) == definitions
        assert (review_digest(changed, *review) != review_digest(built, *review)) == changes_review
