# Changelog

## 0.6.18

- **Docker** : `docker-compose.yml` télécharge maintenant l'image publiée au lieu de la construire. Gardez votre `.env` et votre dossier
  `data`, remplacez le fichier, puis `docker compose up -d`.
- **Sans Home Assistant ni Docker** : `python start.py` installe et démarre NidoParty sur Linux, macOS ou Windows, avec Python 3.12 ou plus récent.
- **Montants** : l'unité est toujours indiquée, et un montant trop grand est refusé avec une explication.
- **NidoParty a son propre dépôt** : [nidobyte-fr/nidoparty](https://github.com/nidobyte-fr/nidoparty). Rien à faire pour l'add-on.
- **Documentation** : elle commence par l'installation, la mise à jour et la sauvegarde.

## 0.6.17

- **Liste des invités sur téléphone** : un vrai tableau, avec les mêmes colonnes triables que sur ordinateur. Groupe, sondage, régime et
  dernier envoi passent sous le nom. L'en-tête reste visible pendant le défilement.
- **Boutons d'envoi et de copie** : toujours affichés en face de chaque foyer. S'il manque l'adresse publique, ils mènent au réglage.
- **Adresse publique** : tapez le nom du site, `fete.exemple.fr`, et l'application ajoute `https://`. De même pour les autres champs d'adresse.
- **Export et import** : le fichier reprend aussi, au choix, les réglages de l'application, dont l'adresse publique. Les mots de passe et
  les clés n'y sont jamais ; l'import dit lesquels saisir de nouveau, et ne remplace pas un réglage déjà rempli sans votre accord.
- **Sur téléphone** : le clavier ne s'ouvre plus tout seul en ouvrant une fiche.

## 0.6.16

- **Pages des invités** : icône dans l'onglet du navigateur et sur l'écran d'accueil du téléphone, et barre du haut du téléphone à la
  couleur de la fête.

## 0.6.15

- **Pages des invités** : les crédits de l'application sont rappelés en bas de page, sans numéro de version.
- **Pages des invités** : le choix de la langue est tout en haut, par-dessus l'image, avec un bouton jour/nuit retenu sur l'appareil.

## 0.6.14

- **L'identifiant technique devient `nidoparty`** : dossier, image et conteneur. Pour Home Assistant, c'est un nouvel add-on, vide au
  départ. La marche à suivre pour y reprendre vos fêtes est dans la documentation, partie « Venir de l'ancien add-on ».
- **Docker** : les variables `NIDOFETE_...` deviennent `NIDOPARTY_...`, à corriger dans votre fichier `.env`. La base est reprise
  toute seule si le dossier `data` reste le même.

## 0.6.13

- **Fête affichée** : son nom et son image restent visibles dans tous les onglets. Avec plusieurs fêtes, le nom est la liste qui permet
  d'en changer.
- **Résumé et Invités** : sur un écran large, le premier encadré montre l'image de l'invitation en miniature.
- **Couleur de repère** : tirée de l'image de la fête, elle souligne l'onglet ouvert et le premier encadré.
- **Version de développement** : « (dev) » dans le nom de l'add-on et repère « DEV » dans la page.

## 0.6.12

- **Dépenses partagées** : pour une dépense à payer, vous choisissez quand demander leur part aux autres : plus tard, tout de suite parce
  que quelqu'un avance l'argent, ou tout de suite pour réunir l'argent avant de payer. Une fois la dépense payée, les parts déjà versées
  ne sont pas redemandées. Une prestation annulée ne réclame plus rien.
- **Page des invités** : une part pas encore demandée s'affiche « Votre part sera de... », au lieu de « Vous n'avez rien à payer ».
- **Inscriptions par un lien commun** : une case rend le téléphone ou l'adresse mail obligatoire.
- **Page des invités** : les champs obligatoires sont signalés, et « Invitation pour... » se lit mieux.

## 0.6.11

- **Téléphone** : les onglets sont fixés en bas de l'écran, avec une icône et leur nom. Changer d'onglet ramène en haut de la page.
- **Invités** : l'en-tête du tableau reste visible pendant le défilement.

## 0.6.10

- **Inscriptions par un lien commun** : le choix (personne, après accord, librement) est aussi dans Réglages > Cette fête. Le lien,
  le QR code et le partage ne s'affichent que si les inscriptions sont ouvertes.
- **Inscriptions en attente** : en haut de la liste des invités, avec Valider et Refuser, sans compter dans les totaux. La page de
  l'invité affiche « Inscription en attente », puis « Inscription confirmée ».
- **Où dormir** : une case à part montre les recherches autour de la ville dès la page d'inscription. L'adresse de la fête et vos
  adresses conseillées n'y figurent pas.
- **Contact** : la liste des invités signale les foyers qui ont un téléphone ou une adresse mail, et ceux qui n'ont ni l'un ni
  l'autre : le bouton d'envoi y est grisé, et toucher « Aucun » permet d'en ajouter un. Un tri les met en haut.
- **Sondages** : la liste des invités indique « À voter » ou « A voté » tant qu'un sondage est ouvert. « Demander son avis » passe
  dans l'onglet Sondages, foyer par foyer.
- **Personnes** : la liste des invités compte les adultes puis les enfants, avec des icônes. « ~ » signale une estimation.

## 0.6.9

- **Où dormir** : une case dans Réglages > Cette fête ajoute à la page des invités vos adresses conseillées et des recherches
  d'hôtels, locations, gîtes, chambres d'hôtes et campings, avec la ville, les dates et le nombre de personnes. Rien n'est
  envoyé à ces sites avant que l'invité ouvre un lien, et l'adresse de la fête n'y figure jamais.
- **PayPal** : un champ à côté de Wero, pour vous et pour vos invités. Le bouton de paiement s'ouvre avec le montant dû. Un lien
  PayPal.Me déjà saisi est repris.
- **Messages aux invités** : un réglage par type d'envoi (lien après une inscription, invitations, rappels, sondages). Une fête
  où tous les envois étaient coupés le reste.
- **Partage des frais** : réglages plus clairs, et « Qui êtes-vous dans la liste ? » prérempli quand un seul foyer est dans le
  groupe « Hôte ».
- **Correction** : enregistrer vos moyens de paiement sur le mauvais foyer ne remplace plus ceux de ce foyer.

## 0.6.8

- **Correction** : la fiche d'une prestation s'enregistre de nouveau, et **Ajouter un devis** répond.
- **Partage des frais** : option de chaque fête, dans Réglages > Cette fête. Les foyers se cochent dans chaque dépense, un par un ou
  par groupe, avec un nombre modifiable. La fenêtre des participants disparaît ; les partages déjà notés sont gardés.
- **Pour vous rembourser** : vos moyens de paiement sont dans Réglages > Cette fête. Un invité indique les siens sur sa page.
- **Dépenses** : un tableau dit ce que chacun a payé, sa part et sa part à venir.
- **Moins de vide** dans tous les onglets, avec deux colonnes sur grand écran.
- **À propos** : bouton (i) avec version, auteur, licence et bibliothèques. La licence est rappelée en bas de page.
- Une adresse refusée dans les réglages dit pourquoi et quoi corriger.

## 0.6.7

- **NidoFête devient NidoParty.** Rien à réinstaller : la mise à jour garde les fêtes, les réglages et les liens déjà envoyés.
  L'identifiant technique reste `nidofete` pour l'instant.
- **Dépenses et prestations réunies** : une dépense est à payer ou payée, peut être le paiement d'une prestation et être
  partagée ou non. Chaque prestation montre ce qu'il reste à payer. Les paiements déjà notés sont repris.
- **Page de l'invité** : ce qu'il doit, à qui et comment payer, puis sa part dans chaque dépense partagée. Il signale son
  paiement avec **J'ai payé**, à confirmer dans Dépenses. Si le partage est montré, il voit désormais le nom, le montant et
  le payeur des dépenses qu'il partage.
- **Se rembourser** : contact Wero ou lien de paiement, saisi par l'organisateur ou par l'invité qui a avancé l'argent.
- **Image de la fête** : le titre est posé dessus, et **Cadrer l'image** permet de la faire glisser et de l'agrandir.
- **Exporter ou importer des fêtes**, toutes ou au choix, dans Réglages > Application.
- La **signature** de la fête remplace « l'organisateur » sur les pages des invités.

## 0.6.6

- **Résumé** : une liste **À faire** dont chaque ligne mène au bon onglet, les dernières réponses, les groupes, les
  régimes, le reste à payer et les prestations. Sur téléphone, les sections se déplient.
- **Sondages par groupe** : **Pour qui ?** limite un sondage à certains groupes. Les autres invités ne le voient pas.
- **Dépenses** est le nouveau nom de l'onglet Partage. Un groupe entier s'ajoute en une fois, et un invité qui ne
  figure dans aucune dépense ne voit rien.
- **Dates** : date de fin, heure de début et heure de fin, toutes facultatives.
- **Réglages** en deux parties, **Cette fête** et **Application**. La date limite de réponse, la langue des invités et
  la suppression de la fête sont maintenant dans Cette fête. Une case y coupe tous les envois de NidoFête aux invités.
- **Liste des invités** : une ligne de totaux. Le groupe « Hôte » est proposé dans la fiche d'un foyer.

## 0.6.5

- **Liste des invités** : un tableau à trier par colonne, avec le statut, le nombre de personnes dont enfants et un
  signal pour les régimes. Sur téléphone, une liste condensée avec **Trier par**. Chaque foyer a un bouton pour
  envoyer ou renvoyer son lien, et un pour le copier.
- **Mail depuis une fiche** : il part directement de NidoFête si l'envoi de mails est vérifié. Avant, le bouton ne
  faisait rien sur un appareil sans appli de mail.
- **Envoi** : une seule fenêtre, qui dit ce que fait chaque moyen (WhatsApp, SMS, mail).
- **Inscriptions** : la case **Valider moi-même chaque inscription**, cochée au départ, peut être décochée.
- **Page des invités** : l'en-tête réduit reste en haut au défilement, et le message d'attente est plus clair.

## 0.6.4

- **À savoir avant la mise à jour** : si vous aviez déjà réglé l'envoi automatique de mails ou de SMS, refaites un
  essai dans **Réglages**. Il ne sert plus tant qu'un essai n'a pas réussi.
- **Après l'inscription**, la personne voit l'adresse et le QR code de sa page. Son lien lui est aussi envoyé tout
  seul, par mail ou par SMS selon ce qu'elle a donné, si cet envoi est vérifié.
- **Réglages des envois** : des étapes, un bouton **Enregistrer et essayer** et un état visible (non réglé, à tester,
  vérifié, en panne). Une panne est aussi signalée dans Invités.
- **Nombre d'adultes et d'enfants** : des listes déroulantes sur la page des invités.

## 0.6.3

- **Image de la fête** : une photo ou une illustration en bandeau, en haut de la page des invités et de la page
  d'inscription. Elle se choisit dans l'onglet Invitation. Une photo de téléphone est redressée et allégée, et le
  lieu de la prise de vue est effacé.
- Une **illustration** est proposée si vous n'avez pas d'image.

## 0.6.2

- **Lien d'inscription et QR code** : une carte en haut des onglets Invités et Invitation crée le lien, puis le
  montre avec son QR code et les boutons pour le partager ou le copier.
- **Onglets au doigt** : sur un téléphone, glissez vers la gauche ou la droite pour changer d'onglet. Des
  changements non enregistrés sont signalés au lieu d'être perdus.

## 0.6.1

- **Carte** : la page des invités ajoute un lien vers Google Maps sous l'adresse. Il reste masqué, comme le
  lieu, tant qu'une inscription n'est pas validée.
- **Mot ou question aux invités** : choisissez le titre du champ libre, par exemple « Une chanson pour la
  soirée ? ». Vide, il devient « Un mot pour », suivi de votre signature.
- **Régimes et allergies** à cocher d'un toucher, avec une ligne libre pour préciser. Ce bloc est replié tant que
  l'invité n'a rien indiqué.
- **QR codes** : celui du lien d'inscription, à imprimer ou à montrer, et celui de la page de chaque invité,
  pour l'ouvrir sur un autre appareil.
- L'onglet **Invitation** signale le lieu ou la description qui manquent. « Message aux invités » s'appelle
  maintenant « Description de la fête ».

## 0.6.0

- **Boutons en face de chaque foyer** : WhatsApp, SMS et Mail ouvrent votre appli avec le message prêt et le
  lien personnel. Le message suit la situation : invitation, relance ou avis sur un sondage.
- Sur un ordinateur, le bouton **SMS** est grisé : il ne marche que depuis un téléphone.
- Bouton **Mail** aussi dans la fiche du foyer. Aucun réglage n'est nécessaire.
- **Envoi automatique** de mails et de SMS : facultatif et replié dans les réglages. Les cases à cocher et les
  boutons d'envoi groupé n'apparaissent dans **Invités** que si l'un des deux est réglé.

## 0.5.0

- **Lien d'inscription** : un même lien pour toute la fête, à partager dans un groupe WhatsApp, un SMS groupé,
  un mail ou ailleurs. Chaque personne s'y inscrit, puis reçoit son lien personnel pour modifier sa réponse.
- **Validation** : une inscription ne compte qu'après votre accord. Elle devient un nouveau foyer, ou complète
  un foyer déjà dans votre liste.
- Le lieu reste masqué jusqu'à la validation, sauf si vous choisissez de le montrer.
- Fermé par défaut : ouvrez-le dans **Invités > Lien d'inscription**. Les liens personnels ne changent pas.

## 0.4.1

- **Alertes Free Mobile** : un espace, la suite de l'adresse (`&msg=...`) ou l'adresse entière collés avec la
  clé sont ignorés, même pour une clé déjà enregistrée. La clé est visible pendant la saisie, et le champ
  demande aux gestionnaires de mots de passe de ne pas le remplir.
- Une clé ou un mot de passe enregistré s'affiche avec des points au lieu d'un champ vide.

## 0.4.0

- **Anglais** : toute la page de l'organisateur existe en français et en anglais, messages d'erreur compris.
  La langue de l'appareil est prise par défaut, le bouton FR/EN en haut de la page la change.
- **Page des invités** dans la langue de leur appareil, avec un lien pour changer.
- **Langue des invités** au choix pour chaque fête, dans l'onglet Invitation : elle sert aux mails, aux SMS
  et aux messages WhatsApp. Les fêtes existantes restent en français.
- Import et export CSV avec des en-têtes en français ou en anglais.
- **Installable comme une appli** sur téléphone et ordinateur, par l'accès direct en HTTPS avec
  `admin_password`. Rien ne change dans Home Assistant.
- Explication des SMS automatiques réécrite : ils sont facultatifs, les boutons WhatsApp et SMS suffisent.
- Le lien vers GitHub passe en haut de la page, à côté des boutons de langue et jour/nuit.

## 0.3.0

- **À changer en Docker seul** : le `docker-compose.yml` fourni place la page de l'organisateur sur le port 8103
  au lieu de 8099. Gardez votre fichier actuel pour conserver l'ancien port.
- **WhatsApp et SMS** : deux boutons par foyer ouvrent l'appli du téléphone avec le message prêt. Texte
  modifiable à chaque envoi, ou personnalisé pour toute la fête.
- **SMS automatiques**, facultatifs, par un téléphone Android avec l'appli libre SMS Gateway : limites par
  heure, par jour et par mois, heures d'envoi, arrêt après trois échecs de suite.
- **Alertes Free Mobile**, facultatives : un SMS à l'organisateur quand un invité répond.
- **Accès direct** facultatif à la page de l'organisateur dans Home Assistant, avec un mot de passe
  (`admin_password`). Port fermé par défaut.

## 0.2.1

- Numéro de version à côté du nom, bouton jour/nuit et lien vers GitHub, comme dans les autres add-ons.
- La page des invités passe en mode nuit quand leur appareil y est.

## 0.2.0

- **Sondages** pour choisir une date, un lieu ou autre chose. Les invités votent depuis leur lien
  personnel ; le choix retenu devient la date ou le lieu de la fête. Mail pour demander leur avis.
- **Prestations** : liste à choisir (traiteur, barnum, sono, lumières...), devis à comparer et à retenir.
- **Partage des frais** : dépenses avancées, parts, qui doit combien à qui, remboursements.

## 0.1.0

- Première version : invités par foyer avec import et export CSV, page d'invitation à lien personnel sans
  compte, réponses (présents, enfants, régimes, message), mails d'invitation et de rappel, budget,
  prestataires et acomptes, plusieurs fêtes.
