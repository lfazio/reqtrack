"""Interface graphique tkinter de REQTRACK (SDD_REQTRACK_FR_0430_a à SDD_REQTRACK_FR_0530_a).

Seul ce paquet importe tkinter. Les traitements longs (analyse, rapports, extraction d'essai)
s'exécutent dans des fils séparés ; les onglets n'accèdent aux documents qu'en lecture, par
l'intermédiaire du résultat d'analyse ou du registre d'extracteurs.
"""
