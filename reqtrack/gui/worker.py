"""Exécution en arrière-plan (SDD_REQTRACK_FR_0430_a).

Les fils ne touchent jamais aux widgets : ils déposent des messages dans une ``queue.Queue``
que l'application vide toutes les 100 ms (``App._poll``) :

* ``("progress", pct, msg)`` — avancement de l'analyse ;
* ``("done", valeur)`` — fin normale ;
* ``("error", exception)`` — échec (``AnalysisCancelled`` en cas d'annulation).
"""
from __future__ import annotations

import copy
import queue
import threading
from typing import Callable

from ..core.analysis import analyse
from ..log import logger


class _Worker:
    """Fil démon et file de messages communs aux deux exécuteurs."""

    def __init__(self) -> None:
        self.queue: queue.Queue = queue.Queue()
        self.thread = threading.Thread(target=self._guarded, daemon=True)
        self.finished = False

    def start(self) -> "_Worker":
        self.thread.start()
        return self

    @property
    def running(self) -> bool:
        return self.thread.is_alive()

    def _guarded(self) -> None:
        try:
            value = self._run()
        except Exception as exc:        # tout échec remonte à l'IHM sous forme de message
            logger.debug("tâche en échec", exc_info=True)
            self.queue.put(("error", exc))
        else:
            self.queue.put(("done", value))

    def _run(self):                     # pragma: no cover - redéfini
        raise NotImplementedError

    def poll(self) -> list[tuple]:
        """Messages disponibles, sans attente ; marque l'exécuteur terminé après done/error."""
        messages = []
        while True:
            try:
                message = self.queue.get_nowait()
            except queue.Empty:
                break
            messages.append(message)
            if message[0] in ("done", "error"):
                self.finished = True
        return messages


class AnalysisWorker(_Worker):
    """Analyse d'une copie du projet : l'utilisateur peut continuer à éditer pendant l'analyse."""

    def __init__(self, project, use_cache: bool = True, analyse_func: Callable = analyse) -> None:
        super().__init__()
        self.project = copy.deepcopy(project)
        self.use_cache = use_cache
        self.analyse_func = analyse_func
        self.cancel_event = threading.Event()

    def cancel(self) -> None:
        self.cancel_event.set()

    def _progress(self, pct: float, msg: str) -> None:
        self.queue.put(("progress", pct, msg))

    def _run(self):
        return self.analyse_func(self.project, progress=self._progress, cancel=self.cancel_event,
                                 use_cache=self.use_cache)


class TaskWorker(_Worker):
    """Tâche quelconque (génération de rapport, essai d'un type, conversion JUnit…)."""

    def __init__(self, func: Callable, *args, **kwargs) -> None:
        super().__init__()
        self.func, self.args, self.kwargs = func, args, kwargs

    def _run(self):
        return self.func(*self.args, **self.kwargs)
