# As Above, So Below. As Within, So Without.
# The Future Dictates the Past and the Past is Always Present.

"""Sampler-enforced JSON schemas for the vault's LLM JSON paths (L1).

The vault has exactly two LLM JSON paths, and both used to enforce
"valid JSON" only, then rely on post-parse validation (M28):

* the cue-sheet path — ``tools.audio_studio_tools._ollama_generate``
  sent Ollama's legacy ``"format": "json"``;
* the chat path — ``studio_service.android_apk_bundle._ollama_chat``
  sent OpenAI-compatible ``response_format: {"type": "json_object"}``
  for the palette call site and the forge-plan call site
  (``studio_service.image_forge.plan_assets``). The SVG-emblem call
  site wants free text, not JSON, and takes no schema.

This module is the single home for the three per-call-site schemas
(the plan text's "shared schema module" choice). Each schema is a
plain JSON Schema dict, stdlib-only — no ``jsonschema`` dependency
(the package is not installed, and the test-runner decision D12
belongs to Glenn). The shapes are taken from the live code paths that
consume them, so the sampler enforces exactly what the consumers
already accept:

* palette — the keys ``expand_brief_via_local_llm`` reads, with the
  shared hex validator's shape (M27: 6 hex digits, optional ``#``)
  and the 60-char tagline the prompt asks for;
* forge plan — ``plan_assets``' cleaning bounds (sprites 2-16
  frames, backgrounds 256-2560 px, at most 4 items per list);
* cue sheet — ``_sanitize_cues``' roles/buses and the prompt's
  peak (-6..-1 dB) / fade (0..10 ms) bounds.

Enforcement is at the sampler: ``_ollama_generate`` passes the
cue-sheet schema as Ollama ``format`` (Ollama accepts a full schema
object there, not just ``"json"``), and ``_ollama_chat`` passes
``response_format: {"type": "json_schema", ...}`` when a schema is
supplied. The M28 strict post-parse, the per-field validators, and
the deterministic fallback are untouched — the schema is the first
gate, not the only gate, so a model that still returns
valid-JSON-wrong-shape falls back exactly as before.

``validate_against_schema`` is the stdlib validator used by the
tests: it checks a decoded value against one of these schemas and
returns a list of human-readable errors (``[]`` is conformant). It
is deliberately test-side support, not a production gate — adding a
strict production-side rejection would change M28's partial-apply
behaviour (e.g. a palette that supplies only ``primary`` and
``tagline`` is applied today), which the L1 plan keeps unchanged.
"""

from __future__ import annotations

import re

# The hex shape the shared M27 validator accepts: 6 hex digits with
# an optional leading "#".
_HEX_COLOR_PATTERN = r"^#?[0-9A-Fa-f]{6}$"
_SLUG_PATTERN = r"^[a-z0-9][a-z0-9_-]*$"


def _hex_color() -> dict:
    return {"type": "string", "pattern": _HEX_COLOR_PATTERN}


def _plan_item(extra: dict | None = None) -> dict:
    schema: dict = {
        "type": "object",
        "properties": {
            "name": {"type": "string", "pattern": _SLUG_PATTERN},
            "prompt": {"type": "string", "minLength": 1, "maxLength": 240},
        },
        "required": ["name", "prompt"],
        "additionalProperties": False,
    }
    if extra:
        schema["properties"].update(extra)
    return schema


PALETTE_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "primary": _hex_color(),
        "secondary": _hex_color(),
        "accent": _hex_color(),
        "highlight": _hex_color(),
        "mood": {"type": "string", "minLength": 1},
        # The palette prompt asks for max 60 chars; the manifest
        # clamps to the Play 80-char max as a second bound.
        "tagline": {"type": "string", "maxLength": 60},
    },
    "required": ["primary", "secondary", "accent", "highlight", "mood", "tagline"],
    "additionalProperties": False,
}

FORGE_PLAN_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "sprites": {
            "type": "array",
            "minItems": 1,
            "maxItems": 4,
            "items": _plan_item({"frames": {"type": "integer", "minimum": 2, "maximum": 16}}),
        },
        "backgrounds": {
            "type": "array",
            "minItems": 1,
            "maxItems": 4,
            "items": _plan_item(
                {
                    "width": {"type": "integer", "minimum": 256, "maximum": 2560},
                    "height": {"type": "integer", "minimum": 256, "maximum": 2560},
                }
            ),
        },
        "splash": {
            "type": "array",
            "minItems": 1,
            "maxItems": 4,
            "items": _plan_item(),
        },
        "ui": {
            "type": "array",
            "minItems": 1,
            "maxItems": 4,
            "items": _plan_item(),
        },
    },
    "required": ["sprites", "backgrounds", "splash", "ui"],
    "additionalProperties": False,
}

