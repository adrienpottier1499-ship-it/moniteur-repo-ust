"""
Moniteur repo UST - la routine du matin en une seule commande (étapes 4e et 5a).

Enchaîne, dans l'ordre :
  1. etape2_historique.py   télécharge les nouvelles données (Fed NY, Trésor, FRED)
  2. etape3_calculs.py      calcule les indicateurs et les alertes
  3. etape3_calendrier.py   prépare les dates à risque (TreasuryDirect)
  4. etape3_bulletin.py     affiche le bulletin dans le Terminal
  5. etape4_page.py         génère moniteur.html
puis ouvre la page dans le navigateur.

Si une étape échoue, la suite s'arrête : on ne génère pas une page à partir de
données incomplètes, et le message dit quelle étape a cassé.

Chaque lancement écrit tout ce qui s'est passé dans logs/AAAA-MM-JJ.log
(les journaux de plus de 30 jours sont supprimés automatiquement).

Lancer dans le Terminal :
    cd ~/Desktop/Perso/JARVIS/"Moniteur Repo"
    python3 lancer.py                 # tout, puis ouvre la page
    python3 lancer.py --sans-ouvrir   # tout, sans ouvrir la page
    python3 lancer.py --auto          # mode automatique : pas de page, tout va dans le journal
Ou double-cliquer sur « Moniteur.command » dans le Finder.
"""

import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

DOSSIER = Path(__file__).parent
DOSSIER_LOGS = DOSSIER / "logs"
DUREE_CONSERVATION_LOGS = timedelta(days=30)

# Notification macOS à la fin du mode automatique : désactivée (choix de l'utilisateur).
# Pour la réactiver : mettre True, et autoriser « Éditeur de script » dans
# Réglages Système → Notifications (c'est par lui que passent les notifications).
NOTIFICATIONS = False

ETAPES = [
    ("Téléchargement des données", "etape2_historique.py"),
    ("Indicateurs et alertes", "etape3_calculs.py"),
    ("Dates à risque", "etape3_calendrier.py"),
    ("Bulletin du jour", "etape3_bulletin.py"),
    ("Page HTML", "etape4_page.py"),
]

# Ces étapes affichent beaucoup de détails de contrôle : à l'écran, on ne montre que
# leur résumé (le journal, lui, garde tout). Le bulletin est affiché en entier.
RESUME_SEULEMENT = {"etape3_calculs.py", "etape3_calendrier.py"}


class Sortie:
    """Écrit à la fois à l'écran et dans le journal du jour."""

    def __init__(self):
        DOSSIER_LOGS.mkdir(exist_ok=True)
        self.chemin = DOSSIER_LOGS / f"{datetime.now():%Y-%m-%d}.log"
        # « a » = on ajoute à la fin : plusieurs lancements le même jour vont dans le même fichier
        self.journal = open(self.chemin, "a", encoding="utf-8")
        self.journal.write(f"\n{'=' * 70}\nLancement du {datetime.now():%d/%m/%Y à %H:%M:%S}\n{'=' * 70}\n")

    def ecran_et_journal(self, texte=""):
        print(texte, flush=True)
        self.journal.write(texte + "\n")
        self.journal.flush()

    def journal_seulement(self, texte):
        self.journal.write(texte + ("" if texte.endswith("\n") else "\n"))
        self.journal.flush()


def nettoyer_vieux_journaux():
    limite = datetime.now() - DUREE_CONSERVATION_LOGS
    for fichier in DOSSIER_LOGS.glob("*.log"):
        if datetime.fromtimestamp(fichier.stat().st_mtime) < limite:
            fichier.unlink()


