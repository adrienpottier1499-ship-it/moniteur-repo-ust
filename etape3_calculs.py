"""
Moniteur repo UST - Étape 3 : indicateurs et alertes.
  3b : lit les CSV bruts de data/ (remplis par etape2_historique.py), les aligne par
       date et calcule les écarts, les variations et le rang dans l'année
       -> data/indicateurs.csv, une ligne par jour de marché.
  3c : applique les seuils d'alerte (liste SEUILS, modifiable)
       -> data/alertes.csv, une ligne par alerte déclenchée.

Lancer dans le Terminal (après etape2_historique.py) :
    cd ~/Desktop/Perso/JARVIS/"Moniteur Repo"
    python3 etape3_calculs.py
"""

from pathlib import Path

import pandas as pd

DOSSIER_DATA = Path(__file__).parent / "data"

# Fenêtre du « rang dans l'année » : ~250 jours de marché = 1 an.
# On exige au moins 60 jours d'historique pour qu'un rang ait du sens.
FENETRE_AN = 250
MINIMUM_JOURS = 60


def lire(serie):
    """Lit data/<serie>.csv dans un tableau pandas, avec la date comme index."""
    return pd.read_csv(DOSSIER_DATA / f"{serie}.csv", parse_dates=["date"], index_col="date")


def rang_dans_l_annee(serie):
    """Pour chaque jour : quel pourcentage des 250 derniers jours était en dessous ?

    100 % = plus haut niveau de l'année, 50 % = niveau médian, 0 % = plus bas.
    """
    return serie.rolling(FENETRE_AN, min_periods=MINIMUM_JOURS).rank(pct=True) * 100


def construire_indicateurs():
    sofr, tgcr, bgcr = lire("sofr"), lire("tgcr"), lire("bgcr")
    onrrp, srf, tga, iorb = lire("onrrp"), lire("srf"), lire("tga"), lire("iorb")

    # 1. Le calendrier : les jours de marché, c'est-à-dire les jours où il y a un SOFR
    #    ou une opération de la Fed. Les opérations sont connues le jour même, alors
    #    que le SOFR n'est publié que le lendemain matin : la dernière ligne peut donc
    #    avoir un SRF mais pas encore de SOFR (case vide).
    jours = sofr.index.union(onrrp.index).sort_values()
    t = pd.DataFrame(index=jours)

    # 2. Les niveaux bruts, alignés sur ce calendrier
    t["sofr"] = sofr["taux"]
    t["tgcr"] = tgcr["taux"]
    t["bgcr"] = bgcr["taux"]
    t["sofr_p1"] = sofr["p1"]
    t["sofr_p99"] = sofr["p99"]
    t["sofr_volume_md"] = sofr["volume_md"]
    t["onrrp_md"] = onrrp["montant_md"]
    t["onrrp_taux"] = onrrp["taux"]       # plancher du corridor
    t["srf_md"] = srf["montant_md"]
    t["srf_taux"] = srf["taux"]           # plafond du corridor
    t["tga_md"] = tga["solde_md"]
    # L'IORB est publié tous les jours calendaires : on prend la valeur du jour
    # (et, par sécurité, la dernière valeur connue si un jour manquait)
    t["iorb"] = iorb["taux"].reindex(jours, method="ffill")

    # 3. Les écarts, en points de base (1 pb = 0,01 %)
    pb = lambda x: (x * 100).round(1)  # noqa: E731  (petite fonction de conversion)
    t["sofr_iorb_pb"] = pb(t["sofr"] - t["iorb"])            # tension sur les réserves
    t["sofr_tgcr_pb"] = pb(t["sofr"] - t["tgcr"])            # prime du bilatéral / dealers
    t["sofr_plafond_pb"] = pb(t["sofr"] - t["srf_taux"])     # négatif = sous le plafond
    t["p99_plafond_pb"] = pb(t["sofr_p99"] - t["srf_taux"])  # ≥ 0 : des trades au-dessus du plafond
    t["dispersion_pb"] = pb(t["sofr_p99"] - t["sofr_p1"])    # marché homogène ou fragmenté

    # 4. Les variations. Calculées sur chaque série d'origine (et non sur le tableau
    #    aligné) pour comparer à la publication précédente, même si un jour manque.
    t["var_sofr_pb"] = pb(sofr["taux"].diff())
    t["var_tgcr_pb"] = pb(tgcr["taux"].diff())
    t["var_sofr_iorb_pb"] = t["sofr_iorb_pb"].dropna().diff().round(1)
    t["var_onrrp_md"] = onrrp["montant_md"].diff().round(3)  # 3 décimales : montants parfois < 1 Md$
    t["var_srf_md"] = srf["montant_md"].diff().round(3)
    t["var_tga_md"] = tga["solde_md"].diff().round(1)
    t["var_tga_5j_md"] = tga["solde_md"].diff(5).round(1)   # 5 publications = 1 semaine

    # 5. Le contexte : où se situe la valeur du jour par rapport à l'année écoulée
    for colonne in ["sofr_iorb_pb", "sofr_tgcr_pb", "dispersion_pb", "srf_md", "tga_md"]:
        t[f"rang_{colonne}"] = rang_dans_l_annee(t[colonne].dropna()).round(0)

    t.index.name = "date"
    return t


