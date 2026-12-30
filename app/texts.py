"""Textes vus par les invités : le français du code sert de clé, l'anglais est ici."""

from __future__ import annotations

LANGS = ("fr", "en")
EN = {
    # Page d'invitation
    "Invitation pour {name}": "Invitation for {name}", "Quand": "When", "Où": "Where", "Ajouter à mon agenda": "Add to my calendar",
    "Une question ? {contact}": "Any questions? {contact}", "Serez-vous là ?": "Will you be there?", "Votre réponse": "Your reply",
    "Oui, avec plaisir": "Yes, with pleasure", "Peut-être": "Maybe", "Non, pas cette fois": "No, not this time",
    "Les réponses sont closes": "Replies are closed", "Pour un changement, contactez {name}.": "For any change, contact {name}.", "l'organisateur": "the organiser",
    "Votre réponse :": "Your reply:",
    "La date n'est pas encore fixée. Donnez votre avis dans le sondage, vous répondrez ensuite.": "The date is not set yet. Vote in the poll first, you will reply later.",
    "Merci, votre réponse est enregistrée. Vous pouvez la modifier ici à tout moment.": "Thank you, your reply is saved. You can change it here at any time.",
    "Merci de répondre avant le {day}.": "Please reply by {day}.", "Adultes": "Adults", "Enfants": "Children",
    "Je mange": "I eat", "Sans": "Without", "Porc": "Pork", "Gluten": "Gluten", "Lactose": "Lactose", "Arachide": "Peanuts", "Fruits à coque": "Nuts", "Fruits de mer": "Seafood",
    "Régimes et allergies": "Diets and allergies", "Autre allergie ou précision": "Other allergy or detail", "par exemple pour qui": "for example who it is for",
    "Végétarien": "Vegetarian", "Végan": "Vegan", "Sans porc": "No pork", "Halal": "Halal", "Casher": "Kosher", "Sans gluten": "Gluten-free", "Sans lactose": "Lactose-free", "Sans fruits à coque": "No tree nuts", "Sans arachide": "No peanuts", "Sans fruits de mer": "No seafood",
    "Voir sur la carte": "See on the map", "Un mot pour {name}": "A word for {name}",
    "Ouvrir cette page sur un autre appareil": "Open this page on another device",
    "Photographiez ce code avec l'autre appareil. Il contient votre lien personnel : ne le partagez pas.": "Scan this code with the other device. It contains your personal link: do not share it.",
    "QR code de votre lien personnel": "QR code of your personal link",
    "facultatif": "optional", "obligatoire": "required",
    "Envoyer ma réponse": "Send my reply", "Modifier ma réponse": "Change my reply",
    "Ce lien est personnel : ne le transférez pas. Vos réponses servent uniquement à organiser cette fête.": "This link is personal: do not forward it. Your replies are only used to organise this party.",
    # Où dormir
    "Où dormir": "Where to stay", "Conseillé par {name}": "Recommended by {name}", "Chercher près de {town}": "Search near {town}",
    "sur {site}": "on {site}", "Hôtels": "Hotels", "Maisons et appartements": "Houses and flats", "Gîtes": "Holiday cottages", "Chambres d'hôtes": "Bed and breakfasts", "Campings": "Campsites",
    "Ces liens ouvrent d'autres sites. Vérifiez les dates et le nombre de personnes avant de réserver.": "These links open other websites. Check the dates and the number of people before you book.",
    # Inscription par le lien commun
    "Vous êtes invités": "You are invited", "Inscrivez-vous": "Sign up", "M'inscrire": "Sign me up",
    "Votre nom ou celui de votre foyer": "Your name or your household's name", "Téléphone ou adresse mail": "Phone or email address",
    "facultatif, pour rester en contact avec {name}": "optional, to stay in touch with {name}", "pour rester en contact avec {name}": "to stay in touch with {name}",
    "Une seule inscription par foyer suffit. Vos réponses servent uniquement à organiser cette fête.": "One sign-up per household is enough. Your replies are only used to organise this party.",
    "La date n'est pas encore fixée. Inscrivez-vous, puis donnez votre avis dans le sondage.": "The date is not set yet. Sign up, then vote in the poll.",
    "Déjà inscrit sur cet appareil": "Already signed up on this device", "Voir ou modifier ma réponse": "See or change my reply",
    "Pour inscrire quelqu'un d'autre, remplissez le formulaire ci-dessous.": "To sign up someone else, fill in the form below.",
    "Communiqué quand votre inscription sera confirmée": "Shared once your sign-up is confirmed", "Communiqué après votre inscription": "Shared after you sign up",
    "Gardez votre lien personnel": "Keep your personal link", "mail": "email",
    "Il sert à voir ou modifier votre réponse. Ne le partagez pas. Pour le copier, appuyez longtemps dessus.": "Use it to see or change your reply. Do not share it. To copy it, press and hold it.",
    "Ce lien vous a été envoyé par {by}, à {to}.": "This link was sent to you by {by}, at {to}.",
    "Ce lien va aussi vous être envoyé par {by}, à {to}.": "This link will also be sent to you by {by}, at {to}.",
    "Inscription reçue : {title}. Votre lien personnel, à garder : {link}": "Sign-up received: {title}. Your personal link, to keep: {link}",
    "Photographiez ce code avec un autre appareil pour y ouvrir votre page.": "Scan this code with another device to open your page there.",
    "Votre inscription : {title}": "Your sign-up: {title}", "Bonjour,": "Hello,", "Voir ma réponse": "See my reply", "Votre inscription est bien reçue.": "Your sign-up has been received.",
    "Voici votre lien personnel, pour voir ou modifier votre réponse :": "Here is your personal link, to see or change your reply:",
    "Si vous ne vous êtes pas inscrit, ignorez ce message.": "If you did not sign up, ignore this message.",
    "C'est noté, merci !": "All noted, thank you!", "Votre inscription est enregistrée.": "Your sign-up is saved.",
    "Inscription en attente": "Sign-up pending", "Merci, c'est bien noté. Il reste à {name} à confirmer votre inscription : revenez sur cette page pour voir la suite.": "Thank you, all noted. Your sign-up still has to be confirmed by {name}: come back to this page to see what happens next.",
    "Inscription confirmée": "Sign-up confirmed", "Votre inscription est confirmée par {name}.": "Your sign-up is confirmed by {name}.",
    "Gardez l'adresse de cette page : c'est votre lien personnel, pour voir ou modifier votre réponse.": "Keep the address of this page: it is your personal link, to see or change your reply.",
    "Indiquez votre nom.": "Enter your name.", "Indiquez un numéro de téléphone ou une adresse mail valide.": "Enter a valid phone number or email address.",
    "Vous êtes invités : {party}. Inscrivez-vous{until} ici : {link}": "You are invited: {party}. Sign up{until} here: {link}",
    "Déjà {n} personnes ont dit oui pour {party}. Pas encore inscrit ? C'est ici{until} : {link}": "{n} people have already said yes to {party}. Not signed up yet? Do it here{until}: {link}",
    # Sondages
    "voix": "votes", "1 voix": "1 vote", "Aucun ne me convient": "None of these suit me", "Un seul choix": "One choice only",
    "Cochez tout ce qui vous convient": "Tick everything that suits you", "Voter": "Vote", "Modifier mon vote": "Change my vote",
    "Merci, votre vote est enregistré. Vous pouvez le modifier ici.": "Thank you, your vote is saved. You can change it here.",
    "Vote non enregistré : cochez au moins un choix, ou seulement « Aucun ne me convient ».": "Vote not saved: tick at least one choice, or only \"None of these suit me\".",
    # Partage des frais
    "Partage des frais": "Shared expenses", "{name} vous doit {amount}.": "{name} owes you {amount}.",
    "Certaines dépenses de la fête sont partagées. Voici celles qui vous concernent et ce qu'il vous reste à faire.": "Some of the party's expenses are shared. Here are the ones that concern you and what is left for you to do.",
    "À payer à {name}": "To pay to {name}", "J'ai payé": "I have paid", "Payer avec le lien de {name}": "Pay with {name}'s link",
    "Avec Wero : ouvrez l'application de votre banque ou Wero, choisissez d'envoyer de l'argent, puis indiquez ce contact.": "With Wero: open your bank's app or Wero, choose to send money, then enter this contact.",
    "Voyez avec {name} comment payer : espèces, virement, Wero.": "Ask {name} how to pay: cash, bank transfer, Wero.",
    "À toucher une fois l'argent envoyé : ce bouton prévient, il ne paie pas.": "Tap once the money is sent: this button only lets people know, it does not pay.",
    "Vous n'avez rien à payer pour le moment.": "You have nothing to pay for now.",
    "Comment vous rembourser": "How to pay you back", "C'est enregistré.": "Saved.", "Enregistrer": "Save",
    "Non enregistré. Pour PayPal, donnez votre nom PayPal.Me, pas une adresse mail. Un autre lien doit commencer par https://.": "Not saved. For PayPal, give your PayPal.Me name, not an email address. Any other link must start with https://.",
    "Visible seulement par {name} et par les personnes qui vous doivent de l'argent.": "Only visible to {name} and to the people who owe you money.",
    "Votre téléphone ou mail Wero": "Your Wero phone or email", "Votre nom ou lien PayPal.Me": "Your PayPal.Me name or link", "Un autre lien de paiement": "Another payment link", "Payer avec PayPal": "Pay with PayPal",
    "Votre part dans chaque dépense": "Your share of each expense", "Vos comptes": "Your account",
    "{amount} en tout, pas encore payé.": "{amount} in total, not paid yet.", "Entièrement à votre charge.": "Entirely yours to cover.",
    "{amount} en tout, avancé par {name}.": "{amount} in total, advanced by {name}.", "{amount} en tout, avancé par vous.": "{amount} in total, advanced by you.",
    "{amount} en tout, pas encore payé : {name} collecte les parts pour payer.": "{amount} in total, not paid yet: {name} is collecting the shares to pay for it.",
    "{amount} en tout, pas encore payé : vous collectez les parts pour payer.": "{amount} in total, not paid yet: you are collecting the shares to pay for it.",
    "À prévoir": "To plan for", "À prévoir, pas encore à payer": "To plan for, not due yet",
    "C'est votre part de ce qui n'est pas encore payé. N'envoyez rien pour l'instant : quand il faudra verser votre part, vous verrez ici à qui et comment.": "This is your share of what is not paid yet. Do not send anything for now: when it is time to send your share, you will see here to whom and how.",
    "{amount} en tout, payé par {name}.": "{amount} in total, paid by {name}.", "{amount} en tout, payé par vous.": "{amount} in total, paid by you.",
    "Vous comptez pour {mine} sur {all}.": "You count for {mine} out of {all}.",
    "Votre part déjà demandée": "Your share already requested", "Ce que vous avez payé ou allez payer": "What you paid or are about to pay",
    "Versé à {name}": "Sent to {name}", "Versé par {name}": "Sent by {name}", "annoncé, à vérifier": "reported, to be checked",
    # Erreurs
    "Choisissez une réponse : oui, peut-être ou non.": "Choose a reply: yes, maybe or no.",
    "Indiquez le nombre d'adultes et d'enfants, entre 0 et 50.": "Enter the number of adults and children, between 0 and 50.",
    "Indiquez au moins une personne, ou répondez non.": "Enter at least one person, or reply no.",
    "Page introuvable": "Page not found",
    "Ce lien d'invitation n'existe pas ou n'est plus valable. Vérifiez qu'il est complet, ou demandez-en un nouveau à la personne qui vous invite.": "This invitation link does not exist or is no longer valid. Check that it is complete, or ask the person inviting you for a new one.",
    "Un instant": "Just a moment", "Trop de modifications en peu de temps. Réessayez dans une heure.": "Too many changes in a short time. Try again in an hour.",
    "Demande refusée": "Request refused", "Cette demande n'a pas pu être traitée.": "This request could not be processed.",
    # Mails et messages courts
    "Invitation : {title}": "Invitation: {title}", "Rappel : {title}": "Reminder: {title}", "Votre avis : {title}": "Your opinion: {title}",
    "Bonjour {name},": "Hello {name},", "Vous avez une invitation !": "You are invited!",
    "Nous n'avons pas encore votre réponse, et elle nous aide à tout préparer.": "We have not had your reply yet, and it helps us get everything ready.",
    "Nous préparons la fête et nous aimerions votre avis :": "We are planning the party and would like your opinion:",
    " avant le {day}": " by {day}", "Merci de nous dire{until} si vous serez là :": "Please let us know{until} if you will be there:",
    "Quelques secondes suffisent pour voter :": "Voting only takes a few seconds:", "Donner mon avis": "Vote", "Voir l'invitation et répondre": "See the invitation and reply",
    "Ce lien est personnel, merci de ne pas le transférer.": "This link is personal, please do not forward it.",
    "voici votre invitation : {party}. Dites-nous{until} si vous serez là : {link}": "here is your invitation: {party}. Let us know{until} if you will be there: {link}",
    "nous n'avons pas encore votre réponse pour {party}. Merci de nous dire{until} si vous serez là : {link}": "we have not had your reply yet for {party}. Please let us know{until} if you will be there: {link}",
    "nous préparons {title} et nous aimerions votre avis. Votez ici : {link}": "we are planning {title} and would like your opinion. Vote here: {link}",
    # Dates
    "de {start} à {stop}": "from {start} to {stop}", "à partir de {start}": "from {start}", "jusqu'à {stop}": "until {stop}",
    "du {start} au {stop}": "from {start} to {stop}", " à {time}": " at {time}",
}


def tr(lang, text, **values):
    text = EN[text] if lang == "en" else text
    return text.format(**values) if values else text


def preferred(header, default):
    """Première langue connue de l'en-tête Accept-Language, dans l'ordre voulu par le navigateur."""
    ranked = []
    for n, part in enumerate(header[:200].split(",")):
        name, _, weight = part.strip().partition(";q=")
        try:
            ranked.append((-float(weight or 1), n, name[:2].lower()))
        except ValueError:
            continue
    return next((name for _, _, name in sorted(ranked) if name in LANGS), default)
