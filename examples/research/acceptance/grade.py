"""Project code kept outside the candidate. The whole file pins the rule and tolerance."""

from math import isclose


def grade(values):
    target = {"two": 3 / 8, "four": 11 / 32, "two_error": 1 / 24, "four_error": 1 / 96}
    ok = (isinstance(values, dict) and target.keys() == values.keys()
          and all(type(values[k]) in (int, float)
                  and isclose(values[k], v, rel_tol=0, abs_tol=1e-9) for k, v in target.items()))
    return ("PASS", "Both sums and absolute errors agree.") if ok else (
        "FAIL", "Expected both sums and absolute errors within 1e-9.")
