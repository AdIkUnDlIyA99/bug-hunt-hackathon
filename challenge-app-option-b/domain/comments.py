"""Comment body validation."""

from __future__ import annotations

from http.middleware.validate import _js_nullish_string, http_error


def validate_comment_body(body: object) -> str:
    trimmed = _js_nullish_string(body).strip()
    if len(trimmed) < 1:
        raise http_error(400, "body_required", "Comments need a body.")
    if len(trimmed) > 2000:
        raise http_error(400, "body_too_long", "Comments are capped at 2000 characters.")
    return trimmed
