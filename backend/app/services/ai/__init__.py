"""Gemini multimodal AI client and drawing analysis services."""

from app.services.ai.drawing_ai import (
    GeminiDetectedObject,
    RevisionAiSummary,
    detect_floorplan_objects_with_gemini,
    extract_engineering_fields_with_gemini,
    summarize_revision_diff_with_gemini,
)
from app.services.ai.gemini_client import (
    GeminiClient,
    GeminiImageInput,
    GeminiNotConfiguredError,
    GeminiRateLimitError,
    GeminiServiceError,
)

__all__ = [
    "GeminiClient",
    "GeminiDetectedObject",
    "GeminiImageInput",
    "GeminiNotConfiguredError",
    "GeminiRateLimitError",
    "GeminiServiceError",
    "RevisionAiSummary",
    "detect_floorplan_objects_with_gemini",
    "extract_engineering_fields_with_gemini",
    "summarize_revision_diff_with_gemini",
]
