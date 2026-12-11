"""Resolve STEP product definitions and assembly occurrences, independently of file order."""
from __future__ import annotations

from collections import Counter, defaultdict
import re


def _without_comments(text: str) -> str:
    """Discard STEP comments while preserving comment markers in quoted strings."""
    output: list[str] = []
    index, quoted = 0, False
    while index < len(text):
        if text[index] == "'":
            output.append("'")
            if quoted and index + 1 < len(text) and text[index + 1] == "'":
                output.append("'")
                index += 2
                continue
            quoted = not quoted
        elif not quoted and text.startswith("/*", index):
            end = text.find("*/", index + 2)
            if end < 0:
                raise ValueError("STEP file contains an unterminated comment.")
            output.append(" ")
            index = end + 2
            continue
        else:
            output.append(text[index])
        index += 1
    return "".join(output)


def _string(value: str) -> str:
    return (value[1:-1] if value.startswith("'") and value.endswith("'") else value).replace("''", "'")


def _arguments(value: str) -> list[str]:
    parts, start, depth, quoted = [], 0, 0, False
    index = 0
    while index < len(value):
        char = value[index]
        if char == "'":
            if quoted and index + 1 < len(value) and value[index + 1] == "'":
                index += 2
                continue
            quoted = not quoted
        elif not quoted:
            if char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
            elif char == "," and depth == 0:
                parts.append(value[start:index].strip())
                start = index + 1
        index += 1
    parts.append(value[start:].strip())
    return parts


def parse_step_assembly(text: str) -> tuple[list[dict], int]:
    """Return parent-first BOM rows with quantities per parent, not inferred by order.

    Repeated occurrences are aggregated. Shared subassemblies are expanded under
    each parent. Invalid references and cyclic assembly definitions are rejected.
    """
    clean = _without_comments(text)
    entities = {}
    for statement in _split_statements(clean):
        match = re.fullmatch(r"\s*#(\d+)\s*=\s*(\w+)\s*\((.*)\)\s*", statement, re.DOTALL)
        if match:
            entities[int(match[1])] = (match[2].upper(), _arguments(match[3]))

    products = {
        key: (_string(args[0]), _string(args[1]))
        for key, (kind, args) in entities.items() if kind == "PRODUCT" and len(args) >= 2
    }

    def resolve(reference: str, seen: set[int] | None = None) -> int:
        if not re.fullmatch(r"#\d+", reference):
            raise ValueError("STEP assembly contains an invalid product reference.")
        key = int(reference[1:])
        visited = set(seen or ())
        if len(visited) >= 100:
            raise ValueError("STEP product-definition references exceed the 100-level limit.")
        if key in visited or key not in entities:
            raise ValueError("STEP assembly contains a cyclic or missing product definition.")
        visited.add(key)
        kind, args = entities[key]
        if kind == "PRODUCT":
            return key
        if (kind == "PRODUCT_DEFINITION" or kind.startswith("PRODUCT_DEFINITION_FORMATION")) and len(args) >= 3:
            return resolve(args[2], visited)
        raise ValueError("STEP assembly reference does not resolve to a product.")

    children: dict[int, Counter] = defaultdict(Counter)
    child_ids = set()
    occurrence_count = 0
    for kind, args in entities.values():
        if kind == "NEXT_ASSEMBLY_USAGE_OCCURRENCE" and len(args) >= 5:
            parent, child = resolve(args[3]), resolve(args[4])
            children[parent][child] += 1
            child_ids.add(child)
            occurrence_count += 1

    def check_cycles(key: int, path: set[int], checked: set[int]):
        if len(path) >= 100:
            raise ValueError("STEP assembly exceeds the 100-level hierarchy limit.")
        if key in path:
            raise ValueError("STEP assembly contains cyclic parent-child relationships.")
        if key in checked:
            return
        for child in children[key]:
            check_cycles(child, path | {key}, checked)
        checked.add(key)

    checked: set[int] = set()
    for key in products:
        check_cycles(key, set(), checked)

    rows: list[dict] = []

    def emit(key: int, parent: int | None, level: int, quantity: int):
        if level >= 100:
            raise ValueError("STEP assembly exceeds the 100-level hierarchy limit.")
        if len(rows) >= 10000:
            raise ValueError("STEP assembly exceeds the 10,000-row expanded BOM limit.")
        number = len(rows) + 1
        code, name = products[key]
        rows.append(dict(item_number=number, part_number=(code or f"STEP-PART-{key}")[:64],
                         description=(name or code or "STEP Component")[:255], quantity=quantity,
                         material=None, assembly_level=level, parent_item_number=parent))
        for child, count in children[key].items():
            emit(child, number, level + 1, count)

    for key in products:
        if key not in child_ids:
            emit(key, None, 0, 1)
    return rows, occurrence_count


def _split_statements(text: str):
    quoted, start, index = False, 0, 0
    while index < len(text):
        if text[index] == "'":
            if quoted and index + 1 < len(text) and text[index + 1] == "'":
                index += 2
                continue
            quoted = not quoted
        elif text[index] == ";" and not quoted:
            yield text[start:index]
            start = index + 1
        index += 1
