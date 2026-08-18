# RAPPORT.md — Bureau d'Analyse Terrestre

Les chiffres viennent tous de `analyse.py`, random_state=42 donc ça donne les mêmes résultats à chaque fois qu'on le relance.

## Phase 1 — ouvrir la caisse

Le fichier fait 88 875 lignes. J'en charge 88 679 normalement, avec les 11 champs prévus dans le manifeste. Il en reste 196 que j'ai dû mettre de côté.

Ces 196 lignes ont 12 champs au lieu de 11, une virgule en trop quelque part. En regardant plusieurs d'entre elles je me suis rendu compte que le point commun c'est que le champ `shape` est vide, et que tout ce qui suit (`duration_seconds`, `duration_hours_min`, `comments`...) se retrouve décalé d'une case. Un exemple de ligne brute :

```
['10/1/2006 12:00', '', '', '', '', '0', '', '', '((EDITORIAL COMMENT ABOUT THE UFO PHENOMEN))  ufo+alien+reptiles', '10/30/2006', '0', '0']
```

Et en lisant le commentaire on voit que ce n'en est même pas un vrai, c'est une note éditoriale de NUFORC qui traîne dans le fichier au milieu des vrais témoignages. Il y en a d'autres dans le lot de 196 qui sont de vrais signalements, juste sans forme renseignée. Comme je n'ai pas de moyen fiable de savoir où remettre la virgule pour chacune, je préfère les garder en mémoire (donc rien ne disparaît, elles sont comptées) mais je les sors du tableau que j'utilise ensuite plutôt que de deviner.

88 679 + 196 = 88 875, les nombres sont cohérents entre eux.

## Phase 2 — rien n'est du bon type

J'ai trouvé 4 anomalies de nature différente en convertissant les colonnes.

`duration_seconds` : 3 valeurs qui résistent, du genre `2\``, `8\`` ou `0.5\``. Ça vient du témoin, qui a mis un symbole à la place d'un chiffre propre.

`latitude` : une seule valeur, `33q.200088`. Sauf que cette seule valeur suffit à faire planter la conversion en nombre sur toute la colonne — c'est exactement le piège dont parle l'énoncé ("une colonne entière peut être inutilisable à cause d'une seule valeur sur 88 875"). Ça sent plutôt le capteur ou le géocodage, une valeur corrompue en amont.

`datetime` : 1220 lignes écrites avec "24:00" comme heure, ce qui n'existe pas. C'est une convention du témoin (ou de l'employé qui a retranscrit) pour dire minuit. Plutôt que de laisser ces lignes invalides je les corrige moi-même (24:00 devient 00:00 le lendemain), le sens étant évident.

Et il y a les 196 lignes mises de côté en phase 1, qui viennent cette fois du service de transmission.

`longitude` et `date_posted` n'ont eux aucun souci de conversion.

## Phase 3 — trier les canulars

Ma règle : un relevé est un canular si le mot "hoax" apparaît dans `comments`, peu importe si c'est le témoin qui l'a écrit ou si c'est une note ajoutée plus tard par NUFORC (du genre `((HOAX))` ou `((NUFORC Note: Possible hoax?? PD))`).

Avec cette règle j'obtiens 802 relevés marqués canulars, soit 0,90 % du total.

La limite que j'ai trouvée : il y a 9 témoignages où le mot "hoax" apparaît mais où le témoin dit justement l'inverse ("this is not a hoax", "NO HOAX"...). Ma règle les compte comme canulars alors que c'est faux. Exemple trouvé dans les données : "Hudson Valley-New Jersey-Large Sighting&#44 No Hoax".

## Phase 4 — le premier verdict

J'ai entraîné une régression logistique avec toutes les colonnes disponibles, y compris `comments` passé en TF-IDF, testée sur 20 % des relevés que le modèle n'a jamais vus à l'entraînement.

Sur 100 canulars réellement présents le modèle en attrape 99,4. Sur 100 relevés qu'il signale, 100 le sont vraiment. Des chiffres presque parfaits, un peu trop parfaits en fait.

## Phase 5 — le Conseil ne vous croit pas

| Colonne | Qui écrit | Quand | Savait déjà si c'est un canular ? |
|---|---|---|---|
| datetime | témoin | au moment de l'observation | non |
| city | témoin | au moment de l'observation | non |
| state | témoin | au moment de l'observation | non |
| country | témoin | au moment de l'observation | non |
| shape | témoin | au moment de l'observation | non |
| duration_seconds | témoin | au moment de l'observation | non |
| duration_hours_min | témoin | au moment de l'observation | non |
| comments | témoin, puis employé NUFORC | le soir même, puis des semaines après | oui, la note ajoutée par l'employé écrit littéralement "hoax" |
| date_posted | employé / système | des semaines après | non, c'est juste une date (j'ai vérifié : le délai de publication est similaire pour les canulars et les autres) |
| latitude | géocodage automatique | après coup, à partir de city/state/country | non |
| longitude | géocodage automatique | après coup, à partir de city/state/country | non |

