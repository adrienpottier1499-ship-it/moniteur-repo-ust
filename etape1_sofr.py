"""
Moniteur repo UST - Étape 1 : récupérer le dernier SOFR publié par la Fed de New York.

Lancer dans le Terminal :
    cd ~/Desktop/Perso/JARVIS/"Moniteur Repo"
    python3 etape1_sofr.py
"""

import json
import urllib.request

# Adresse de l'API publique de la Fed de New York (gratuite, sans clé)
URL = "https://markets.newyorkfed.org/api/rates/secured/sofr/last/1.json"


def recuperer_sofr():
    # 1. On interroge l'API (comme si on ouvrait la page dans un navigateur)
    with urllib.request.urlopen(URL, timeout=15) as reponse:
        donnees = json.load(reponse)

    # 2. La réponse contient une liste "refRates" : on prend la première (la plus récente)
    return donnees["refRates"][0]


def afficher(sofr):
    print()
    print("=== SOFR - dernier fixing publié ===")
    print(f"Date            : {sofr.get('effectiveDate')}")
    print(f"Taux            : {sofr.get('percentRate')} %")
    print(f"Volume          : {sofr.get('volumeInBillions')} Md$")
    p1, p99 = sofr.get("percentPercentile1"), sofr.get("percentPercentile99")
    if p1 is not None and p99 is not None:
        print(f"Percentile 1-99 : {p1} % -> {p99} %  (écart {round((p99 - p1) * 100)} pb)")
    print()


if __name__ == "__main__":
    try:
        afficher(recuperer_sofr())
    except Exception as erreur:
        print("Impossible de récupérer le SOFR :", erreur)
        print("Copie ce message et envoie-le à Claude.")