CUE_SHEET_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "cues": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string", "minLength": 1},
                    "source": {"type": "string", "minLength": 1},
                    "role": {
                        "type": "string",
                        "enum": ["sfx", "ui", "vox", "bgm", "ambience"],
                    },
                    "bus": {
                        "type": "string",
                        "enum": ["SFX", "VOX", "Music", "Ambience"],
                    },
                    "target_peak_db": {"type": "number", "minimum": -6.0, "maximum": -1.0},
                    "fade_ms": {"type": "integer", "minimum": 0, "maximum": 10},
                    "loop": {"type": "boolean"},
                },
                "required": ["id", "source", "role", "bus", "target_peak_db", "fade_ms", "loop"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["cues"],
    "additionalProperties": False,
}

# ``_ollama_chat`` names, one per json_mode call site.
SCHEMA_NAMES = {
    "palette": "forge_palette",
    "plan": "forge_plan",
}


def validate_against_schema(value: object, schema: dict, where: str = "$") -> list[str]:
    """Validate ``value`` against a JSON Schema dict (stdlib only).

    Supports the keywords these schemas use: ``type``, ``properties``,
    ``required``, ``additionalProperties``, ``enum``, ``pattern``,
    ``minLength``/``maxLength``, ``minimum``/``maximum``,
    ``minItems``/``maxItems``, ``items``. Returns a list of errors;
    ``[]`` means conformant. Unknown keywords are ignored. Note
    ``bool`` is not an ``integer``/``number`` here, matching JSON
    Schema semantics (Python ``bool`` subclasses ``int``).
    """
    errors: list[str] = []
    if not isinstance(schema, dict):
        return [f"{where}: schema must be an object"]
    schema_type = schema.get("type")
    if schema_type is not None:
        if schema_type == "integer":
            if not (isinstance(value, int) and not isinstance(value, bool)):
                return [f"{where}: expected integer, got {value!r}"]
        elif schema_type == "number":
            if not (isinstance(value, (int, float)) and not isinstance(value, bool)):
                return [f"{where}: expected number, got {value!r}"]
        elif schema_type == "string":
            if not isinstance(value, str):
                return [f"{where}: expected string, got {value!r}"]
        elif schema_type == "boolean":
            if not isinstance(value, bool):
                return [f"{where}: expected boolean, got {value!r}"]
        elif schema_type == "object":
            if not isinstance(value, dict):
                return [f"{where}: expected object, got {value!r}"]
        elif schema_type == "array":
            if not isinstance(value, list):
                return [f"{where}: expected array, got {value!r}"]
        else:
            return [f"{where}: unsupported schema type {schema_type!r}"]
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{where}: expected one of {schema['enum']!r}, got {value!r}")
    if isinstance(value, str):
        if "minLength" in schema and len(value) < schema["minLength"]:
            errors.append(f"{where}: string shorter than {schema['minLength']}")
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            errors.append(f"{where}: string longer than {schema['maxLength']}")
        if "pattern" in schema and not re.search(schema["pattern"], value):
            errors.append(f"{where}: {value!r} does not match {schema['pattern']!r}")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{where}: {value!r} below minimum {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(f"{where}: {value!r} above maximum {schema['maximum']}")
    if isinstance(value, list):
        if "minItems" in schema and len(value) < schema["minItems"]:
            errors.append(f"{where}: array shorter than {schema['minItems']} items")
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            errors.append(f"{where}: array longer than {schema['maxItems']} items")
        if "items" in schema:
            for index, item in enumerate(value):
                errors.extend(validate_against_schema(item, schema["items"], f"{where}[{index}]"))
    if isinstance(value, dict):
        properties = schema.get("properties", {})
        for key in schema.get("required", []):
            if key not in value:
                errors.append(f"{where}: missing required property {key!r}")
        for key, prop_schema in properties.items():
            if key in value:
                errors.extend(validate_against_schema(value[key], prop_schema, f"{where}.{key}"))
        if schema.get("additionalProperties") is False:
            for key in value:
                if key not in properties:
                    errors.append(f"{where}: unexpected property {key!r}")
    return errors
