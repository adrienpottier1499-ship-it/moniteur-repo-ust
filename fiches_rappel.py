"""
Moniteur repo UST - Étape 4d : textes des fiches rappel.

Une fiche par tuile, quatre rubriques fixes. Ce fichier ne contient QUE du texte :
tu peux le corriger ou l'enrichir librement, puis relancer etape4_page.py.

Mise en forme (volontairement minimale) :
  - une ligne vide sépare deux paragraphes ;
  - une ligne qui commence par « - » devient une puce ;
  - **texte** s'affiche en gras.
"""

FICHES = {
    # ------------------------------------------------------------------------
    "sofr": {
        "titre": "SOFR — Secured Overnight Financing Rate",
        "c_est_quoi": """
Le taux moyen auquel on emprunte du cash au jour le jour contre des Treasuries en collatéral.
C'est le taux de référence du dollar depuis la fin du LIBOR : swaps, prêts et FRN s'y indexent.

Il couvre l'essentiel du repo Treasury US, environ 3 000 Md$ par jour :
- le tri-party (plateforme BNY), où les money market funds placent leur cash ;
- le GCF (repo interdealers compensé, en aveugle) ;
- le bilatéral compensé par la FICC (DVP), où se financent les dealers et les hedge funds.
""",
        "comment_calcule": """
La Fed de New York collecte les transactions de la veille et publie vers 8 h ET le
**taux médian pondéré par les volumes** : la moitié des montants s'est traitée au-dessus,
l'autre moitié en dessous. Les trades « specials » (titres très demandés, donc prêtés à
taux bas) sont en partie écartés, pour que le SOFR reflète le financement « général ».

Elle publie aussi les percentiles 1, 25, 75 et 99 : ils montrent la dispersion des
taux autour de la médiane. Le moniteur les utilise pour deux alertes (dispersion p99 − p1,
et p99 au-dessus du plafond SRF).

Attention au décalage : le SOFR daté d'un jour J est publié le matin de J+1 ouvré.
""",
        "comment_lire": """
Le niveau seul dit peu de choses : il suit les taux de la Fed. Ce qui compte, c'est **où
il se situe dans le corridor** de la Fed, entre le plancher (taux ON RRP) et le plafond
(taux SRF), et en particulier par rapport à l'IORB (voir la tuile SOFR − IORB).

- Une hausse d'un ou deux points de base en fin de mois est normale.
- Une hausse qui dure hors des dates à risque signale un manque de cash structurel.
- Un p99 qui s'écarte de la médiane signale un marché fragmenté : certains acteurs
  paient beaucoup plus cher que les autres.
""",
        "lien_reste": """
- **TGCR** : le SOFR est presque toujours 1 à 3 pb au-dessus, car il inclut le bilatéral,
  plus cher. Un écart qui s'ouvre au-delà signale des bilans de dealers sous pression.
- **IORB** : SOFR − IORB est le meilleur résumé de la rareté des réserves bancaires.
- **SRF** : quand le SOFR approche le plafond, les banques ont intérêt à emprunter à la Fed.
- **TGA et ON RRP** : ce sont les deux « réservoirs » qui retirent ou rendent du cash au marché.
""",
    },
    # ------------------------------------------------------------------------
    "tgcr": {
        "titre": "TGCR — Tri-party General Collateral Rate",
        "c_est_quoi": """
Le taux du repo **tri-party** contre Treasuries : un agent (BNY) se place entre le prêteur
et l'emprunteur, gère le collatéral et le règlement. Côté prêteurs de cash, on trouve
surtout les money market funds ; côté emprunteurs, les dealers.

C'est le segment le plus « propre » et le moins cher du repo Treasury. Le moniteur
télécharge aussi le **BGCR** (Broad General Collateral Rate), qui ajoute au tri-party le
repo interdealers GCF ; en pratique BGCR et TGCR sont presque toujours identiques.
""",
        "comment_calcule": """
Même méthode que le SOFR : médiane des taux pondérée par les volumes, publiée par la Fed
de New York à J+1 vers 8 h ET. Les opérations de la Fed elle-même (ON RRP) sont exclues.
Le volume tourne autour de 1 200 Md$ par jour.
""",
        "comment_lire": """
Le TGCR mesure le coût du cash **pour les emprunteurs les mieux placés**, sur la
plateforme la plus liquide. Quand le TGCR monte, ce n'est pas un problème de dealers :
c'est le cash lui-même qui devient rare chez les money market funds.

À l'inverse, si le SOFR monte et que le TGCR reste stable, la tension est ailleurs,
dans le bilatéral : bilans des dealers, positions à leviers des hedge funds
(basis trade), fin de période réglementaire.
""",
        "lien_reste": """
- **SOFR − TGCR** (alerte du moniteur) : 2 pb est l'écart habituel ; à 4-5 pb, le
  bilatéral se tend nettement plus que le tri-party.
- **ON RRP** : un money market fund place au TGCR s'il est au-dessus du taux ON RRP,
  sinon il place à la Fed. Avec un TGCR bien au-dessus du plancher, l'ON RRP se vide.
""",
    },
    # ------------------------------------------------------------------------
    "sofr_iorb": {
        "titre": "SOFR − IORB — la rareté des réserves",
        "c_est_quoi": """
L'IORB (Interest on Reserve Balances) est le taux que la Fed verse aux banques sur leurs
réserves, c'est-à-dire leur cash déposé à la Fed. Il est fixé par le FOMC, à l'intérieur
du corridor : aujourd'hui 15 pb au-dessus du plancher ON RRP et 10 pb sous le plafond SRF.

L'écart SOFR − IORB compare le prix du cash **sur le marché** au rendement du cash
**laissé à la Fed**. C'est l'indicateur que la Fed elle-même suit pour juger si les
réserves sont « abondantes » ou en train de devenir rares.
""",
        "comment_calcule": """
SOFR − IORB, exprimé en points de base (1 pb = 0,01 %). L'IORB vient de FRED (Fed de
Saint-Louis), téléchargé sans clé.

Le moniteur suit aussi le **saut** de cet écart d'un jour à l'autre : comme l'IORB bouge
en même temps que les taux de la Fed, ce saut neutralise les décisions du FOMC et ne
réagit qu'aux vrais mouvements de marché.

Le **rang** indique la part des jours de l'année écoulée où l'écart était plus bas.
""",
        "comment_lire": """
L'arbitrage de base : une banque qui a des réserves gagne l'IORB sans risque. Elle ne
prête en repo que si le repo paie plus. Tant que les réserves sont abondantes, ce
cash afflue et tire le SOFR **sous** l'IORB.

- **SOFR sous l'IORB** : réserves abondantes, le cash cherche preneur.
- **Autour de 0** : zone de transition, les banques deviennent sélectives.
- **Nettement au-dessus** : le cash manque. À +10 pb, le SOFR touche le plafond SRF.

Référence historique : en septembre 2019, avec des réserves devenues trop rares, le SOFR
a bondi à 5,25 % pour un taux sur réserves à 2,10 %. C'est cet épisode qui a conduit la
Fed à créer le SRF.
""",
        "lien_reste": """
- **SRF** : la conséquence directe d'un écart qui monte. Si le marché paie plus que le
  plafond, les banques vont chercher le cash à la Fed.
- **TGA et ON RRP** : chaque dollar qui entre au TGA ou à l'ON RRP sort des réserves
  bancaires (voir la tuile TGA). Ce sont les causes ; SOFR − IORB est l'effet.
- **Dates à risque** : un écart élevé en fin de mois est banal ; un écart élevé un jour
  ordinaire est le vrai signal.
""",
    },
    # ------------------------------------------------------------------------
    "srf": {
        "titre": "SRF — Standing Repo Facility",
        "c_est_quoi": """
Le guichet permanent où la Fed **prête** du cash au jour le jour contre Treasuries,
agencies et MBS, au taux du **plafond** du corridor. Créé en 2021 après la crise de
septembre 2019, il sert de soupape : si le repo de marché devient plus cher que le taux
SRF, les contreparties éligibles (primary dealers et banques admises) peuvent venir
emprunter à la Fed.

Deux opérations par jour : le matin (8 h 15 ET) et l'après-midi (13 h 30 ET).
""",
        "comment_calcule": """
Le moniteur additionne les montants acceptés des deux opérations du jour (en Md$), en
gardant le détail matin / après-midi dans data/srf.csv, et ignore les opérations de
test (« Small Value Exercises »).

Le format a changé le 11/12/2025 : avant, adjudications avec un taux minimum ; depuis,
taux fixe et toute la demande servie (« full allotment »). Le taux reste celui du plafond.
""",
        "comment_lire": """
En temps normal, le SRF est à zéro : le marché est moins cher que la Fed, personne n'a
de raison d'y aller. Tout recours significatif est donc un signal.

- **Quelques centaines de millions** : bruit, tests, ajustements de fin de journée.
- **Plus de 1 Md$** : une partie du marché a trouvé le cash trop cher ailleurs.
- **Plus de 10 Md$** : tension nette. Sur l'année écoulée, cela n'est arrivé que
  autour des fins de mois, de la fin d'année, des échéances fiscales et des gros
  règlements de Treasuries.

Un recours **le matin** est plus parlant qu'un recours l'après-midi : la tension est
visible dès l'ouverture, avant les flux de la journée.
""",
        "lien_reste": """
- **SOFR − IORB et p99** : quand le haut de la distribution du SOFR dépasse le taux SRF,
  le recours au SRF suit en général le même jour.
- **ON RRP** : c'est son miroir au plancher. Plafond actif et plancher vide : le système
  est plus près de la pénurie que de l'abondance.
- **Règlements de Treasuries** : les acheteurs doivent financer les titres le jour du
  règlement, ce qui pèse sur le repo exactement ce jour-là.
""",
    },
    # ------------------------------------------------------------------------
    "onrrp": {
        "titre": "ON RRP — Overnight Reverse Repo",
        "c_est_quoi": """
Le guichet où la Fed **emprunte** du cash au jour le jour, en donnant des Treasuries en
collatéral, au taux du **plancher** du corridor. Il est ouvert aux money market funds,
aux agences fédérales (GSE) et aux banques. Une opération par jour, à 12 h 45 ET.

C'est le « parking » du cash excédentaire : quand le marché paie moins que le taux
ON RRP, les fonds placent à la Fed.
""",
        "comment_calcule": """
Montant total accepté par la Fed lors de l'opération du jour (en Md$), avec le nombre de
contreparties et le taux servi. Les opérations de test sont écartées. Publication le
jour même, vers 13 h 15 ET.
""",
        "comment_lire": """
L'ON RRP mesure le **cash en trop** dans le système.

- **Plusieurs centaines de Md$** : abondance. Fin 2022, il dépassait 2 500 Md$.
- **Quasiment vide**, comme aujourd'hui : il n'y a plus de cash excédentaire. Les fonds
  trouvent mieux sur le marché (le TGCR est au-dessus du plancher).

Ce n'est pas une alerte du moniteur, car il est vide presque toute l'année. C'est un
**état de fond** : le coussin a disparu. Conséquence : toute nouvelle ponction (hausse du
TGA, réduction du bilan de la Fed) se prend désormais directement sur les réserves des
banques.

Un rebond ponctuel (fin d'année, fin de trimestre) signifie que les banques réduisent
leur bilan et refusent le cash des fonds, qui se rabattent sur la Fed.
""",
        "lien_reste": """
- **TGCR** : les money market funds arbitrent entre le TGCR et le taux ON RRP.
- **TGA** : tant que l'ON RRP était plein, une hausse du TGA était absorbée par lui.
  Vide, elle pèse sur les réserves, donc sur SOFR − IORB.
- **SRF** : son miroir au plafond.
""",
    },
    # ------------------------------------------------------------------------
    "tga": {
        "titre": "TGA — Treasury General Account",
        "c_est_quoi": """
Le compte courant du Trésor américain à la Fed. Tous les impôts encaissés et tous les
produits d'émission de dette y entrent ; toutes les dépenses fédérales et tous les
remboursements de dette en sortent.

Le Trésor annonce chaque trimestre le solde qu'il vise ; le niveau effectif bouge
fortement autour des dates d'impôts et de règlement des adjudications.
""",
        "comment_calcule": """
Solde de clôture publié dans le Daily Treasury Statement (Fiscal Data, sans clé), en
Md$, ainsi que les dépôts et retraits du jour. Publication vers 16 h ET le jour ouvré
suivant. Le moniteur suit aussi la variation sur 5 publications (une semaine).
""",
        "comment_lire": """
Le TGA est un **passif de la Fed**, comme les réserves bancaires et l'ON RRP. Au bilan de
la Fed, à actif inchangé :

**réserves bancaires = actifs de la Fed − billets − TGA − ON RRP**

Donc chaque dollar qui entre au TGA (impôts payés, Treasuries réglés) **sort des
réserves** des banques. Une hausse de 100 Md$ du TGA en une semaine, c'est 100 Md$ de
réserves en moins, si l'ON RRP ne peut plus amortir (c'est le cas aujourd'hui).

- **Hausse rapide** : drainage de liquidité, souvent aux échéances fiscales et aux
  grosses semaines de règlement.
- **Baisse** : le Trésor dépense ou rembourse, le cash revient vers les banques.
""",
        "lien_reste": """
- **ON RRP** : l'autre réservoir. Vide, il ne peut plus compenser une hausse du TGA.
- **SOFR − IORB** : c'est là que l'effet d'un drainage de réserves devient visible.
- **Dates à risque** : impôts (15/01, 15/04, 15/06, 15/09, 15/12) et règlements de
  Treasuries font monter le TGA ; le calendrier permet de l'anticiper.
""",
    },
}
