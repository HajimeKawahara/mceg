"""Vocabulary and comparison rules for v0.2 temperature and pressure conditions."""

from decimal import Decimal
from typing import Literal


Unit = Literal["K", "Pa", "bar", "MPa", "GPa"]
QuantityName = Literal[
    "temperature", "pressure", "melt_total_pressure", "hydrogen_fugacity",
    "water_partial_pressure", "carbon_dioxide_partial_pressure",
    "carbon_monoxide_fugacity", "methane_fugacity", "nitrogen_partial_pressure",
    "water_fugacity", "helium_fugacity",
]
SCALE = {"K": 1, "Pa": 1, "bar": 100000, "MPa": 1000000, "GPa": 1000000000}


def canonical_quantity(name, quantity):
    """Convert to kelvin or pascals while keeping each quantity distinct."""
    if (name == "temperature") != (quantity.unit == "K"):
        raise ValueError(f"Incompatible unit for {name}: {quantity.unit}")
    if quantity.value < 0 or (name == "temperature" and quantity.value == 0):
        raise ValueError(f"Invalid {name}: {quantity.value}")
    return Decimal(str(quantity.value)) * SCALE[quantity.unit]


def sample_signature(context, coordinates=None):
    """Compare sampled coordinates in canonical units with type-sensitive settings."""
    if coordinates is None:
        coordinates = context
    return (
        tuple((k, canonical_quantity(k, context.quantities[k])) for k in sorted(coordinates.quantities)),
        tuple((k, type(context.settings[k]), context.settings[k]) for k in sorted(coordinates.settings)),
    )
