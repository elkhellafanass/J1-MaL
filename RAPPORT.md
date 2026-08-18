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