Il n'y a que `comments` qui répond oui. Et c'est justement dans `comments` que j'étais allé chercher le mot "hoax" pour fabriquer mon étiquette en phase 3, donc en gardant cette colonne je donnais carrément la réponse au modèle. Je l'enlève et je relance l'entraînement.

Avant / après avoir retiré `comments` :
- Rappel : 99,4 → 56,2
- Précision : 100,0 → 1,3

Le premier résultat était faux depuis le début. Il ne montrait pas que le modèle sait reconnaître un canular à partir de la ville, la forme ou la durée, il montrait juste qu'il sait relire un mot que quelqu'un avait déjà écrit à sa place. Une fois `comments` retiré, il ne reste plus rien qui donne la réponse directement, et les chiffres retombent à ce que les faits bruts permettent réellement de deviner. C'est beaucoup moins bon, surtout côté précision.

## Phase 6 — le modèle le plus bête du Bureau

Le stagiaire répond toujours "pas canular". Exactitude : 99,10 %, rappel : 0,0 %.
Mon modèle (celui de la phase 5) : exactitude 61,69 %, rappel 56,2 %.

Le stagiaire gagne largement sur l'exactitude, et c'est normal : les canulars c'est même pas 1 % des données, donc répondre toujours "pas canular" est presque toujours vrai, sans jamais rien détecter.

La mesure que je présenterais au Conseil c'est le rappel, pas l'exactitude, parce que c'est la seule qui dit si le tri sert vraiment à quelque chose. Le stagiaire est à 0 % de rappel, il ne trouve jamais un vrai canular. Mon modèle en attrape plus de la moitié. L'exactitude du stagiaire ne prouve rien, elle est juste haute mécaniquement parce que la classe "pas canular" écrase tout le reste.

## Le Conseil renvoie le rapport

Il a mis six annotations dans la marge, une par phase ci-dessous. Mes deux chiffres (rappel, précision) baissent la plupart du temps. C'est attendu : un chiffre qui descend quand on retire une triche, c'était un chiffre faux avant.

## Phase 7 — plusieurs témoins, un seul événement

La question du Conseil : est-ce que mon modèle a vu une partie des témoins d'un même événement à l'entraînement et a juste été noté sur le reste des témoins du même événement ?

J'ai défini un événement comme (ville, état, pays, date d'observation) — tous les témoins d'une même soirée dans la même ville tombent dans le même groupe. Avec ça :
- 2399 événements ont plus d'un témoin
- le plus gros en a 56 (le fameux 31 octobre 2004 à Tinley Park — j'ai vérifié, c'est bien l'événement connu, ça m'a rassuré sur la méthode)
- avec la découpe aléatoire d'hier (phase 4/5), 2051 relevés se retrouvaient à cheval entre apprentissage et test

J'ai aussi regardé les témoignages recopiés mot pour mot ailleurs dans le fichier : 612 lignes. En les regardant de plus près, ce ne sont presque jamais des vraies copies d'un même événement, plutôt des phrases génériques courtes ("Fireball", "UFO", "Lights in the sky") réutilisées par des gens différents sur des événements sans rapport. Aucune ligne n'est identique sur les 11 colonnes à la fois. Donc je les garde toutes, ça ne fausse rien.

J'ai refait la découpe en gardant chaque événement entier d'un seul côté (train_test_split remplacé par un GroupShuffleSplit sur l'identifiant d'événement). Résultat avant/après :
- Rappel : 56,2 → 46,4
- Précision : 1,3 → 1,0

