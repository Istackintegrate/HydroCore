"""Builds an OpenAPI 3.1 document from the route registry and Pydantic schemas."""

from __future__ import annotations

import re
from typing import Any

from app.core.routing import AUTHENTICATED, PUBLIC, RouteSpec

_PATH_PARAM = re.compile(r"<(?:(\w+):)?(\w+)>")


def _path(rule: str) -> tuple[str, list[dict[str, Any]]]:
    params = []
    for converter, name in _PATH_PARAM.findall(rule):
        params.append({"name": name, "in": "path", "required": True,
                       "schema": {"type": "integer" if converter == "int" else "string"}})
    return _PATH_PARAM.sub(r"{\2}", rule) or "/", params


def build_openapi(routes: list[RouteSpec]) -> dict[str, Any]:
    paths: dict[str, dict[str, Any]] = {}
    components: dict[str, Any] = {}
    error = {"$ref": "#/components/schemas/Error"}
    for spec in routes:
        path, params = _path(spec.rule)
        op: dict[str, Any] = {"summary": spec.summary, "tags": [spec.tag], "parameters": list(params)}
        if spec.permission != PUBLIC:
            op["security"] = [{"bearerAuth": []}]
            op["x-required-permission"] = None if spec.permission == AUTHENTICATED else spec.permission
        if spec.query is not None:
            schema = spec.query.model_json_schema()
            for name, prop in schema.get("properties", {}).items():
                op["parameters"].append({"name": name, "in": "query", "required": name in schema.get("required", []),
                                         "schema": prop})
        if spec.body is not None:
            schema = spec.body.model_json_schema(ref_template="#/components/schemas/{model}")
            components.update(schema.pop("$defs", {}))
            components[spec.body.__name__] = schema
            op["requestBody"] = {"required": True, "content": {"application/json": {
                "schema": {"$ref": f"#/components/schemas/{spec.body.__name__}"}}}}
        responses: dict[str, Any] = {}
        if spec.status == 204:
            responses["204"] = {"description": "No content"}
        elif spec.response is not None:
            schema = spec.response.model_json_schema(ref_template="#/components/schemas/{model}")
            components.update(schema.pop("$defs", {}))
            name = spec.response.__name__
            components[name] = schema
            responses[str(spec.status)] = {"description": "Success", "content": {"application/json": {
                "schema": {"$ref": f"#/components/schemas/{name}"}}}}
        else:
            responses[str(spec.status)] = {"description": "Success"}
        for code, text in (("400", "Bad request"), ("401", "Not signed in"), ("403", "Not permitted"),
                           ("404", "Not found"), ("409", "Conflict"), ("422", "Validation or business rule failed"),
                           ("429", "Rate limited")):
            responses[code] = {"description": text, "content": {"application/json": {"schema": error}}}
        paths.setdefault(path, {})[spec.method.lower()] = op
    components["Error"] = {
        "type": "object", "required": ["error"],
        "properties": {"error": {"type": "object", "required": ["code", "message"], "properties": {
            "code": {"type": "string"}, "message": {"type": "string"}, "details": {}}}},
    }
    return {
        "openapi": "3.1.0",
        "info": {"title": "WATERFLOW AI API", "version": "1.0.0",
                 "description": "Sachet water factory ERP. Money is integer kobo; quantities are integers."},
        "paths": paths,
        "components": {"schemas": components,
                       "securitySchemes": {"bearerAuth": {"type": "http", "scheme": "bearer", "bearerFormat": "JWT"}}},
    }
