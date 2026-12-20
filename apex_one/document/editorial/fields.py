"""`data-field` binding for template-engine documents: a strict port of the engine's bindFields().

The approved engine (`apex-document.js`) fills every element carrying `data-field="key"` (or `"key.N"` for an item
of an array field such as closingStatement) with the config value, replacing the element's content with one text
node. The element itself stays where the source put it, with its attributes. Here the values come from the
document definition (`document.fields` in the content YAML), and binding is strict where the engine was lenient:

- a field the engine does not know is an error (in the definition or in the markup);
- a field referenced by the markup but missing from the definition is an error;
- a referenced value that is empty, or an array index out of range, is an error: no silently empty text.

Binding runs at compile time, before bidi isolation, exactly the engine's order (bindFields, then autoIsolate)."""

from __future__ import annotations

from bs4 import NavigableString, Tag

# The engine's bindable config keys (DEFAULTS in apex-document.js minus behaviour switches such as dir/watermark).
ENGINE_TEXT_FIELDS = frozenset({"documentTitle", "documentSubtitle", "programName", "year", "deadline", "country",
                                "runningHeader", "brand"})
ENGINE_LIST_FIELDS = frozenset({"closingStatement"})
ENGINE_FIELDS = ENGINE_TEXT_FIELDS | ENGINE_LIST_FIELDS


class FieldBindingError(ValueError):
    """A data-field cannot be resolved deterministically."""


def validate_fields(fields: dict) -> None:
    unknown = sorted(set(fields) - ENGINE_FIELDS)
    if unknown:
        raise FieldBindingError(f"unknown field(s) in the document definition: {unknown}")
    for k, v in fields.items():
        if k in ENGINE_LIST_FIELDS:
            if not (isinstance(v, list) and all(isinstance(x, str) for x in v)):
                raise FieldBindingError(f"field {k} must be a list of strings")
        elif not isinstance(v, str):
            raise FieldBindingError(f"field {k} must be a string")


def resolve(fields: dict, ref: str) -> str:
    key, dot, idx = ref.partition(".")
    if key not in ENGINE_FIELDS:
        raise FieldBindingError(f'data-field="{ref}": unknown field {key!r}')
    if key not in fields:
        raise FieldBindingError(f'data-field="{ref}": required field {key!r} is missing from the document definition')
    v = fields[key]
    if key in ENGINE_LIST_FIELDS:
        if not dot or not idx.isdigit():
            raise FieldBindingError(f'data-field="{ref}": list field {key!r} needs an index ("{key}.0")')
        if int(idx) >= len(v):
            raise FieldBindingError(f'data-field="{ref}": index {idx} out of range ({len(v)} items)')
        v = v[int(idx)]
    elif dot:
        raise FieldBindingError(f'data-field="{ref}": {key!r} is not a list field')
    if not v.strip():
        raise FieldBindingError(f'data-field="{ref}": value is empty')
    return v


def bind_fields(root: Tag, fields: dict) -> int:
    """Fill every `[data-field]` under `root` in place. Returns the number of elements bound."""
    validate_fields(fields)
    n = 0
    for el in root.select("[data-field]"):
        value = resolve(fields, el["data-field"])
        el.clear()
        el.append(NavigableString(value))
        n += 1
    return n


def referenced_fields(root: Tag) -> list[str]:
    return [el["data-field"] for el in root.select("[data-field]")]