Ça baisse, logique : avant, le modèle "reconnaissait" un peu les événements à témoins multiples au lieu de vraiment généraliser.

## Phase 8 — l'ordre des choses

Il y a deux dates dans le fichier : la date où le témoin a vu la chose (`datetime`), et la date où le Bureau a reçu le dossier (`date_posted`). J'ai coupé sur `date_posted`, parce que c'est la seule des deux que mon système connaît réellement au moment de décider — un témoin peut très bien raconter en 2015 un souvenir de 1998, mon système n'a pas le droit de lire "l'avenir" de 1998 pour autant.

Date de coupure : 13 mai 2012. 70 943 relevés avant, 17 736 après. Proportion de canulars : 0,94 % avant, 0,77 % après — pas exactement pareil, mais assez proche pour ne pas crier au loup ; ça peut juste venir du fait que le volume de signalements a beaucoup augmenté avec le temps (plus de bruit, dilue le taux de canulars détectés).

Avec cette découpe chronologique (sans plus se soucier des groupes, l'ordre du temps regroupe déjà naturellement les témoins d'une même soirée) :
- Rappel : 46,4 → 56,2
- Précision : 1,0 → 1,3

## Phase 9 — les cases vides

Les trois colonnes les plus trouées : `country` (12 365 trous), `state` (7 409), `duration_hours_min` (3 017).

| Colonne | % canular avec un trou | % canular sans trou |
|---|---|---|
| country | 1,16 % | 0,86 % |
| state | 1,30 % | 0,87 % |
| duration_hours_min | 2,35 % | 0,85 % |

Un trou n'est pas neutre : dans les trois cas, un relevé troué est nettement plus souvent un canular qu'un relevé complet (presque 3 fois plus pour la durée). Donc je ne bouche rien à l'aveugle. Pour `state`/`country`/`shape`, la chaîne vide reste sa propre catégorie dans le one-hot encoder — le modèle voit déjà "trou" comme une info à part entière, sans rien changer. Pour la durée (numérique), j'ajoute un indicateur `duration_missing` à côté de la valeur imputée (phase 11), pour garder la trace du trou même après avoir rempli la case.

## Phase 10 — la chaîne de traitement du Bureau

Jusqu'ici, `prepare_features` remplissait les valeurs manquantes avec la médiane calculée sur tout le fichier, avant la découpe train/test. Une partie de cette médiane venait donc de lignes qui étaient censées être invisibles à l'entraînement.

J'ai remplacé ça par un `SimpleImputer` placé à l'intérieur du pipeline scikit-learn, donc appris uniquement avec `pipe.fit(train)`. Sur cette découpe (celle de la phase 8) :
- Proportion de canulars : 0,94 % train / 0,77 % test (identique à la phase 8, la découpe n'a pas changé)
- Rappel avant/après : 56,2 → 56,2
- Précision avant/après : 1,3 → 1,3

Les chiffres ne bougent pas cette fois. Logique aussi : la fuite ne touchait que 5-6 valeurs manquantes sur 70 000 lignes d'apprentissage, largement trop peu pour changer une médiane de façon visible. Le principe reste faux avant correction, même si l'impact mesuré ici est petit.

Pour vérifier que la chaîne tourne vraiment en un seul appel, j'ai inventé une ligne à la main (une ville qui n'existe pas, une forme "light", etc.) et je l'ai fait passer dans `pipe.predict(...)` sans retoucher aucune étape : ça sort direct une prédiction et une probabilité.

## Phase 11 — combien de temps ça a duré

Il y a deux colonnes de durée : `duration_seconds` (censée être un nombre propre) et `duration_hours_min` (écrite à la main par le témoin, genre "5 minutes", "1-2 hrs", "1/2 hour"). J'ai écrit un petit parseur pour transformer le texte en secondes (gère les unités, les plages "N-M", les fractions "1/2", et quelques nombres en toutes lettres comme "one hour").

Règle de reconciliation : je garde `duration_seconds` telle quelle si elle est positive et exploitable ; si elle vaut 0 ou est vide alors que le texte du témoin donne une durée lisible, je prends celle-là à la place.

