## Transcr8 (Captiv8)

Pilote Transcr8 depuis un Stream Deck.

**Réglage**

1. Dans Transcr8 : menu **Télécommande → Stream Deck / Companion…**, cochez « Activer ».
2. Ici : hôte `127.0.0.1` si Companion tourne sur le même Mac, sinon l'adresse IP du Mac
   (cochez alors « Autoriser un autre ordinateur » dans Transcr8 et copiez le jeton).
3. Port : `8765` par défaut.

**Boutons prêts à l'emploi** : onglet *Presets → Transcr8*.

- **ENREGISTRER** démarre tout de suite (session datée, renommable ensuite).
- **ARRÊTER** demande un 2ᵉ appui dans les 3 secondes (le bouton devient orange « CONFIRMER ? »).
- **QUESTIONS** bascule le début et la fin de la période de questions (jaune quand active).
- **PAUSE**, **CONFÉRENCIER SUIVANT**, **NOTE** (texte libre), **ALARME** (coupe le bip de perte de signal).

**Variables** : `$(transcr8:elapsed)`, `$(transcr8:speaker)`, `$(transcr8:session)`,
`$(transcr8:state)`, `$(transcr8:level)`, `$(transcr8:last_message)`…
