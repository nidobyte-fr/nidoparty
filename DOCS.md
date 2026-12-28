# NidoFête

## Démarrer

1. Ouvrez **NidoFête** dans le panneau latéral et créez votre fête.
2. Dans **Invitation**, complétez la date, le lieu et le message, puis **Voir la page des invités**.
3. Dans **Invités**, ajoutez les foyers un par un, ou importez un fichier CSV.
4. Dans **Réglages**, renseignez l'adresse publique et l'envoi de mails (voir plus bas).
5. Envoyez-vous un mail d'essai, puis essayez avec un foyer à votre propre adresse avant d'inviter tout le monde.

## Rendre les invitations accessibles

Vos invités ouvrent leur page depuis Internet. L'add-on écoute sur deux ports :

| Port | Contenu | À exposer |
|---|---|---|
| 8098 | pages des invités, uniquement par lien personnel | oui, en HTTPS |
| 8099 | organisateur : liste complète, budget, réglages | **jamais** |

Avec l'add-on, le port 8099 n'est pas publié : la page de l'organisateur passe par Home Assistant.

Dans votre proxy inverse (Nginx Proxy Manager, Synology, Caddy...), créez un nom, par exemple
`fete.exemple.fr`, avec un certificat, dirigé vers `http://adresse-de-home-assistant:8098`. Indiquez
ensuite `https://fete.exemple.fr` dans **Réglages > Adresse publique**. Si les journaux d'accès du
proxy sont conservés, ils contiennent les liens personnels : protégez-les ou désactivez-les pour ce nom.

## Liens personnels

Chaque foyer a son lien, impossible à deviner. Qui a le lien peut voir et modifier la réponse de ce
foyer, mais rien des autres. Un lien transféré par erreur se remplace dans la fiche du foyer : l'ancien
cesse de marcher tout de suite.

Sans adresse mail, copiez le lien ou le message tout prêt depuis la fiche et envoyez-le par SMS ou
messagerie.

## Mails

Les mails partent de votre propre messagerie, un toutes les quelques secondes. Votre fournisseur peut
limiter le nombre d'envois par jour : vérifiez avant une longue liste.

- **Envoyer l'invitation** : aux foyers cochés, sinon aux foyers « Sûr » pas encore invités par mail.
- **Relancer** : aux foyers cochés ou invités par mail, seulement s'ils n'ont pas répondu et n'ont rien
  reçu depuis trois jours.

Rien ne part sans confirmation, et aucun rappel n'est automatique. Un envoi coupé en route n'est pas
refait tout seul, pour ne pas écrire deux fois à la même personne.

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

Un nom déjà dans la liste n'est pas repris.

## Nombre d'invités et budget

Un foyer compte pour sa réponse s'il en a donné une, sinon pour l'estimation. Les « non » ne comptent
pas. Un poste au **prix par personne** suit ce nombre. **Prévu** additionne tous les postes sauf les
annulés ; **Réservé** seulement ceux à l'état Réservé ; **Payé** les paiements qui ont une date.

## Données personnelles

Tout reste dans la base de l'add-on et dans ses sauvegardes, qui contiennent aussi le mot de passe de
messagerie : protégez-les. Aucune ressource extérieure n'est chargée par les pages. Après la fête,
**Invitation > Supprimer cette fête** efface les invités, les réponses et le budget.

## Docker sans Home Assistant

Voir `docker-compose.yml` : définissez `NIDOFETE_PASSWORD`. L'heure de la fête suit la variable `TZ`.
