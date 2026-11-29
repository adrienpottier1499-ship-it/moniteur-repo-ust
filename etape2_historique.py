"""
Moniteur repo UST - Étape 2 : historique d'un an.
  2a : SOFR, TGCR, BGCR (taux de référence de la Fed NY)
  2b : ON RRP (opération quotidienne de reverse repo de la Fed NY)
       + SRF (Standing Repo Facility : la Fed prête du cash, thermomètre de tension)
  2c : TGA (compte du Trésor à la Fed, Daily Treasury Statement)
  2d : mise à jour incrémentale, sans doublon
  3a : IORB (taux des réserves, FRED)

Premier lancement : le script récupère les 12 derniers mois (Fed NY et Trésor,
gratuit, sans clé) et les enregistre dans data/<serie>.csv.
Lancements suivants : il ne retélécharge que les derniers jours et complète
les fichiers. On peut le relancer autant de fois qu'on veut : jamais de doublon.

Lancer dans le Terminal :
    cd ~/Desktop/Perso/JARVIS/"Moniteur Repo"
    python3 etape2_historique.py
"""

import csv
import json
import sys
import urllib.request
from datetime import date, timedelta
from pathlib import Path

# Dossier où l'on range les fichiers CSV (créé automatiquement s'il n'existe pas)
DOSSIER_DATA = Path(__file__).parent / "data"

# Les trois taux repo de la Fed NY : même API, même structure de réponse
SERIES_FED = ["sofr", "tgcr", "bgcr"]

# Adresse de l'API : on remplit la série et les deux dates
URL_FED = (
    "https://markets.newyorkfed.org/api/rates/secured/{serie}/search.json"
    "?startDate={debut}&endDate={fin}"
)

# Colonnes enregistrées dans le CSV (nom dans le fichier -> nom dans l'API)
COLONNES = {
    "date": "effectiveDate",
    "taux": "percentRate",
    "p1": "percentPercentile1",
    "p25": "percentPercentile25",
    "p75": "percentPercentile75",
    "p99": "percentPercentile99",
    "volume_md": "volumeInBillions",
}


def telecharger_serie(serie, debut, fin):
    """Demande à la Fed tous les fixings d'une série entre deux dates."""
    url = URL_FED.format(serie=serie, debut=debut.isoformat(), fin=fin.isoformat())
    with urllib.request.urlopen(url, timeout=30) as reponse:
        donnees = json.load(reponse)

    # On ne garde que les colonnes utiles, renommées en français
    lignes = []
    for fixing in donnees["refRates"]:
        lignes.append({nom: fixing.get(champ) for nom, champ in COLONNES.items()})

    # La Fed renvoie du plus récent au plus ancien : on remet dans l'ordre chronologique
    lignes.sort(key=lambda ligne: ligne["date"])
    return lignes


# --- ON RRP -------------------------------------------------------------------
# Les résultats des opérations d'open market de la Fed NY (repo ET reverse repo)
URL_OPERATIONS = (
    "https://markets.newyorkfed.org/api/rp/results/search.json"
    "?startDate={debut}&endDate={fin}"
)


def telecharger_operations(debut, fin):
    """Récupère toutes les opérations de la Fed NY (repo ET reverse repo) sur la période.

    Les « Small Value Exercises » sont des tests techniques de quelques centaines
    de millions, pas de vraies opérations : on les écarte dès le départ.
    """
    url = URL_OPERATIONS.format(debut=debut.isoformat(), fin=fin.isoformat())
    with urllib.request.urlopen(url, timeout=30) as reponse:
        operations = json.load(reponse)["repo"]["operations"]
    return [op for op in operations if "Small Value Exercise" not in op.get("note", "")]


def extraire_onrrp(operations):
    """ON RRP : la Fed emprunte du cash (plancher des taux). Une opération par jour."""
    lignes = []
    for op in operations:
        if op["operationType"] != "Reverse Repo":
            continue
        lignes.append({
            "date": op["operationDate"],
            "montant_md": round(op["totalAmtAccepted"] / 1e9, 3),  # en milliards de $
            "nb_contreparties": op.get("acceptedCpty"),
            "taux": op["details"][0].get("percentAwardRate"),      # taux servi par la Fed
        })

    lignes.sort(key=lambda ligne: ligne["date"])
    return lignes


