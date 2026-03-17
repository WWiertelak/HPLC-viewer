"""Optional AI-based grouping and ordering for sample names."""

from __future__ import annotations

import dataclasses
import json
import os
from collections import Counter
from functools import lru_cache
from typing import Any

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

MODEL = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")
REASONING_MODEL_PREFIXES = ("o1", "o3", "o4", "gpt-5")
SYSTEM_PROMPT = (
    "You are an expert lab assistant for HPLC sample naming cleanup. "
    "Group similar sample names and return a strict sort order for the UI. "
    "Sort order (mandatory): 1) WT (wild-type, kontrola) samples first, "
    "2) then KO (knockout, e.g. A2KO) samples, 3) then by experimental condition. "
    "Within each of these, sort by replicate number (powt 1, powt 2, powt 3...). "
    "global_order must list every input name exactly once in this order."
)
GROUPING_SCHEMA_PROPERTIES = {
    "groups": {
        "type": "array",
        "items": {
            "type": "object",
            "properties": {
                "group_name": {"type": "string"},
                "reason": {"type": "string"},
                "items": {
                    "type": "array",
                    "items": {"type": "string"},
                },
            },
            "required": ["group_name", "reason", "items"],
            "additionalProperties": False,
        },
    },
    "global_order": {
        "type": "array",
        "items": {"type": "string"},
    },
}


def _dataclass_to_properties(schema_type: type) -> dict[str, Any]:
    """Convert a simple dataclass into JSON schema properties."""
    if not dataclasses.is_dataclass(schema_type):
        raise TypeError("schema_type must be a dataclass type")

    type_map = {
        str: {"type": "string"},
        int: {"type": "integer"},
        float: {"type": "number"},
        bool: {"type": "boolean"},
        list[str]: {"type": "array", "items": {"type": "string"}},
    }
    properties: dict[str, Any] = {}
    for f in dataclasses.fields(schema_type):
        properties[f.name] = type_map.get(f.type, {"type": "string"})
    return properties


@lru_cache(maxsize=1)
def _get_client() -> OpenAI:
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is missing.")
    return OpenAI(api_key=api_key)


def is_ai_available() -> bool:
    return bool(os.getenv("OPENAI_API_KEY", "").strip())


def chat(
    prompt: str,
    schema: type | dict | None = None,
    *,
    system: str | None = None,
    model: str = MODEL,
    reasoning_effort: str | None = None,
) -> dict | str:
    """
    Calls the OpenAI Responses API using the SDK.

    Args:
        prompt: User message sent to the model.
        schema: Optional schema for structured output. Accepts either a dataclass
                type or a raw JSON Schema properties dict. If provided, the response
                is guaranteed to match the schema.
        system: Optional system instruction for the model.
        model: OpenAI model to use.
        reasoning_effort: Optional reasoning effort for reasoning models.

    Returns:
        dict matching the schema if schema is provided, otherwise a plain str.
    """
    params: dict[str, Any] = {
        "model": model,
        "input": [{"role": "user", "content": prompt}],
    }

    if system:
        params["instructions"] = system

    if (
        reasoning_effort is not None
        and reasoning_effort != "none"
        and any(model.startswith(prefix) for prefix in REASONING_MODEL_PREFIXES)
    ):
        params["reasoning"] = {"effort": reasoning_effort}

    if schema is not None:
        if dataclasses.is_dataclass(schema):
            properties = _dataclass_to_properties(schema)
        else:
            properties = schema

        params["text"] = {
            "format": {
                "type": "json_schema",
                "name": "response",
                "strict": True,
                "schema": {
                    "type": "object",
                    "properties": properties,
                    "required": list(properties.keys()),
                    "additionalProperties": False,
                },
            }
        }

    try:
        response = _get_client().responses.create(**params)
    except Exception as e:
        raise RuntimeError(f"OpenAI API error: {e}") from e

    text = getattr(response, "output_text", "")
    if not text and hasattr(response, "output"):
        for item in response.output:
            if getattr(item, "type", None) == "message":
                for part in getattr(item, "content", []):
                    if getattr(part, "type", None) == "output_text":
                        text = getattr(part, "text", "")
                        break
                if text:
                    break

    return json.loads(text) if schema is not None else text


def _safe_default(names: list[str], error: str | None = None) -> dict[str, Any]:
    return {
        "groups": [{"group_name": "all_samples", "reason": "fallback", "items": names}],
        "global_order": names,
        "used_ai": False,
        "error": error or "",
    }


def _coerce_order_to_input(input_names: list[str], suggested_order: list[str]) -> list[str]:
    """
    Align AI order with original names, preserving duplicates and unknown handling.
    """
    original_counter = Counter(input_names)
    result: list[str] = []

    for name in suggested_order:
        if original_counter[name] > 0:
            result.append(name)
            original_counter[name] -= 1

    for name in input_names:
        if original_counter[name] > 0:
            result.append(name)
            original_counter[name] -= 1
    return result


def group_and_sort_sample_names(names: list[str], model: str = MODEL) -> dict[str, Any]:
    """
    Group and order sample names with AI.
    Falls back to input order on any API/validation error.
    """
    clean_names = [str(n).strip() for n in names if str(n).strip()]
    if not clean_names:
        return _safe_default([])
    if not is_ai_available():
        return _safe_default(clean_names, "OPENAI_API_KEY is missing.")

    prompt = (
        "Task: Group and sort HPLC sample names. Return global_order in this exact sort order:\n\n"
        "1) WT first (wild-type, kontrola, control) — all WT samples before any KO.\n"
        "2) Then KO (knockout, e.g. A2KO, KO) — all KO samples next.\n"
        "3) Then by condition (e.g. GAL, treatment) if applicable.\n"
        "4) Within each group, sort by replicate: powt 1, powt 2, powt 3...\n\n"
        "Rules: Use original names exactly (no edits). Include every name exactly once in global_order. "
        "Groups can describe the logic; global_order must follow the order above.\n\n"
        "Example: '2.1 MLukasik NGLIK mannozydaza powt 1 WT kontrola' -> WT group; "
        "'11.1 MLukasik NGLIK mannozydaza powt 3 A2KO GAL' -> KO group, condition GAL.\n\n"
        f"Input sample names (JSON list):\n{json.dumps(clean_names, ensure_ascii=True)}\n"
    )

    try:
        payload = chat(
            prompt=prompt,
            schema=GROUPING_SCHEMA_PROPERTIES,
            system=SYSTEM_PROMPT,
            model=model,
        )
        if not isinstance(payload, dict):
            return _safe_default(clean_names, "Invalid AI response payload type.")

        groups = payload.get("groups")
        suggested_order = payload.get("global_order")
        if not isinstance(groups, list) or not isinstance(suggested_order, list):
            return _safe_default(clean_names, "AI response missing groups/global_order.")

        final_order = _coerce_order_to_input(clean_names, [str(x) for x in suggested_order])
        return {
            "groups": groups,
            "global_order": final_order,
            "used_ai": True,
            "error": "",
        }
    except Exception as exc:
        return _safe_default(clean_names, str(exc))
