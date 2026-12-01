"""Per-product-line matching Skills: matching-skills/<product-line>/SKILL.md.

The frontmatter is the machine-readable part (parameters, requirement-to-spec mapping, unit, rule and
margin). The Markdown body is guidance for the model when the precheck result is partial or data is
missing. Adding a product line means adding a folder; validate it with `validate_skill`.

The frontmatter uses a YAML subset so the worker needs no third-party parser: nested mappings by
indentation, block lists ("- "), flow lists ([a, b]), quoted and plain scalars, numbers, true/false/null,
"|" and ">" block text, and "#" comments. Quote values that start with ">" or "<" (for example rule: ">=").
"""

import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILLS_DIR = HERE / "matching-skills"

RULES = (">=", "<=", "range-contains", "includes", "equals")
PRODUCT_TYPES = ("instrument", "option", "software", "solution")
NAME = re.compile(r"^[a-z][a-z0-9-]{0,39}$")
SEMVER = re.compile(r"^\d+\.\d+\.\d+$")
TOP_KEYS = {"name", "description", "productLine", "version", "productTypes", "parameters", "judgment"}
REQUIRED_TOP = {"name", "description", "productLine", "version", "parameters"}
PARAMETER_KEYS = {"requirement", "spec", "unit", "rule", "margin", "partialFloor", "label"}
JUDGMENT_KEYS = {"model", "maxCases"}


class SkillError(ValueError):
    pass


# ---- YAML subset ----------------------------------------------------------------------------

def _strip_comment(line):
    quote = None
    for index, char in enumerate(line):
        if quote:
            if char == quote and line[index - 1] != "\\":
                quote = None
        elif char in "\"'":
            quote = char
        elif char == "#" and (index == 0 or line[index - 1] in " \t"):
            return line[:index].rstrip()
    return line.rstrip()


def _split_flow(text):
    items, current, quote = [], "", None
    for char in text:
        if quote:
            current += char
            if char == quote:
                quote = None
        elif char in "\"'":
            quote = char
            current += char
        elif char == ",":
            items.append(current.strip())
            current = ""
        elif char in "[]{}":
            raise SkillError("nested flow collections are not supported")
        else:
            current += char
    if current.strip():
        items.append(current.strip())
    return items


def scalar(text):
    text = text.strip()
    if text.startswith('"'):
        try:
            return json.loads(text)
        except ValueError as error:
            raise SkillError(f"invalid quoted text {text}") from error
    if text.startswith("'"):
        if not text.endswith("'") or len(text) < 2:
            raise SkillError(f"invalid quoted text {text}")
        return text[1:-1].replace("''", "'")
    if text.startswith("["):
        if not text.endswith("]"):
            raise SkillError(f"unclosed list {text}")
        return [scalar(item) for item in _split_flow(text[1:-1])]
    if text.startswith("{"):
        raise SkillError("flow mappings ({...}) are not supported; use indented keys")
    if text.startswith((">", "<", "|", "&", "*", "!", "%", "@", "`")):
        raise SkillError(f"quote the value {text}")
    lowered = text.lower()
    if lowered in ("true", "false"):
        return lowered == "true"
    if lowered in ("null", "~", ""):
        return None
    if re.fullmatch(r"[-+]?\d+", text):
        return int(text)
    if re.fullmatch(r"[-+]?(\d+\.\d*|\.\d+|\d+)([eE][-+]?\d+)?", text):
        return float(text)
    return text


def _indent(line):
    return len(line) - len(line.lstrip(" "))


def parse_yaml(text):
    if "\t" in text:
        raise SkillError("use spaces, not tabs, in the frontmatter")
    raw = text.split("\n")
    lines = []
    index = 0
    while index < len(raw):
        line = raw[index]
        stripped = _strip_comment(line)
        match = re.match(r"^(\s*)(- )?([A-Za-z_][\w-]*):\s*([|>])[-+]?\s*$", stripped)
        if match:
            # Block text: collect more-indented lines verbatim.
            base = _indent(line) + (2 if match.group(2) else 0)
            block, index = [], index + 1
            while index < len(raw) and (not raw[index].strip() or _indent(raw[index]) > base):
                block.append(raw[index])
                index += 1
            inner = min((_indent(item) for item in block if item.strip()), default=0)
            body = [item[inner:] if item.strip() else "" for item in block]
            joined = "\n".join(body).strip("\n")
            if match.group(4) == ">":
                joined = re.sub(r"(?<!\n)\n(?!\n)", " ", joined)
            lines.append(f"{match.group(1)}{match.group(2) or ''}{match.group(3)}: {json.dumps(joined, ensure_ascii=False)}")
            continue
        if stripped.strip():
            lines.append(stripped)
        index += 1
    if not lines:
        return {}
    value, end = _parse_block(lines, 0, _indent(lines[0]))
    if end != len(lines):
        raise SkillError(f"unexpected indentation near: {lines[end].strip()}")
    return value