def extraire_srf(operations):
    """SRF (Standing Repo Facility) : la Fed prête du cash contre collatéral (plafond).

    Il y a deux opérations par jour, une le matin (8 h 15) et une l'après-midi
    (13 h 30) : on les additionne pour avoir une ligne par jour, tout en gardant
    le détail matin / après-midi.
    """
    par_jour = {}
    for op in operations:
        if op["operationType"] != "Repo":
            continue
        jour = par_jour.setdefault(op["operationDate"], {
            "date": op["operationDate"],
            "montant_md": 0.0,
            "matin_md": 0.0,
            "apres_midi_md": 0.0,
            "taux": None,
        })
        montant = op["totalAmtAccepted"] / 1e9  # en milliards de $
        jour["montant_md"] += montant
        # Avant midi = opération du matin, sinon après-midi
        if op["releaseTime"] < "12:00":
            jour["matin_md"] += montant
        else:
            jour["apres_midi_md"] += montant
        # Taux de la facilité, identique pour tous les collatéraux. Le nom du champ
        # dépend du format : « percentOfferingRate » depuis le 11/12/2025 (taux fixe,
        # full allotment), « minimumBidRate » avant (adjudication à prix multiples)
        for detail in op["details"]:
            taux = detail.get("percentOfferingRate", detail.get("minimumBidRate"))
            if taux is not None:
                jour["taux"] = taux

    lignes = sorted(par_jour.values(), key=lambda ligne: ligne["date"])
    # Arrondi à la fin (pour éviter les 0.30000000000000004 des additions)
    for ligne in lignes:
        for cle in ("montant_md", "matin_md", "apres_midi_md"):
            ligne[cle] = round(ligne[cle], 3)
    return lignes


# --- TGA ----------------------------------------------------------------------
# Daily Treasury Statement, table « Operating Cash Balance » (Fiscal Data, sans clé)
URL_TGA = (
    "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/"
    "accounting/dts/operating_cash_balance"
    "?filter=record_date:gte:{debut}&sort=record_date&page%5Bsize%5D=10000"
)

# Pour chaque jour, le Trésor publie 4 lignes ; on les range dans 3 colonnes
LIGNES_TGA = {
    "Treasury General Account (TGA) Closing Balance": "solde_md",
    "Total TGA Deposits (Table II)": "depots_md",
    "Total TGA Withdrawals (Table II) (-)": "retraits_md",
}


def telecharger_tga(debut):
    """Solde de clôture du compte du Trésor à la Fed, plus les entrées et sorties du jour."""
    url = URL_TGA.format(debut=debut.isoformat())
    with urllib.request.urlopen(url, timeout=30) as reponse:
        donnees = json.load(reponse)

    # Garde-fou : si l'API a coupé la réponse en plusieurs pages, on le signale
    if donnees["meta"]["total-count"] > len(donnees["data"]):
        raise ValueError("réponse incomplète (plusieurs pages), à adapter")

    par_jour = {}
    for ligne in donnees["data"]:
        colonne = LIGNES_TGA.get(ligne["account_type"])
        if colonne is None:
            continue  # ligne « Opening Balance » : redondante avec le solde de la veille
        # On fixe l'ordre des colonnes du CSV : date, solde, dépôts, retraits
        jour = par_jour.setdefault(ligne["record_date"], {
            "date": ligne["record_date"], "solde_md": None, "depots_md": None, "retraits_md": None,
        })
        # Bizarrerie du Trésor : le montant du jour est rangé dans « open_today_bal »,
        # même pour le solde de clôture. Les montants sont en millions de $ -> on passe en Md$.
        jour[colonne] = round(float(ligne["open_today_bal"]) / 1000, 1)

    return sorted(par_jour.values(), key=lambda ligne: ligne["date"])


# --- IORB (étape 3a) ----------------------------------------------------------
# Taux de rémunération des réserves des banques à la Fed. Source : FRED (Fed de
# Saint-Louis). Le fichier CSV « fredgraph » se télécharge sans clé d'API.
URL_IORB = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=IORB&cosd={debut}"


def telecharger_iorb(debut):
    """Niveau de l'IORB, une ligne par jour calendaire (week-ends compris)."""
    url = URL_IORB.format(debut=debut.isoformat())
    with urllib.request.urlopen(url, timeout=30) as reponse:
        texte = reponse.read().decode("utf-8")

    lignes = []
    # Le fichier a deux colonnes : observation_date, IORB
    for ligne in csv.DictReader(texte.splitlines()):
        valeur = ligne["IORB"]
        if valeur in ("", "."):  # FRED note « . » quand il n'y a pas de valeur
            continue
        lignes.append({"date": ligne["observation_date"], "taux": float(valeur)})
    return lignes


# --- Mise à jour incrémentale (étape 2d) --------------------------------------
# Premier lancement (pas de fichier) : on télécharge un an.
# Lancements suivants : on repart de la dernière date connue MOINS une marge,
# pour rattraper d'éventuelles révisions publiées après coup par la Fed ou le Trésor.
PROFONDEUR_INITIALE = timedelta(days=365)
MARGE_REVISION = timedelta(days=10)


def lire_csv(serie):
    """Lit data/<serie>.csv et renvoie un dictionnaire {date: ligne} (vide si absent)."""
    chemin = DOSSIER_DATA / f"{serie}.csv"
    if not chemin.exists():
        return {}
    with open(chemin, newline="", encoding="utf-8") as fichier:
        return {ligne["date"]: ligne for ligne in csv.DictReader(fichier)}


def date_de_depart(existant, aujourd_hui):
    """D'où faut-il retélécharger ? Un an si rien en stock, sinon dernière date - marge."""
    if not existant:
        return aujourd_hui - PROFONDEUR_INITIALE
    derniere = date.fromisoformat(max(existant))
    return derniere - MARGE_REVISION


