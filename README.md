# NidoFête (add-on Home Assistant)

Organise une fête à la maison : qui est invité, qui vient, combien ça coûte.

*Self-hosted party planner: households, personal RSVP links, invitation e-mails, budget and vendors. French interface.*

- **Invités** par foyer, avec import et export CSV
- **Invitation** en ligne avec un lien personnel par foyer, sans compte à créer
- **Réponses** : adultes, enfants, régimes et allergies, message, modifiables par l'invité
- **Mails** d'invitation et de rappel, par votre propre messagerie
- **Budget** : prestataires, prix par personne, acomptes et échéances

La page de l'organisateur et celles des invités sont servies par deux serveurs
séparés : seul le second est à exposer sur Internet.

Architectures : `amd64`, `aarch64`. Fonctionne aussi en Docker sans Home
Assistant. Voir [DOCS.md](DOCS.md).
