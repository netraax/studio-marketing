# Configuration IA globale Devin

Branche feature/global-devin-settings, basée sur feature/influencer-crm-devin
(72a848b87b01c59654081c44397415e96a55948c), trois commits au-dessus de main.
Ne pas fusionner séparément les mêmes commits CRM si cette branche est intégrée.

## Usage
Paramètres > Configuration IA globale. Cliquer sur Actualiser les options
Devin pour alimenter le catalogue depuis le CLI local. Sélectionner le modèle,
laisser la découverte actualiser les niveaux ACP, sélectionner la réflexion et
enregistrer. Les variantes combinées sont exposées par leurs IDs réels.
Aucune liste de modèles ou niveaux inventée. Si les cinq options sont
réparties entre variantes et réflexion ACP, les deux concepts restent distincts.

La préférence est commune à Vintalyze et Pianity ; elle est persistée dans
studio_devin_settings (SQLite locale). Les deux managers résolvent une copie
au lancement. Tous les appels existants qui transmettent None héritent.
Une dérogation explicite ne change pas le réglage global ; changer de modèle
ne reprend pas automatiquement la réflexion d'un autre modèle. Le défaut CLI
est une option explicite pour une mission. Les permissions ne font pas partie
des préférences. Les missions guidées, les articles, les implémentations, les
corrections/reprises et le CRM utilisent le même résolveur. Collectes directes,
envoi d'e-mails, mutations Ads et validations humaines restent distinctes.

GET des réglages/capacités est passif. La découverte ouvre une nouvelle session
ACP sans prompt, sélectionne uniquement un modèle annoncé, ferme le processus
et mémorise le catalogue spécifique. Un échec conserve les préférences.
Les paramètres demandés sont vérifiés après chaque set_config_option avant
prompt. Le modèle et la réflexion annoncés avant le prompt sont enregistrés
séparément des souhaits ; une bascule interne non annoncée n'est pas détectable.
Les résultats CRM mis en cache ne sont pas réétiquetés avec les préférences
actuelles ; la recherche de cache tient compte de la configuration demandée.

## Recette
Sauvegarder la DB locale et intégrer la branche sans écraser d'autres travaux.
Comparer les options réelles au Test GPT, vérifier le changement dynamique de
SWE-2.1, sauvegarder et redémarrer le backend/frontend. Changer de projet et
vérifier le même réglage. Tester une mission guidée, une correction et une
mission CRM avec doubles ACP avant tout prompt payant réel. Vérifier le refus
d'une option et l'historique. Vérifier qu'un changement pendant une mission ne
la modifie pas et qu'un choix exceptionnel ne change pas la préférence.
Aucun envoi d'e-mail ni campagne réelle pour la recette. Tests CI synthétiques,
build frontend ; la disponibilité exacte des modèles nécessite le CLI local.
