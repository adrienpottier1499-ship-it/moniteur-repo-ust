"""
Moniteur repo UST - Étape 3e : bulletin du jour dans le Terminal.

Aperçu texte de la future page HTML. Il répond à la question :
« le financement en dollars est-il tendu ou détendu aujourd'hui, et pourquoi ? »

Il ne télécharge rien : il lit les fichiers préparés par les scripts précédents.
Ordre de lancement :
    cd ~/Desktop/Perso/JARVIS/"Moniteur Repo"
    python3 etape2_historique.py      # 1. données brutes
    python3 etape3_calculs.py         # 2. indicateurs et alertes
    python3 etape3_calendrier.py      # 3. dates à risque
    python3 etape3_bulletin.py        # 4. bulletin
"""

from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from etape3_calendrier import calendrier as regles_calendrier, ecart_ouvre

DOSSIER_DATA = Path(__file__).parent / "data"
LARGEUR = 78


def lire(nom):
    return pd.read_csv(DOSSIER_DATA / f"{nom}.csv", parse_dates=["date"])


def derniere(t, colonne):
    """Dernière valeur publiée d'une colonne, avec sa date (les séries n'ont pas toutes
    la même date de dernière publication : SOFR à J+1, opérations de la Fed le jour même)."""
    serie = t[colonne].dropna()
    return serie.index[-1], serie.iloc[-1]


def fleche(variation):
    if pd.isna(variation) or variation == 0:
        return "="
    return "▲" if variation > 0 else "▼"


def tuile(t, nom, colonne, unite, colonne_var=None, colonne_rang=None, decimales=2):
    """Une ligne du bulletin : valeur, variation du jour, rang dans l'année, date."""
    jour, valeur = derniere(t, colonne)
    texte = f"  {nom:<14}{valeur:>9.{decimales}f} {unite:<4}"
    if colonne_var:
        var = t.loc[jour, colonne_var]
        unite_var = "pb" if unite in ("%", "pb") else unite
        texte += f"  {fleche(var)} {var:+7.1f} {unite_var:<4}" if pd.notna(var) else " " * 17
    else:
        texte += " " * 17
    if colonne_rang and pd.notna(t.loc[jour, colonne_rang]):
        texte += f"  rang {t.loc[jour, colonne_rang]:3.0f} %"
    else:
        texte += " " * 12
    return texte + f"   ({jour:%d/%m})"


def position_dans_corridor(sofr, plancher, plafond):
    """Petite règle graphique : où se situe le SOFR entre plancher et plafond."""
    largeur = 40
    position = round((sofr - plancher) / (plafond - plancher) * largeur)
    position = max(0, min(largeur, position))
    return "[" + "-" * position + "●" + "-" * (largeur - position) + "]"


def verdict(alertes_du_jour):
    if (alertes_du_jour["niveau"] == "tension").any():
        return "TENDU"
    if len(alertes_du_jour):
        return "VIGILANCE"
    return "DÉTENDU"


def alertes_du_jour(t, alertes):
    """Les alertes des dernières publications : le SOFR du dernier jour connu, et les
    opérations de la Fed qui ont pu être publiées après lui."""
    dernier_sofr, _ = derniere(t, "sofr")
    return alertes[alertes["date"] >= dernier_sofr]


def contextes(du_jour, calendrier, aujourd_hui):
    """Pour chaque alerte, la liste des dates à risque à 1 jour ouvré près.

    calendrier.csv ne couvre que l'avenir : pour expliquer les alertes passées, on
    recalcule les dates à risque régulières autour d'elles. Un jour férié compte
    aussi : la veille, on finance sur plusieurs nuits d'un coup.
    Renvoie une liste (une entrée par alerte) de tableaux de dates à risque.
    """
    if du_jour.empty:
        return []
    debut = du_jour["date"].min().date() - timedelta(days=7)
    contexte = pd.concat([regles_calendrier(debut, aujourd_hui, avec_treasury=False), calendrier])
    # Si les montants réels sont connus (calendrier.csv), ils remplacent la règle
    contexte = contexte.drop_duplicates(subset=["date", "type"], keep="last")
    resultat = []
    for jour_alerte in du_jour["date"]:
        proches = contexte[contexte["date"].apply(
            lambda d: ecart_ouvre(d.date(), jour_alerte.date()) <= 1)]
        resultat.append(proches.sort_values("date"))
    return resultat


