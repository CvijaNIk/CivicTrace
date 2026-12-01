#!/usr/bin/env python3
"""Portfolio readiness v1: evidence-based scorecard, not release authorization.

Run: python portfolio_readiness_v1.py
     python portfolio_readiness_v1.py --format json
     python portfolio_readiness_v1.py --self-test
     python portfolio_readiness_v1.py --export-baseline > assessment.json
     python portfolio_readiness_v1.py --assessment assessment.json --candidate-sha <reviewed-sha>

This file deliberately coexists with product-native readiness methods.
Scores refer to the pinned candidate, not the assessment-only branch HEAD.
Grade scale: 0 no qualifying evidence; 1 scoped design/partial evidence;
2 demonstrated partial implementation or specific author-reported tests;
3 representative exact-candidate hosted or independent execution;
4 all applicable acceptance evidence. Planning is a separate, provisional
estimate, never an evidence substitute. A grade of 0 means no qualifying
evidence in this assessment, not proof that functionality does not exist.
For a new assessment, export JSON, review the source/commit and evidence,
update both grade vectors and derived scores, retain the historical baseline,
and validate the new file against its intended candidate SHA.
The validator checks internal consistency, not truth of external evidence.
No network, secrets, product runtime dependencies, or release permissions.
"""
import argparse
import copy
import json
import re
import sys
from datetime import date
from pathlib import Path

BASELINE_JSON = "{\"schema\":\"portfolio-readiness/v1\",\"assessment_date\":\"2026-12-01\",\"target_date\":\"2027-07-31\",\"weights\":{\"Functional completeness\":18,\"Technical quality\":12,\"Security & privacy\":12,\"Testing & verification\":12,\"Production & deployment\":12,\"User experience\":8,\"Commercial readiness\":8,\"Market validation\":4,\"Monetization\":4,\"Maintenance sustainability\":5,\"Acquisition readiness\":3,\"Low remaining effort\":2},\"grade_max\":4,\"repository\":\"CvijaNIk/CivicTrace\",\"product\":\"CivicTrace\",\"track\":\"B\",\"scope\":\"External product / narrow workflow\",\"stage\":\"Functional prototype\",\"candidate_sha\":\"bfa6a0ff464edf1aa03650454832220f1f2a1f26\",\"candidate_context\":\"Main; many feature branches discovered, not reconciled\",\"source\":\"https://github.com/CvijaNIk/CivicTrace/blob/main/README.md\",\"evidence\":\"README describes offline synthetic procurement demo; branches unreviewed\",\"evidence_basis\":\"Prior candidate register; not refreshed this cycle\",\"documented_grades\":{\"Functional completeness\":1,\"Technical quality\":1,\"Security & privacy\":0,\"Testing & verification\":0,\"Production & deployment\":0,\"User experience\":1,\"Commercial readiness\":0,\"Market validation\":0,\"Monetization\":0,\"Maintenance sustainability\":0,\"Acquisition readiness\":0,\"Low remaining effort\":0},\"planning_grades\":{\"Functional completeness\":1,\"Technical quality\":2,\"Security & privacy\":2,\"Testing & verification\":1,\"Production & deployment\":1,\"User experience\":1,\"Commercial readiness\":0,\"Market validation\":2,\"Monetization\":1,\"Maintenance sustainability\":2,\"Acquisition readiness\":1,\"Low remaining effort\":1},\"documented_score\":9.5,\"planning_score\":31.25,\"gap\":21.75,\"gate\":\"NO-GO / unverified\",\"workflow\":\"Offline source-linked procurement explorer\",\"next_action\":\"Preserve free core promise; validate rights and provenance; paid custom work only if compatible\"}"

WEIGHTS = {
    "Functional completeness": 18,
    "Technical quality": 12,
    "Security & privacy": 12,
    "Testing & verification": 12,
    "Production & deployment": 12,
    "User experience": 8,
    "Commercial readiness": 8,
    "Market validation": 4,
    "Monetization": 4,
    "Maintenance sustainability": 5,
    "Acquisition readiness": 3,
    "Low remaining effort": 2,
}
SHA = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
MAX_BYTES = 1_000_000
GATE = "NO-GO / unverified"

def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key: " + key)
        result[key] = value
    return result

def reject_constant(value):
    raise ValueError("non-finite JSON constant: " + value)

def parse(raw):
    return json.loads(raw, object_pairs_hook=unique_pairs,
                      parse_constant=reject_constant)

def score(grades):
    if not isinstance(grades, dict) or set(grades) != set(WEIGHTS):
        raise ValueError("exactly 12 defined dimensions required")
    if any(type(g) is not int or not 0 <= g <= 4 for g in grades.values()):
        raise ValueError("grades must be integers 0 through 4")
    return sum(WEIGHTS[k] * grades[k] for k in WEIGHTS) / 4