def _parse_block(lines, index, indent):
    if lines[index].lstrip().startswith("- ") or lines[index].strip() == "-":
        return _parse_list(lines, index, indent)
    return _parse_mapping(lines, index, indent)


def _key_value(line):
    match = re.match(r"^([A-Za-z_][\w-]*):(?:\s+(.*))?$", line)
    if not match:
        raise SkillError(f"expected 'key: value', got: {line}")
    return match.group(1), match.group(2)


def _parse_mapping(lines, index, indent):
    result = {}
    while index < len(lines):
        line = lines[index]
        current = _indent(line)
        if current < indent:
            break
        if current > indent:
            raise SkillError(f"unexpected indentation near: {line.strip()}")
        if line.lstrip().startswith("- "):
            break
        key, rest = _key_value(line.strip())
        if key in result:
            raise SkillError(f"the key {key} is repeated")
        index += 1
        if rest is None or rest == "":
            if index < len(lines) and (_indent(lines[index]) > indent or
                                       (_indent(lines[index]) == indent and lines[index].lstrip().startswith("- "))):
                result[key], index = _parse_block(lines, index, _indent(lines[index]))
            else:
                result[key] = None
        else:
            result[key] = scalar(rest)
    return result, index


def _parse_list(lines, index, indent):
    result = []
    while index < len(lines):
        line = lines[index]
        if _indent(line) != indent or not (line.lstrip().startswith("- ") or line.strip() == "-"):
            if _indent(line) > indent:
                raise SkillError(f"unexpected indentation near: {line.strip()}")
            break
        content = line.strip()[2:].strip() if line.strip() != "-" else ""
        if re.match(r"^[A-Za-z_][\w-]*:(\s|$)", content):
            lines[index] = " " * (indent + 2) + content
            value, index = _parse_mapping(lines, index, indent + 2)
            result.append(value)
        elif content == "":
            index += 1
            if index < len(lines) and _indent(lines[index]) > indent:
                value, index = _parse_block(lines, index, _indent(lines[index]))
                result.append(value)
            else:
                result.append(None)
        else:
            result.append(scalar(content))
            index += 1
    return result, index


# ---- Skill files ----------------------------------------------------------------------------

def split_frontmatter(text):
    text = text.replace("\r\n", "\n")
    if not text.startswith("---\n"):
        raise SkillError("SKILL.md must start with a '---' frontmatter block")
    end = text.find("\n---", 4)
    if end < 0:
        raise SkillError("the frontmatter block is not closed with '---'")
    after = text[end + 4:]
    if after and not after.startswith("\n"):
        raise SkillError("the closing '---' must be on its own line")
    return text[4:end + 1], after.lstrip("\n")


