"""Exécution en arrière-plan (SDD_REQTRACK_FR_0430_a).

Les fils ne touchent jamais aux widgets : ils déposent des messages dans une ``queue.Queue``
que l'application vide toutes les 100 ms (``App._poll``) :

* ``("progress", pct, msg)`` — avancement de l'analyse ;
* ``("done", valeur)`` — fin normale ;
* ``("error", exception)`` — échec (``AnalysisCancelled`` en cas d'annulation).

Tant qu'un fil travaille, l'intervalle de bascule du GIL est réduit (``FAST_SWITCH_S``) : le fil
principal reprend la main en moins d'une milliseconde après chaque appel à Tcl, au lieu d'attendre
l'intervalle par défaut (5 ms, arrondi à la résolution de l'horloge, environ 15 ms, sous Windows).

Les objets qui existent au démarrage du premier fil sont gelés (``gc.freeze``) jusqu'à la fin du
dernier : IHM, projet, résultat précédent. Une collecte complète du ramasse-miettes s'exécute dans
le fil qui alloue et garde le GIL. Elle ne parcourt alors que les objets créés par l'analyse, au
lieu de tout le tas. Sur un tas de 200 000 objets, la pire pause passe de 80 ms à 10 ms. Le modèle
ne forme pas de cycles : un objet gelé devenu inutile est libéré par le comptage de références.

Chaque fil abaisse enfin sa propre priorité (``system.lower_thread_priority``). Quand le
processeur est disputé, l'interface et le serveur de fenêtres passent devant le travail de
fond : sur macOS, le redimensionnement pendant l'analyse dépassait 200 ms alors qu'il prend 40 ms
au repos.
"""
from __future__ import annotations

import copy
import gc
import queue
import sys
import threading
from typing import Callable

from .. import system
from ..core.analysis import analyse
from ..log import logger


FAST_SWITCH_S = 0.0005
_switch_lock = threading.Lock()
_switch_state = {"active": 0, "saved": None}


def _busy(delta: int) -> None:
    """Compte les fils actifs. Tant qu'il y en a, l'intervalle de bascule du GIL est réduit et
    les objets antérieurs au premier fil sont gelés pour le ramasse-miettes."""
    with _switch_lock:
        if delta > 0 and _switch_state["active"] == 0:
            _switch_state["saved"] = sys.getswitchinterval()
            sys.setswitchinterval(min(_switch_state["saved"], FAST_SWITCH_S))
            gc.freeze()
        _switch_state["active"] += delta
        if delta < 0 and _switch_state["active"] == 0:
            sys.setswitchinterval(_switch_state["saved"])
            gc.unfreeze()


class _Worker:
    """Fil démon et file de messages communs aux deux exécuteurs."""

    def __init__(self) -> None:
        self.queue: queue.Queue = queue.Queue()
        self.thread = threading.Thread(target=self._guarded, daemon=True)
        self.finished = False

    def start(self) -> "_Worker":
        _busy(+1)
        try:
            self.thread.start()
        except BaseException:
            _busy(-1)
            raise
        return self

    @property
    def running(self) -> bool:
        return self.thread.is_alive()

    def _guarded(self) -> None:
        try:
            system.lower_thread_priority()      # l'interface passe devant le travail de fond
            value = self._run()
        except Exception as exc:        # tout échec remonte à l'IHM sous forme de message
            logger.debug("tâche en échec", exc_info=True)
            self.queue.put(("error", exc))
        else:
            self.queue.put(("done", value))
        finally:
            _busy(-1)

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
