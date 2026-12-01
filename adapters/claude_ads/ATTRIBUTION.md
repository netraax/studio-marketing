# Claude Ads — portage initial
Source: https://github.com/AgriciDaniel/claude-ads/tree/fc3908e786c318776df89a3a098333da377364be
Licence MIT, copyright Daniel Agrici. Texte conservé dans LICENSE-upstream.txt.
- workflow_contracts.py : copie du validateur autonome Python upstream, non activé dans le runtime.
- reference_only/ : copies de documentation et manifestes, inertes, jamais chargées automatiquement par Devin. Ces manifestes décrivent les capacités upstream, PAS les capacités du Studio.
- Aucun installateur, hook, cockpit, SDK publicitaire, adaptateur live ou compétence exécutable importé.
- Les autres compétences restent dans le catalogue upstream à inventorier; ce lot n'est pas un portage exhaustif.
- Vérification statique de provenance effectuée, exécution et conformité locale restant à vérifier.
