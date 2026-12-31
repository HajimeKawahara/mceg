"""Resolve only the derivations selected by a Study, including their upstream conditions."""

from hashlib import sha256

import yaml

from .inference import (Assumption, AssumptionSource, Binding, Derivation, InferenceRule,
                        Prior, Scope, Vocabulary, instantiate)
from .validator import read_document

ERRORS = (ValueError, OSError, yaml.YAMLError)


def collect_derivations(study, rows, issues, files, read, load, direct_result):
    """Use the snapshot reader for both working and historical records."""
    reviews = {}
    for row in rows:
        for item in [row, *row.get("progress", [])]:
            if item.get("assessment_sha256"):
                s = item["selection"]
                reviews[s["contract"], s["assessment"], s["digest_profile"]] = item

    nodes, identities, adoptions = {}, {}, {}
    active = set()
    replays = set()

    def include(pin):
        digest = sha256(read(pin.source)).hexdigest()
        if digest != pin.sha256 or files.setdefault(pin.source, digest) != digest:
            raise ValueError(f"Changed input {pin.source}")

    def parse(pin, model):
        record = model.model_validate(load(pin.source, read_document))
        if files[pin.source] != pin.sha256:
            raise ValueError(f"Changed {model.__name__} digest for {pin.source}")
        if hasattr(pin, "key") and pin.key != record.key:
            raise ValueError(f"Expected {pin.key}, received {record.key}")
        if hasattr(record, "key"):
            key = model, record.key
            if identities.setdefault(key, pin.sha256) != pin.sha256:
                raise ValueError(f"Conflicting {model.__name__} pins for {record.key}")
        return record

    def adopt(ref, info):
        row = reviews.get((ref.contract, ref.assessment, ref.digest_profile))
        if row is None:
            raise ValueError("Select the exact premise review in selection or progress")
        if (ref.contract_sha256 != row["contract_sha256"] or
                ref.assessment_sha256 != row["assessment_sha256"]):
            raise ValueError("Contract or review digest mismatch")
        s = row["selection"]
        e = next((v for v in row["evidence"] if v["direct"] and v["id"] == ref.evidence), None)
        if not e or ref.binding.model_dump() not in e["artifacts"]:
            raise ValueError("Binding must be pinned by this review's direct Evidence")
        b = parse(ref.binding, Binding)
        if (b.assessment != ref.assessment or b.evidence != ref.evidence or b.claim != s["claim"]
                or b.subject != s["subject"] or b.context != s["context"]
                or b.subject != e["subject"] or b.context != e["context"]
                or b.method.id != row["method"]["id"] or b.method.revision != row["method"]["revision"]):
            raise ValueError("Claim revision, subject, context, method or review binding mismatch")
        key = ref.contract_sha256, ref.assessment
        if adoptions.setdefault(key, ref.binding.sha256) != ref.binding.sha256:
            raise ValueError("Conflicting premise bindings for one review")
        info["review"] = dict(claim=b.claim, subject=b.subject, context=b.context,
                              method=b.method.model_dump(), support=row["support"], origin=row["origin"])
        if any(c["status"] == "FAIL" for c in row["checks"]):
            raise ValueError("Premise review integrity check failed")
        unpinned = any(set(entry["sources"]) - {a["source"] for a in entry["artifacts"]}
                       for entry in row["evidence"])
        if row["origin"] != "reviewed" or row["support"] != "supported":
            info.update(status="unresolved", reason=f"Need reviewed support, received {row['support']}")
        elif not direct_result(row, e):
            info.update(status="unresolved", reason="Missing direct result")
        elif any(c["name"] == "source_audit" and c["status"] != "PASS" for c in row["checks"]):
            info.update(status="unresolved", reason="Incomplete source audit")
        elif unpinned or any(f["status"] != "PASS" for f in row["files"]):
            info.update(status="unresolved", reason="Incomplete evidence or file pins")
        return b

    def resolve(ref, info, scope, leaves):
        if isinstance(ref, Prior):
            upstream = visit(ref.derivation)
            leaves.update(upstream["assumptions"])
            if upstream["scope"]["sha256"] != scope:
                raise ValueError("Upstream scope mismatch")
            if upstream["status"] != "conditional":
                info.update(status=upstream["status"], reason=f"Check {ref.derivation.key}")
            return upstream["conclusion"]
        if isinstance(ref, AssumptionSource):
            binding = parse(ref.binding, Assumption)
            leaves.add(ref.binding.sha256)
        else:
            binding = adopt(ref, info)
        if binding.scope_sha256 != scope:
            raise ValueError("Premise scope mismatch")
        info["reason_for_adoption"] = binding.reason
        return binding.atom.model_dump()

    def visit(pin):
        if pin.key in active:
            raise ValueError(f"Cyclic derivation at {pin.key}")
        if pin.key in nodes:
            if (pin.source, pin.sha256) != (nodes[pin.key]["source"], nodes[pin.key]["sha256"]):
                raise ValueError(f"Conflicting derivation pins for {pin.key}")
            return nodes[pin.key]
        if len(active) >= 64:
            raise ValueError("Derivation nesting exceeds 64")
        application = parse(pin, Derivation)
        rule = parse(application.rule, InferenceRule)
        vocabulary = parse(application.vocabulary, Vocabulary)
        scope = parse(application.scope, Scope)
        for obj in [scope, *scope.objects.values()]:
            for attachment in obj.inputs:
                include(attachment)
        expected, target = instantiate(rule, vocabulary, scope, application)
        node = application.model_dump(exclude_none=True)
        node.update(source=pin.source, sha256=pin.sha256, expected=target.model_dump(),
                    proof_reference=rule.proof_reference, proof_status="not_replayed",
                    status="conditional", premises={}, conditions=scope.model_dump())
        if application.conclusion != target:
            node.update(status="invalid", error="Declared conclusion differs from the rule instance")
        leaves = set()
        active.add(pin.key)
        try:
            for name, atom in expected.items():
                ref = application.premises.get(name)
                info = dict(expected=atom.model_dump(), status="conditional")
                node["premises"][name] = info
                if ref is None:
                    info.update(status="unresolved", reason="Missing premise")
                else:
                    info["source"] = ref.model_dump()
                    try:
                        info["actual"] = resolve(ref, info, application.scope.sha256, leaves)
                        if info["actual"] != info["expected"]:
                            raise ValueError("Supplied atom differs from the instantiated premise")
                    except ERRORS as exc:
                        info.update(status="invalid", reason=str(exc))
                if info["status"] == "invalid" or node["status"] == "conditional":
                    node["status"] = info["status"]
        finally:
            active.remove(pin.key)
        node["assumptions"] = sorted(leaves)
        nodes[pin.key] = node
        return node

    gaps = []
    for goal, row in zip(study.goals, rows):
        for pin in goal.derivations or ():
            check = dict(derivation=pin.key, required=pin.required)
            row.setdefault("inference_checks", []).append(check)
            try:
                node = visit(pin)
                check["status"] = node["status"]
                if node["status"] == "invalid":
                    raise ValueError(node.get("error", "Invalid premise, inspect the derivation"))
                if pin.required and set(node["assumptions"]) - set(pin.allow_assumptions):
                    raise ValueError("Required derivation depends on undeclared assumptions")
                if pin.replay:
                    policy = study.acceptance
                    if not (policy and policy.required and any(
                            c.id == pin.replay.check and c.evaluation == "project" and
                            c.evaluator_sha256 == pin.replay.evaluator.sha256 for c in policy.checks)):
                        raise ValueError("Formal replay requires a matching independent project check")
                    replay = pin.replay
                    if replay.check in replays or not pin.required:
                        raise ValueError("Use a dedicated replay check on a required derivation")
                    replays.add(replay.check)
                    for attachment in [replay.evaluator, replay.toolchain, replay.dependencies, *replay.sources]:
                        include(attachment)
                    check["required_replay"] = pin.replay.check
                if pin.required and node["status"] == "unresolved":
                    gaps.append(f"{goal.id}/{pin.key}")
            except ERRORS as exc:
                check.update(status="invalid", error=str(exc))
                issues.append(dict(goal=goal.id, error=f"{pin.key}: {exc}"))
    return nodes, gaps