def en_texte(valeur):
    """Écrit une valeur comme elle apparaît dans le CSV (pour comparer ancien et nouveau)."""
    return "" if valeur is None else str(valeur)


def fusionner_et_enregistrer(serie, existant, lignes_neuves):
    """Fusionne l'existant et les nouvelles lignes PAR DATE, puis réécrit le fichier.

    Comme on range tout dans un dictionnaire dont la clé est la date, une même date
    ne peut exister qu'une seule fois : c'est ce qui empêche les doublons.
    Si la nouvelle valeur diffère de l'ancienne, c'est une révision : la nouvelle gagne.
    """
    nouvelles, revisees = 0, 0
    for ligne in lignes_neuves:
        ligne = {cle: en_texte(valeur) for cle, valeur in ligne.items()}
        ancienne = existant.get(ligne["date"])
        if ancienne is None:
            nouvelles += 1
        elif ancienne != ligne:
            revisees += 1
        existant[ligne["date"]] = ligne

    lignes = [existant[d] for d in sorted(existant)]
    if lignes:
        DOSSIER_DATA.mkdir(exist_ok=True)
        with open(DOSSIER_DATA / f"{serie}.csv", "w", newline="", encoding="utf-8") as fichier:
            ecrivain = csv.DictWriter(fichier, fieldnames=list(lignes[-1]))
            ecrivain.writeheader()
            ecrivain.writerows(lignes)
    return lignes, nouvelles, revisees


def afficher_bilan(serie, lignes, nouvelles, revisees, colonne, unite):
    """Une ligne de contrôle par série : stock total, dernière valeur, ce qui a changé."""
    derniere = lignes[-1]
    print(f"{serie.upper():5} | {len(lignes):3} lignes | du {lignes[0]['date']} au {derniere['date']}"
          f" | dernier : {derniere[colonne]} {unite}"
          f" | +{nouvelles} nouvelle(s), {revisees} révisée(s)")


if __name__ == "__main__":
    echecs = []  # les sources qui n'ont pas pu être mises à jour
    aujourd_hui = date.today()
    print(f"\nMise à jour des données du {aujourd_hui}\n")

    # 1. SOFR, TGCR, BGCR : un appel par série
    for serie in SERIES_FED:
        try:
            existant = lire_csv(serie)
            neuves = telecharger_serie(serie, date_de_depart(existant, aujourd_hui), aujourd_hui)
            bilan = fusionner_et_enregistrer(serie, existant, neuves)
            afficher_bilan(serie, *bilan, "taux", "%")
        except Exception as erreur:
            # Une série en échec n'empêche pas les autres de se mettre à jour
            print(f"{serie.upper():5} | ÉCHEC : {erreur}")
            echecs.append(serie.upper())

    # 2. ON RRP et SRF : un seul téléchargement des opérations de la Fed, deux fichiers.
    #    On part de la date la plus ancienne des deux, pour couvrir les deux séries.
    try:
        existant_rrp, existant_srf = lire_csv("onrrp"), lire_csv("srf")
        depart = min(date_de_depart(existant_rrp, aujourd_hui),
                     date_de_depart(existant_srf, aujourd_hui))
        operations = telecharger_operations(depart, aujourd_hui)

        bilan = fusionner_et_enregistrer("onrrp", existant_rrp, extraire_onrrp(operations))
        afficher_bilan("onrrp", *bilan, "montant_md", "Md$")
        bilan = fusionner_et_enregistrer("srf", existant_srf, extraire_srf(operations))
        afficher_bilan("srf", *bilan, "montant_md", "Md$")
    except Exception as erreur:
        print(f"ONRRP / SRF | ÉCHEC : {erreur}")
        echecs.append('ONRRP / SRF')

    # 3. TGA : source différente (Trésor américain)
    try:
        existant = lire_csv("tga")
        neuves = telecharger_tga(date_de_depart(existant, aujourd_hui))
        bilan = fusionner_et_enregistrer("tga", existant, neuves)
        afficher_bilan("tga", *bilan, "solde_md", "Md$")
    except Exception as erreur:
        print(f"TGA   | ÉCHEC : {erreur}")
        echecs.append('TGA')

    # 4. IORB : FRED (Fed de Saint-Louis)
    try:
        existant = lire_csv("iorb")
        neuves = telecharger_iorb(date_de_depart(existant, aujourd_hui))
        bilan = fusionner_et_enregistrer("iorb", existant, neuves)
        afficher_bilan("iorb", *bilan, "taux", "%")
    except Exception as erreur:
        print(f"IORB  | ÉCHEC : {erreur}")
        echecs.append('IORB')
    print()

    # Bilan : une source en panne n'empêche pas la suite (la page affichera la date de
    # sa dernière valeur), mais si TOUT a échoué, c'est sûrement internet : on s'arrête.
    if echecs:
        print(f"Attention : pas de mise à jour pour {', '.join(echecs)}.")
        if len(echecs) == 6:  # SOFR, TGCR, BGCR, ONRRP/SRF, TGA, IORB
            print("Aucune source n'a répondu : vérifier la connexion internet.")
            sys.exit(1)
