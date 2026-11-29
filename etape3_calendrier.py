"""
Moniteur repo UST - Étape 3d : calendrier des dates à risque.

Les tensions du repo tombent surtout à des dates prévisibles. Ce script les liste :
  - fins de mois, de trimestre et d'année (bilans des banques photographiés) ;
  - échéances d'impôts (le cash part vers le TGA) ;
  - règlements de Treasuries coupons (les acheteurs doivent financer les titres),
    avec les montants réels publiés par TreasuryDirect (gratuit, sans clé) ;
  - jours fériés du marché obligataire (SIFMA).

Il vérifie aussi, sur l'historique, que les jours d'alertes tombent bien sur ces dates.
Résultat : data/calendrier.csv (les 30 prochains jours).

Lancer dans le Terminal (après etape3_calculs.py) :
    cd ~/Desktop/Perso/JARVIS/"Moniteur Repo"
    python3 etape3_calendrier.py
"""

import json
import urllib.request
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

DOSSIER_DATA = Path(__file__).parent / "data"
HORIZON_JOURS = 30

# Jours de fermeture du marché obligataire US (recommandations SIFMA).
# 2025-2026 : vérifiés sur l'historique (aucun SOFR publié ces jours-là).
# 2027 : à revérifier sur sifma.org quand SIFMA publiera son calendrier définitif.
JOURS_FERIES = {
    date(2025, 12, 25),
    date(2026, 1, 1), date(2026, 1, 19), date(2026, 2, 16), date(2026, 4, 3),
    date(2026, 5, 25), date(2026, 6, 19), date(2026, 7, 3), date(2026, 9, 7),
    date(2026, 10, 12), date(2026, 11, 11), date(2026, 11, 26), date(2026, 12, 25),
    date(2027, 1, 1), date(2027, 1, 18), date(2027, 2, 15), date(2027, 3, 26),
    date(2027, 5, 31), date(2027, 6, 18), date(2027, 7, 5), date(2027, 9, 6),
    date(2027, 10, 11), date(2027, 11, 11), date(2027, 11, 25), date(2027, 12, 24),
}

# Échéances d'impôts : acomptes des sociétés (15/04, 15/06, 15/09, 15/12),
# des particuliers (15/01, 15/04, 15/06, 15/09) et solde de l'impôt sur le revenu (15/04).
ECHEANCES_IMPOTS = {
    (1, 15): "acomptes des particuliers",
    (4, 15): "impôt sur le revenu + acomptes sociétés et particuliers",
    (6, 15): "acomptes des sociétés et des particuliers",
    (9, 15): "acomptes des sociétés et des particuliers",
    (12, 15): "acomptes des sociétés",
}

# TreasuryDirect : adjudications annoncées (à venir) et récentes (déjà adjugées)
URL_A_VENIR = "https://www.treasurydirect.gov/TA_WS/securities/upcoming?format=json"
URL_RECENTES = "https://www.treasurydirect.gov/TA_WS/securities/auctioned?format=json&days=30"


# --- Jours ouvrés -------------------------------------------------------------
def est_ouvre(jour):
    """Vrai si le marché obligataire US est ouvert ce jour-là."""
    return jour.weekday() < 5 and jour not in JOURS_FERIES


def ouvre_suivant(jour):
    """Le jour lui-même s'il est ouvré, sinon le prochain jour ouvré."""
    while not est_ouvre(jour):
        jour += timedelta(days=1)
    return jour


def ouvre_precedent(jour):
    """Le jour lui-même s'il est ouvré, sinon le jour ouvré précédent."""
    while not est_ouvre(jour):
        jour -= timedelta(days=1)
    return jour


