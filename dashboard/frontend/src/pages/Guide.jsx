// Guide d'utilisation — tutoriel complet, aligné sur les fonctionnalités RÉELLES du studio.
// Tout ce qui est décrit ici existe et fonctionne dans le dashboard actuel.

function Box({ type, title, children }) {
  // types: info (violet), action (lime), warning (ambre), manual (rouge = opération manuelle)
  return (
    <div className={`gbox gbox-${type}`}>
      <strong>{title}</strong>
      <div>{children}</div>
    </div>
  )
}

function Steps({ items }) {
  return (
    <ol className="gsteps">
      {items.map((it, i) => (
        <li key={i}><span className="gnum">{i + 1}</span><div>{it}</div></li>
      ))}
    </ol>
  )
}

function NavLink({ to, children }) {
  // lien direct vers un onglet du dashboard — navigation interne reelle
  return (
    <button type="button" className="gnavlink"
      onClick={() => window.dispatchEvent(new CustomEvent('nav', { detail: to }))}>
      {children}
    </button>
  )
}

function Checklist({ items }) {
  return (
    <ul className="gchecklist">
      {items.map((it, i) => <li key={i}><span className="gcheck">✓</span><div>{it}</div></li>)}
    </ul>
  )
}

function DayPlan({ day, time, children }) {
  return (
    <div className="gday">
      <div className="gday-head"><strong>{day}</strong><span className="gday-time">{time}</span></div>
      <div className="gday-body">{children}</div>
    </div>
  )
}

function Section({ title, children, open = false }) {
  return (
    <details className="gsection" open={open}>
      <summary>{title}</summary>
      <div className="gcontent">{children}</div>
    </details>
  )
}

import GuideRoutine from './GuideRoutine'