# --- Seuils d'alerte (étape 3c) -----------------------------------------------
# Deux niveaux par alerte : « vigilance » (à surveiller) et « tension » (signal fort).
# Calibrage visé sur l'année écoulée : vigilance ~5-10 % des jours, tension ~2-4 %.
# Une alerte qui sonne tous les jours ne sert à rien ; une qui ne sonne jamais non plus.
# « absolu » = on regarde la taille du mouvement, qu'il soit à la hausse ou à la baisse.
SEUILS = [
    {"nom": "SOFR − IORB", "colonne": "sofr_iorb_pb", "unite": "pb",
     "vigilance": 5, "tension": 10, "absolu": False,
     "pourquoi": "Réserves rares. À +10 pb, le SOFR touche le plafond (taux SRF)."},
    {"nom": "Saut de SOFR − IORB", "colonne": "var_sofr_iorb_pb", "unite": "pb",
     "vigilance": 5, "tension": 10, "absolu": True,
     "pourquoi": "Mouvement brutal du jour, hors décisions de la Fed (l'IORB bouge avec)."},
    {"nom": "SOFR − TGCR", "colonne": "sofr_tgcr_pb", "unite": "pb",
     "vigilance": 4, "tension": 5, "absolu": False,
     "pourquoi": "Le bilatéral (FICC DVP) se tend plus que le tri-party : bilans des dealers."},
    {"nom": "p99 au-dessus du plafond", "colonne": "p99_plafond_pb", "unite": "pb",
     "vigilance": 5, "tension": 10, "absolu": False,
     "pourquoi": "Une partie du marché paie plus cher que la Fed elle-même."},
    {"nom": "Dispersion p99 − p1", "colonne": "dispersion_pb", "unite": "pb",
     "vigilance": 18, "tension": 25, "absolu": False,
     "pourquoi": "Marché fragmenté : tout le monde n'accède pas au cash au même prix."},
    {"nom": "Recours au SRF", "colonne": "srf_md", "unite": "Md$",
     "vigilance": 1, "tension": 10, "absolu": False,
     "pourquoi": "Des banques empruntent au plafond de la Fed plutôt qu'au marché."},
    {"nom": "Hausse du TGA sur 5 jours", "colonne": "var_tga_5j_md", "unite": "Md$",
     "vigilance": 100, "tension": 150, "absolu": False,
     "pourquoi": "Le Trésor encaisse : autant de réserves qui quittent les banques."},
]


def calculer_alertes(t):
    """Renvoie la liste des alertes déclenchées, une ligne par (jour, alerte)."""
    lignes = []
    for s in SEUILS:
        valeurs = t[s["colonne"]].dropna()
        mesure = valeurs.abs() if s["absolu"] else valeurs
        for jour, valeur in valeurs.items():
            if mesure[jour] >= s["tension"]:
                niveau = "tension"
            elif mesure[jour] >= s["vigilance"]:
                niveau = "vigilance"
            else:
                continue
            lignes.append({"date": jour, "alerte": s["nom"], "niveau": niveau,
                           "valeur": valeur, "unite": s["unite"]})
    return pd.DataFrame(lignes).sort_values(["date", "alerte"]).set_index("date")


