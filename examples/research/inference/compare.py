"""Recheck the three synthetic premises with exact rationals."""
from fractions import Fraction

target = Fraction("0.34")
tolerance = Fraction("0.02")
quadratic_integral = Fraction(1, 3)  # Antiderivative x**3 / 3 on [0, 1].
constant_integral = target * (1 - 0)
assert abs(quadratic_integral - target) == Fraction(1, 150) <= tolerance
assert abs(constant_integral - target) == 0 <= tolerance
assert 0**2 != target  # Different function values at x = 0.
print("Both admissible. Different at zero. Underlying profile unknown.")
