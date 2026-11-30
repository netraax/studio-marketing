// Sections 12-15 du guide — manuel de travail quotidien, construit sur les
// donnees REELLES de Vintalyze au moment de la redaction (novembre 2026).
// Les exemples chiffres sont des photographies reelles ; ils evolueront avec le temps.

function Box({ type, title, children }) {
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

function Section({ title, children, open = false }) {
  return (
    <details className="gsection" open={open}>
      <summary>{title}</summary>
      <div className="gcontent">{children}</div>
    </details>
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

export default function GuideRoutine() {
  return (
    <>
      {/* ================= 12. ROUTINE QUOTIDIENNE ================= */}
      <Section title="12. Ma routine SEO quotidienne — le workflow pas à pas">
        <p>
          Cette section est votre manuel de travail quotidien. Chaque étape indique l'onglet exact,
          le bouton précis et le résultat attendu. Temps total : <strong>5 à 10 minutes par jour</strong>.
        </p>

        <Box type="action" title="Étape 1 — le matin, ouvrez d'abord la Vue d'ensemble">
          <p>Onglet : <NavLink to="overview">→ aller à la Vue d'ensemble</NavLink>. C'est votre météo : elle répond à la seule question qui compte — <em>mon référencement s'améliore-t-il ?</em></p>
        </Box>
        <Steps items={[
          <>Regardez les <strong>4 cartes du haut</strong> (clics, impressions, CTR, position) avec le filtre <strong>28 jours</strong>. Chaque carte compare à la période précédente de même longueur.</>,
          <>Interprétez les badges : <strong>vert = amélioration, rouge = régression</strong>. Attention, pour la position c'est inversé : une position qui <em>baisse</em> (de 15 à 8) est une <em>amélioration</em> — le badge le sait et affiche la bonne couleur.</>,
          <>Ne paniquez jamais sur une variation d'un jour. Le SEO bouge lentement : quelques pourcents de variation sur 7 jours sont du bruit normal. Ne tirez des conclusions que sur les tendances de 28 jours ou plus.</>,
        ]} />
        <Box type="info" title="Comment interpréter concrètement">
          <table>
            <thead><tr><th>Situation</th><th>Lecture</th><th>Action</th></tr></thead>
            <tbody>
              <tr><td>Impressions en hausse, clics en hausse</td><td>tout va bien — Google vous montre plus et les gens cliquent</td><td>ne rien changer, continuer</td></tr>
              <tr><td>Impressions en hausse, clics stables</td><td>Google vous teste mais vos titres n'attirent pas le clic</td><td>travail CTR — scénario A, section 14</td></tr>
              <tr><td>Impressions en baisse</td><td>perte de visibilité — pages qui décrochent ou saisonnalité</td><td>regarder les mots-clés en régression (étape 2)</td></tr>
              <tr><td>Position qui monte (chiffre plus grand)</td><td>vous reculez dans les résultats Google</td><td>identifier la requête concernée avant d'agir</td></tr>
            </tbody>
          </table>
        </Box>

        <Box type="action" title="Étape 2 — contrôlez les mots-clés qui bougent (2 minutes)">
          <p>Toujours dans la Vue d'ensemble, descendez au tableau <strong>« Mots-clés en mouvement »</strong>.</p>
        </Box>
        <Steps items={[
          <>Colonne <strong>progression</strong> : ce qui marche. Exemple réel actuel : « vintalyze » progresse (19 → 27 clics sur 28 jours, position 1). Ne touchez à rien sur ces requêtes.</>,
          <>Colonne <strong>régression</strong> : c'est là qu'est votre travail. Exemple réel actuel : « vinted dashboard » a chuté (18 → 4 impressions, position 2,5 → 4,8). Ces requêtes sont vos candidates pour le travail de la semaine.</>,
          <>Règle anti-bruit : le studio ne montre que les requêtes avec au moins 15 impressions — en dessous, les variations ne veulent rien dire.</>,
        ]} />

        <Box type="action" title="Étape 3 — vérifiez les pages stratégiques (1 minute)">
          <p>Onglet : <NavLink to="pages">→ aller aux Pages</NavLink>. Les pages qui comptent pour Vintalyze aujourd'hui, par ordre d'enjeu réel :</p>
          <table>
            <thead><tr><th>Page</th><th>Situation réelle actuelle</th><th>Pourquoi la surveiller</th></tr></thead>
            <tbody>
              <tr><td><code>/</code> (accueil)</td><td>561 impressions, 126 clics</td><td>elle porte presque tout votre trafic — toute régression ici est prioritaire</td></tr>
              <tr><td><code>/comparison</code></td><td>324 impressions, <strong>1 seul clic</strong></td><td>énorme gisement : beaucoup de gens la voient, presque personne ne clique</td></tr>
              <tr><td><code>/features</code></td><td>87 impressions, 2 clics</td><td>page commerciale centrale — elle doit convertir l'intention « outil vinted »</td></tr>
              <tr><td><code>/faq</code> et <code>/about-us</code></td><td>90 impressions chacune, 0 clic</td><td>contenu trop mince — Google les montre peu et mal</td></tr>
            </tbody>
          </table>
        </Box>

        <Box type="action" title="Étape 4 — repérez les opportunités chaudes (une à deux fois par semaine suffit)">
          <p>Onglet : <NavLink to="opportunities">→ aller aux Opportunités</NavLink>.</p>
        </Box>
        <Steps items={[
          <>Triez par <strong>score</strong> : au-dessus de 70, l'opportunité mérite votre attention ; en dessous de 50, laissez de côté pour l'instant.</>,
          <>Cliquez <strong>« détails »</strong> pour comprendre : le score s'explique toujours (impressions, position, tendance). Ne vous fiez jamais au score seul.</>,
          <>Pour débuter, privilégiez le type <strong>ctr_gap</strong> (beaucoup d'impressions, peu de clics) — c'est souvent un titre ou une meta description à réécrire : travail simple à fort effet. Exemple réel actuel : « vinted crm » fait 131 impressions et 0 clic — score 96,4, le plus élevé de votre tableau.</>,
          <>Bouton <strong>« générer une recommandation »</strong> : transforme l'opportunité en recommandation concrète dans Validations. Si elle existe déjà, elle est actualisée — jamais dupliquée.</>,
          <>Bouton <strong>« ignorer »</strong> : pour les requêtes hors sujet de votre business — ne les laissez pas encombrer la vue.</>,
        ]} />

        <Box type="action" title="Étape 5 — choisissez les priorités dans Validations">
          <p>Onglet : <NavLink to="validations">→ aller aux Validations</NavLink>. Toutes les recommandations attendent votre décision ici.</p>
        </Box>
        <Steps items={[
          <>La priorité <strong>haute</strong> d'abord, toujours. Vos hautes priorités réelles actuelles : le sitemap (#1), les canonicals (#2), la page /comparison (#10), l'alignement « vinted crm » (#11), l'article pilier (#7) et l'enrichissement de /features (#6).</>,
          <>Cliquez <strong>« détails »</strong> pour lire les preuves avant toute décision : une recommandation sans preuves chiffrées claires ne mérite pas d'être approuvée.</>,
          <>Trois décisions possibles : <strong>approuver</strong> (vous acceptez le principe — rien n'est encore modifié), <strong>rejeter</strong> (hors sujet ou pas maintenant), <strong>demander une révision</strong> (l'idée est bonne mais doit être précisée — écrivez ce que Devin doit corriger).</>,
          <>Cochez plusieurs recommandations compatibles (ex : plusieurs corrections techniques) pour les mettre en œuvre <strong>en une seule mission groupée</strong> — cela économise sérieusement des tokens.</>,
        ]} />

        <Box type="info" title="Étape 6 — quelle mission pour quelle situation, avec quel moteur">
          <table>
            <thead><tr><th>Situation</th><th>Action dans le studio</th><th>Modèle / réflexion</th></tr></thead>
            <tbody>
              <tr><td>correction technique ciblée (meta, Hn, canonical, image)</td><td>Validations → « Mettre en œuvre »</td><td><strong>swe-2-flash-medium</strong>, réflexion faible — suffisant et économique</td></tr>
              <tr><td>réécriture complète d'une page, travail multi-fichiers</td><td>Validations → « Mettre en œuvre »</td><td>modèle par défaut — la qualité prime ici</td></tr>
              <tr><td>rédaction d'article</td><td>Articles → « rédiger avec Devin »</td><td>modèle par défaut — bien écrire exige un bon modèle</td></tr>
              <tr><td>photographie de l'état SEO (hebdomadaire)</td><td>Pilotage → « Cycle SEO complet »</td><td>modèle par défaut — une fois par semaine seulement</td></tr>
              <tr><td>actualiser les chiffres Google</td><td>pas de mission — la collecte déterministe le fait sans tokens (section 15, règle économie)</td><td>aucun token</td></tr>
            </tbody>
          </table>
        </Box>

        <Box type="manual" title="Étape 7 — appliquer et publier une recommandation approuvée">
          <Steps items={[
            <>Validations → <strong>« Mettre en œuvre »</strong> : Devin travaille dans un worktree isolé — vos fichiers personnels ne sont jamais touchés. Résultat attendu : statut « en cours » puis « modifications prêtes ».</>,
            <>Suivez dans <NavLink to="pilotage">→ Pilotage</NavLink> : répondez aux permissions (« autoriser pour la session » convient aux missions habituelles) et laissez travailler — 5 à 15 minutes selon la tâche.</>,
            <>De retour dans Validations, carte de l'implémentation → <strong>« voir le diff git »</strong> : relisez les modifications réelles. Si quelque chose cloche : « demander une révision » avec votre feedback.</>,
            <><strong>« autoriser le commit »</strong> puis <strong>« autoriser le push »</strong> — chacun est un clic séparé, et la branche peut toujours être supprimée si vous changez d'avis.</>,
            <><strong>« créer la pull request »</strong> (ou suivez la procédure manuelle affichée), puis fusionnez sur GitHub — c'est la fusion qui déclenche généralement le déploiement automatique.</>,
            <>Ouvrez le site en ligne et <strong>vérifiez de vos yeux</strong> que la modification est bien là. Puis dans Validations : <strong>« confirmer la mise en production »</strong> — c'est ce clic, et jamais le push, qui démarre la mesure des résultats.</>,
          ]} />
        </Box>

        <Box type="action" title="Étape 8 — vérifiez les résultats des actions passées (30 secondes)">
          <p>Vue d'ensemble → tableau <strong>« Actions SEO et mesures avant/après »</strong>. Les mesures arrivent à J+7, J+14, J+28, J+60 et J+90 après chaque confirmation de production. « En attente » signifie que le délai n'est pas encore atteint — pas que ça ne marche pas. Ne jugez jamais une modification avant J+28 au minimum.</p>
        </Box>

        <Box type="warning" title="Les trois pièges du débutant">
          Ne modifiez pas une page déjà modifiée il y a moins de 3-4 semaines — vous ne saurez jamais ce qui a causé quoi. Ne lancez pas un cycle SEO complet tous les jours — les données n'évoluent pas assez vite pour le justifier. Ne publiez pas plusieurs grosses modifications le même jour — vous ne pourrez pas attribuer les effets.
        </Box>
      </Section>

      {/* ================= 13. SEMAINE TYPE ================= */}
      <Section title="13. Exemple concret — une semaine de travail avec Vintalyze">
        <p>
          Planning réaliste adapté à votre situation actuelle (13 recommandations actives, dont plusieurs
          corrections techniques simples et un gisement CTR important). Les durées indiquées sont <strong>votre
          temps personnel</strong> — Devin travaille en parallèle sans vous. Adaptez librement : c'est une
          proposition, pas une obligation.
        </p>

        <DayPlan day="Lundi — analyse et priorités" time="30 minutes personnelles + 1 mission">
          <Checklist items={[
            <>Ouvrez la <NavLink to="overview">Vue d'ensemble</NavLink> (5 min) : notez les tendances de la semaine écoulée.</>,
            <>Lancez le <strong>« Cycle SEO complet »</strong> depuis <NavLink to="pilotage">Pilotage</NavLink> — une fois par semaine, pas plus. Il actualise les données, audite le site et détecte les opportunités. Votre présence n'est requise que pour les permissions.</>,
            <>Pendant la mission, lisez les recommandations dans <NavLink to="validations">Validations</NavLink> et décidez des priorités de la semaine : choisissez 2 ou 3 recommandations maximum — jamais plus.</>,
          ]} />
          <p className="small dim">Résultat attendu : données fraîches, et un plan de semaine clair écrit sur papier ou dans un coin du dashboard.</p>
        </DayPlan>

        <DayPlan day="Mardi — corrections techniques" time="45 minutes personnelles">
          <Checklist items={[
            <>Dans Validations, approuvez les corrections techniques simples — situation réelle actuelle : le sitemap (#1), les canonicals (#2), les dimensions d'images (#3) sont parfaitement compatibles entre elles.</>,
            <>Cochez-les toutes et cliquez <strong>« mettre en œuvre en une seule mission »</strong> — une mission groupée au lieu de trois : grosse économie de tokens. Pour ces corrections ciblées, le modèle <strong>swe-2-flash-medium</strong> suffit largement.</>,
            <>Suivez dans Pilotage, répondez aux permissions, vérifiez le diff, autorisez commit et push, créez la PR.</>,
          ]} />
          <p className="small dim">Résultat attendu : une pull request groupée de corrections techniques, prête à fusionner. Ne fusionnez pas encore si vous voulez vérifier en local d'abord.</p>
        </DayPlan>

        <DayPlan day="Mercredi — contenu des pages existantes" time="30 minutes personnelles">
          <Checklist items={[
            <>Fusionnez la PR de la veille après vérification, puis confirmez la mise en production dans Validations une fois en ligne — la mesure démarre.</>,
            <>Attaquez le gisement CTR : approuvez la recommandation #10 (/comparison : 324 impressions, 1 clic — situation réelle) et mettez-la en œuvre. Travail d'intention et de contenu : gardez le modèle par défaut.</>,
            <>En parallèle, consultez <NavLink to="opportunities">Opportunités</NavLink> : ignorez les requêtes hors sujet, générez des recommandations pour les meilleurs scores.</>,
          ]} />
          <p className="small dim">Note honnête : l'analyse concurrentielle automatisée reste partiellement manuelle aujourd'hui — l'étape « competitors » des cycles exige le jugement de l'agent et n'est clôturée qu'après travail réel. La recherche de mots-clés, elle, est déjà dans vos données GSC réelles (onglet Mots-clés).</p>
        </DayPlan>

        <DayPlan day="Jeudi — rédaction d'article" time="45 minutes personnelles">
          <Checklist items={[
            <>Onglet <NavLink to="articles">Articles</NavLink> : ouvrez l'espace éditorial de l'article pilier #7 (« comment vendre plus sur Vinted » — la requête fait partie de vos opportunités réelles, score 78,8).</>,
            <>Cliquez <strong>« rédiger avec Devin »</strong> — la mission écrit le contenu dans un fichier du studio, sans toucher au site.</>,
            <>Une fois la mission terminée : <strong>« importer la rédaction Devin »</strong>, puis relisez <em>entièrement</em> dans l'éditeur. Corrigez ce qui ne sonne pas comme vous — chaque sauvegarde crée une nouvelle version, rien ne se perd.</>,
            <>Ne validez pas encore : laissez reposer une nuit, relisez à tête froide demain.</>,
          ]} />
          <p className="small dim">Résultat attendu : une version relue de l'article, prête à valider. Jamais de publication le jour même de la rédaction.</p>
        </DayPlan>

        <DayPlan day="Vendredi — validation et publication" time="40 minutes personnelles">
          <Checklist items={[
            <>Relisez l'article une dernière fois, validez le contenu, planifiez la date de publication dans le calendrier éditorial.</>,
            <>Cliquez <strong>« intégrer au site »</strong> : Devin analysera l'architecture Nuxt avant de proposer l'intégration — Vintalyze n'a pas de blog aujourd'hui, cette première intégration est structurante, prenez le temps de bien relire le diff.</>,
            <>Vérifiez aussi les résultats des actions de mardi et mercredi dans la Vue d'ensemble — tableau des mesures. À ce stade précoce, attendez-vous à « en attente » : c'est normal et honnête.</>,
          ]} />
        </DayPlan>

        <DayPlan day="Samedi — suivi léger" time="5 minutes">
          <Checklist items={[
            <>Vue d'ensemble uniquement : tendances, mots-clés en mouvement. Aucune action — le week-end, Google respire comme tout le monde.</>,
          ]} />
        </DayPlan>

        <DayPlan day="Dimanche — repos" time="0 à 5 minutes">
          <Checklist items={[
            <>Rien. Ou simple consultation par curiosité. Le SEO est un marathon : la régularité bat l'intensité.</>,
          ]} />
        </DayPlan>

        <Box type="info" title="Temps total de la semaine">
          Environ <strong>2h30 à 3h de votre temps personnel</strong> par semaine, réparties en sessions courtes.
          Devin travaille pendant que vous faites autre chose — votre rôle est de décider, vérifier et autoriser.
        </Box>
      </Section>

      {/* ================= 14. SCENARIOS REELS ================= */}
      <Section title="14. Scénarios pratiques — construits sur vos vraies données">
        <Box type="warning" title="Cadre honnête">
          Les chiffres ci-dessous sont vos <strong>données Google Search Console réelles</strong> au moment de la
          rédaction de ce guide — ils évolueront. Les séquences d'actions sont exactement celles à suivre.
          En revanche, aucun résultat chiffré futur n'est prédit : personne ne peut garantir un gain de position,
          et ce studio ne le fera jamais.
        </Box>

        <h3 className="gsub">Scénario A — une page avec beaucoup d'impressions mais presque aucun clic</h3>
        <p className="small dim">Données réelles : <code>/comparison</code> — 324 impressions, 1 seul clic, soit un CTR proche de 0 %. La recommandation #10 existe déjà dans vos Validations.</p>
        <Steps items={[
          <>Détection : onglet <NavLink to="pages">Pages</NavLink> — la page ressort avec un contraste frappant impressions/clics. L'onglet Opportunités montre aussi des ctr_gap liés (« vinted crm » : 131 impressions, 0 clic).</>,
          <>Comprendre avant d'agir : les gens voient la page dans Google mais ne cliquent pas — le titre ou la meta description ne correspond pas à ce qu'ils cherchent. Pour une page comparative, ils veulent « X vs Y, lequel choisir ».</>,
          <>Validations → recommandation #10 → « détails » pour relire les preuves → <strong>approuver</strong> → <strong>« Mettre en œuvre »</strong>.</>,
          <>Devin réécrit titre/meta/contenu dans le worktree. Vérifiez le diff : le nouveau titre doit contenir la formulation comparative que les gens tapent.</>,
          <>Publiez (commit → push → PR → fusion), vérifiez en ligne, confirmez la production.</>,
          <>Mesure : dans 28 jours minimum, comparez le CTR de la page dans le tableau des actions SEO. Un passage de ~0 % à même 2-3 % de CTR sur 324 impressions représenterait environ 7-10 clics supplémentaires par période — mais rien n'est garanti, c'est la mesure qui tranchera.</>,
        ]} />

        <h3 className="gsub">Scénario B — un mot-clé qui perd des positions</h3>
        <p className="small dim">Données réelles : « vinted dashboard » — impressions passées de 18 à 4, position de 2,5 à 4,8 sur la comparaison de périodes.</p>
        <Steps items={[
          <>Détection : Vue d'ensemble → tableau des mots-clés en mouvement → colonne régression.</>,
          <>Premier réflexe — ne rien modifier tout de suite. Une régression peut être du bruit, une saisonnalité ou un test de Google. Vérifiez sur 2 semaines si la tendance se confirme.</>,
          <>Si elle se confirme : ouvrez la page qui ranke sur cette requête (onglet Mots-clés — la ou les pages associées sont indiquées) et regardez-la comme un utilisateur : le contenu répond-il vraiment à « je veux un dashboard pour mon activité Vinted » ?</>,
          <>Créez la recommandation : Opportunités → retrouvez la requête → « générer une recommandation » (ou elle existe déjà si un cycle l'a détectée). Puis la chaîne habituelle : approuver → mettre en œuvre → publier → mesurer.</>,
          <>Piège à éviter : ne réécrivez pas la page entière pour une petite régression — un ajustement ciblé (titre, intro, structure) est plus sûr et plus mesurable.</>,
        ]} />

        <h3 className="gsub">Scénario C — une opportunité de création de contenu</h3>
        <p className="small dim">Données réelles : « swot vinted » — 71 impressions, 0 clic, position 63. Vous n'avez pas de page dédiée : Google vous montre quand même, preuve que la demande existe.</p>
        <Steps items={[
          <>Détection : onglet Opportunités ou Mots-clés — une requête avec des impressions mais une position très profonde (au-delà de 30) signifie souvent qu'aucune page ne répond vraiment à la question.</>,
          <>Décision business d'abord : cette requête correspond-elle à votre cible ? « Analyse SWOT boutique Vinted » — oui, c'est exactement le sujet de votre outil. La recommandation #14 (article SWOT) existe déjà dans vos Validations.</>,
          <>Onglet <NavLink to="articles">Articles</NavLink> → ouvrez l'espace éditorial → « rédiger avec Devin ».</>,
          <>Relisez, éditez, validez, intégrez — la chaîne complète de la section Articles.</>,
          <>Mesure réaliste : une nouvelle page met souvent 4 à 12 semaines à trouver sa position. Patience — surveillez l'indexation puis les impressions, les clics viendront après.</>,
        ]} />

        <h3 className="gsub">Scénario D — une recommandation technique à appliquer</h3>
        <p className="small dim">Données réelles : recommandation #1 — créer et soumettre un sitemap.xml, priorité haute, en attente dans vos Validations.</p>
        <Steps items={[
          <>Validations → #1 → « détails » : les preuves montrent qu'aucun sitemap n'est détecté — Google explore votre site à l'aveugle.</>,
          <><strong>Approuver</strong> puis <strong>« Mettre en œuvre »</strong>. Bonus économie : cochez aussi #2 (canonicals) et #3 (dimensions d'images) — trois corrections techniques compatibles en une seule mission groupée.</>,
          <>Modèle : swe-2-flash-medium suffit — ce sont des corrections ciblées, pas de l'architecture.</>,
          <>Vérifiez le diff attentivement : pour un sitemap sur un site Nuxt, la solution peut être un module de génération ou un fichier statique — les deux sont légitimes, Devin choisira selon votre architecture.</>,
          <>Après publication : le sitemap se soumet aussi dans Google Search Console (opération manuelle, une minute, dans l'interface Google — le studio ne peut pas le faire à votre place).</>,
          <>Mesure : l'effet d'un sitemap est indirect (meilleure exploration). Ne vous attendez pas à un pic mesurable — c'est une fondation, pas un levier de croissance visible. Le studio vous le dira honnêtement.</>,
        ]} />

        <h3 className="gsub">Scénario E — un article à rédiger et publier</h3>
        <p className="small dim">Données réelles : recommandation #7 — guide pilier « comment vendre plus sur Vinted », opportunité quick_win score 78,8 à l'origine.</p>
        <Steps items={[
          <>Articles → espace éditorial de #7 → « rédiger avec Devin ». La mission écrit dans le studio — le site n'est pas touché à cette étape.</>,
          <>« Importer la rédaction Devin » puis relecture complète : c'est <em>votre</em> contenu, votre expertise métier doit s'y retrouver. Devin ne connaît pas vos clients — ajoutez vos vrais exemples, retirez ce qui est générique.</>,
          <>Si des passages ne conviennent pas : « demander une correction à Devin » avec un feedback précis (« la partie pricing est trop vague, développe avec des fourchettes réelles du marché ») plutôt que de tout réécrire vous-même.</>,
          <>Validez, planifiez la date dans le calendrier éditorial, puis « intégrer au site ». Première intégration = analyse d'architecture — relisez le diff avec attention particulière.</>,
          <>Après publication : patience. Surveillez l'apparition des impressions sur les requêtes cibles dans les semaines suivantes.</>,
        ]} />

        <h3 className="gsub">Scénario F — une modification publiée dont on mesure les résultats</h3>
        <p className="small dim">Exemple pédagogique (pas un résultat réel — rien n'est encore mesuré) : la correction du H1 multiple de l'accueil, réellement effectuée dans le worktree de test mais <em>non encore publiée</em>.</p>
        <Steps items={[
          <>Situation de départ : la recommandation #8 a été mise en œuvre et commitée dans sa branche — elle attend le push, qui reste votre décision.</>,
          <>Une fois publiée et confirmée en production : la mesure démarre automatiquement. Ne consultez pas les résultats avant J+7 — il n'y a littéralement rien à voir.</>,
          <>Lecture honnête des résultats : à J+28, le tableau des actions SEO montrera clics/impressions/position avant et après. Une amélioration est un <em>signal</em>, pas une preuve absolue — Google bouge pour mille raisons. Le studio affiche ce rappel en permanence : corrélation ≠ causalité.</>,
          <>Si rien n'a bougé à J+60 : ce n'est pas forcément un échec — certaines corrections (H1, canonicals) sont des fondations qui évitent des problèmes plutôt que des leviers de croissance. Les leviers visibles sont les contenus et les titres.</>,
          <>Si régression nette et persistante à J+28 : ne paniquez pas, analysez — la modification est-elle vraiment la seule chose qui a changé ? Un retour arrière est toujours possible (la branche et l'historique git existent).</>,
        ]} />
      </Section>

      {/* ================= 15. PREMIER MOIS ================= */}
      <Section title="15. Votre premier mois — feuille de route 30 jours">
        <p>
          Feuille de route adaptée à l'état réel actuel de Vintalyze : 13 recommandations actives,
          corrections techniques de fondation en attente, un gisement CTR important sur /comparison,
          trois articles proposés, et un trafic concentré sur la page d'accueil.
        </p>

        <h3 className="gsub">Semaine 1 — fondations techniques</h3>
        <Checklist items={[
          <>Mission groupée : sitemap (#1) + canonicals (#2) + dimensions d'images (#3) — une seule mission, modèle économique. Publiez en début de semaine.</>,
          <>Soumettez le sitemap dans Google Search Console (manuel, 1 minute).</>,
          <>Lancez le cycle SEO complet hebdomadaire — il devient votre photographie de référence « semaine zéro ».</>,
          <>Ne touchez à rien d'autre : laissez ces fondations se stabiliser.</>,
        ]} />

        <h3 className="gsub">Semaine 2 — le gisement CTR</h3>
        <Checklist items={[
          <>Mise en œuvre de la recommandation #10 (/comparison) — le plus fort potentiel de votre tableau actuel.</>,
          <>Mise en œuvre de #11 (alignement « vinted crm ») — la requête à 131 impressions et 0 clic. Attention : si #10 et #11 concernent la même page, regroupez-les en une seule mission pour éviter les conflits.</>,
          <>En fin de semaine : premières mesures J+7 des corrections techniques — attendez-vous à « pas de changement visible », c'est normal pour des fondations.</>,
        ]} />

        <h3 className="gsub">Semaine 3 — contenu</h3>
        <Checklist items={[
          <>Rédaction de l'article pilier #7 (« comment vendre plus sur Vinted ») — relecture sur deux jours, validation, intégration.</>,
          <>Enrichissement de /features (#6) si le temps le permet — sinon semaine 4.</>,
          <>Premières lectures des mesures CTR de la semaine 2 — trop tôt pour conclure, mais vérifiez qu'il n'y a pas de régression franche.</>,
        ]} />

        <h3 className="gsub">Semaine 4 — consolidation et bilan</h3>
        <Checklist items={[
          <>Aucune nouvelle modification majeure : laissez les mesures se construire.</>,
          <>Relisez le tableau des actions SEO : J+28 des corrections de la semaine 1 — premiers vrais signaux.</>,
          <>Cycle SEO complet + bilan écrit : qu'est-ce qui a progressé, qu'est-ce qui stagne, qu'est-ce qu'on fait le mois prochain ?</>,
          <>Décidez de la suite : article #14 (SWOT) ou #16 (comparatif) selon ce que disent les données.</>,
        ]} />

        <h3 className="gsub">Les rythmes à respecter — référence permanente</h3>
        <Box type="action" title="Chaque jour (5-10 minutes)">
          Vue d'ensemble → tendances et mots-clés en mouvement → éventuellement Pilotage si une mission tourne. C'est tout.
        </Box>
        <Box type="action" title="Une fois par semaine (le lundi)">
          Cycle SEO complet + revue des opportunités + choix des priorités de la semaine. Jamais plus d'un cycle par semaine : les données n'évoluent pas assez vite pour justifier davantage, et chaque cycle consomme des tokens.
        </Box>
        <Box type="action" title="Une fois par mois">
          Bilan complet : mesures J+28+ des actions passées, décisions stratégiques (quels contenus créer le mois suivant), revue des pages en déclin long.
        </Box>

        <h3 className="gsub">Quand patienter avant de modifier à nouveau une page</h3>
        <Steps items={[
          <>Règle simple : <strong>3 à 4 semaines minimum</strong> entre deux modifications d'une même page — sinon impossible d'attribuer les effets.</>,
          <>Exception légitime : une erreur évidente introduite par la modification (faute, balise cassée) se corrige immédiatement — ce n'est pas une nouvelle modification, c'est une réparation.</>,
          <>Le suivi des actions dans la Vue d'ensemble vous montre quelles pages sont « en cours de mesure » — considérez-les comme en quarantaine.</>,
        ]} />

        <h3 className="gsub">Comment éviter de gaspiller des tokens</h3>
        <Checklist items={[
          <>Regroupez les corrections compatibles en une seule mission (le multi-select dans Validations existe pour ça).</>,
          <>Utilisez le modèle rapide (swe-2-flash-medium) pour les corrections ciblées — réservez le modèle par défaut au contenu et à l'architecture.</>,
          <>Un cycle SEO complet par semaine maximum — pas un par jour.</>,
          <>N'utilisez jamais une mission Devin pour simplement actualiser les chiffres Google : la collecte déterministe le fait sans aucun token.</>,
          <>Avant de lancer une mission, demandez-vous : « est-ce que je sais exactement ce que j'attends comme résultat ? » — sinon, c'est une mission exploratoire coûteuse.</>,
        ]} />

        <h3 className="gsub">Comment savoir si votre stratégie fonctionne réellement</h3>
        <Steps items={[
          <>Le seul juge de paix : les <strong>comparaisons de périodes de la Vue d'ensemble sur 28 et 90 jours</strong> — clics en premier (c'est ce qui compte business), impressions ensuite (c'est le signal avant-coureur).</>,
          <>Les mesures avant/après des actions individuelles : si la majorité de vos actions montrent une amélioration ou une neutralité à J+28+, la stratégie est saine. Les actions individuelles ne prouvent rien seules — c'est la tendance d'ensemble qui compte.</>,
          <>Signe encourageant déjà visible dans vos données réelles : « vintalyze » progresse (19 → 27 clics) — mais honnêtement, cette tendance est antérieure au studio. Les premiers résultats attribuables à votre travail arriveront avec les mesures des actions des semaines 1 et 2.</>,
          <>Patience calibrée : un site jeune comme Vintalyze mesure ses progrès en mois, pas en jours. Si à 90 jours les clics globaux n'ont pas progressé, ce sera le moment de questionner la stratégie — pas avant.</>,
        ]} />

        <Box type="info" title="En une phrase">
          Chaque jour : regarder. Chaque semaine : une analyse, deux ou trois actions maximum. Chaque mois :
          un bilan honnête. La régularité et la mesure font la stratégie — pas le volume de missions.
        </Box>
      </Section>
    </>
  )
}