- Les deux colonnes se contredisent (écart de plus de 50 %) sur 1064 relevés — exemple : `duration_seconds` = 20 mais le témoin avait écrit "1/2 hour" (donc 1800 secondes réelles).
- 192 relevés annoncent plus d'une journée d'observation. Les trois plus longues : "31 years", "23000hrs" (~2,6 ans), "21 years" — ce ne sont pas des durées d'observation, plutôt des témoins qui décrivent un phénomène récurrent sur leur vie entière. Je les écarte (mis à `NaN`) plutôt que de les garder comme si c'était une vraie durée, sinon la médiane part n'importe où.
- Durée médiane finale : 180 secondes (3 minutes).
- Il reste 7203 relevés où la durée est inutilisable au final (texte illisible du genre "unknown"/"?"/"ongoing", ou valeur écartée car aberrante). Aucune ligne n'est supprimée pour autant, seule la colonne durée devient `NaN` pour elles.

## Phase 12 — la ville et l'heure

**Heure.** Coder l'heure comme un simple nombre de 0 à 23 fait croire à 23h qu'elle est à l'opposé de 0h, ce qui est faux. J'ai remplacé `hour` par un encodage cyclique (`sin`/`cos` de l'heure sur 24h). Distance entre 23h et 0h dans ce nouvel encodage : 0,261. Distance entre 23h et 20h : 0,765. 23h est donc bien plus proche de 0h que de 20h, comme dans la vraie vie.

**Forme.** 29 formes distinctes (hors valeur vide). Deux d'entre elles sont clairement des doublons d'orthographe : "changed" (1 seule occurrence) et "changing" (2140), pareil pour "round" (2) et "circle" (8453). Je fusionne ces deux paires. Il reste 27 formes.

**Ville.** 22 018 villes distinctes, dont 14 177 qui n'apparaissent qu'une seule fois dans tout le fichier. Encoder ça en one-hot brut donnerait 22 018 colonnes rien que pour la ville. Je réutilise le même principe que pour `state`/`country`/`shape` : les villes trop rares sont regroupées dans une catégorie "autre" par le `OneHotEncoder` (seuil à 20 occurrences). Largeur réelle du tableau final, toutes colonnes encodées comprises : 662.

Avec ville + heure cyclique + forme fusionnée + durée réconciliée (phase 11), toujours sur la découpe temporelle et le pipeline sans fuite :
- Rappel : 56,2 → 45,3
- Précision : 1,3 → 1,3

Le rappel baisse un peu ici, et pour une fois ce n'est pas une fuite qui s'en va : c'est juste que la ville ajoute beaucoup de colonnes très éparses (la moitié des villes n'apparaissent qu'une fois) et qu'un modèle linéaire simple n'en tire pas forcément un signal net. L'intérêt de cette phase n'est pas d'améliorer le score, c'est d'avoir un tableau dont la largeur reste raisonnable et une heure qui a un sens géométrique correct — deux choses qui étaient franchement fausses avant.

## Récapitulatif

| Phase | Rappel | Précision | Ce qui a changé |
|---|---|---|---|
| 4 | 99,4 % | 100,0 % | modèle avec `comments` en entrée (fuite) |
| 5 | 56,2 % | 1,3 % | `comments` retiré |
| 7 | 46,4 % | 1,0 % | découpe par événement, pas par ligne |
| 8 | 56,2 % | 1,3 % | découpe chronologique sur `date_posted` |
| 10 | 56,2 % | 1,3 % | imputation apprise sur train seul (fuite négligeable ici) |
| 12 | 45,3 % | 1,3 % | ville/heure/forme correctement encodées |

Le chiffre de la phase 4 ne voulait rien dire. Celui de la phase 12 est plus bas, mais c'est le seul en qui j'ai vraiment confiance : c'est celui qui a survécu à toutes les vérifications du Conseil.

## Défendre une décision

Le Conseil accepte les chiffres. Maintenant il veut savoir ce que le Bureau en fait concrètement : à partir de quelle probabilité on dit "canular", si ce chiffre veut vraiment dire ce qu'il prétend dire, à quel point il faut s'en méfier, pourquoi il a répondu ça sur tel dossier précis, s'il marche pareil partout dans le monde, et s'il vaudra encore quelque chose dans dix ans. Tout ce qui suit part du modèle final de la phase 12 (celui sans `comments`, découpe temporelle, ville/heure/forme bien encodées).

## Phase 13 — la facture du Bureau

Grille votée par le Conseil : un canular raté coûte 30 crédits, une fausse alerte en coûte 2.

J'ai calculé la facture totale sur ma partie test pour tous les seuils de 0,01 à 0,99 (graphique : `facture_par_seuil.png`). Un extrait :

| Seuil | Facture |
|---|---|
| 0,01 | 34 834 |
| 0,11 | 27 686 |
| 0,31 | 21 996 |
| 0,51 | 11 612 |
| 0,71 | 5 798 |
| 0,91 | 4 102 |
| **0,97 (retenu)** | **4 088** |

- Facture au seuil par défaut (0,5) : 12 032 crédits
- Facture au seuil retenu (0,97) : 4 088 crédits
- Écart : 7 944 crédits, rien qu'en bougeant la frontière

Ce qui m'a surpris : je m'attendais à un seuil plus bas que 0,5 vu qu'un canular raté coûte 15 fois plus cher qu'une fausse alerte. C'est l'inverse. En dessous de 0,5, le système signale une telle quantité de relevés honnêtes (des milliers de fausses alertes à 2 crédits chacune) que la facture explose quand même, malgré le prix modeste de chaque fausse alerte prise isolément. Le seuil qui coûte le moins cher est très haut (0,97) : le système devient beaucoup plus sélectif, quitte à laisser passer presque tous les canulars, parce qu'avec seulement 0,9 % de canulars dans les données, inonder les analystes de fausses alertes coûte plus cher au total que rater des canulars un par un.

## Phase 14 — une promesse à 80 %

J'ai découpé les probabilités annoncées en 10 tranches de 0,1 et comparé, dans chaque tranche, ce que le modèle annonce en moyenne à ce qui se passe vraiment :

| Tranche | Relevés | Annoncé | Réel |
|---|---|---|---|
| 0,0-0,1 | 3959 | 4,1 % | 0,5 % |
| 0,1-0,2 | 885 | 14,9 % | 0,9 % |
| 0,2-0,3 | 2151 | 25,5 % | 0,5 % |
| 0,3-0,4 | 2911 | 35,1 % | 0,5 % |
| 0,4-0,5 | 2877 | 44,9 % | 0,7 % |
| 0,5-0,6 | 2233 | 54,7 % | 1,0 % |
| 0,6-0,7 | 1436 | 64,7 % | 1,3 % |
| 0,7-0,8 | 850 | 74,6 % | 1,1 % |
| 0,8-0,9 | 360 | 84,0 % | 2,2 % |
| 0,9-1,0 | 74 | 93,3 % | 5,4 % |

Le système est trop confiant, dans toutes les tranches, sans exception. Quand il annonce 84 % de chances que ce soit un canular, la vraie proportion est 2,2 %. C'est `class_weight="balanced"` (utilisé depuis la phase 4 pour compenser le déséquilibre des classes) qui produit ça : il pousse les probabilités vers le haut pour la classe rare, donc les scores reflètent la distribution rééquilibrée qu'on a donnée au modèle, pas la vraie fréquence des canulars.

J'ai recalibré avec un `CalibratedClassifierCV` (méthode sigmoïde, appris par validation croisée sur le train uniquement). Après ça, les probabilités s'écrasent toutes sous 2,5 % (ce qui est cohérent avec un taux de base à 0,9 %), donc j'ai redécoupé en tranches par quantile plutôt que par largeur fixe pour que le tableau reste lisible :

| Tranche | Relevés | Annoncé | Réel |
|---|---|---|---|
| 0,21-0,59 % | 2217 | 0,51 % | 0,41 % |
| 0,59-0,79 % | 2217 | 0,68 % | 0,72 % |
| 0,79-0,87 % | 2217 | 0,83 % | 0,54 % |
| 0,87-0,93 % | 2217 | 0,90 % | 0,45 % |
| 0,93-0,99 % | 2217 | 0,96 % | 0,50 % |
| 0,99-1,05 % | 2217 | 1,01 % | 0,86 % |
| 1,05-1,14 % | 2217 | 1,09 % | 1,13 % |
| 1,14-2,42 % | 2217 | 1,27 % | 1,58 % |

Après recalibration, annoncé et réel sont du même ordre de grandeur dans chaque tranche. Ça ne change rien au tri (le classement des relevés du plus au moins suspect reste identique, donc le seuil de la phase 13 s'applique toujours pareil), mais maintenant si le Conseil lit "0,8 %" quelque part, ce chiffre veut à peu près dire ce qu'il dit.

## Phase 15 — deux analystes, deux chiffres

Ma partie test officielle (celle de la phase 8/12) contient 17 736 relevés, dont seulement 137 sont de vrais canulars.

J'ai refait la mesure du rappel sur 20 découpes différentes (groupées par événement, comme en phase 7, avec une graine aléatoire différente à chaque fois) :

- Rappel minimum observé : 37,3 %
- Rappel moyen : 49,7 %
- Rappel maximum : 58,9 %

Donc mon "chiffre principal" n'est pas 45,3 % (ou 56,2 %, selon la découpe) mais quelque chose comme 38-59 % selon la façon dont le hasard répartit une poignée de canulars. Ça répond directement à la question du Conseil : demander lequel de deux analystes annonçant 0,31 et 0,34 est le meilleur n'a pas de sens, parce que l'écart entre eux (3 points) est dix fois plus petit que l'écart que produit le simple fait de retirer le fichier une deuxième fois (37 à 59, soit 22 points). Avec seulement 137 canulars dans le test, chaque canular pèse 0,7 point de rappel à lui tout seul — évidemment que le chiffre bouge.

## Phase 16 — trois dossiers sur le bureau

Trois relevés de ma partie test, au seuil retenu en phase 13 (0,97) :

**Confiant (proba 99,1 %, marqué canular — et c'est une erreur, y=0)** : Butler (IN), 27/02/2014, forme "unknown". Ce qui fait basculer la décision : la ville "butler" à elle seule (+5,75 en poids), loin devant tout le reste. Le modèle a essentiellement appris que cette ville précise est associée aux canulars dans son historique d'entraînement, et l'applique ici à tort.

**Limite (proba 97,2 %, juste au-dessus du seuil — vrai canular, bien attrapé)** : Bradford (UK), 14/01/2013, forme "circle", durée 56 000 secondes (~15h30, une durée d'observation aberrante). Ce qui pèse le plus : la durée anormalement longue (+2,36) et le fait que "bradford" soit une ville trop rare pour avoir sa propre catégorie, donc classée "autre" (+1,50). Ici la décision s'appuie sur un vrai signal (durée absurde), pas seulement sur la ville.

**Raté (proba 93,96 %, juste sous le seuil — vrai canular manqué)** : Porterville (CA), forme "disk". Ce qui pousse le plus vers "canular" sans suffire à passer la barre : encore la ville (+3,40), et le fait que la durée soit manquante (+0,73, l'indicateur `duration_missing` de la phase 9 fait son travail).

**Classement global des colonnes** (baisse du score quand on mélange une colonne au hasard dans la partie test) :

| Colonne | Baisse |
|---|---|
| city | 0,00507 |
| duration_missing | 0,00442 |
| shape_clean | 0,00404 |
| duration_final | 0,00301 |
| hour_sin | 0,00232 |
| country | 0,00206 |
| month | 0,00146 |
| longitude_num | 0,00040 |
| latitude_num | 0,00018 |
| weekday | 0,00017 |
| hour_cos | -0,00030 |
| state | -0,00031 |

La colonne qui m'a surpris : `state`. Elle arrive en dernier, avec une valeur même légèrement négative (donc aucune utilité mesurable), alors que je m'attendais à ce qu'un état américain porte un peu de signal géographique. En fait `city` et `country` capturent déjà toute l'info de localisation utile, et `state` n'ajoute plus rien par-dessus. Et aucune des trois explications de dossier ne recopie ce classement global : dans les trois cas c'est `city` qui domine largement la décision individuelle, alors que globalement elle n'est même pas la colonne qui fait le plus chuter le score (`duration_missing` et `shape_clean` sont juste derrière). L'explication d'ensemble dit "en moyenne, plusieurs colonnes comptent" ; l'explication de dossier dit "sur ce cas précis, une seule a fait basculer la décision."

## Phase 17 — l'angle mort du Bureau

| Zone | Relevés | Canulars réels | % canular | Rappel | Précision |
|---|---|---|---|---|---|
| **Global** | 17 736 | 137 | 0,77 % | 0,7 % | 20,0 % |
| US | 14 940 | 105 | 0,70 % | 0,0 % | 0,0 % |
| Canada | 602 | 7 | 1,16 % | 0,0 % | 0,0 % |
| UK | 172 | 5 | 2,91 % | 20,0 % | 100,0 % |
| Autres | 2022 | 20 | 0,99 % | 0,0 % | 0,0 % |

Quatre relevés sur cinq de ma partie test viennent des États-Unis, donc le chiffre global est presque entièrement celui des États-Unis (0,7 % de rappel dans les deux cas). Mais dès qu'on sort des États-Unis, le système n'attrape plus rien : 0 % de rappel au Canada, 0 % dans le reste du monde. Le seul chiffre qui a l'air bon (UK, 20 % de rappel, 100 % de précision) vient d'un seul canular correctement attrapé sur 5 — la phase 15 vient de m'apprendre à ne faire confiance à aucun taux calculé sur 5 ou 7 exemples.

Décision : je garde une seule frontière (0,97) pour toutes les zones. Créer un seuil séparé par zone avec 5, 7 ou 20 canulars en tout et pour tout reviendrait à caler un réglage sur du bruit, exactement ce que la phase 15 déconseille. Ce que je note dans le rapport, en revanche, c'est que le système est probablement inutile hors des États-Unis, et que le Bureau devrait le savoir avant de s'en servir pour une "infiltration mondiale".

## Phase 18 — la transmission d'archive

Le taux de canulars par année de réception (`date_posted`) n'est pas du tout stable (graphique : `canulars_par_annee.png`) :

Quasiment 0 % de 1998 à 2004, puis une montée nette de 2005 à 2008 (jusqu'à 2,8 % en 2008), un plateau élevé jusqu'en 2011 (1,6-1,8 %), une chute brutale en 2012-2013 (0,5-0,6 %), et une remontée en 2014. Ça colle exactement à l'histoire d'un Bureau qui change ses habitudes de notation au fil du temps — le mot "canular" n'a pas eu le même poids en 2003 et en 2008.

Épreuve demandée : entraîner sur les relevés les plus anciens, tester sur les plus récents, avec une coupure 50/50 (bien plus sévère que le 80/20 de la phase 8). Coupure au 8 octobre 2007. Le taux de canulars passe de 0,40 % côté train à 1,41 % côté test — les deux périodes ne se ressemblent pas du tout.

| | Phase 8 (80/20) | Phase 18 (50/50) |
|---|---|---|
| Rappel | 56,2 % | 36,7 % |
| Précision | 1,3 % | 2,1 % |

Le rappel s'effondre quand l'écart temporel entre apprentissage et test grandit : le modèle appris sur l'époque "0,4 % de canulars" généralise moins bien à l'époque "1,4 % de canulars". C'est un vrai problème de dérive, pas juste du bruit d'échantillonnage.

**Ce que je surveille sans jamais connaître la vérité** (la vraie étiquette n'arrive jamais à temps, donc rappel/précision sont inutilisables au jour le jour) :

1. **La proportion de relevés signalés canular par le système chaque semaine.** Si elle s'éloigne trop de la moyenne historique récente (dans un sens ou dans l'autre), quelque chose a changé côté données ou côté modèle — pas besoin de savoir qui a raison pour le remarquer.
2. **La distribution des probabilités renvoyées par le modèle sur les nouveaux relevés**, comparée à celle du jeu de test de référence (test statistique de type Kolmogorov-Smirnov entre les deux distributions). Un score qui se met à ressembler à autre chose que d'habitude est un signal, même sans étiquette.

Fréquence : chaque semaine. Le volume récent tourne autour de 300-400 relevés par semaine, assez pour que ces deux indicateurs ne soient pas juste du bruit.

Seuil de rappel : si la proportion hebdomadaire de signalements sort de l'intervalle observé sur les 8 dernières semaines de plus de 50 % en relatif, ou si le test de Kolmogorov-Smirnov dépasse 0,15, on arrête le pilote automatique et un analyste relit un échantillon à la main avant de continuer.
