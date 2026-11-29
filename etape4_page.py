"""
Moniteur repo UST - Étape 4 : page HTML autonome.

Lit les fichiers préparés par l'étape 3 (indicateurs, alertes, calendrier), les met
au format JSON, et les glisse dans modele_page.html. Résultat : moniteur.html, un
fichier unique qui s'ouvre d'un double-clic, même hors ligne.

Ce script ne calcule rien de nouveau : il reprend les fonctions du bulletin pour que
la page et le Terminal disent exactement la même chose.

Lancer dans le Terminal (après etape3_bulletin.py) :
    cd ~/Desktop/Perso/JARVIS/"Moniteur Repo"
    python3 etape4_page.py
    open moniteur.html
"""

import json
import re
from datetime import date, datetime
from pathlib import Path

import pandas as pd

from etape3_bulletin import alertes_du_jour, contextes, derniere, lire, verdict
from etape3_calculs import SEUILS
from etape3_calendrier import ecart_ouvre
from fiches_rappel import FICHES

DOSSIER = Path(__file__).parent
MODELE = DOSSIER / "modele_page.html"
PAGE = DOSSIER / "moniteur.html"
JOURS_GRAPHIQUE = 60  # profondeur du graphique, en jours de marché

# Les tuiles, dans l'ordre d'affichage.
# « alertes » : les alertes de l'étape 3c qui colorent la tuile quand elles sonnent.
TUILES = [
    {"cle": "sofr", "nom": "SOFR", "colonne": "sofr", "unite": "%", "decimales": 2,
     "variation": "var_sofr_pb", "unite_variation": "pb", "rang": None,
     "alertes": ["Dispersion p99 − p1", "p99 au-dessus du plafond"]},
    {"cle": "tgcr", "nom": "TGCR", "colonne": "tgcr", "unite": "%", "decimales": 2,
     "variation": "var_tgcr_pb", "unite_variation": "pb", "rang": None,
     "alertes": ["SOFR − TGCR"]},
    {"cle": "sofr_iorb", "nom": "SOFR − IORB", "colonne": "sofr_iorb_pb", "unite": "pb",
     "decimales": 0, "signe": True, "variation": "var_sofr_iorb_pb", "unite_variation": "pb",
     "rang": "rang_sofr_iorb_pb", "alertes": ["SOFR − IORB", "Saut de SOFR − IORB"]},
    {"cle": "srf", "nom": "SRF", "colonne": "srf_md", "unite": "Md$", "decimales": 2,
     "variation": "var_srf_md", "unite_variation": "Md$", "rang": "rang_srf_md",
     "alertes": ["Recours au SRF"]},
    {"cle": "onrrp", "nom": "ON RRP", "colonne": "onrrp_md", "unite": "Md$", "decimales": 2,
     "variation": "var_onrrp_md", "unite_variation": "Md$", "rang": None, "alertes": []},
    {"cle": "tga", "nom": "TGA", "colonne": "tga_md", "unite": "Md$", "decimales": 0,
     "variation": "var_tga_md", "unite_variation": "Md$", "rang": "rang_tga_md",
     "alertes": ["Hausse du TGA sur 5 jours"]},
]

MOTS_VERDICT = {"TENDU": "tension", "VIGILANCE": "vigilance", "DÉTENDU": "calme"}


def nombre_fr(x, decimales=2):
    """3.95 -> « 3,95 » (format français)."""
    return f"{x:,.{decimales}f}".replace(",", " ").replace(".", ",")


def valeur_ou_rien(x):
    """Les cases vides de pandas (NaN) deviennent « null » en JSON."""
    return None if pd.isna(x) else float(x)