def validate_skill(frontmatter, body, folder, dictionary):
    """Return a list of problems; an empty list means the Skill is usable."""
    problems = []
    if not isinstance(frontmatter, dict):
        return ["the frontmatter must be a mapping"]
    unknown = set(frontmatter) - TOP_KEYS
    missing = REQUIRED_TOP - set(frontmatter)
    if unknown:
        problems.append(f"unknown keys: {', '.join(sorted(unknown))}")
    if missing:
        problems.append(f"missing keys: {', '.join(sorted(missing))}")
    name = frontmatter.get("name")
    if not isinstance(name, str) or not NAME.match(name):
        problems.append("name must be lowercase letters, digits and hyphens")
    elif name != folder:
        problems.append(f"name {name} must equal the folder name {folder}")
    if frontmatter.get("productLine") != folder:
        problems.append(f"productLine must equal the folder name {folder}")
    description = frontmatter.get("description")
    if not isinstance(description, str) or not description.strip() or len(description) > 1024:
        problems.append("description must be text of at most 1024 characters")
    if not isinstance(frontmatter.get("version"), str) or not SEMVER.match(frontmatter.get("version", "")):
        problems.append("version must be a quoted SemVer such as \"1.0.0\"")
    types = frontmatter.get("productTypes", list(PRODUCT_TYPES))
    if not isinstance(types, list) or not types or any(item not in PRODUCT_TYPES for item in types):
        problems.append(f"productTypes must list some of {', '.join(PRODUCT_TYPES)}")
    judgment = frontmatter.get("judgment", {})
    if judgment is not None:
        if not isinstance(judgment, dict) or set(judgment) - JUDGMENT_KEYS:
            problems.append("judgment may only set model and maxCases")
        else:
            if judgment.get("model", "optional") not in ("optional", "off"):
                problems.append("judgment.model must be optional or off")
            cases = judgment.get("maxCases", 24)
            if not isinstance(cases, int) or isinstance(cases, bool) or not 1 <= cases <= 200:
                problems.append("judgment.maxCases must be an integer from 1 to 200")
    parameters = frontmatter.get("parameters")
    if not isinstance(parameters, list) or not parameters:
        problems.append("parameters must be a non-empty list")
        parameters = []
    seen = set()
    for index, item in enumerate(parameters):
        where = f"parameters[{index}]"
        if not isinstance(item, dict):
            problems.append(f"{where} must be a mapping")
            continue
        extra = set(item) - PARAMETER_KEYS
        if extra:
            problems.append(f"{where}: unknown keys {', '.join(sorted(extra))}")
        requirement = item.get("requirement")
        if not isinstance(requirement, str) or dictionary.parameter(requirement) is None:
            problems.append(f"{where}.requirement must be a parameter from the parameter dictionary")
            continue
        if requirement in seen:
            problems.append(f"{where}.requirement {requirement} is listed twice")
        seen.add(requirement)
        spec = item.get("spec", requirement)
        if not isinstance(spec, str) or not re.match(r"^[a-z][a-z0-9_]{0,63}$", spec):
            problems.append(f"{where}.spec must be a spec field name")
        rule = item.get("rule")
        if rule not in RULES:
            problems.append(f"{where}.rule must be one of {', '.join(RULES)}")
        categorical = dictionary.is_categorical(requirement)
        if categorical and rule not in ("includes", "equals"):
            problems.append(f"{where}: {requirement} has no unit, so the rule must be includes or equals")
        if not categorical:
            issue = dictionary.unit_issue(requirement, item.get("unit"))
            if issue:
                problems.append(f"{where}.unit: {issue}")
            if rule in ("includes",):
                problems.append(f"{where}: includes needs a parameter without a unit")
        margin = item.get("margin", 1)
        if not isinstance(margin, (int, float)) or isinstance(margin, bool) or not 1 <= margin <= 10:
            problems.append(f"{where}.margin must be a number from 1 to 10")
        floor = item.get("partialFloor", 1)
        if not isinstance(floor, (int, float)) or isinstance(floor, bool) or not 0 < floor <= 1:
            problems.append(f"{where}.partialFloor must be a number above 0 and at most 1")
    if not body.strip():
        problems.append("the body must give the model guidance for partial or missing data")
    return problems


class Skill:
    def __init__(self, folder, frontmatter, body):
        self.folder = folder
        self.name = frontmatter["name"]
        self.product_line = frontmatter["productLine"]
        self.version = frontmatter["version"]
        self.description = frontmatter["description"]
        self.product_types = frontmatter.get("productTypes") or list(PRODUCT_TYPES)
        judgment = frontmatter.get("judgment") or {}
        self.model = judgment.get("model", "optional")
        self.max_cases = judgment.get("maxCases", 24)
        self.parameters = []
        for item in frontmatter["parameters"]:
            self.parameters.append({
                "requirement": item["requirement"],
                "spec": item.get("spec", item["requirement"]),
                "unit": item.get("unit"),
                "rule": item["rule"],
                "margin": float(item.get("margin", 1)),
                "partialFloor": float(item.get("partialFloor", 1)),
            })
        self.body = body.strip()

    def rule_for(self, requirement_parameter):
        for item in self.parameters:
            if item["requirement"] == requirement_parameter:
                return item
        return None

    def summary(self):
        return {"name": self.name, "productLine": self.product_line, "version": self.version,
                "parameters": [item["requirement"] for item in self.parameters]}


def load_skill_text(text, folder, dictionary):
    frontmatter_text, body = split_frontmatter(text)
    frontmatter = parse_yaml(frontmatter_text)
    problems = validate_skill(frontmatter, body, folder, dictionary)
    if problems:
        raise SkillError(f"{folder}/SKILL.md: " + "; ".join(problems))
    return Skill(folder, frontmatter, body)


def load_skills(dictionary, directory=SKILLS_DIR):
    """Load every matching Skill. Returns (skills by product line, problems)."""
    skills, problems = {}, []
    root = Path(directory)
    if not root.is_dir():
        return skills, [f"{root.name} folder is missing"]
    for folder in sorted(path for path in root.iterdir() if path.is_dir()):
        path = folder / "SKILL.md"
        if not path.is_file():
            problems.append(f"{folder.name}: SKILL.md is missing")
            continue
        try:
            skill = load_skill_text(path.read_text(encoding="utf-8"), folder.name, dictionary)
        except SkillError as error:
            problems.append(str(error))
            continue
        skills[skill.product_line] = skill
    return skills, problems
