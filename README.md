# NidoParty (add-on Home Assistant)

Organise une fête à la maison : qui est invité, qui vient, combien ça coûte.

*Self-hosted party planner: households, personal RSVP links, polls, invitation e-mails, WhatsApp and SMS messages, vendors, budget and shared expenses. French and English interface.*

- **Invités** par foyer, avec import et export CSV
- **Invitation** en ligne avec un lien personnel par foyer, sans compte à créer
- **Lien d'inscription** commun à partager dans un groupe : chacun s'inscrit, vous validez
- **Réponses** : adultes, enfants, régimes et allergies, message, modifiables par l'invité
- **WhatsApp, SMS et mail** : en face de chaque foyer, un bouton ouvre votre appli avec le message prêt
- **Envois automatiques**, facultatifs : mails par votre propre messagerie, SMS par un téléphone
  Android avec [SMS Gateway](https://github.com/capcom6/android-sms-gateway), dans des limites réglables
- **Français et anglais**, pour l'organisateur comme pour les invités
- **Alerte par SMS** à chaque réponse, pour les abonnés Free Mobile
- **Sondages** pour choisir une date, un lieu ou autre chose
- **Prestations et budget** : devis à comparer, prix par personne, acomptes et échéances
- **Où dormir**, facultatif : vos adresses conseillées et des recherches d'hôtels, locations, gîtes et campings près de la fête
- **Partage des frais** facultatif entre plusieurs foyers, avec les remboursements à faire

La page de l'organisateur et celles des invités sont servies par deux serveurs
séparés : seul le second est à exposer sur Internet.

Architectures : `amd64`, `aarch64`. Fonctionne aussi en Docker sans Home
Assistant. Voir [DOCS.md](DOCS.md).

## Licence

[MIT](../LICENSE), © Nidobyte. Bibliothèques : [FastAPI](https://github.com/fastapi/fastapi) et
[Pydantic](https://github.com/pydantic/pydantic) (MIT), [Starlette](https://github.com/Kludex/starlette),
[Uvicorn](https://github.com/Kludex/uvicorn) et [Segno](https://github.com/heuer/segno) (BSD-3-Clause).