def libelle_date_risque(ligne, jour_alerte):
    """Version courte d'une date à risque pour le verdict, ex. « 30/11 : fin de mois »."""
    texte = ligne["type"]
    if ligne["type"] == "règlement coupons":
        # « Règlement de Treasuries : 218 Md$ (7-Year, ...) » -> « règlement de 218 Md$ de Treasuries »
        montant = re.search(r": ([^(]*Md\$)", ligne["detail"])
        texte = f"règlement de {montant.group(1).strip()} de Treasuries" if montant else "règlement de Treasuries"
    elif ligne["type"] == "marché fermé":
        # La veille d'un jour férié, on finance sur plusieurs nuits d'un coup
        texte = ("marché fermé : l'alerte tombe la veille, financement sur plusieurs nuits"
                 if jour_alerte < ligne["date"] else "marché fermé la veille")
    return f"{ligne['date']:%d/%m} : {texte}"


def construire_tuiles(t, du_jour):
    tuiles = []
    for config in TUILES:
        jour, valeur = derniere(t, config["colonne"])
        # Niveau de la tuile : le plus grave parmi ses alertes du jour
        siennes = du_jour[du_jour["alerte"].isin(config["alertes"])]
        niveau = None
        if (siennes["niveau"] == "tension").any():
            niveau = "tension"
        elif len(siennes):
            niveau = "vigilance"
        tuiles.append({
            "cle": config["cle"],
            "nom": config["nom"],
            "valeur": float(valeur),
            "unite": config["unite"],
            "decimales": config["decimales"],
            "signe": config.get("signe", False),
            "variation": valeur_ou_rien(t.loc[jour, config["variation"]]),
            "unite_variation": config["unite_variation"],
            # Même précision que la valeur (sinon +0,05 Md$ s'afficherait ±0,0)
            "decimales_variation": config["decimales"] if config["unite_variation"] != "pb" else 0,
            "rang": valeur_ou_rien(t.loc[jour, config["rang"]]) if config["rang"] else None,
            "date": jour.date().isoformat(),
            "niveau": niveau,
        })
    return tuiles


def valeur_alerte(a):
    """« +5 pb », « 23,15 Md$ » : la valeur d'une alerte, au format français."""
    decimales = 0 if a["unite"] == "pb" else 2
    texte = nombre_fr(a["valeur"], decimales)
    if a["valeur"] > 0 and a["unite"] == "pb":
        texte = "+" + texte
    return f"{texte} {a['unite']}"


def trier_alertes(du_jour):
    """Les tensions d'abord, puis les vigilances ; à niveau égal, la plus récente d'abord."""
    ordre = du_jour.assign(rang=du_jour["niveau"].map({"tension": 0, "vigilance": 1}))
    return ordre.sort_values(["rang", "date"], ascending=[True, False])


def construire_verdict(du_jour):
    """Le bandeau du haut : un mot, et une ligne courte par alerte. Le détail
    (seuils, explication, contexte) est dans le bloc « Ce qui a bougé »."""
    mot = verdict(du_jour)
    raisons = [f"<b>{a['alerte']}</b> en {a['niveau']} : {valeur_alerte(a)} le {a['date']:%d/%m}"
               for _, a in trier_alertes(du_jour).iterrows()]
    if not raisons:
        raisons.append("Aucune alerte sur les dernières publications.")
    return {"mot": mot, "niveau": MOTS_VERDICT[mot], "raisons": raisons}


def construire_mouvements(du_jour, calendrier, aujourd_hui):
    """Bloc « Ce qui a bougé » : chaque alerte avec son seuil, sa signification et
    son contexte, puis la liste des indicateurs restés calmes."""
    seuils = {s["nom"]: s for s in SEUILS}
    contexte_par_index = dict(zip(du_jour.index, contextes(du_jour, calendrier, aujourd_hui)))
    alertes = []
    for index, a in trier_alertes(du_jour).iterrows():
        s = seuils[a["alerte"]]
        proches = contexte_par_index[index]
        alertes.append({
            "nom": a["alerte"],
            "niveau": a["niveau"],
            "date": a["date"].date().isoformat(),
            "valeur": valeur_alerte(a),
            "seuils": (f"vigilance ≥ {s['vigilance']} {s['unite']}, tension ≥ {s['tension']} {s['unite']}"
                       + (" (hausse ou baisse)" if s["absolu"] else "")),
            "pourquoi": s["pourquoi"],
            "contexte": [libelle_date_risque(l, a["date"]) for _, l in proches.iterrows()],
        })
    calmes = [s["nom"] for s in SEUILS if s["nom"] not in set(du_jour["alerte"])]
    return {"alertes": alertes, "calmes": calmes}


