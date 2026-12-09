"""Hiérarchie d'exceptions de REQTRACK (SDD_REQTRACK_NFR_0060_a)."""
from __future__ import annotations


class ReqtrackError(Exception):
    """Erreur de base de l'outil."""


class ProjectError(ReqtrackError):
    """Erreur de contenu ou de structure d'un fichier projet."""

    def __init__(self, message: str, key_path: str = "") -> None:
        self.key_path = key_path
        self.message = message
        super().__init__(f"{key_path} : {message}" if key_path else message)


class RuleError(ReqtrackError):
    """Règle de capture invalide (syntaxe ou groupes nommés manquants)."""

    def __init__(self, message: str, doc_type: str = "", rule: str = "",
                 position: int | None = None) -> None:
        self.doc_type = doc_type
        self.rule = rule
        self.position = position
        self.message = message
        where = ".".join(p for p in (doc_type, rule) if p)
        pos = f" (position {position})" if position is not None else ""
        super().__init__(f"{where} : {message}{pos}" if where else f"{message}{pos}")


class ExtractionError(ReqtrackError):
    """Document absent, illisible ou de format non pris en charge."""

    def __init__(self, message: str, path: str = "") -> None:
        self.path = path
        self.message = message
        super().__init__(f"{path} : {message}" if path else message)


class MissingDependencyError(ReqtrackError):
    """Bibliothèque tierce absente."""


class ReportError(ReqtrackError):
    """Erreur lors de la construction ou du rendu d'un rapport."""


class AnalysisCancelled(ReqtrackError):
    """Analyse interrompue à la demande de l'utilisateur."""


class ProtectedPathError(ReqtrackError):
    """Écriture refusée : la destination est un document source protégé ou un fichier existant."""

    def __init__(self, message: str, path: str = "") -> None:
        self.path = path
        self.message = message
        super().__init__(f"{path} : {message}" if path else message)