export default function Guide() {
  return (
    <div className="guide">
      <h2>Guide d'utilisation</h2>
      <p className="note">
        Ce tutoriel vous rend autonome sur le Marketing Studio. Chaque section correspond à des
        fonctionnalités <em>réellement disponibles</em> dans le dashboard. Légende des encadrés :
      </p>
      <div className="glegend">
        <span className="gbox gbox-info">info — explication</span>
        <span className="gbox gbox-action">automatique — le studio le fait</span>
        <span className="gbox gbox-manual">manuel — vous le faites</span>
        <span className="gbox gbox-warning">attention — piège fréquent</span>
      </div>

      {/* ============================= 1. VUE D'ENSEMBLE ============================= */}
      <Section title="1. Comment fonctionne le studio — la version 30 secondes" open>
        <p>
          Le Marketing Studio est un outil <strong>local</strong> qui pilote le référencement (SEO)
          de vos sites. Il fonctionne en trois couches :
        </p>
        <Steps items={[
          <>Les <strong>données réelles</strong> : Google Search Console mesure en permanence combien de fois
            votre site apparaît dans Google (impressions), est cliqué (clics), et à quelle position. Ces chiffres
            arrivent dans le studio avec environ 3 jours de retard — c'est Google, pas nous.</>,
          <>Le <strong>moteur Python</strong> : il collecte ces données, les stocke dans une base locale (SQLite),
            détecte les problèmes techniques de vos pages et calcule quelles requêtes offrent le plus
            d'opportunités de progression.</>,
          <>Les <strong>missions Devin</strong> : vous lancez des missions depuis l'écran « Pilotage Devin ».
            Un agent Devin se connecte alors, utilise les données et les outils du studio, et produit analyses,
            rapports et recommandations. <em>Vous</em> décidez ensuite ce qui sera appliqué — rien n'est publié
            sans votre validation.</>,
        ]} />
        <Box type="warning" title="La règle d'or du studio">
          Le studio ne publie <strong>jamais</strong> rien tout seul : ni modification de site, ni article,
          ni déploiement. Il prépare, mesure et recommande. Vous validez. C'est voulu — c'est ce qui
          garantit qu'aucune erreur automatique ne peut casser votre site.
        </Box>
        <Box type="info" title="Les écrans, un par un">
          <ul className="glist">
            <li><strong>Vue d'ensemble</strong> — les chiffres clés : clics, impressions, CTR, position sur 7, 28 et 90 jours, plus la courbe quotidienne. C'est votre tableau de bord météo.</li>
            <li><strong>Mots-clés</strong> — toutes les requêtes Google qui affichent votre site, avec leurs performances. Le badge ⚠ signale une cannibalisation (plusieurs de vos pages se concurrencent sur la même requête — mauvais signe).</li>
            <li><strong>Pages</strong> — les performances par page de votre site. Les lignes surlignées = beaucoup d'impressions mais presque pas de clics (gros potentiel gâché).</li>
            <li><strong>Opportunités</strong> — les requêtes où vous pouvez progresser le plus vite, classées par score.</li>
            <li><strong>Validations</strong> — les actions proposées en attente de votre décision. C'est votre file de travail.</li>
            <li><strong>Missions</strong> — l'historique technique des cycles du moteur.</li>
            <li><strong>Pilotage Devin</strong> — le centre de commandement : lancez les missions, suivez-les en direct, gérez les permissions.</li>
            <li><strong>Articles</strong> — les articles proposés par les analyses, avec leur statut.</li>
          </ul>
        </Box>
      </Section>

      {/* ============================= 2. LES 10 MISSIONS ============================= */}
      <Section title="2. Les 10 types de missions — utilité et moment de lancement">
        <p>
          Une mission = un agent Devin qui travaille pour vous sur une tâche précise, en utilisant les
          données réelles du studio. Voici quand lancer chacune :
        </p>
        <table>
          <thead><tr><th>Mission</th><th>Ce qu'elle produit</th><th>Quand la lancer</th></tr></thead>
          <tbody>
            <tr><td><strong>Cycle SEO complet</strong></td><td>Analyse totale : données GSC, audit, concurrents, opportunités, recommandations priorisées + rapport</td><td>Une fois par semaine — c'est votre rendez-vous principal</td></tr>
            <tr><td><strong>Audit technique</strong></td><td>Contrôle des pages : titles, metas, structure, images, schema.org, sitemap…</td><td>Après chaque modification du site, ou une fois par mois</td></tr>
            <tr><td><strong>Actualisation GSC</strong></td><td>Recharge les dernières données Google dans le studio</td><td>Avant toute session de travail — coût quasi nul, très rapide</td></tr>
            <tr><td><strong>Analyse concurrentielle</strong></td><td>Qui ranke sur vos requêtes cibles, avec quels angles, quels contenus vous manquent</td><td>Une fois par mois, ou avant de créer du contenu</td></tr>
            <tr><td><strong>Recherche d'opportunités</strong></td><td>Recalcule et classe les opportunités sur les données fraîches</td><td>Après une actualisation GSC</td></tr>
            <tr><td><strong>Création d'un article</strong></td><td>Un brief complet : requête cible, plan, angles différenciants, preuves</td><td>Quand une opportunité validée exige un nouveau contenu</td></tr>
            <tr><td><strong>Optimisation d'une page</strong></td><td>Propositions concrètes (titre, meta, contenu) pour la page au plus fort potentiel</td><td>Quand une page a beaucoup d'impressions mais peu de clics</td></tr>
            <tr><td><strong>Analyse après modification</strong></td><td>Comparaison avant/après des performances, avec les précautions d'interprétation</td><td>2 à 4 semaines après une mise en production</td></tr>
            <tr><td><strong>Rapport hebdomadaire</strong></td><td>La synthèse de la semaine : évolutions, décisions en attente, priorités</td><td>Chaque fin de semaine</td></tr>
            <tr><td><strong>Mission personnalisée</strong></td><td>Ce que vous demandez en langage libre</td><td>Pour tout besoin non couvert ci-dessus</td></tr>
          </tbody>
        </table>
        <Box type="action" title="Enchaînement type recommandé">
          Actualisation GSC → Recherche d'opportunités → puis selon les résultats : Optimisation de page
          ou Création d'article. Les trois premières se lancent en 2 minutes et orientent toute la suite.
        </Box>
      </Section>

      {/* ============================= 3. MODELE ET REFLEXION ============================= */}
      <Section title="3. Choisir le modèle IA et le niveau de réflexion">
        <p>Dans « Pilotage Devin », deux réglages avant chaque mission :</p>
        <Box type="info" title="Le modèle">
          <ul className="glist">
            <li><strong>défaut CLI</strong> — laissez ce choix au début. C'est la configuration recommandée par Devin, adaptée automatiquement.</li>
            <li><strong>swe-2-high / swe-2-1-medium</strong> — les modèles maison de Devin, excellents en travail de code et d'analyse structurée.</li>
            <li><strong>claude-opus-5-5 / claude-fable-5-2</strong> — très forts en rédaction et nuance éditoriale : utiles pour les articles.</li>
            <li><strong>gpt-6-2-astra</strong> — alternative polyvalente.</li>
            <li><strong>swe-2-flash</strong> — le plus rapide et économique : suffisant pour l'actualisation GSC ou les petites missions.</li>
          </ul>
        </Box>
        <Box type="info" title="Le niveau de réflexion">
          <ul className="glist">
            <li><strong>medium</strong> — missions simples et rapides (actualisation, rapports).</li>
            <li><strong>high</strong> — le bon défaut pour les analyses SEO et les optimisations.</li>
            <li><strong>max</strong> — réservé aux problèmes vraiment complexes (stratégie de contenu complète, debugging difficile). Plus lent et plus coûteux.</li>
          </ul>
        </Box>
        <Box type="action" title="Règle simple">
          Au début, ne touchez à rien : « défaut CLI » convient à tout. Ne changez que si une mission
          vous semble trop superficielle (montez en high/max) ou trop lente pour une tâche simple
          (descendez vers flash/medium).
        </Box>
      </Section>

      {/* ============================= 4. SUIVRE UNE MISSION ============================= */}
      <Section title="4. Suivre une mission et gérer les permissions">
        <Steps items={[
          <>Dans « Pilotage Devin », choisissez le type de mission, puis cliquez <strong>« lancer la mission réelle »</strong>. L'écran de suivi s'ouvre.</>,
          <>La console noire affiche en direct : la <em>réflexion</em> de l'agent (gris italique), ses <em>messages</em> (violet), et les <em>outils</em> qu'il exécute (cyan) — scripts, lectures de fichiers, recherches.</>,
          <>En haut : le statut (running, completed, failed…), la durée réelle, et les tokens consommés quand la mission se termine.</>,
        ]} />
        <Box type="manual" title="Les demandes de permission — c'est vous qui décidez">
          <p>
            Quand Devin veut utiliser un outil qui agit (exécuter un script, écrire un fichier), la mission
            se met en pause et un encadré jaune apparaît : <strong>« Devin demande une autorisation humaine »</strong>.
            Vous voyez exactement quel outil est concerné, et vous choisissez :
          </p>
          <ul className="glist">
            <li><strong>Allow</strong> — autoriser cette fois seulement.</li>
            <li><strong>Yes, allow … (this session)</strong> — autoriser cet outil pour toute la mission. C'est le choix pratique pour les scripts Python du studio.</li>
            <li><strong>Reject</strong> — refuser. La mission continue mais l'agent devra contourner ou s'arrêter.</li>
          </ul>
          <p>
            Une mission en mode <em>accept-edits</em> peut demander plusieurs permissions (une par nouvel outil) :
            c'est normal, c'est le contrôle voulu. En mode <em>plan</em>, aucune permission n'est demandée mais
            l'agent ne peut rien écrire — il analyse seulement.
          </p>
        </Box>
        <Box type="warning" title="Le bouton annuler">
          Il arrête la mission immédiatement. Utile si l'agent part dans une mauvaise direction —
          vous relancez ensuite avec un prompt plus précis. Les travaux déjà sauvegardés dans
          <code>reports/</code> ne sont pas perdus.
        </Box>
      </Section>

      {/* ============================= 5. VALIDATIONS ============================= */}
      <Section title="5. Consulter, approuver ou refuser les recommandations">
        <p>
          Les missions produisent des <strong>recommandations</strong> : actions concrètes proposées
          (corriger un title, créer un sitemap, écrire un article…). Elles arrivent toutes dans l'écran
          « Validations » avec le statut <span className="badge pending">pending</span>.
        </p>
        <Steps items={[
          <>Lisez chaque carte : la priorité (haute/moyenne/basse), le titre, et surtout le détail qui contient les <strong>preuves chiffrées</strong> (ex : « 139 impressions / 1 clic mesurés »).</>,
          <>Trois choix : <strong>approuver</strong> (vous acceptez l'idée — elle passe dans votre liste de travail), <strong>rejeter</strong> (elle est archivée), ou ne rien faire (elle attend).</>,
          <>Erreur de clic ? Les éléments décidés en bas de page peuvent être <em>remis en attente</em>.</>,
        ]} />
        <Box type="manual" title="Distinction capitale">
          <strong>Approuver une recommandation ne fait RIEN d'automatique.</strong> Cela signifie seulement
          « oui, cette action mérite d'être faite ». La mise en œuvre — modifier le site, écrire l'article,
          déployer — est une étape séparée, toujours manuelle ou explicitement lancée par vous.
          Inversement, autoriser un outil pendant une mission (permission) ne vaut pas non plus
          autorisation de publier quoi que ce soit sur Internet.
        </Box>
      </Section>

      {/* ============================= 6. DEVIN ET LE CODE VINTALYZE ============================= */}
      <Section title="6. « Mettre en œuvre » — Devin intervient dans le projet source, en isolation totale">
        <Box type="info" title="Le prérequis : l’écran Paramètres">
          Le chemin du projet source, le dépôt GitHub et la branche principale sont configurés dans <strong>Paramètres</strong>. Le studio vérifie réellement l’accès : dépôt git valide, remote correspondant, et — crucial — le nombre de fichiers modifiés localement dans votre copie personnelle.
        </Box>
        <Steps items={[
          <>Depuis <strong>Validations</strong>, approuvez une recommandation puis cliquez <strong>« Mettre en œuvre »</strong>. Vous pouvez aussi sélectionner plusieurs recommandations compatibles pour une mission groupée.</>,
          <>Le studio crée automatiquement un <strong>worktree git isolé</strong> — une copie de travail séparée basée sur <code>master</code>, avec une branche dédiée <code>seo/impl-N-…</code>. <strong>Vos fichiers modifiés et votre branche de travail ne sont jamais touchés.</strong></>,
          <>La mission Devin démarre avec tout le contexte : recommandation, preuves SEO chiffrées, contraintes (pas de données inventées, interdiction de commit/push). Suivez-la dans <strong>Pilotage</strong> : chaque outil demande votre permission.</>,
          <>Devin analyse l’architecture Nuxt, modifie le code, et rend compte. Rien n’est commité ni poussé sans votre autorisation explicite dans Validations.</>,
        ]} />
        <Box type="warning" title="Pourquoi des worktrees ?">
          Votre dossier Vintalyze_New contient votre travail en cours. Un worktree permet à git de matérialiser une seconde copie de travail sur une autre branche <em>sans toucher la première</em>. Le studio ne supprimera, ne réinitialisera et ne committera jamais vos modifications personnelles.
        </Box>
      </Section>

      {/* ============================= 7. GIT / PRODUCTION ============================= */}
      <Section title="7. Diff, commit, push, production — chaque étape est une autorisation séparée">
        <p>Dans <strong>Validations</strong>, chaque implémentation affiche sa carte de suivi. Les opérations git sont <strong>déterministes</strong> (exécutées directement par le studio, pas par l’agent) et chacune exige votre clic :</p>
        <Steps items={[
          <><strong>« Voir le diff git »</strong> — les modifications exactes du worktree, fichier par fichier.</>,
          <><strong>« Autoriser le commit »</strong> — commit dans la branche <code>seo/impl-N</code> du worktree uniquement, avec votre message.</>,
          <><strong>« Autoriser le push »</strong> — pousse la branche seo vers GitHub. Une branche non principale ne déclenche normalement aucun déploiement, mais vérifiez la configuration de votre hébergeur.</>,
          <><strong>« Créer la pull request »</strong> — nécessite GitHub CLI (<code>gh</code>) ; sinon la procédure manuelle est affichée. <strong>La fusion de la PR est votre décision</strong> — elle peut déclencher le déploiement automatique.</>,
          <><strong>« Confirmer la mise en production »</strong> — seulement après vérification réelle en ligne. C’est cette confirmation — jamais un push — qui déclenche la mesure avant/après J+7/14/28/60/90.</>,
        ]} />
        <Box type="manual" title="Ce qui est automatique vs manuel — le tableau honnête">
          <table>
            <thead><tr><th>Opération</th><th>Qui le fait</th></tr></thead>
            <tbody>
              <tr><td>Analyser, mesurer, recommander, dédupliquer</td><td className="dim">automatique (missions)</td></tr>
              <tr><td>Créer le worktree et la branche seo</td><td className="dim">automatique au « Mettre en œuvre »</td></tr>
              <tr><td>Modifier le code dans le worktree</td><td className="dim">Devin, avec vos permissions</td></tr>
              <tr><td>Commit / push / PR dans la branche seo</td><td>vous, clic par clic dans Validations</td></tr>
              <tr><td>Fusion de la PR, déploiement production</td><td><strong>vous, toujours</strong></td></tr>
              <tr><td>Mesure avant/après</td><td className="dim">automatique après votre confirmation de production</td></tr>
            </tbody>
          </table>
        </Box>
      </Section>

      {/* ============================= 8. ARTICLES SEO ============================= */}
      <Section title="8. Rédiger, valider et publier un article SEO">
        <Steps items={[
          <><strong>Le brief</strong> — lancez « Création d'un article ». La mission produit un brief dans <code>reports/vintalyze/&lt;date&gt;/BRIEF-…md</code> : requête cible justifiée par les données, plan détaillé, angles différenciants face à ce qui ranke déjà.</>,
          <><strong>La validation du brief</strong> — lisez-le. La requête cible vous semble-t-elle bonne pour le business ? Si oui, passez à la rédaction ; sinon, rejetez et relancez avec des précisions.</>,
          <><strong>La rédaction</strong> — mission personnalisée : « Rédige l'article complet selon le brief BRIEF-xxx.md, en français, orienté vendeurs Vinted professionnels, sans statistiques inventées ». Pour les articles, le modèle claude-opus ou fable donne souvent le meilleur style.</>,
          <><strong>La relecture humaine</strong> — indispensable. Vérifiez chaque affirmation factuelle sur votre produit. Devin écrit bien, mais vous seul connaissez vos vraies fonctionnalités et chiffres.</>,
          <><strong>La publication</strong> — manuelle : copiez l'article dans votre CMS/site, ou demandez une mission qui l'intègre au code du site en branche (voir section 6-7). L'écran « Articles » du studio suit les propositions et leur statut.</>,
        ]} />
        <Box type="warning" title="Interdits éditoriaux du studio">
          Jamais de faux témoignages, jamais de statistiques inventées, jamais de « n°1 garanti ».
          Google détecte et pénalise ces pratiques — et elles sont contraires aux règles du studio.
        </Box>
      </Section>

      {/* ============================= 9. MESURE ============================= */}
      <Section title="9. Mesurer les résultats après mise en ligne">
        <Steps items={[
          <><strong>Déclarez la mise en production</strong> — après avoir réellement déployé une modification,
            allez dans « Validations » : sur la recommandation approuvée, indiquez la date réelle de déploiement
            et cliquez « déclarer en production ». C'est ce qui active la mesure.</>,
          <><strong>Suivez la mesure dans « Vue d'ensemble »</strong> — le tableau « Actions SEO réalisées »
            compare automatiquement l'avant/après à J+7, J+14, J+28, J+60 et J+90, et le graphique marque
            la date de déploiement d'un losange lime. Les cases affichent « en attente » tant que l'horizon
            n'est pas atteint — patience obligatoire, Google met des semaines à réévaluer une page.</>,
          <><strong>Interprétez avec prudence</strong> — le studio rappelle partout : une hausse après votre
            modification n'est pas une preuve qu'elle en est la cause (saisonnalité, actualité, concurrence…).
            Les <em>clics</em> sont la métrique la plus fiable. La mission « Analyse après modification »
            produit une lecture détaillée avec ces précautions.</>,
        ]} />
        <Box type="info" title="Lire les chiffres sans se tromper">
          <ul className="glist">
            <li><strong>Position</strong> = moyenne sur la période, pas le rang actuel en direct.</li>
            <li><strong>CTR</strong> = clics ÷ impressions. Un CTR qui monte avec une position stable = votre titre/meta attire plus. Bon signe.</li>
            <li><strong>Impressions en hausse</strong> = Google vous montre plus souvent — votre contenu gagne en pertinence perçue.</li>
            <li>Les données GSC ont ~3 jours de retard : ne comparez jamais une période qui inclut les 3 derniers jours.</li>
          </ul>
        </Box>
      </Section>

      {/* ============================= 10. ROUTINE ============================= */}
      <Section title="10. La routine SEO — quotidien, hebdo, mensuel">
        <Box type="action" title="Chaque jour de travail SEO (5 minutes)">
          <ul className="glist">
            <li>Ouvrir « Validations » : traiter les recommandations en attente (approuver/rejeter).</li>
            <li>Regarder « Vue d'ensemble » : rien d'anormal ? (chute brutale = alerte)</li>
          </ul>
        </Box>
        <Box type="action" title="Chaque semaine (30-60 minutes) — LE rendez-vous principal">
          <Steps items={[
            <>Mission « Actualisation GSC » (2 min, données fraîches).</>,
            <>Mission « Cycle SEO complet » — le rapport produit oriente votre semaine.</>,
            <>Traiter les nouvelles recommandations dans « Validations ».</>,
            <>Choisir UNE action prioritaire de la semaine (une optimisation de page OU un article) — mieux vaut une action bien faite que cinq ébauchées.</>,
            <>Mission « Rapport hebdomadaire » en fin de semaine pour consolider.</>,
          ]} />
        </Box>
        <Box type="action" title="Chaque mois (2 heures)">
          <ul className="glist">
            <li>Mission « Analyse concurrentielle » : les concurrents bougent-ils ?</li>
            <li>Mission « Audit technique » complet.</li>
            <li>Mission « Analyse après modification » pour chaque changement déployé le mois précédent.</li>
            <li>Bilan : quelles actions ont produit des résultats mesurés ? Le studio garde tout l'historique en base pour ces comparaisons.</li>
          </ul>
        </Box>
      </Section>

      {/* ============================= 11. EXEMPLE COMPLET ============================= */}
      <Section title="11. Exemple complet — du problème détecté à la mise en production, avec le nouveau fonctionnement">
        <p>
          Parcours réel type avec la chaîne actionnable, illustré sur la correction du H1 multiple
          de la page d'accueil Vintalyze (réellement exécutée pendant les tests du studio) :
        </p>
        <Steps items={[
          <><strong>Détection (lundi, automatique)</strong> — le cycle SEO hebdomadaire audite le site et détecte : « la page d'accueil émet deux balises H1 ». La recommandation apparaît dans <strong>Validations</strong> avec ses preuves et sa priorité. Si une mission ultérieure redétecte le même problème, la recommandation existante est <em>actualisée</em> — jamais dupliquée.</>,
          <><strong>Approbation (1 clic)</strong> — vous lisez les preuves, cliquez <strong>« approuver »</strong>. Rien ne se passe encore : approuver n'est pas autoriser la publication.</>,
          <><strong>Mise en œuvre (1 clic)</strong> — vous cliquez <strong>« Mettre en œuvre »</strong>. Le studio crée un worktree isolé (<code>seo/impl-1-…</code> basé sur <code>master</code>) — votre copie de travail et vos 53 fichiers modifiés ne sont pas touchés — et lance Devin avec tout le contexte. Pour une correction simple comme celle-ci, vous pouvez choisir le modèle rapide dans le sélecteur pour économiser des tokens.</>,
          <><strong>Suivi (5-15 min)</strong> — dans <strong>Pilotage</strong>, vous voyez Devin analyser l'architecture Nuxt et localiser le composant fautif. Les demandes de permission arrivent dans l'interface : vous pouvez autoriser une fois, pour la session, ou refuser — l'agent s'adapte honnêtement. Vous pouvez annuler à tout moment.</>,
          <><strong>Vérification (2 min)</strong> — la mission terminée, la carte d'implémentation dans Validations passe à « modifications prêtes ». Cliquez <strong>« voir le diff git »</strong> : la correction exacte (le second <code>&lt;h1&gt;</code> devient <code>&lt;h2&gt;</code> dans <code>AnimatedShaderHero.vue</code>), fichier par fichier. Si quelque chose ne convient pas : « demander une révision » avec votre feedback.</>,
          <><strong>Commit (1 clic)</strong> — <strong>« autoriser le commit »</strong> avec votre message. Il se produit dans la branche seo du worktree, jamais ailleurs.</>,
          <><strong>Push (1 clic)</strong> — <strong>« autoriser le push »</strong> envoie la branche sur GitHub. Une branche <code>seo/*</code> ne déclenche normalement aucun déploiement — mais vérifiez la configuration de votre hébergeur.</>,
          <><strong>Pull request</strong> — <strong>« créer la pull request »</strong> si GitHub CLI est installé ; sinon la procédure manuelle exacte s'affiche avec le lien direct. <strong>La fusion est votre décision</strong> — elle déclenchera probablement le déploiement automatique (Vercel/Railway).</>,
          <><strong>Vérification en ligne (manuelle)</strong> — une fois déployé, ouvrez le site, inspectez le HTML : un seul H1. <em>C'est cette vérification humaine qui compte, pas le succès du push.</em></>,
          <><strong>Confirmation (1 clic)</strong> — <strong>« confirmer la mise en production »</strong> dans Validations. Le studio refuse si rien n'a été commité, et avertit si la branche n'a pas été poussée. La mesure avant/après démarre alors : J+7, J+14, J+28, J+60, J+90 visibles dans la vue d'ensemble, avec la mention honnête « corrélation ≠ causalité ».</>,
        ]} />
        <Box type="info" title="Récapitulatif des clics réels">
          Approuver → Mettre en œuvre → (permissions) → voir le diff → autoriser le commit → autoriser le push →
          créer la PR → fusionner sur GitHub (vous) → vérifier en ligne (vous) → confirmer la production.
          Total : une dizaine de clics, zéro copier-coller de prompt, zéro manipulation manuelle de Markdown.
        </Box>
        <Box type="warning" title="Variante articles">
          Pour un article : rédiger avec Devin → importer la rédaction → <strong>relire et éditer dans l'éditeur intégré</strong> (chaque sauvegarde crée une version) → valider le contenu → intégrer au site — la même chaîne worktree reprend la main, Devin analysant l'architecture Nuxt pour proposer l'intégration blog adaptée.
        </Box>
      </Section>

      <GuideRoutine />

      <div className="gfooter">
        <p>
          Ce guide couvre l'intégralité des fonctionnalités actuelles du studio. Si une mission échoue,
          l'erreur exacte est affichée dans le suivi — elle n'est jamais maquillée en succès. Bon pilotage !
        </p>
      </div>
    </div>
  )
}
