"""Validador mínimo de JSON Schema (subconjunto usado pelos contratos do projeto).

Cobre: $ref local, type (incl. lista e null), enum, required, properties,
additionalProperties false, items, pattern, minimum/maximum, minItems/maxItems,
minLength/maxLength. Palavra-chave fora do subconjunto falha alto, para o teste não
aceitar um esquema que ele não sabe conferir.
"""

import re
from collections.abc import Mapping
from typing import Any

_KNOWN = {
    "$ref", "type", "enum", "required", "properties", "additionalProperties", "items",
    "pattern", "minimum", "maximum", "minItems", "maxItems", "minLength", "maxLength",
    "description", "default", "title", "$schema", "$id",
}  # fmt: skip
_TYPES: dict[str, tuple[type, ...]] = {
    "object": (dict,),
    "array": (list,),
    "string": (str,),
    "integer": (int,),
    "number": (int, float),
    "boolean": (bool,),
}


def _resolve(ref: str, root: Mapping[str, Any]) -> Mapping[str, Any]:
    if not ref.startswith("#/"):
        raise ValueError(f"$ref não local: {ref}")
    node: Any = root
    for part in ref[2:].split("/"):
        node = node[part]
    return node  # type: ignore[no-any-return]


def _type_ok(value: object, name: str) -> bool:
    if name == "null":
        return value is None
    if isinstance(value, bool) and name in {"integer", "number"}:
        return False
    return isinstance(value, _TYPES[name])


def _object(value: dict[str, Any], schema: Mapping[str, Any], root: Mapping[str, Any],
            path: str) -> list[str]:  # fmt: skip
    out = [f"{path}: falta {k}" for k in schema.get("required", []) if k not in value]
    props = schema.get("properties", {})
    if schema.get("additionalProperties") is False:
        out += [f"{path}: campo não declarado {k}" for k in value if k not in props]
    for k, sub in props.items():
        if k in value:
            out += errors(value[k], sub, root, f"{path}.{k}")
    return out


def _array(value: list[Any], schema: Mapping[str, Any], root: Mapping[str, Any],
           path: str) -> list[str]:  # fmt: skip
    out = []
    if len(value) < schema.get("minItems", 0) or len(value) > schema.get("maxItems", 10**9):
        out.append(f"{path}: tamanho de lista fora do limite")
    if "items" in schema:
        for i, item in enumerate(value):
            out += errors(item, schema["items"], root, f"{path}[{i}]")
    return out


def _scalar(value: object, schema: Mapping[str, Any], path: str) -> list[str]:
    out = []
    if isinstance(value, str):
        if "pattern" in schema and not re.search(schema["pattern"], value):
            out.append(f"{path}: não casa {schema['pattern']}")
        if not schema.get("minLength", 0) <= len(value) <= schema.get("maxLength", 10**9):
            out.append(f"{path}: comprimento fora do limite")
    if isinstance(value, int | float) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            out.append(f"{path}: abaixo do mínimo")
        if "maximum" in schema and value > schema["maximum"]:
            out.append(f"{path}: acima do máximo")
    return out


def errors(value: object, schema: Mapping[str, Any], root: Mapping[str, Any],
           path: str = "$") -> list[str]:  # fmt: skip
    unknown = set(schema) - _KNOWN
    if unknown:
        raise ValueError(f"{path}: palavras-chave não suportadas: {sorted(unknown)}")
    if "$ref" in schema:
        return errors(value, _resolve(schema["$ref"], root), root, path)
    if "type" in schema:
        names = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(_type_ok(value, n) for n in names):
            return [f"{path}: tipo {type(value).__name__} fora de {names}"]
    out: list[str] = []
    if "enum" in schema and value not in schema["enum"]:
        out.append(f"{path}: {value!r} fora do enum")
    if isinstance(value, dict):
        out += _object(value, schema, root, path)
    if isinstance(value, list):
        out += _array(value, schema, root, path)
    return out + _scalar(value, schema, path)
