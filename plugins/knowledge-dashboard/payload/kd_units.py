"""The shared parameter dictionary: parameter names, canonical units and unit conversion."""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


class UnitError(ValueError):
    """A unit is unknown or belongs to another dimension."""


class Dictionary:
    def __init__(self, data):
        self.data = data
        self.version = data.get("version", "0.0.0")
        self.dimensions = data["dimensions"]
        self.aliases = data.get("aliases", {})
        self.parameters = data["parameters"]
        self._unit_dimension = {}
        for name, dimension in self.dimensions.items():
            for unit in dimension["units"]:
                if unit in self._unit_dimension:
                    raise ValueError(f"unit {unit} is declared in two dimensions")
                self._unit_dimension[unit] = name
        for name, parameter in self.parameters.items():
            if parameter.get("dimension") not in self.dimensions:
                raise ValueError(f"parameter {name} has an unknown dimension")

    @classmethod
    def load(cls, path=HERE / "parameters.json"):
        return cls(json.loads(Path(path).read_text(encoding="utf-8")))

    def normalize_unit(self, unit):
        if unit is None:
            return None
        unit = str(unit).strip()
        return self.aliases.get(unit, unit)

    def parameter(self, name):
        return self.parameters.get(name)

    def dimension_of(self, parameter):
        entry = self.parameters.get(parameter)
        return entry["dimension"] if entry else None

    def is_categorical(self, parameter):
        return self.dimension_of(parameter) == "category"

    def canonical_unit(self, parameter):
        dimension = self.dimension_of(parameter)
        return self.dimensions[dimension]["canonical"] if dimension else None

    def label(self, parameter, language="en"):
        entry = self.parameters.get(parameter)
        if not entry:
            return parameter
        labels = entry.get("label", {})
        return labels.get(language) or labels.get("en") or parameter

    def unit_issue(self, parameter, unit):
        """Return None when `unit` fits the parameter, otherwise a short reason."""
        dimension = self.dimension_of(parameter)
        if dimension is None:
            return f"parameter {parameter} is not in the parameter dictionary"
        if dimension == "category":
            return None
        unit = self.normalize_unit(unit)
        if not unit:
            return f"{parameter} needs a unit ({self.dimensions[dimension]['canonical']})"
        found = self._unit_dimension.get(unit)
        if found is None:
            return f"unit {unit} is not in the parameter dictionary"
        if found != dimension:
            return f"unit {unit} is a {found} unit, but {parameter} is measured in {dimension}"
        return None

    def convert(self, value, unit, target, parameter):
        """Convert `value` from `unit` to `target` for `parameter`."""
        issue = self.unit_issue(parameter, unit) or self.unit_issue(parameter, target)
        if issue:
            raise UnitError(issue)
        units = self.dimensions[self.dimension_of(parameter)]["units"]
        return value * units[self.normalize_unit(unit)] / units[self.normalize_unit(target)]