def lancer_etape(sortie, numero, titre, script):
    """Lance un script avec le même Python que celui-ci. Renvoie True si tout va bien."""
    sortie.ecran_et_journal(f"\n[{numero}/{len(ETAPES)}] {titre} ({script})")
    debut = time.time()
    resultat = subprocess.run([sys.executable, script], cwd=DOSSIER, capture_output=True, text=True)
    duree = time.time() - debut

    # Le journal garde toujours la sortie complète, erreurs comprises
    sortie.journal_seulement(resultat.stdout)
    if resultat.stderr:
        sortie.journal_seulement("--- erreurs ---\n" + resultat.stderr)

    if resultat.returncode != 0:
        if script not in RESUME_SEULEMENT:
            print(resultat.stdout, end="")
        sortie.ecran_et_journal(f"      ÉCHEC après {duree:.0f} s.")
        if resultat.stderr:
            # Les dernières lignes de l'erreur suffisent en général à comprendre
            print("      " + "\n      ".join(resultat.stderr.strip().splitlines()[-6:]))
        return False

    if script in RESUME_SEULEMENT:
        # Une seule ligne utile à l'écran : la dernière ligne « -> enregistré dans ... »
        lignes = [l for l in resultat.stdout.splitlines() if l.strip().startswith("->")]
        print(f"      ok en {duree:.0f} s " + (lignes[-1].strip() if lignes else ""))
    else:
        print(resultat.stdout, end="")
        print(f"      ok en {duree:.0f} s")
    sortie.journal_seulement(f"      ok en {duree:.0f} s")
    return True


def resume_du_jour():
    """Une phrase pour la notification : le verdict et l'alerte la plus grave."""
    from etape3_bulletin import alertes_du_jour, lire, verdict
    from etape4_page import trier_alertes, valeur_alerte

    t = lire("indicateurs").set_index("date")
    du_jour = alertes_du_jour(t, lire("alertes"))
    mot = verdict(du_jour)
    if du_jour.empty:
        return mot, "Aucune alerte sur les dernières publications."
    alertes = trier_alertes(du_jour)
    premiere = alertes.iloc[0]
    texte = f"{premiere['alerte']} : {valeur_alerte(premiere)}"
    if len(alertes) > 1:
        texte += f" (+{len(alertes) - 1} autre{'s' if len(alertes) > 2 else ''})"
    return mot, texte


def notifier(titre, message):
    """Notification macOS (via AppleScript). Les guillemets sont neutralisés."""
    propre = lambda s: s.replace("\\", "").replace('"', "'")  # noqa: E731
    script = f'display notification "{propre(message)}" with title "{propre(titre)}" sound name "Glass"'
    subprocess.run(["osascript", "-e", script], capture_output=True)


if __name__ == "__main__":
    mode_auto = "--auto" in sys.argv
    ouvrir = not mode_auto and "--sans-ouvrir" not in sys.argv
    sortie = Sortie()
    nettoyer_vieux_journaux()

    for numero, (titre, script) in enumerate(ETAPES, start=1):
        if not lancer_etape(sortie, numero, titre, script):
            sortie.ecran_et_journal(f"\nArrêt : l'étape « {titre} » a échoué, les suivantes ne sont pas lancées.")
            sortie.ecran_et_journal("La page de la veille (moniteur.html) n'a pas été modifiée.")
            sortie.ecran_et_journal(f"Détails dans le journal : {sortie.chemin}")
            print("Copie ce message et envoie-le à Claude.\n")
            if mode_auto and NOTIFICATIONS:
                notifier("Moniteur repo UST : ÉCHEC", f"Étape « {titre} » en échec. Voir logs/{sortie.chemin.name}")
            sys.exit(1)

    page = DOSSIER / "moniteur.html"
    mot, texte = resume_du_jour()
    sortie.ecran_et_journal(f"\nTout est à jour. Verdict : {mot} — {texte}")
    sortie.ecran_et_journal(f"Page : {page}")
    sortie.ecran_et_journal(f"Journal : {sortie.chemin}")
    if mode_auto and NOTIFICATIONS:
        notifier(f"Repo UST : {mot}", texte)
    if ouvrir:
        subprocess.run(["open", str(page)])   # « open » : commande macOS pour ouvrir un fichier
