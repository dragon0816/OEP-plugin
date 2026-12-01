"""A small JSON Schema validator for the subset the card schemas use.

Supported keywords: type, enum, const, properties, required, additionalProperties (boolean),
items, minItems, maxItems, minLength, maxLength, minimum, maximum, pattern, anyOf and $ref
(same file "#/$defs/x" or another schema file "name.schema.json#/$defs/x").
The worker cannot install jsonschema, so this stays dependency-free.
"""

import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCHEMA_DIR = HERE / "schemas"
CARD_KINDS = ("architecture-node", "company", "relation", "technology", "requirement", "product", "mapping")

_TYPES = {
    "string": lambda value: isinstance(value, str),
    "number": lambda value: isinstance(value, (int, float)) and not isinstance(value, bool),
    "integer": lambda value: isinstance(value, int) and not isinstance(value, bool),
    "boolean": lambda value: isinstance(value, bool),
    "object": lambda value: isinstance(value, dict),
    "array": lambda value: isinstance(value, list),
    "null": lambda value: value is None,
}


def load_registry(directory=SCHEMA_DIR):
    """Read every *.schema.json file into {file name: schema}."""
    registry = {}
    for path in sorted(Path(directory).glob("*.schema.json")):
        registry[path.name] = json.loads(path.read_text(encoding="utf-8"))
    return registry


class Validator:
    def __init__(self, registry):
        self.registry = registry

    def card_schema(self, kind):
        return self.registry[f"{kind}.schema.json"], f"{kind}.schema.json"

    def validate_card(self, kind, fields):
        schema, root = self.card_schema(kind)
        return self.validate(fields, schema, root)

    def _resolve(self, ref, root):
        file_name, _, pointer = ref.partition("#")
        root = file_name or root
        node = self.registry[root]
        for part in [part for part in pointer.split("/") if part]:
            node = node[part]
        return node, root

    def validate(self, value, schema, root, path="$"):
        errors = []
        if "$ref" in schema:
            target, target_root = self._resolve(schema["$ref"], root)
            return self.validate(value, target, target_root, path)
        if "anyOf" in schema:
            options = [self.validate(value, option, root, path) for option in schema["anyOf"]]
            if all(options):
                best = min(options, key=len)
                return best if len(options) == 1 else [f"{path} does not match any allowed form ({best[0]})"]
        expected = schema.get("type")
        if expected is not None:
            names = expected if isinstance(expected, list) else [expected]
            if not any(_TYPES[name](value) for name in names):
                return [f"{path} must be {' or '.join(names)}"]
        if "enum" in schema and value not in schema["enum"]:
            errors.append(f"{path} must be one of {', '.join(map(str, schema['enum']))}")
        if "const" in schema and value != schema["const"]:
            errors.append(f"{path} must be {schema['const']!r}")
        if isinstance(value, str):
            if len(value) < schema.get("minLength", 0):
                errors.append(f"{path} is too short")
            if "maxLength" in schema and len(value) > schema["maxLength"]:
                errors.append(f"{path} is longer than {schema['maxLength']} characters")
            if "pattern" in schema and not re.search(schema["pattern"], value):
                errors.append(f"{path} has an invalid format")
        if _TYPES["number"](value):
            if "minimum" in schema and value < schema["minimum"]:
                errors.append(f"{path} must be at least {schema['minimum']}")
            if "maximum" in schema and value > schema["maximum"]:
                errors.append(f"{path} must be at most {schema['maximum']}")
        if isinstance(value, list):
            if len(value) < schema.get("minItems", 0):
                errors.append(f"{path} needs at least {schema['minItems']} items")
            if "maxItems" in schema and len(value) > schema["maxItems"]:
                errors.append(f"{path} has more than {schema['maxItems']} items")
            if "items" in schema:
                for index, item in enumerate(value):
                    errors.extend(self.validate(item, schema["items"], root, f"{path}[{index}]"))
        if isinstance(value, dict):
            properties = schema.get("properties", {})
            for key in schema.get("required", []):
                if key not in value:
                    errors.append(f"{path}.{key} is required")
            for key, item in value.items():
                if key in properties:
                    errors.extend(self.validate(item, properties[key], root, f"{path}.{key}"))
                elif schema.get("additionalProperties") is False:
                    errors.append(f"{path}.{key} is not a known field")
        return errors

    def property_types(self, kind):
        """Return {field: set of JSON types} for coercing string field values from the review store."""
        schema, root = self.card_schema(kind)
        result = {}
        for key, prop in schema.get("properties", {}).items():
            result[key] = self._types(prop, root)
        return result

    def _types(self, schema, root):
        if "$ref" in schema:
            target, target_root = self._resolve(schema["$ref"], root)
            return self._types(target, target_root)
        if "anyOf" in schema:
            return set().union(*(self._types(option, root) for option in schema["anyOf"]))
        if "enum" in schema:
            return {"string"}
        expected = schema.get("type", "string")
        return set(expected if isinstance(expected, list) else [expected])