def construire_dates(calendrier, aujourd_hui):
    """Bloc « Dates à risque » : un groupe par jour, avec le compte à rebours."""
    jours = []
    for jour, groupe in calendrier.groupby("date"):
        jours.append({
            "date": jour.date().isoformat(),
            "dans": ecart_ouvre(aujourd_hui, jour.date()),   # en jours ouvrés
            "evenements": [{"type": ty, "detail": de} for ty, de in zip(groupe["type"], groupe["detail"])],
        })
    return jours


def construire_graphique(t, alertes, nb_jours=JOURS_GRAPHIQUE):
    """Les 60 derniers jours de marché : taux, corridor de la Fed et alertes du jour.

    Une case vide (SOFR pas encore publié) devient « null » : la courbe s'interrompt.
    """
    points = []
    for jour, ligne in t.tail(nb_jours).iterrows():
        sonnees = alertes[alertes["date"] == jour]
        points.append({
            "date": jour.date().isoformat(),
            "sofr": valeur_ou_rien(ligne["sofr"]),
            "tgcr": valeur_ou_rien(ligne["tgcr"]),
            "iorb": valeur_ou_rien(ligne["iorb"]),
            "plancher": valeur_ou_rien(ligne["onrrp_taux"]),   # taux ON RRP
            "plafond": valeur_ou_rien(ligne["srf_taux"]),      # taux SRF
            "srf_md": valeur_ou_rien(ligne["srf_md"]),
            "alertes": [{"nom": a["alerte"], "niveau": a["niveau"]} for _, a in sonnees.iterrows()],
        })
    return points


def construire_fiches(t):
    """Les fiches rappel (textes de fiches_rappel.py) + des repères chiffrés sur l'année,
    recalculés chaque jour : plus bas, médiane, plus haut, avec leurs dates."""
    fiches = {}
    for config in TUILES:
        serie = t[config["colonne"]].dropna().tail(250)   # ~1 an de jours de marché
        fiches[config["cle"]] = {
            **FICHES[config["cle"]],
            "reperes": {
                "unite": config["unite"],
                "decimales": config["decimales"],
                "min": float(serie.min()), "date_min": serie.idxmin().date().isoformat(),
                "mediane": float(serie.median()),
                "max": float(serie.max()), "date_max": serie.idxmax().date().isoformat(),
                "depuis": serie.index[0].date().isoformat(),
            },
        }
    return fiches


def construire_donnees():
    t = lire("indicateurs").set_index("date")
    alertes = lire("alertes")
    calendrier = lire("calendrier")
    aujourd_hui = date.today()
    du_jour = alertes_du_jour(t, alertes)
    return {
        "date_bulletin": f"{aujourd_hui:%d/%m/%Y}",
        "genere_le": f"{datetime.now():%d/%m/%Y à %H:%M}",
        "verdict": construire_verdict(du_jour),
        "mouvements": construire_mouvements(du_jour, calendrier, aujourd_hui),
        "dates": construire_dates(calendrier, aujourd_hui),
        "tuiles": construire_tuiles(t, du_jour),
        "graphique": construire_graphique(t, alertes),
        "fiches": construire_fiches(t),
    }


if __name__ == "__main__":
    donnees = construire_donnees()
    modele = MODELE.read_text(encoding="utf-8")
    # On remplace le marqueur du modèle par les données (au format JSON)
    page = modele.replace("/*DONNEES*/null", json.dumps(donnees, ensure_ascii=False, indent=1))
    PAGE.write_text(page, encoding="utf-8")
    print(f"\nPage générée : {PAGE}")
    print(f"Verdict : {donnees['verdict']['mot']} ({len(donnees['tuiles'])} tuiles)")
    print("Pour l'ouvrir :  open moniteur.html\n")