def afficher_calibration(t, alertes):
    """Pour chaque seuil : combien de jours il aurait sonné, quand, et où on en est."""
    print("\n=== Calibration des seuils sur l'année écoulée ===\n")
    for s in SEUILS:
        a = alertes[alertes["alerte"] == s["nom"]]
        nb_jours = t[s["colonne"]].notna().sum()
        nb_vig = (a["niveau"] == "vigilance").sum()
        nb_ten = (a["niveau"] == "tension").sum()
        derniere = t[s["colonne"]].dropna()
        signe = "|x| " if s["absolu"] else ""
        print(f"{s['nom']}  ({signe}vigilance ≥ {s['vigilance']} {s['unite']},"
              f" tension ≥ {s['tension']} {s['unite']})")
        print(f"   {s['pourquoi']}")
        print(f"   Sur {nb_jours} jours : vigilance {nb_vig} j ({nb_vig / nb_jours:.0%}),"
              f" tension {nb_ten} j ({nb_ten / nb_jours:.0%})")
        recents = ", ".join(f"{d.date()} ({v:+g})" for d, v in a["valeur"].tail(4).items())
        print(f"   Derniers déclenchements : {recents or 'aucun'}")
        print(f"   Dernière valeur : {derniere.iloc[-1]:+g} {s['unite']} le {derniere.index[-1].date()}\n")

    # Les jours « multi-alertes » : c'est là que le marché a vraiment été tendu
    par_jour = alertes.groupby(level="date").size()
    print("Les jours où 3 alertes ou plus ont sonné ensemble :")
    for jour, nb in par_jour[par_jour >= 3].items():
        noms = ", ".join(alertes.loc[[jour], "alerte"])
        print(f"   {jour.date()} : {nb} alertes ({noms})")


def afficher_controle(t):
    """Contrôle visuel : dernières lignes, statistiques des écarts, jours extrêmes."""
    print(f"\nTableau d'indicateurs : {len(t)} jours, du {t.index[0].date()} au {t.index[-1].date()}\n")

    print("--- Les 3 derniers jours (écarts en pb, montants en Md$) ---")
    colonnes = ["sofr", "tgcr", "iorb", "sofr_iorb_pb", "sofr_tgcr_pb", "sofr_plafond_pb",
                "dispersion_pb", "srf_md", "onrrp_md", "tga_md", "var_tga_5j_md"]
    print(t[colonnes].tail(3).to_string())

    print("\n--- Les écarts sur l'année (en pb) ---")
    ecarts = ["sofr_iorb_pb", "sofr_tgcr_pb", "sofr_plafond_pb", "p99_plafond_pb", "dispersion_pb"]
    print(t[ecarts].describe().loc[["min", "25%", "50%", "75%", "max"]].round(1).to_string())

    print("\n--- Les 5 jours où SOFR − IORB a été le plus élevé ---")
    print(t.nlargest(5, "sofr_iorb_pb")[["sofr", "iorb", "sofr_iorb_pb", "srf_md", "tga_md"]].to_string())

    derniere = t.dropna(subset=["sofr"]).iloc[-1]
    print(f"\nDernier SOFR publié ({derniere.name.date()}) : SOFR − IORB = {derniere['sofr_iorb_pb']:+.0f} pb,"
          f" rang dans l'année : {derniere['rang_sofr_iorb_pb']:.0f} %\n")


if __name__ == "__main__":
    tableau = construire_indicateurs()
    tableau.to_csv(DOSSIER_DATA / "indicateurs.csv")
    afficher_controle(tableau)
    print(f"-> enregistré dans {DOSSIER_DATA / 'indicateurs.csv'}")

    alertes = calculer_alertes(tableau)
    alertes.to_csv(DOSSIER_DATA / "alertes.csv")
    afficher_calibration(tableau, alertes)
    print(f"\n-> enregistré dans {DOSSIER_DATA / 'alertes.csv'}\n")
