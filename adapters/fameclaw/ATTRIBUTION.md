# Réutilisation FameClaw

Dépôt audité : https://github.com/aspidoff/fameclaw, commit `d94c3436a489b4bf8de7dca2aa99af319e663599` (v1.2.0).

Les scripts et l’architecture ont été audités. Aucune portion de code sous licence FSL (`score_channels.py`, `negotiate.py`) n’a été copiée. La V1 ne copie pas non plus les scripts shell MIT en production, car les tests réels ont montré leur fragilité Windows/YouTube actuelle. Le module reprend uniquement des concepts documentés/licites : recherche par graines YouTube, chaînes proches via recommandations, scan borné de sites publics, provenance des e-mails, suppression/exclusion, validation manuelle et principes SMTP/IMAP. L’implémentation Python est spécifique à Marketing Studio (`engine/influencer_youtube.py`, `engine/influencer_store.py`, `engine/influencer_mail.py`).

La licence MIT de FameClaw (Pocketsnap LLC dba Shoutcart) est conservée dans `upstream/fameclaw/LICENSE` pour référence locale ; `upstream/` n’est pas versionné.
