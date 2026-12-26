# MIZANIA

**[Page interactive](https://abdellahelkhamlichi.github.io/mizania-financial-report-analyst/)** · [English](README.md) · [Résultats](docs/results.md) · [Protocole](docs/protocol.md)

Lit des rapports annuels (PDF), contrôle chaque chiffre, répond aux questions et dit quels chiffres une personne doit regarder.

Recopier les chiffres d'un rapport est facile. Savoir lesquels sont faux est la vraie difficulté. MIZANIA n'accepte un chiffre que si autre chose le confirme : une
addition dans l'état financier, une règle comptable, ou le même chiffre imprimé dans le rapport suivant. Le reste va à une personne, avec la raison.

**Un modèle de langage ne calcule jamais et n'écrit jamais un chiffre.** Il peut montrer un chiffre du doigt, transformer une question en formule ou améliorer le style
d'une note. Le code contrôle chacun de ces gestes, et le programme fonctionne sans aucun modèle.

<!-- results -->
|  | Premier test aveugle | Second test aveugle |
|---|---|---|
| Rapports, sociétés | 128, 16 | 94, 82 |
| Trois états trouvés | 87.5% | 95.7% |
| Chiffres lus juste et acceptés | 82.3% | **97.4%** |
| Chiffres faux acceptés | 4 sur 473 | **2 sur 407** |
| Erreurs plantées acceptées | 9.3% | 1.1% |
<!-- /results -->

Le premier test était mauvais et il est publié tel quel. Les défauts ont été corrigés, puis 94 rapports que personne n'avait ouverts ont servi une seule fois.
[Tout ce qui a échoué est listé](docs/results.md) (en anglais).

## Essayer

```bash
pip install -e .
mizania read rapport.pdf --year 2024 --language fr --note note.pdf
mizania ask rapport.pdf "Quelle est la marge nette en 2024 ?"
mizania serve            # API sur http://localhost:8000/docs
```

Ou `docker compose up`, puis http://localhost:8080 pour la page et http://localhost:8000/docs pour l'API.

## Comment ça marche

1. Le programme trouve le bilan, le compte de résultat et le tableau de flux parmi des centaines de pages.
2. Il reconstruit les lignes et les colonnes à partir de la position des mots, et garde la place exacte de chaque chiffre.
3. Il refait les additions, applique les règles comptables et compare avec le rapport de l'année suivante.
4. Un chiffre confirmé est accepté. Un chiffre douteux attend une personne ; sa décision est gardée à côté de la lecture de la machine.
5. Une question devient une petite formule, calculée par du code sur les chiffres contrôlés. Si un chiffre manque, la réponse est « absent ».

Le module d'analyse donne les ratios, le score Z'' d'Altman, une probabilité de défaillance et une note de synthèse en français ou en anglais.

## Limites

- Les banques et les assurances sont hors du sujet, comme les rapports scannés : un PDF sans texte est refusé.
- Les contrôles voient un chiffre faux, pas un nom faux. Un vrai chiffre pris sur la mauvaise ligne peut passer : quatre des six erreurs trouvées sont de ce type.
- Les règles françaises ont été essayées sur trois rapports marocains (Cosumar, Maroc Telecom, OCP) vus pendant leur écriture. C'est une démonstration, pas une mesure.
- Les chiffres de référence ont été transcrits avec un assistant IA avant de regarder les réponses du programme, puis vérifiés par additions.
- Le modèle de défaillance a appris sur des sociétés américaines cotées jusqu'en 2011. Ce n'est pas une notation, et rien ici n'est un conseil d'achat ou de vente.

Abdellah El Khamlichi