if __name__ == "__main__":
    t = lire("indicateurs").set_index("date")
    alertes = lire("alertes")
    calendrier = lire("calendrier")
    aujourd_hui = date.today()

    du_jour = alertes_du_jour(t, alertes)

    print("\n" + "═" * LARGEUR)
    print(f"  MONITEUR REPO UST — bulletin du {aujourd_hui:%d/%m/%Y}")
    print("═" * LARGEUR)
    print(f"\n  Financement en dollars : {verdict(du_jour)}\n")

    # --- Tuiles -----------------------------------------------------------------
    print("  " + "─" * (LARGEUR - 2))
    print(f"  {'':<14}{'niveau':>14}  {'variation':>15}  {'vs année':>10}   date")
    print("  " + "─" * (LARGEUR - 2))
    print(tuile(t, "SOFR", "sofr", "%", "var_sofr_pb"))
    print(tuile(t, "TGCR", "tgcr", "%", "var_tgcr_pb"))
    print(tuile(t, "SOFR − IORB", "sofr_iorb_pb", "pb", "var_sofr_iorb_pb",
                "rang_sofr_iorb_pb", decimales=0))
    print(tuile(t, "ON RRP", "onrrp_md", "Md$", "var_onrrp_md"))
    print(tuile(t, "SRF", "srf_md", "Md$", "var_srf_md", "rang_srf_md"))
    print(tuile(t, "TGA", "tga_md", "Md$", "var_tga_md", "rang_tga_md", decimales=0))
    print("  " + "─" * (LARGEUR - 2))

    # --- Corridor de la Fed -----------------------------------------------------
    jour, sofr = derniere(t, "sofr")
    plancher, iorb, plafond = t.loc[jour, ["onrrp_taux", "iorb", "srf_taux"]]
    print(f"\n  Corridor de la Fed ({jour:%d/%m}) :")
    print(f"  ON RRP {plancher:.2f} % {position_dans_corridor(sofr, plancher, plafond)} SRF {plafond:.2f} %")
    print(f"  SOFR {sofr:.2f} % : {(sofr - plancher) * 100:+.0f} pb au-dessus du plancher,"
          f" {(sofr - iorb) * 100:+.0f} pb vs IORB ({iorb:.2f} %),"
          f" {(plafond - sofr) * 100:.0f} pb sous le plafond")

    # --- Ce qui a bougé : les alertes, avec leur explication probable ----------
    print("\n  CE QUI A BOUGÉ")
    if du_jour.empty:
        print("  Aucune alerte sur les dernières publications.")
    for (_, a), proches in zip(du_jour.iterrows(), contextes(du_jour, calendrier, aujourd_hui)):
        pourquoi = (" ; ".join(f"{d:%d/%m} {ty}" for d, ty in zip(proches["date"], proches["type"]))
                    if len(proches) else "pas de date à risque proche : à creuser")
        print(f"  [{a['niveau'].upper():9}] {a['date']:%d/%m} {a['alerte']} : {a['valeur']:+g} {a['unite']}")
        print(f"              -> contexte : {pourquoi}")

    # --- Dates à risque à venir -------------------------------------------------
    print("\n  DATES À RISQUE (30 prochains jours)")
    for jour, groupe in calendrier.groupby("date"):
        print(f"  {jour:%a %d/%m} : " + "\n             ".join(groupe["detail"]))
    print("\n" + "═" * LARGEUR + "\n")
