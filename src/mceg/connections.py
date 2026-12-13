"""Compose explicitly selected scalar definitions using the model's quantity aliases."""

from __future__ import annotations

from pydantic import Field, model_validator

from .schema_v02 import Record
from .schema_v03 import Key
from .symbolic import SympySource, _sympy, to_sympy


class Connection(Record):
    """An independent expected equality written in the adopted model's aliases."""

    id: Key
    relations: list[Key] = Field(min_length=1)
    expected: SympySource

    @model_validator(mode="after")
    def distinct_relations(self):
        if len(self.relations) != len(set(self.relations)):
            raise ValueError("Select each connection relation once")
        return self


class UnsupportedConnection(ValueError):
    """The selected definitions are outside the supported scalar fragment."""


def _equality(source, label):
    if source is None:
        raise UnsupportedConnection(f"{label} has no SymPy definition")
    expr = to_sympy(source)
    sp = _sympy()

    if not isinstance(expr, sp.Equality) or not isinstance(expr.lhs, sp.Symbol):
        raise UnsupportedConnection(f"{label} needs an explicit scalar output equality")
    # Preserve the distinction between exact identities and numerical tests.
    # Bound variables and functions require more than a symbol substitution.
    ops = {sp.Add, sp.Mul, sp.Pow, sp.sin, sp.cos, sp.exp, sp.log, sp.Abs}
    for node in sp.preorder_traversal(expr.rhs):
        if isinstance(node, (sp.Symbol, sp.Rational)) or node in (sp.pi, sp.E):
            continue
        if node.func == sp.Pow and (not isinstance(node.exp, sp.Rational) or abs(node.exp) > 64):
            raise UnsupportedConnection(f"{label} needs small rational powers")
        if node.func not in ops:
            raise UnsupportedConnection(f"{label} uses an unsupported scalar operation")
    if any(s != sp.Symbol(s.name) for s in expr.free_symbols):
        raise UnsupportedConnection(f"{label} requires assumption-free symbols")
    return expr


def compose_relations(contract, model, relations, output):
    """Return a SymPy RHS in model aliases. Only selected definitions expand.

    The underlying mathematical model may be cyclic or implicit. This local
    check requires a unique, acyclic definition for each intermediate output.
    """
    sp = _sympy()
    by_id = {r.id: r for r in model.relations}
    equations = {(e.id, e.revision): e for e in contract.equations}
    definitions = {}
    for key in relations:
        if key not in by_id:
            raise ValueError(f"Unknown relation {key!r}")
        relation = by_id[key]
        equation = equations[relation.equation.id, relation.equation.revision]
        expr = _equality(getattr(equation, "sympy", None), key)
        rename = {s: sp.Symbol(relation.quantities[s.name]) for s in expr.free_symbols}
        lhs = rename[expr.lhs]
        if lhs in definitions:
            raise ValueError(f"Ambiguous definitions for {lhs}")
        definitions[lhs] = expr.rhs.xreplace(rename)
    if not definitions or sp.Symbol(output) not in definitions:
        raise ValueError(f"Missing definition for output {output}")

    expanded = {}
    visiting = set()

    def resolve(symbol):
        if symbol in visiting:
            raise ValueError(f"Cyclic connection at {symbol}")
        if symbol not in expanded:
            visiting.add(symbol)
            rhs = definitions[symbol]
            inputs = {s: resolve(s) for s in rhs.free_symbols if s in definitions}
            expanded[symbol] = rhs.xreplace(inputs)
            visiting.remove(symbol)
        return expanded[symbol]

    expression = resolve(sp.Symbol(output))
    if expanded.keys() != definitions.keys():
        raise ValueError("Disconnected definitions: " + ", ".join(sorted(
            s.name for s in definitions.keys() - expanded.keys())))
    if expression.has(sp.nan, sp.zoo, sp.oo, -sp.oo, sp.Float):
        raise UnsupportedConnection("Composed expression is not finite and exact")
    return expression


def check_connection(contract, model, check: Connection) -> dict:
    """Compare formal expressions on their common domain. Never run provider code."""
    row = {"id": check.id, "relations": check.relations}
    try:
        expected = _equality(check.expected, "Expected expression")
        sp = _sympy()

        unknown = {s.name for s in expected.free_symbols} - model.quantities.keys()
        if unknown:
            raise ValueError(f"Unknown model aliases in expectation: {sorted(unknown)}")
        if expected.lhs in expected.rhs.free_symbols:
            raise ValueError("Expected output cannot be an input to its own reference")
        actual = compose_relations(contract, model, check.relations, expected.lhs.name)
        row.update(output=expected.lhs.name, composed=sp.srepr(actual),
                   expected=sp.srepr(expected.rhs))
        residual = sp.cancel(actual - expected.rhs)
        row["residual"] = sp.srepr(residual)
        if residual == 0:
            return dict(row, status="PASS", message="Exact symbolic residual is zero")
        if residual.has(sp.nan, sp.oo, -sp.oo, sp.zoo):
            raise UnsupportedConnection("Undefined symbolic residual")
        numerator = residual.as_numer_denom()[0]
        poly = numerator.as_poly(*numerator.free_symbols) if numerator.free_symbols else None
        if residual.is_zero is False or (poly is not None and not poly.is_zero and
                                         (poly.domain.is_ZZ or poly.domain.is_QQ)):
            return dict(row, status="FAIL", message="Nonzero symbolic residual")
        return dict(row, status="UNKNOWN", message="Could not establish a symbolic identity")
    except (UnsupportedConnection, ArithmeticError, RecursionError) as exc:
        return dict(row, status="UNKNOWN", message=str(exc))
    except ValueError as exc:
        return dict(row, status="FAIL", message=str(exc))