def dernier_ouvre_du_mois(annee, mois):
    """Dernier jour ouvré du mois (c'est ce jour-là que les bilans sont photographiés)."""
    return ouvre_precedent(date(annee + mois // 12, mois % 12 + 1, 1) - timedelta(days=1))


def ecart_ouvre(jour_a, jour_b):
    """Nombre de jours ouvrés entre deux dates (0 = même jour, 1 = jour ouvré voisin)."""
    debut, fin = sorted((jour_a, jour_b))
    nb, jour = 0, debut
    while jour < fin:
        jour += timedelta(days=1)
        nb += est_ouvre(jour)
    return nb


def mois_entre(debut, fin):
    """Liste des (année, mois) couverts par la période."""
    annee, mois = debut.year, debut.month
    while (annee, mois) <= (fin.year, fin.month):
        yield annee, mois
        annee, mois = (annee + 1, 1) if mois == 12 else (annee, mois + 1)


# --- Les événements -----------------------------------------------------------
def evenements_reguliers(debut, fin):
    """Événements qui reviennent selon une règle fixe (calculés, sans internet)."""
    evts = []
    for annee, mois in mois_entre(debut, fin):
        # Fins de période : année > trimestre > mois
        jour = dernier_ouvre_du_mois(annee, mois)
        if mois == 12:
            evts.append((jour, "fin d'année", "Fin d'année : bilans au 31/12, tensions maximales"))
            # La fin d'année n'est pas un jour mais une période : les banques réduisent
            # leur bilan plusieurs jours avant, et le marché met quelques jours à se
            # normaliser après. On marque les 4 jours ouvrés avant et les 2 après.
            avant, apres = jour, jour
            for _ in range(4):
                avant = ouvre_precedent(avant - timedelta(days=1))
                evts.append((avant, "période de fin d'année", "Période de fin d'année (avant le 31/12)"))
            for _ in range(2):
                apres = ouvre_suivant(apres + timedelta(days=1))
                evts.append((apres, "période de fin d'année", "Période de fin d'année (après le 31/12)"))
        elif mois in (3, 6, 9):
            evts.append((jour, "fin de trimestre", "Fin de trimestre : bilans des banques publiés"))
        else:
            evts.append((jour, "fin de mois", "Fin de mois"))

        # Impôts
        if (mois, 15) in ECHEANCES_IMPOTS:
            jour = ouvre_suivant(date(annee, mois, 15))
            evts.append((jour, "impôts", f"Échéance fiscale : {ECHEANCES_IMPOTS[(mois, 15)]}"))

        # Règlements de coupons, par habitude le 15 et le dernier jour du mois
        # (décalés au jour ouvré suivant). Remplacés par les montants réels quand connus.
        dernier_jour = date(annee + mois // 12, mois % 12 + 1, 1) - timedelta(days=1)
        for nominal in (date(annee, mois, 15), dernier_jour):
            evts.append((ouvre_suivant(nominal), "règlement coupons",
                         "Règlement habituel de Notes/Bonds (montant non encore annoncé)"))

    # Jours fériés (marché fermé : le financement de la veille court sur 2+ nuits)
    for jour in sorted(JOURS_FERIES):
        evts.append((jour, "marché fermé", "Marché obligataire fermé (SIFMA)"))

    return [e for e in evts if debut <= e[0] <= fin]


def reglements_treasury(debut, fin):
    """Règlements de Notes et Bonds annoncés, avec leurs montants (TreasuryDirect)."""
    titres = []
    for url in (URL_A_VENIR, URL_RECENTES):
        with urllib.request.urlopen(url, timeout=30) as reponse:
            titres += json.load(reponse)

    par_jour, deja_vus = {}, set()
    for t in titres:
        if t["securityType"] == "Bill":
            continue  # les bills se règlent tous les mardis et jeudis : on ne garde que les coupons
        reglement = date.fromisoformat(t["issueDate"][:10])
        cle = (t["cusip"], reglement)
        if not (debut <= reglement <= fin) or cle in deja_vus:
            continue
        deja_vus.add(cle)
        montant = float(t["offeringAmount"]) / 1e9 if t.get("offeringAmount") else None
        par_jour.setdefault(reglement, []).append((t["securityTerm"], montant))

    evts = []
    for jour, liste in par_jour.items():
        connus = [m for _, m in liste if m is not None]
        if not connus:
            total = "montants pas encore annoncés"
        elif len(connus) < len(liste):
            total = f"au moins {sum(connus):.0f} Md$ (certains montants pas encore annoncés)"
        else:
            total = f"{sum(connus):.0f} Md$"
        termes = ", ".join(terme for terme, _ in liste)
        evts.append((jour, "règlement coupons", f"Règlement de Treasuries : {total} ({termes})"))
    return evts


def calendrier(debut, fin, avec_treasury=True):
    """Tous les événements de la période, triés. Les montants réels remplacent la règle."""
    evts = evenements_reguliers(debut, fin)
    if avec_treasury:
        reels = reglements_treasury(debut, fin)
        jours_reels = {jour for jour, _, _ in reels}
        evts = [e for e in evts if not (e[1] == "règlement coupons" and e[0] in jours_reels)]
        evts += reels
    table = pd.DataFrame(evts, columns=["date", "type", "detail"])
    table["date"] = pd.to_datetime(table["date"])
    return table.sort_values(["date", "type"]).reset_index(drop=True)


# --- Vérification sur l'historique ----------------------------------------------
def verifier_historique():
    """Les jours où 3 alertes ou plus ont sonné tombent-ils sur une date à risque ?"""
    alertes = pd.read_csv(DOSSIER_DATA / "alertes.csv", parse_dates=["date"])
    par_jour = alertes.groupby("date").size()
    jours_tendus = par_jour[par_jour >= 3].index

    debut, fin = jours_tendus.min().date(), jours_tendus.max().date()
    evts = calendrier(debut - timedelta(days=5), fin + timedelta(days=5), avec_treasury=False)
    evts = evts[evts["type"] != "marché fermé"]

    print("\n=== Vérification : les jours d'alertes multiples tombent-ils sur une date à risque ? ===")
    print("(à 1 jour ouvré près : la tension déborde souvent sur la veille ou le lendemain)\n")
    expliques = 0
    for jour in jours_tendus:
        ecart = evts["date"].apply(lambda d: ecart_ouvre(d.date(), jour.date()))
        proches = evts[ecart <= 1]
        if len(proches):
            expliques += 1
            raisons = " + ".join(sorted(set(proches["type"])))
        else:
            raisons = "AUCUNE date à risque connue"
        print(f"   {jour.date()} : {par_jour[jour]} alertes -> {raisons}")
    print(f"\n   {expliques} jours sur {len(jours_tendus)} expliqués par le calendrier.")


if __name__ == "__main__":
    aujourd_hui = date.today()
    fin = aujourd_hui + timedelta(days=HORIZON_JOURS)

    try:
        a_venir = calendrier(aujourd_hui, fin)
    except Exception as erreur:
        print(f"TreasuryDirect indisponible ({erreur}) : calendrier sans les montants réels.")
        a_venir = calendrier(aujourd_hui, fin, avec_treasury=False)

    a_venir.to_csv(DOSSIER_DATA / "calendrier.csv", index=False)
    print(f"\n=== Dates à risque du {aujourd_hui} au {fin} ===\n")
    for jour, groupe in a_venir.groupby("date"):
        print(f"{jour:%a %d/%m/%Y}")
        for detail in groupe["detail"]:
            print(f"   - {detail}")

    verifier_historique()
    print(f"\n-> enregistré dans {DOSSIER_DATA / 'calendrier.csv'}\n")