def validate(a, expected_sha=None):
    if not isinstance(a, dict) or a.get("schema") != "portfolio-readiness/v1":
        raise ValueError("unsupported assessment schema")
    if a.get("weights") != WEIGHTS or type(a.get("grade_max")) is not int or a["grade_max"] != 4:
        raise ValueError("readiness v1 weights or grade scale changed")
    for key in ("repository", "product", "scope", "stage", "candidate_context",
                "evidence", "evidence_basis", "source", "workflow", "next_action"):
        if not isinstance(a.get(key), str) or not a[key].strip():
            raise ValueError("missing text field: " + key)
    if not a["source"].startswith("https://github.com/"):
        raise ValueError("GitHub source URL required")
    if not isinstance(a.get("candidate_sha"), str) or not SHA.fullmatch(a["candidate_sha"]):
        raise ValueError("invalid candidate object ID")
    if expected_sha is not None and expected_sha != a["candidate_sha"]:
        raise ValueError("assessment is stale or refers to another candidate")
    for key in ("assessment_date", "target_date"):
        if not isinstance(a.get(key), str) or date.fromisoformat(a[key]).isoformat() != a[key]:
            raise ValueError("invalid ISO date: " + key)
    if a.get("gate") != GATE:
        raise ValueError("this assessment cannot authorize a commercial release")
    doc = score(a.get("documented_grades"))
    plan = score(a.get("planning_grades"))
    if any(a["documented_grades"][k] > a["planning_grades"][k] for k in WEIGHTS):
        raise ValueError("planning grade below documented grade")
    gap = plan - doc
    for key, calculated in (("documented_score", doc), ("planning_score", plan), ("gap", gap)):
        if type(a.get(key)) not in (int, float) or a[key] != calculated:
            raise ValueError("recorded score mismatch: " + key)
    return {"documented_score": doc, "planning_score": plan, "gap": gap,
            "gate": GATE, "evidence_verified_by_validator": False}

def self_test(a):
    validate(a, a["candidate_sha"])
    zero = {k: 0 for k in WEIGHTS}
    full = {k: 4 for k in WEIGHTS}
    if score(zero) != 0 or score(full) != 100:
        raise AssertionError("score endpoints")
    for k in WEIGHTS:
        v = dict(zero)
        v[k] = 4
        if score(v) != WEIGHTS[k]:
            raise AssertionError("dimension weight: " + k)
    def bad(change):
        b = copy.deepcopy(a)
        change(b)
        try:
            validate(b)
        except ValueError:
            return
        raise AssertionError("invalid assessment accepted")
    key = next(iter(WEIGHTS))
    bad(lambda b: b["documented_grades"].update({key: True}))
    bad(lambda b: b["planning_grades"].update({key: 5}))
    bad(lambda b: b["documented_grades"].pop(key))
    bad(lambda b: b.update(documented_score=b["documented_score"] + .25))
    bad(lambda b: b.update(gate="GO"))
    bad(lambda b: b.update(candidate_sha="invalid"))
    bad(lambda b: b["weights"].update({key: 99}))
    def inverted(b):
        b["documented_grades"][key] = 4
        b["planning_grades"][key] = 0
    bad(inverted)
    try:
        validate(a, "0" * 40 if a["candidate_sha"] != "0" * 40 else "1" * 40)
    except ValueError:
        pass
    else:
        raise AssertionError("different candidate accepted")
    for raw in ('{"x":1,"x":2}', '{"x":NaN}'):
        try:
            parse(raw)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid JSON accepted")
    print("Self-test passed: arithmetic, 12 dimensions, invalid input, candidate mismatch, NO-GO.")

def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--assessment", type=Path, help="reviewed replacement assessment JSON")
    parser.add_argument("--candidate-sha", help="exact assessed candidate object ID; reject mismatch")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    parser.add_argument("--export-baseline", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    try:
        if args.assessment:
            with args.assessment.open("rb") as stream:
                raw = stream.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                raise ValueError("assessment file too large")
            a = parse(raw)
        else:
            a = parse(BASELINE_JSON)
        result = validate(a, args.candidate_sha)
        if args.self_test:
            self_test(a)
        elif args.export_baseline:
            print(json.dumps(a, indent=2, ensure_ascii=True))
        elif args.format == "json":
            print(json.dumps({**a, **result}, indent=2, ensure_ascii=True))
        else:
            print(a["product"] + " | " + a["scope"])
            print("Assessment: " + a["assessment_date"] + " | target: " + a["target_date"])
            print("Candidate: " + a["candidate_sha"] + " (" + a["candidate_context"] + ")")
            print("Documented readiness: %.2f/100" % result["documented_score"])
            print("Planning estimate: %.2f/100 (not independently reconciled)" % result["planning_score"])
            print("Verification gap: %.2f points" % result["gap"])
            print("Gate: " + result["gate"])
            print("Dimension | Weight | Documented grade | Planning grade")
            for k, w in WEIGHTS.items():
                print("%s | %d%% | %d/4 | %d/4" % (k, w, a["documented_grades"][k], a["planning_grades"][k]))
            print("Evidence: " + a["evidence"])
            print("Source: " + a["source"])
            print("Next action: " + a["next_action"])
            print("Internal consistency only; external evidence and release gates require review.")
    except (ValueError, OSError, TypeError, KeyError) as exc:
        parser.exit(2, "Readiness validation failed: " + str(exc) + "\n")

if __name__ == "__main__":
    main()
