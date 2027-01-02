# NidoParty

Organise une fête à la maison : qui est invité, qui vient, combien ça coûte. **Bêta.**

*Self-hosted party planner: households, personal RSVP links, polls, invitation e-mails, WhatsApp and SMS messages, vendors, budget and shared expenses. French and English interface.*

Présentation et captures : [nidobyte.fr](https://nidobyte.fr/projets/nidoparty.html).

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

## Essayer en ligne

[nidoparty.nidobyte.fr](https://nidoparty.nidobyte.fr) ouvre NidoParty dans votre navigateur, sans compte ni installation. Vos fêtes
restent sur votre appareil. Les réponses en ligne des invités et les envois demandent une installation chez vous : [détails](DOCS.md#version-en-ligne).

## Installer

À héberger chez soi, de trois façons, avec les mêmes fonctions et les mêmes données :

| | |
|---|---|
| **Add-on Home Assistant** | dépôt [hassio-addons](https://github.com/nidobyte-fr/hassio-addons) |
| **Docker** | `docker compose up -d`, image `ghcr.io/nidobyte-fr/nidoparty` (`amd64`, `aarch64`) |
| **Votre serveur** | `python start.py`, avec Python 3.12 ou plus récent |

Le détail, les réglages et la mise à jour sont dans [DOCS.md](DOCS.md).

Licence [MIT](LICENSE), © Nidobyte. Bibliothèques : [FastAPI](https://github.com/fastapi/fastapi) et
[Pydantic](https://github.com/pydantic/pydantic) (MIT), [Starlette](https://github.com/Kludex/starlette),
[Uvicorn](https://github.com/Kludex/uvicorn) et [Segno](https://github.com/heuer/segno) (BSD-3-Clause).
