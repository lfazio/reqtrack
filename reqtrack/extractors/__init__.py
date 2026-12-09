"""Extraction du texte des documents (registre extensible d'extracteurs)."""
from __future__ import annotations

from .base import (ExtractorInfo, extract, extractor_names, get_extractor, register_extractor,
                   supported_extensions)
from .docx_ext import extract_docx
from .junit_ext import extract_junit
from .pdf_ext import extract_pdf
from .text_ext import extract_text

register_extractor("docx", [".docx"], extract_docx)
register_extractor("pdf", [".pdf"], extract_pdf)
register_extractor("text", [".md", ".markdown", ".txt", ".rst", ".csv"], extract_text)
register_extractor("junit", [".xml"], extract_junit)

__all__ = ["ExtractorInfo", "extract", "extractor_names", "get_extractor", "register_extractor",
           "supported_extensions"]
