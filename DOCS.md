# NidoParty

## Installer

Les réglages de l'installation sont les mêmes partout : des variables d'environnement, décrites dans
[.env.example](.env.example). `NIDOPARTY_PASSWORD` est obligatoire hors Home Assistant. Tout le reste se règle dans la page.

NidoParty écoute sur deux ports, un pour vous et un pour vos invités. **Seul celui des invités est à ouvrir depuis Internet** :
voir [Rendre les invitations accessibles](#rendre-les-invitations-accessibles).

### Add-on Home Assistant

Ajoutez le dépôt [nidobyte-fr/hassio-addons](https://github.com/nidobyte-fr/hassio-addons) à la boutique, puis installez
NidoParty. La page de l'organisateur s'ouvre depuis le panneau latéral, sans mot de passe. Pour l'ouvrir aussi par une adresse à
part, définissez **admin_password** dans la configuration, puis donnez un numéro au port 8099 dans la partie **Réseau**. Sans
mot de passe, l'accès direct est refusé.

### Docker

1. Récupérez `docker-compose.yml` et `.env.example`.
2. Copiez `.env.example` sous le nom `.env`, puis indiquez le mot de passe.
3. Lancez `docker compose up -d`. La page de l'organisateur est sur le port 8103, celles des invités sur le port 8098.

### Sur votre serveur, sans conteneur

NidoParty est une application web Python. Elle ne vise aucun système en particulier ; il faut Python 3.12 ou plus récent, et
aucun autre outil.

1. Téléchargez une [version publiée](https://github.com/nidobyte-fr/nidoparty/releases), ou clonez le dépôt.
2. Copiez `.env.example` sous le nom `.env`, puis indiquez le mot de passe.
3. Lancez `python start.py` : il installe les dépendances dans `.venv`, puis démarre la page de l'organisateur sur
   `http://127.0.0.1:8103` et celles des invités sur `http://127.0.0.1:8098`.

Le démarrage automatique, l'utilisateur système et le proxy restent à votre choix. Pour un gestionnaire de services, la commande
est `python start.py`, à lancer dans n'importe quel dossier. `python start.py --prepare` installe sans démarrer et affiche la
commande complète. Pour utiliser votre propre serveur ASGI, il ne remplace pas `python -m app.server` : ce module lance
aussi les envois, et doit tourner en **un seul** processus.

### Accès de l'organisateur depuis Internet

Gardez cette page sur votre réseau si vous le pouvez. Sinon, passez par un proxy HTTPS, jamais par le port directement. Les liens
de la page sont relatifs : un sous-dossier convient aussi. Dix mots de passe faux en cinq minutes bloquent la connexion.

## Mettre à jour

- **Add-on** : depuis la boutique.
- **Docker** : récupérez le nouveau `docker-compose.yml`, puis `docker compose up -d`.
- **Serveur** : remplacez les fichiers par ceux de la nouvelle version, en gardant `.env` et `data`, puis relancez
  `python start.py`. Les dépendances sont mises à jour si besoin.

La base est mise à jour toute seule au démarrage. D'un add-on à un autre, voir
[Venir de l'ancien add-on](#venir-de-lancien-add-on).

## Sauvegarder

Fêtes, invités, images et réglages tiennent dans un seul dossier : `/data` dans l'add-on, inclus dans les sauvegardes de Home
Assistant, `data` en Docker et sur un serveur (`NIDOPARTY_DATA` pour en changer). Arrêtez l'app avant de le copier. Il passe
d'une installation à l'autre. Il contient des coordonnées et des mots de passe : protégez-le.

Pour ne reprendre que certaines fêtes, voir [Exporter ou importer des fêtes](#exporter-ou-importer-des-fêtes).

## Démarrer

1. Ouvrez **NidoParty** et créez votre fête.
2. Dans **Invitation**, complétez la date, le lieu et le message, puis **Voir la page des invités**.
3. Dans **Invités**, ajoutez les foyers un par un, ou importez un fichier CSV.
4. Dans **Réglages > Application**, renseignez l'adresse publique (voir plus bas).
5. Essayez avec un foyer à votre propre numéro ou adresse avant d'inviter tout le monde.

## Rendre les invitations accessibles

Vos invités ouvrent leur page depuis Internet. Les deux pages ont chacune leur port :

| Page | Add-on | Docker et serveur | À exposer |
|---|---|---|---|
| Invités, par lien personnel ou lien d'inscription | 8098 | 8098 | oui, en HTTPS |
| Organisateur : liste complète, budget, réglages | 8099, fermé au départ | 8103 | non |

Dans votre proxy inverse (Nginx Proxy Manager, Synology, Caddy...), créez un nom, par exemple
`fete.exemple.fr`, avec un certificat, dirigé vers le port 8098 de la machine où tourne NidoParty. Indiquez
ensuite `fete.exemple.fr` dans **Réglages > Application > Adresse publique**. Le nom ne peut pas
contenir de tiret bas ( _ ) : prenez un tiret simple. Si les journaux d'accès du
proxy sont conservés, ils contiennent les liens personnels : protégez-les ou désactivez-les pour ce nom.

## Liens personnels

Chaque foyer a son lien, impossible à deviner. Qui a le lien peut voir et modifier la réponse de ce
foyer, mais rien des autres. Un lien transféré par erreur se remplace dans la fiche du foyer : l'ancien
cesse de marcher tout de suite.

Dans **Invités**, la liste est un tableau : un clic sur un titre de colonne trie, un second inverse le tri. Sur un écran étroit, le tableau garde les colonnes Nom, Statut, Personnes et Contact ; groupe, sondage, régime et dernier envoi passent sous le nom, et **Trier par** donne tous les tris. La première ligne donne les totaux des foyers affichés : réponses par foyer, personnes et enfants attendus, régimes. La colonne Personnes compte les adultes, puis les enfants entre parenthèses ; « ~ » signale une estimation, tant que le foyer n'a pas répondu. La colonne Contact montre une icône si un téléphone ou une adresse mail est renseigné, et **Aucun** sinon : touchez-le pour ajouter un contact, ou triez dessus pour voir d'abord les foyers à compléter. Sans contact, le bouton d'envoi est grisé ; **Copier le lien** reste utilisable. La colonne Régime signale un régime ; le détail est dans la fiche du foyer.

Chaque foyer a deux boutons : un pour envoyer ou renvoyer son lien (voir plus bas), et **Copier le lien**. Sur téléphone, ce sont deux icônes : un avion et deux feuilles. Sans adresse publique, aucun lien n'existe encore : les boutons mènent alors au réglage à remplir.

Le nom et l'image de la fête affichée restent en haut dans tous les onglets. Avec plusieurs fêtes, le nom devient une liste pour
passer de l'une à l'autre. Une couleur de repère, tirée de cette image, souligne l'onglet ouvert et le premier encadré.

Sur un téléphone, les onglets sont en bas de l'écran. Glissez le doigt vers la gauche ou la droite pour passer d'un onglet à l'autre.

## Lien d'inscription

Un même lien pour toute la fête, à partager dans un groupe : ne publiez jamais un lien personnel dans un
groupe, chacun pourrait modifier la réponse de ce foyer. En haut des onglets **Invités** et
**Invitation**, la carte **Lien d'inscription et QR code** montre le lien et son QR code dès que les inscriptions sont ouvertes. Fermées, elle propose de les ouvrir. Touchez
**Partager** pour l'envoyer par WhatsApp, SMS ou mail, ou pour copier le texte.

Chaque personne indique son nom et sa réponse, et arrive sur sa page personnelle, avec l'adresse et le QR code de
cette page. Elle reçoit aussi son lien tout seul, sans le lieu, si vous avez réglé l'envoi :

- par mail si elle a donné une adresse et que les [mails automatiques](#mails-automatiques) sont vérifiés ;
- par SMS si elle a donné un portable et que les [SMS automatiques](#sms-automatiques) sont vérifiés, dans leurs
  limites et leurs heures d'envoi.

Comme le formulaire est public, un même destinataire reçoit un message par jour au plus, avec 30 mails et 20 SMS par
jour en tout. La page n'annonce l'envoi que s'il est prévu ou fait.

**Réglages > Cette fête > Inscriptions par un lien commun** dit qui peut s'inscrire : personne, toute personne qui a le lien après votre
accord, ou librement. **Téléphone ou adresse mail obligatoire** refuse une inscription sans l'un ou l'autre ; seule la forme est vérifiée, pas que
le numéro ou l'adresse existe. La fenêtre du lien d'inscription montre et change les mêmes réglages.

Avec **après mon accord**, l'inscription apparaît en tête de la liste des **Invités** avec le statut **En attente**, et
ne compte ni dans les totaux ni dans les sondages avant votre accord :

- **Valider** l'ajoute à la liste comme nouveau foyer ;
- touchez son nom pour voir le détail ou choisir un foyer existant : la réponse y est reportée, et ses deux liens
  marchent. Cette fenêtre s'ouvre d'elle-même si la personne semble déjà dans la liste ;
- **Refuser** l'efface, avec son lien personnel.

L'invité n'est pas prévenu de votre décision. Sa page affiche **Inscription en attente**, puis **Inscription confirmée** ; après un
refus, son lien ne marche plus. Le lieu reste masqué jusqu'à la validation,
sauf si vous cochez **Montrer le lieu dès la page d'inscription**. Le reste de l'invitation est visible par toute
personne qui a le lien. S'il circule trop, choisissez **Personne : inscriptions fermées** ou remplacez-le.

Avec **librement**, la personne rejoint tout de suite votre liste et voit le lieu : toute personne qui a le lien peut donc
le voir en s'inscrivant. Si son nom, son mail ou son numéro est déjà dans votre liste, l'inscription reste à valider,
pour ne pas compter le foyer deux fois.

Limites : 60 inscriptions par heure et 200 en attente de validation par fête. Au-delà de 1000 foyers, le lien n'inscrit
plus personne.

## Page des invités

Elle montre ce que vous remplissez dans l'onglet **Invitation** : date, lieu, description de la fête,
signature et contact. Un message rappelle ce qui manque. Les crédits de l'application sont en bas de page.

- **Dates et heures** : toutes facultatives. La date de fin sert aux fêtes de plusieurs jours ; laissez-la vide pour une
  fête qui finit dans la nuit. Sans heure de début, l'agenda de l'invité reçoit des journées entières.
- **Lieu** : la page ajoute un lien « Voir sur la carte », qui ouvre Google Maps. Écrivez l'adresse complète.
  Rien n'est envoyé à Google tant que l'invité ne touche pas ce lien.
- **Où dormir** : facultatif, voir plus bas.
- **Mot ou question aux invités** : le titre du champ libre de leur réponse, par exemple « Une chanson pour la
  soirée ? ». Vide, il devient « Un mot pour », suivi de votre signature.
- **Signature** : le nom de qui invite. Il remplace « l'organisateur » partout où l'invité le lirait.
- **Image de la fête** : une photo ou une illustration, en bandeau derrière le titre. Elle est
  réduite avant l'envoi, et le lieu de la prise de vue est retiré. L'aperçu d'un lien partagé peut aussi la montrer.
  Une illustration est proposée si vous n'avez pas d'image. Le bandeau montre une partie de l'image, en 3 sur 2 : **Cadrer l'image**,
  ouvert après chaque envoi, permet de la faire glisser et de l'agrandir, avec le titre par-dessus. Sans réglage, elle est centrée.
- **Régimes et allergies** : une liste à cocher, avec une ligne libre pour préciser. Le bloc est replié, et s'ouvre seul si l'invité a déjà indiqué quelque chose.
- **QR codes** : celui du lien d'inscription, à imprimer ou à montrer, se trouve en haut des onglets
  **Invités** et **Invitation**. Au bas de sa page, chaque invité a aussi le sien pour l'ouvrir sur un autre appareil.
  Ces images sont faites par NidoParty, sans service extérieur, et demandent l'adresse publique.

### Où dormir

Cochez **Aider les invités à trouver où dormir** dans **Réglages > Cette fête**, puis vérifiez le code postal et la ville,
repris de l'adresse de la fête quand elle les contient. La page de chaque invité montre alors :

- **vos adresses conseillées**, une par ligne, avec leurs liens cliquables ;
- **des liens de recherche** : hôtels (Booking, Google Maps), maisons et appartements (Airbnb), gîtes et chambres d'hôtes
  (Gîtes de France si vous collez son lien, sinon Google Maps), campings (Google Maps).

Booking et Airbnb reçoivent la ville, les dates et le nombre de personnes : arrivée le premier jour, départ le dernier,
ou le lendemain si la fête tient sur un jour. L'invité peut les changer sur le site. Google Maps ne reçoit que la ville.

**Gîtes de France** désigne chaque commune par un numéro, que NidoParty ne peut pas deviner. Pour l'utiliser, dépliez
**Ajouter Gîtes de France** dans les réglages, ouvrez leur liste des communes, touchez la vôtre et collez l'adresse de la page. Les
boutons Gîtes et Chambres d'hôtes y mènent alors, dates et nombre de personnes compris. Changer de ville efface ce lien.

Rien n'est envoyé à ces sites tant que l'invité n'ouvre pas un lien, et l'adresse de la fête n'y figure jamais. NidoParty
ne réserve rien, ne touche aucune commission et ne connaît ni les prix ni les disponibilités. Ces sites peuvent changer la
forme de leurs liens : il faut alors refaire la recherche sur place. Le bloc disparaît pour qui répond non, après la fête,
et tant qu'une inscription à valider n'a pas accès au lieu.
Sur la page d'inscription commune, il n'apparaît que si vous cochez **Aussi sur la page d'inscription** : toute personne qui a le
lien voit alors la ville et les recherches, mais ni l'adresse de la fête ni vos adresses conseillées,
réservées aux personnes inscrites et acceptées.

## Langues

La page de l'organisateur suit la langue de l'appareil. Le bouton **FR/EN**, en haut, la change, et ce choix
est retenu sur cet appareil.

Chaque invité voit sa page dans la langue de son appareil, en français ou en anglais, et peut en changer par
le lien en haut de la page. À côté, un bouton passe du jour à la nuit ; sans choix, la page suit l'appareil. Les mails, les SMS et les messages WhatsApp partent dans la **langue des invités**
choisie dans **Réglages > Cette fête**. Vos propres textes (titre, message, sondages) ne sont pas traduits.

## Écrire à un foyer

En face de chaque foyer, et dans sa fiche, un bouton ouvre la fenêtre d'envoi. Elle montre le message, à modifier si
besoin, et une ligne par moyen d'envoi :

- **WhatsApp** et **SMS** ouvrent votre appli avec le destinataire et le message déjà remplis. Vous relisez, puis
  vous envoyez. SMS est grisé sur un ordinateur ; WhatsApp y ouvre WhatsApp Web ou l'appli installée.
- **Mail** part tout de suite de NidoParty si les [mails automatiques](#mails-automatiques) sont vérifiés. Sinon, il
  ouvre l'appli de mail de l'appareil. Si l'appareil n'en a pas, rien ne s'ouvre.
- **Copier le message** et **Copier le lien** servent pour toute autre appli.

Il faut l'adresse publique, et dans la fiche un numéro de portable ou une adresse mail. Le bouton suit la
situation : **Inviter**, **Relancer** ou **Renvoyer**.

NidoParty ne peut pas savoir si vous avez envoyé un message par WhatsApp ou SMS : au retour, touchez **Oui, le noter**
pour que le foyer compte comme invité.

Le texte se modifie avant chaque envoi. Pour le changer partout, remplissez **Message court** dans
Invitation, avec `{nom}`, `{fete}`, `{date}` et `{lien}`.

## Réglages

- **Cette fête** : date limite de réponse, inscriptions par un lien commun, messages aux invités, langue des invités, où dormir, partage des frais, suppression de la fête.
- **Application** : adresse publique, envois automatiques, alertes. Ces réglages servent à toutes vos fêtes.

**Messages aux invités** règle chaque envoi à part, pour cette fête :

- **part tout seul** : son lien personnel, à chaque personne qui s'inscrit ;
- **part quand vous appuyez sur Envoyer** : les invitations, les rappels et les demandes d'avis sur les sondages.

Un envoi décoché ne part plus de NidoParty, ni par mail ni par SMS, et ce qui attendait est annulé. Vous pouvez toujours écrire
vous-même depuis votre appareil, et les alertes Free, qui n'écrivent qu'à vous, continuent.

## Vérification des envois automatiques

Mails et SMS automatiques sont facultatifs. Dans **Réglages > Application**, chacun a ses étapes et se termine par **Enregistrer et
essayer**. Rien ne part tout seul tant que cet essai n'a pas réussi :

| État | Sens |
|---|---|
| Non réglé | Rien n'est rempli |
| À tester | Rempli ou modifié depuis le dernier essai |
| Vérifié | Le dernier envoi a réussi avec ces réglages |
| En panne | Le dernier envoi a échoué, avec la raison. Aussi signalé dans **Invités** |

Un mail est réussi quand votre serveur l'accepte : regardez s'il n'est pas arrivé dans les indésirables. Un SMS est
réussi quand le téléphone confirme son départ.

## Mails automatiques

Pour envoyer son lien à chaque personne qui s'inscrit, et écrire à tous les foyers en une fois. Réglez
**Réglages > Application > Envoi automatique de mails**. Les mails
partent de votre propre messagerie, un toutes les quelques secondes. Votre fournisseur peut
limiter le nombre d'envois par jour : vérifiez avant une longue liste.

- **Envoyer l'invitation** : aux foyers cochés, sinon aux foyers « Sûr » pas encore invités.
- **Demander l'avis des invités**, dans Sondages : aux foyers « Sûr » qui n'ont pas voté.
- **Relancer** : aux foyers cochés ou déjà invités, seulement s'ils n'ont pas répondu et n'ont rien
  reçu depuis trois jours.

Hormis le lien envoyé après une inscription, rien ne part sans confirmation, et aucun rappel n'est automatique. Un envoi coupé en route n'est pas
refait tout seul, pour ne pas écrire deux fois à la même personne.

## SMS automatiques

Il faut un téléphone Android avec une carte SIM et l'appli libre
[SMS Gateway](https://github.com/capcom6/android-sms-gateway). Les SMS partent de votre ligne. Sans cela, les
boutons en face de chaque foyer suffisent pour écrire à la main.

1. Téléchargez le fichier APK depuis GitHub (l'appli n'est pas sur le Play Store) et installez-le selon la
   [notice](https://docs.sms-gate.app/installation/). Android peut afficher un avertissement ou bloquer
   l'installation. Puis activez **Local Server** et démarrez-la.
2. Dans **Réglages > Application > Envoi automatique de SMS**, choisissez **Téléphone sur le réseau local**, puis
   recopiez l'adresse (port 8080), l'identifiant et le mot de passe affichés dans l'appli.
3. Saisissez votre propre numéro et touchez **Enregistrer et essayer**, puis essayez avec un seul foyer.

Donnez au téléphone une adresse fixe dans votre box et retirez l'appli de l'économie de batterie. La
liaison avec le téléphone n'est pas chiffrée : gardez-la sur votre réseau. C'est pourquoi NidoParty accepte ici une adresse
locale ; il n'écrit qu'à celle que vous avez saisie et ne suit aucune redirection. Le service en ligne
sms-gate.app et un serveur privé sont aussi possibles ; avec le premier, numéros et messages passent par
ses serveurs.

L'auteur de l'appli déconseille l'envoi en masse, à cause des restrictions des opérateurs. NidoParty
garde donc des limites :

| Limite | Au départ | Maximum |
|---|---|---|
| SMS par heure | 20 | 60 |
| SMS par 24 heures | 50 | 200 |
| Destinataires différents sur 30 jours | 150 | 250 |
| Heures d'envoi | 9 h à 20 h | 7 h à 22 h |

Ces valeurs sont un choix prudent, pas une garantie : nous n'avons pas trouvé de plafond publié par les
opérateurs. Un message long compte pour plusieurs SMS. De plus :

- un seul SMS à la fois, avec 45 secondes au moins entre deux, et le suivant attend la confirmation du
  téléphone ;
- les envois s'arrêtent après trois échecs de suite, ou si le mot de passe est refusé, jusqu'à **Reprendre** ;
- pas deux messages au même foyer en moins de trois jours, et aucun numéro d'un autre pays ;
- effacer une fête ne remet pas les compteurs à zéro.

## Alertes Free Mobile

Réservé aux abonnés Free Mobile. Dans votre espace abonné, activez l'option **Notifications par SMS** : elle
donne une clé, à recopier avec votre identifiant dans **Réglages > Application**. Vous recevez alors un SMS quand un
invité répond. Cette option n'écrit qu'au titulaire de la ligne : elle ne sert pas à inviter. Le nom de la
fête, les noms des foyers et leurs réponses passent par le service de Free.

## Sondages

Un sondage demande de choisir **une date**, **un lieu** ou **autre chose**. Il s'affiche sur la page de
chaque invité concerné, avec une voix par foyer, modifiable tant que le sondage est ouvert. Vous voyez qui a
voté quoi ; les invités ne voient que le nombre de voix, et seulement si vous l'autorisez.

**Pour qui ?** limite le sondage à certains groupes, ceux des fiches de vos foyers. Les autres ne le voient pas et ne
comptent pas dans les votes. Rien de coché : tout le monde. Un sondage clos disparaît de la page des invités.

**Demander l'avis des invités** envoie un mail ou un SMS avec leur lien aux foyers « Sûr » concernés qui n'ont pas
encore voté, après confirmation. Pour écrire à un seul
foyer, ouvrez **Pas encore voté** sous le sondage puis touchez **Demander son avis**.

Tant qu'un sondage est ouvert, la liste des invités a une colonne **Sondage** : **À voter** ou **A voté**, avec le compte
s'il y en a plusieurs.

**Retenir** clôt le sondage, et la date ou le lieu choisi devient celui de la fête. Tant que la date
n'est pas fixée et qu'un sondage de date est ouvert, les invités votent mais ne répondent pas encore à
l'invitation.

## Prestations

Touchez une prestation proposée pour l'ajouter, puis ouvrez-la pour noter les devis. **Retenir ce
devis** reprend son prestataire et son prix dans le budget. Un devis non retenu ne compte pas dans le
prévu.

**Ajouter un paiement**, sous chaque prestation, note un acompte ou un solde, à payer ou payé. C'est une dépense
rattachée à la prestation : elle apparaît aussi dans **Dépenses**, et la prestation montre ce qu'il reste à payer.
Supprimer une prestation retire ce qui restait à payer ; ce qui est déjà payé reste dans **Dépenses**.

## Dépenses

L'onglet réunit tout ce que la fête coûte. Une dépense a :

- un **état** : **À payer**, avec une échéance facultative, ou **Payé**, avec sa date et la personne qui a payé ;
- une **prestation**, facultative : la dépense en est alors un paiement ;
- un **partage**, si vous l'avez activé : les participants cochés en prennent chacun une part.

Un montant s'écrit avec une virgule ou un point. Le champ est un champ de texte, avec le clavier numérique sur téléphone : dans un champ
numérique, certains navigateurs lisent « 12,50 » comme 1250.

### Partager entre plusieurs foyers

Le partage est une option de chaque fête : cochez **Plusieurs foyers paient ensemble** dans **Réglages > Cette fête**. Décochée,
le partage disparaît de Dépenses et des pages des invités, sans rien effacer.

Dans chaque dépense, **Partager cette dépense** montre la liste de vos foyers : cochez-les un par un, par groupe, ou reprenez
ceux de la dernière dépense partagée. Un foyer compte pour son nombre d'adultes, que vous pouvez corriger pour cette dépense :
un foyer qui compte pour 2 paie deux fois plus qu'une personne seule. Le tableau donne ensuite pour chacun :

- **A payé ou va payer** : les dépenses partagées qu'il a payées, ou dont il avance l'argent ou réunit les parts ;
- **Sa part** : ce qu'il doit prendre à sa charge dans celles qui sont payées, avancées ou collectées ;
- **Sa part à venir** : la même chose pour celles qui restent à payer. Elle ne crée pas encore de dette.

Pour une dépense encore **À payer**, **Quand demander leur part aux autres ?** propose trois cas :

- **Plus tard** : chacun lit sur sa page « Votre part sera de... », et ne doit encore rien ;
- **Quelqu'un avance l'argent** : chacun doit dès maintenant sa part à cette personne, vous ou un autre foyer ;
- **On réunit l'argent avant de payer** : chacun verse d'abord sa part à la personne choisie, qui paie ensuite.

Notez ensuite la dépense **Payé** par cette même personne : les parts déjà versées ne sont pas redemandées. Si c'est quelqu'un
d'autre qui a payé, NidoParty calcule ce qui doit lui être rendu.

L'onglet indique aussi qui doit combien à qui, avec peu de virements.

### Se rembourser

Vos propres moyens de paiement se règlent dans **Réglages > Cette fête > Comment vous rembourser** : le téléphone ou l'adresse mail
que vous utilisez avec **Wero**, votre nom ou lien **PayPal.Me**, et un autre lien de paiement si vous en avez un. Un invité qui a avancé de l'argent
indique les siens sur sa page. Ils sont montrés à ceux qui doivent de l'argent à cette personne, et à eux seuls.

**Qui êtes-vous dans la liste ?** dit quel foyer est le vôtre : quand une dépense est payée par ce foyer, c'est à vous que les
autres doivent leur part. Il est proposé d'office si un seul foyer est dans le groupe « Hôte ». Ce foyer est aussi proposé
d'office dans une nouvelle dépense. Vos moyens de paiement restent les vôtres : se tromper de foyer n'efface pas ceux d'un invité.

**Payer avec PayPal** ouvre la page PayPal.Me de la personne avec le montant dû, en euros, déjà rempli. Une adresse mail PayPal ne
suffit pas : il faut avoir créé son lien PayPal.Me.

NidoParty ne paie rien, ne contacte aucun service et ne peut pas vérifier qu'un numéro ou une adresse est bien inscrit à Wero.
Wero ne publie pas de lien permanent pour payer un particulier : l'invité ouvre lui-même l'application de sa banque ou Wero,
puis indique le contact et le montant affichés.

### Ce que voit l'invité

Avec **Montrer à chacun ce qu'il doit**, chacun voit sur sa page ce qu'il doit, à qui et comment payer, sa part à venir, puis les dépenses
qu'il partage, qui les a payées et sa part. Il ne voit ni les autres dépenses, ni les comptes des autres. **J'ai payé** note le remboursement,
marqué « annoncé par l'invité » : touchez **Bien reçu** après vérification, ou ouvrez-le pour le supprimer.
Un invité qui ne partage aucune dépense ne voit rien.

## Import CSV

Séparateur point-virgule, virgule ou tabulation. La ligne d'en-tête est cherchée dans les 20 premières
lignes. Colonnes reconnues :

| Colonne | Contenu |
|---|---|
| Personne ou foyer, Nom | obligatoire |
| Groupe | texte libre |
| Adultes, Enfants | nombres ; vide : 1 adulte, 0 enfant |
| Invitation | « À voir », sinon le foyer est « Sûr » |
| Réponse | Oui, Non, Peut-être |
| Contact, ou E-mail et Téléphone | dans Contact, l'adresse mail est reconnue toute seule |
| Régime, allergies | texte libre |
| Notes | visibles par l'organisateur seul |

Les en-têtes et les réponses en anglais marchent aussi (Name, Adults, Answer, Yes, Maybe...).

Un nom déjà dans la liste n'est pas repris.

## Résumé

L'onglet s'ouvre sur **À faire** : inscriptions à valider, foyers à inviter ou sans réponse, prestations à réserver, paiements en retard ou dans les 30 jours. Un clic mène au bon onglet. Suivent les réponses, les groupes, les régimes, le budget, les prestations, les sondages en cours et le partage des frais. Une rubrique vide ne s'affiche pas. Sur téléphone, chaque section se déplie d'un appui et garde son chiffre principal dans le titre.

## Nombre d'invités et budget

Un foyer compte pour sa réponse s'il en a donné une, sinon pour l'estimation. Les « non » ne comptent
pas. Une prestation au **prix par personne** suit ce nombre. **Prévu** additionne le prix des prestations, ou
leurs paiements s'ils le dépassent, et les dépenses sans prestation. D'une prestation annulée, seul ce qui est payé compte. **Réservé**
compte les prestations à l'état Réservé et toutes les dépenses notées ; **Déjà payé**, les dépenses à l'état Payé.

## Exporter ou importer des fêtes

Dans **Réglages > Application**, cochez les fêtes à **exporter**, toutes par défaut. Le fichier JSON contient les invités, leurs réponses et
leurs liens, les sondages, les prestations, les dépenses, l'image et l'historique des envois. Les messages encore en attente n'y sont pas.
Une case ajoute les réglages de l'application : adresse publique, messagerie, indicatif, limites des SMS et identifiant Free. Les mots de passe,
les clés et la liaison avec la passerelle SMS n'y sont jamais.

**Importer un fichier** montre les fêtes qu'il contient et vous laisse choisir. L'import ajoute les fêtes, sans rien remplacer ni effacer. Un réglage
encore vide est coché d'avance ; un réglage déjà rempli n'est remplacé que si vous le cochez. La liste de ce qui reste à saisir s'affiche ensuite. Sur une autre
installation, les liens déjà envoyés restent valables si l'adresse publique est la même. Une fête déjà présente est importée comme une copie, avec de nouveaux liens.

Le fichier contient des coordonnées et des liens personnels : ne le partagez pas.

## Données personnelles

Tout reste dans la base de NidoParty et dans ses sauvegardes, qui contiennent aussi les mots de passe de
messagerie et de passerelle SMS, et la clé Free : protégez-les. Aucune ressource extérieure n'est chargée par les pages. Après la fête,
**Réglages > Cette fête > Supprimer** efface les invités, les réponses, les votes et les
comptes.

## Installer la page comme une appli

Le navigateur ne propose l'installation que si la page a sa propre adresse en **HTTPS**. Il faut donc
l'accès par mot de passe, derrière un proxy HTTPS (voir [Installer](#installer)). Ensuite :

- **Android, Chrome** : bouton **Installer** dans les réglages de NidoParty, ou menu du navigateur ;
- **iPhone, Safari** : **Partager > Sur l'écran d'accueil**.

Le mot de passe est redemandé tous les 90 jours. Une connexion au serveur reste nécessaire : l'appli ne
fonctionne pas hors ligne.

Sans HTTPS, les réglages l'expliquent à la place du bouton. La page ouverte depuis Home Assistant ne
s'installe pas et n'en parle pas : elle dépend de la session de Home Assistant.
L'appli Home Assistant pour Android sait créer un raccourci vers une page, dans **Paramètres > Appli
compagnon > Gérer les raccourcis**.

## Version en ligne

[nidoparty.nidobyte.fr](https://nidoparty.nidobyte.fr) fait tourner la même application dans votre navigateur, avec
[Pyodide](https://github.com/pyodide/pyodide) (MPL-2.0). Aucun serveur ne reçoit vos données. Une fête d'exemple est déjà là, et
**Nouvelle fête** crée la vôtre.

- **Sauvegarder** : vos fêtes sont dans le navigateur, qui peut les effacer, par exemple avec ses données de navigation. Le bouton
  **Sauvegarder** les enregistre dans un fichier ; il devient jaune après un changement. Ce fichier s'importe dans **Réglages**, en ligne
  sur un autre appareil ou dans une installation chez vous.
- **Ce qui demande une installation chez vous** : les invités qui répondent depuis leur appareil, les envois WhatsApp, SMS et mail, les
  alertes, et la même fête sur plusieurs appareils. En ligne, les liens des invités ne s'ouvrent que dans votre navigateur.
- **Recommencer** efface tout et remet la fête d'exemple.

Il faut un navigateur à jour, hors navigation privée. La première ouverture télécharge environ 9 Mo ; ensuite, la page s'ouvre aussi sans réseau.

Pour la construire soi-même : `pip install -r requirements.txt`, puis `python online/build.py dossier`, à publier sur un hébergement
statique à la racine d'un domaine en HTTPS.

## Venir de l'ancien add-on

Jusqu'à la version 0.6.13, l'identifiant était `nidofete`. Home Assistant voit `nidoparty` comme un autre add-on, vide au départ. Il
voit aussi deux add-ons différents dans les catalogues « Nidobyte » et « Nidobyte (dev) » : la même marche à suivre sert à passer de l'un à l'autre.

1. Dans l'ancien, **Réglages > Application > Exporter**, le jour même : une réponse reçue après l'export n'y serait pas. Jusqu'à
   la version 0.6.16, notez aussi les réglages de l'onglet Application : ils ne sont pas dans le fichier. Depuis, seuls les mots de passe et les clés manquent.
2. Arrêtez l'ancien add-on et désactivez son lancement au démarrage : les deux utilisent le port 8098. Ne le désinstallez pas encore.
3. Installez le nouveau, reprenez la même configuration (`admin_password`, ports), puis démarrez-le.
4. **Réglages > Application > Importer**, puis vérifiez que l'**adresse publique** est la même : les liens et QR codes déjà envoyés restent valables.
   Saisissez de nouveau les mots de passe demandés.
5. Si votre proxy inverse vise l'adresse de la machine et le port 8098, rien à changer. S'il vise le nom de l'ancien add-on, mettez celui du nouveau.
6. Ouvrez un lien d'invité déjà envoyé. S'il s'affiche, vous pouvez désinstaller l'ancien add-on, ce qui efface ses données.

En Docker, gardez le même dossier `data` : la base est reprise au premier démarrage. Dans `.env`, `NIDOFETE_PASSWORD` devient `NIDOPARTY_PASSWORD`.
Supprimez l'ancien conteneur avant de démarrer le nouveau.
