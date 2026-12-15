# Transcr8

Transcr8 enregistre la sortie mono de la matrice et la transcrit **en direct, 100 % en local**, en français, en anglais ou dans un mélange des deux. Le script identifie qui parle, et on peut le corriger pendant la session puis l'exporter proprement.

Plateforme : **macOS 13 ou plus récent, Mac Apple Silicon (M1 à M4)**. Recommandé : M2 ou plus récent avec 16 Go de mémoire.

---

## Documents

Cliquez sur une page pour ouvrir le PDF complet.

### Brochure client : ce que fait Transcr8 et ce que vous recevez

<a href="docs/marketing/Transcr8_Brochure_client.pdf"><img src="docs/apercus/readme/brochure_fr-1.png" width="49%"></a> <a href="docs/marketing/Transcr8_Brochure_client.pdf"><img src="docs/apercus/readme/brochure_fr-2.png" width="49%"></a>

🇬🇧 English version: [Transcr8 client brochure (PDF)](docs/marketing/Transcr8_Brochure_client_EN.pdf)

### Guide rapide : faire fonctionner Transcr8 en 4 étapes

<a href="docs/utilisation/Transcr8_Guide_rapide.pdf"><img src="docs/apercus/readme/guide_fr-1.png" width="49%"></a> <a href="docs/utilisation/Transcr8_Guide_rapide.pdf"><img src="docs/apercus/readme/guide_fr-2.png" width="49%"></a>

🇬🇧 English version: [Transcr8 quick guide (PDF)](docs/utilisation/Transcr8_Quick_guide.pdf)

### Préparer votre événement (pour le client) · Fiche pour les conférenciers

<a href="docs/client/Transcr8_Guide_preparation_client.pdf"><img src="docs/apercus/readme/prep_fr-1.png" width="49%"></a> <a href="docs/Fiche_conferencier_Transcr8.pdf"><img src="docs/apercus/readme/fiche-1.png" width="49%"></a>

🇬🇧 English version: [Client preparation guide (PDF)](docs/client/Transcr8_Client_preparation_guide.pdf)

---

## Installation (la façon simple)

1. Sur GitHub, ouvrez le dépôt, cliquez sur **Code** puis **Download ZIP**, et décompressez le fichier.
2. Dans le dossier, faites **clic droit sur « Installer Transcr8.command » puis Ouvrir**. Au premier lancement, macOS demande de confirmer, puisque le fichier vient d'internet.
3. Laissez la fenêtre travailler, de 10 à 30 minutes selon la connexion. Le script :
   - vérifie le Mac (puce Apple, macOS 13 ou plus récent, espace disque, internet) ;
   - installe Python 3.11 **pour Transcr8 seulement**, sans toucher au reste du Mac ;
   - installe toutes les bibliothèques ;
   - télécharge les modèles une seule fois (environ 5 Go) ;
   - crée **Transcr8.app** dans Applications, avec l'icône Captiv8 ;
   - vérifie que tout fonctionne hors ligne : cartes de son, détection de voix, empreintes vocales, transcription ;
   - copie la fiche pour les conférenciers sur le Bureau.
4. Au premier enregistrement, macOS demande l'accès au micro : cliquez sur **Autoriser**.

**Mettre à jour** : téléchargez la nouvelle version et relancez « Installer Transcr8.command ». Les modèles ne sont pas retéléchargés, et le cerveau et les sessions sont conservés.

**Désinstaller** : « Désinstaller Transcr8.command ». Les sessions dans Documents/Transcr8 ne sont jamais supprimées. Le script demande séparément s'il faut aussi effacer le cerveau (voix, lexiques, corrections).

En cas de problème, le journal se trouve dans `~/Library/Application Support/Transcr8/installation.log`. Celui de l'application est `transcr8.log`, dans le même dossier.

## Compiler une version autonome (.dmg, pour distribuer)

Sur un Mac Apple Silicon, avec internet **seulement pour cette étape** (téléchargement des modèles, environ 5 Go) :

```bash
brew install python@3.11
```

```bash
./packaging/build_mac.sh
```

Résultat : `dist/Transcr8-0.1.0.dmg`. Il contient l'application, tous les modèles et la fiche pour les conférenciers. Une fois installée, l'application **n'utilise plus jamais internet**.

**Pour distribuer à d'autres Mac sans avertissement de sécurité**, il faut un compte Apple Developer (99 $ US par année), puis :

```bash
xcrun notarytool store-credentials transcr8
```

```bash
SIGN_ID="Developer ID Application: Captiv8 (XXXXXXXXXX)" NOTARY_PROFILE=transcr8 ./packaging/build_mac.sh
```

Sans signature, l'application fonctionne sur le Mac qui l'a compilée. Sur un autre Mac, il faut faire clic droit puis **Ouvrir** au premier lancement.

**Lancer sans compiler** (pour le développement) :

```bash
python3.11 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt
```

```bash
python packaging/download_models.py
```

```bash
python -m transcr8
```

---

## Utilisation

### Avant la session
1. **Carte de son** et **canal** : choisissez le canal où arrive la sortie de la matrice. Réglez le **gain** pour que le vu-mètre « Entrée » tourne autour de −18 dB, avec des crêtes sous −6 dB. Le voyant rouge signale une saturation.
2. **Format** : WAV 16 ou 24 bits, ou MP3 de 128 à 320 kbps, en mono ou en stéréo. Une **copie WAV brute** (`audio_brut.wav`) est toujours enregistrée en plus, comme filet de sécurité.
3. **Dossier** des sessions : chaque session y a son propre sous-dossier.
4. **Écoute** : choisissez la sortie casque, et le son brut ou traité.
5. **Cerveau** : importez les enregistrements des conférenciers (voir plus bas) et activez les lexiques utiles.

### Pendant la session
- **● ENREGISTRER** : on donne un titre, un client, la langue et les lexiques actifs. Le texte défile ensuite en direct.
- **Cliquez sur un nom** pour le renommer (nom, fonction, organisation). Tout le script se met à jour, et la voix peut être ajoutée au cerveau, avec consentement.
- **Cliquez sur une phrase** pour la corriger, changer l'intervenant, ou **apprendre une correction** (« zarelto » devient « Xarelto ») qui s'appliquera partout ensuite.
- **Fusionner** : si une même personne a été séparée en deux intervenants.
- **Marqueurs** : F1 Début période de questions, F2 Fin période de questions, F3 Pause, F4 Reprise, F5 Conférencier suivant, F6 Note libre.
- **Affichage épuré ou verbatim** : on peut basculer à tout moment.
- **Alarme de perte de signal** : bandeau rouge et bip si rien n'arrive de la matrice pendant 8 secondes. Un marqueur est aussi ajouté au script.
- Le Mac **ne se met pas en veille** pendant l'enregistrement.

### Après la session
- La **passe finale** démarre automatiquement : tout l'enregistrement brut est retranscrit avec le modèle le plus précis (Whisper large-v3). Les noms donnés pendant la session sont conservés. Les passages incertains, ou très différents du direct, sont **surlignés**.
- **Exporter** : Word, PDF, TXT, sous-titres SRT et VTT, JSON. Options : épuré ou verbatim, horodatage, marqueurs, surlignage des passages incertains (version de travail), **décalage de timecode** pour se caler sur la vidéo, logo du client.

### Récupération après un plantage
L'audio (WAV mis à jour toutes les 2 secondes) et le texte (sauvegardé à chaque phrase) sont écrits en continu. Au prochain lancement, Transcr8 propose de **récupérer la session** et de relancer la passe finale sur l'audio récupéré.

---

### Mettre à jour en un clic

Choisissez **Aide > Rechercher une mise à jour…**.

- Si une version plus récente existe sur GitHub, Transcr8 montre ce qui a changé.
- Si vous acceptez, l'application se ferme et l'installation se fait dans le Terminal, sans question. Transcr8 se rouvre ensuite.
- Les modèles déjà téléchargés sont gardés. Les sessions, les voix, les lexiques et les réglages sont conservés.
- Si le dépôt est public, aucun jeton n'est demandé. S'il est privé, collez la première fois un **jeton GitHub en lecture seule** :
  - GitHub > Settings > Developer settings > Fine-grained tokens ;
  - accès au dépôt « transcr8 » seulement ;
  - permission *Contents : Read-only*.
- Le jeton est rangé dans le trousseau du Mac.
- Après une installation faite à la main, la première vérification propose toujours la mise à jour, parce que la version installée n'est pas encore connue.

### Résumé et traduction (sur le Mac, rien n'est envoyé)

- **Fichier > Résumé de la session…** crée un résumé en Word et en texte, en français ou en anglais.
  - Il contient les points clés, les décisions et suivis, et les **questions de la salle**.
  - Les questions sont reprises mot pour mot de la transcription.
- **Fichier > Traduire la transcription (FR ↔ EN)…** traduit le document segment par segment.
  - Les intervenants et les timecodes sont gardés, avec le même branding.
  - Formats : Word, PDF, SRT, VTT et texte. Les fichiers portent « (EN) » ou « (FR) » dans leur nom.
- Ces fonctions utilisent un modèle de langue local, Qwen2.5 (licence Apache 2.0).
  - Sur un Mac de 16 Go ou plus, c'est la version 7B (environ 4 Go). Sur un Mac de 8 Go, c'est la version 1.5B, moins précise.
  - L'installateur télécharge le modèle une seule fois.
- Ces fonctions ne sont pas offertes pendant l'enregistrement, pour ne pas ralentir la transcription en direct.
- Les documents indiquent qu'ils sont générés automatiquement. **Relisez-les avant de les envoyer.**

### Style du client

Dans la fenêtre d'export, la section **Style du client** règle :

- les titres : « Dr » ou « docteur » ;
- les heures : « 14 h 30 », « 14:30 » ou « 14h30 » ;
- les guillemets ;
- les grands nombres : « 1 000 » ;
- les pourcentages : « 50 % ».

Ces choix sont retenus pour chaque client. Ils changent seulement le document exporté : la transcription n'est pas modifiée.

## Les intervenants : enregistrement vocal standardisé

Chaque conférencier lit le même texte d'environ 40 secondes. La fiche PDF bilingue se trouve dans **Aide > Fiche d'instructions pour les conférenciers**.

1. « Je m'appelle [Prénom Nom], j'épelle : [N-O-M]. Je suis [fonction] chez [organisation]. »
2. « J'accepte que ma voix soit utilisée pour m'identifier dans les transcriptions. »
3. Phrase de référence en français (identique pour tous).
4. « My name is [Prénom Nom]. » suivi de la phrase de référence en anglais.

Le fichier se nomme **`NOM_Prenom.m4a`**. Le format est libre : Dictaphone de l'iPhone, WAV, MP3, etc.

Il y a deux façons de l'ajouter :
- **Cerveau > Importer des enregistrements** : un ou plusieurs fichiers à la fois.
- **Cerveau > Enregistrer un intervenant au micro** : au soundcheck, **à travers la matrice**. C'est l'option à privilégier, car la voix passe par exactement la même chaîne audio que pendant la session.

Transcr8 fait ensuite cinq choses :
- il **contrôle la qualité** du fichier (durée, saturation, bruit, une seule voix) ;
- il **extrait** le nom, la fonction, l'organisation et l'épellation, et corrige l'orthographe du nom à partir de l'épellation ;
- il **compare** le nom entendu avec le nom du fichier ;
- il **détecte le consentement** prononcé dans l'enregistrement ;
- il affiche une **fiche à valider**. La voix et le nom entrent ensuite au cerveau, et le nom est ajouté automatiquement au lexique.

Les voix inconnues sont nommées **« Question de la salle 1, 2… »**.

**Une voix inconnue qui se présente est renommée automatiquement.** Il faut que la personne se présente au début de sa prise de parole, par exemple :
- « Bonjour, je m'appelle Marie Côté, je suis infirmière au CHUM… »
- « Oui bonjour, Marie Côté du CHUM… »
- « Hi, my name is John Smith, from Pfizer… »

« Question de la salle 2 » devient alors « Marie Côté », avec sa fonction et son organisation, partout dans le texte. Un message en bas de la fenêtre le signale, et un clic sur le nom permet de corriger.

Transcr8 reste prudent : il ne renomme jamais une voix déjà connue. Il ignore aussi les phrases comme « je suis d'accord », « comme disait Marc Tremblay » ou « Bonjour Julie Bélanger, merci… », qui s'adressent à quelqu'un d'autre. Ce comportement est réglable (`auto_name_intro` dans les réglages).

### Loi 25 : données biométriques
- Le consentement est exigé avant d'ajouter une voix. La preuve (l'enregistrement original) est conservée avec l'empreinte.
- Chaque voix a une **date de suppression automatique** (1 an par défaut).
- **Cerveau > Voix enregistrées > Supprimer définitivement** efface l'empreinte et l'enregistrement.
- Rien ne quitte l'ordinateur.
- La création d'une banque de caractéristiques biométriques doit être **déclarée à la Commission d'accès à l'information**. À valider avec un juriste.

---

## Stream Deck (Bitfocus Companion)

L'opérateur peut piloter Transcr8 depuis un Stream Deck, sans toucher au Mac.

**Installer le module (une seule fois)**
1. L'installateur dépose `Transcr8-Companion.tgz` sur le Bureau. Il se trouve aussi dans le dossier `companion/` du code.
2. Dans Companion (version 4 recommandée) : onglet **Modules**, puis **Import module package**. Choisissez `Transcr8-Companion.tgz`.
3. Onglet **Connections** : ajoutez **Captiv8 Transcr8**.
   - Si Companion tourne sur le même Mac : hôte `127.0.0.1`, port `8765`.
4. Onglet **Buttons**, puis **Presets → Transcr8** : glissez les boutons sur le Stream Deck.

**Dans Transcr8**, menu **Télécommande → Stream Deck / Companion…**
- La télécommande est active par défaut. Elle n'écoute que ce Mac.
- Si Companion tourne sur un autre ordinateur, cochez « Autoriser un autre ordinateur ». Recopiez ensuite l'adresse IP et le **jeton** affichés dans la connexion Companion.

**Les boutons**

| Bouton | Effet | Couleur |
|---|---|---|
| ● REC | Démarre tout de suite, sans fenêtre (la session est datée et se renomme ensuite). Pour arrêter : **2 appuis en 3 s**. | rouge en cours, orange « CONFIRMER ? » |
| QUESTIONS | Début ou fin de la période de questions | jaune pendant les questions |
| PAUSE | Pause ou reprise | bleu |
| CONFÉ SUIVANT | Marqueur « Conférencier suivant » | |
| NOTE | Insère une note (texte réglable, ex. « Diapo ») | |
| ALARME OFF | Coupe le bip de perte de signal | rouge si perte de signal |
| CASQUE / VERBATIM | Écoute on/off, affichage épuré ou verbatim | |
| État, Intervenant, Niveau | Affichage seulement : durée, intervenant en cours, niveau d'entrée | |

Variables utilisables sur n'importe quel bouton : `$(transcr8:elapsed)`, `$(transcr8:state)`, `$(transcr8:speaker)`, `$(transcr8:session)`, `$(transcr8:level)`, `$(transcr8:last_message)`.

**Sans le module** (module « Generic HTTP » ou autre logiciel) : faites des requêtes `GET` ou `POST` sur `http://127.0.0.1:8765/api/action/<action>`.
- Actions : `rec_start`, `rec_stop`, `rec_toggle`, `questions_toggle`, `questions_start`, `questions_end`, `pause_toggle`, `pause`, `resume`, `next_speaker`, `note?text=…`, `mute_alarm`, `monitor_toggle`, `view_toggle`.
- L'état complet est à `GET /api/status`.
- En réseau, ajoutez `?token=…`.

**Reconstruire le module** (développeurs) :

```bash
cd companion/captiv8-transcr8 && npm install && npm run package
```

---

## Sous-titres en direct (switcher, projecteur, OBS)

**Sur un 2e écran ou un switcher** : *Télécommande > Sortie sous-titres sur un 2e écran* (⌘ T).
Transcr8 détecte les écrans branchés. Sur l'écran choisi, il affiche les sous-titres en plein écran.

- **Fond** : noir (luma key), blanc (luma inversé), vert ou bleu (chroma key), ou toute autre couleur.
- **Résolution et fréquence** : les modes que propose l'écran ou le convertisseur, par exemple 1080p 59,94, 1080p 29,97 ou 720p 59,94.
- **Taille du texte, nombre de lignes, position, alignement et marge de sécurité.** Majuscules et contour noir en option.
- **Contenu** : avec le nom des intervenants, ou CC seulement.
- **Entrelacé (1080i 59,94 / 29,97)** : un Mac sort seulement en progressif. Choisissez 1920 × 1080 à 59,94 Hz. Réglez ensuite le convertisseur HDMI → SDI (Blackmagic, Decimator…) pour qu'il sorte en 1080i.
- Échap ferme la sortie. Le mode d'écran revient à la normale à la fin de la session.
- Le Stream Deck a un bouton **SOUS-TITRES**, qui est bleu quand la sortie est active.

**Dans un navigateur, OBS ou vMix** : *Télécommande > Sous-titres dans un navigateur* donne l'adresse de la page, avec ses options (fond, taille, noms).

## Préparer un événement avec le client

Tout est dans `docs/client/`. Le client reçoit **une seule page** : `Transcr8_Guide_preparation_client.pdf` (ou `Transcr8_Client_preparation_guide.pdf` en anglais). On lui demande un courriel, environ une semaine avant l'événement, avec ce qu'il a déjà :
1. la liste des intervenants (le programme suffit) ;
2. les mots difficiles (une liste, ou les présentations telles quelles) ;
3. son logo.

Tout est facultatif. **Les voix s'enregistrent sur place au test de son**, avec **Cerveau > Enregistrer un intervenant au micro** : 30 secondes par personne, à travers la console. C'est aussi ce qui donne la meilleure reconnaissance.

Pour les gros événements, on peut proposer en plus le classeur `Transcr8_Preparation.xlsx`, facultatif. On peut alors ranger ce que le client envoie dans un dossier :

```
Organisation_Evenement/
  Transcr8_Preparation.xlsx   (facultatif)
  Voix/NOM_Prenom.m4a …       (facultatif)
  Logo/logo.png
  Documents/   (programme, présentations, glossaire)
```

**Cerveau > Importer un dossier client…** charge tout en une fois :
- **Le lexique** « Client — Nom », activé automatiquement. Il contient les termes du classeur, les glossaires du dossier (fichiers nommés *lexique*, *glossaire* ou *glossary*), les noms des intervenants, leurs organisations et le nom du client.
- **Le logo**, mémorisé pour ce client. Il est proposé automatiquement à l'export.
- **Le titre, le client et le lieu**, pré-remplis dans la prochaine nouvelle session.
- **Les voix**, analysées une à une. Le classeur fait foi pour l'orthographe des noms, les fonctions et les organisations. Il reste à valider chaque fiche.

Le résumé avant l'import indique les **voix manquantes**, à enregistrer au test de son, et les refus de consentement.

Pour regénérer les PDF et le classeur :

```bash
python docs/client/make_guide.py
```

---

## Le cerveau

Il est conservé dans `~/Library/Application Support/Transcr8/cerveau/`.

| Élément | Rôle |
|---|---|
| Voix | Empreintes vocales (ECAPA-TDNN), fiche, preuve de consentement, date d'expiration |
| Lexiques | Médical, juridique, par client… Import depuis TXT, CSV, Excel ou Word. Les termes actifs orientent la reconnaissance. |
| Corrections apprises | Remplacements appliqués automatiquement à toutes les transcriptions |

Pour sauvegarder le cerveau ou le copier sur un autre Mac, copiez ce dossier.

---

## Qualité du texte

**Verbatim ou épuré**
- La transcription est toujours faite en **verbatim** : Whisper est incité à garder les « euh ».
- Le mode **épuré** en est dérivé. Il retire les hésitations, les répétitions (« le le ») et les faux départs (« on va, on va faire »), mais **ne reformule jamais**.
- Les répétitions voulues (« très très », « non non », « nous nous sommes ») sont conservées.

**Protection contre les hallucinations**
1. Une détection de voix (Silero VAD) fait que rien n'est transcrit pendant un silence ou de la musique.
2. Les segments sont rejetés selon les mesures du modèle : probabilité de non-parole, confiance, taux de compression.
3. Une liste noire retire les phrases fantômes connues (« Sous-titres réalisés par… », « Merci d'avoir regardé »…).
4. Les boucles de répétition sont coupées.
5. Les passages à faible confiance sont **surlignés**, jamais inventés.
6. Le texte du direct est comparé à celui de la passe finale, et les écarts sont signalés.

**Français et anglais** : la langue est détectée par énoncé et limitée au français et à l'anglais. Un énoncé très court garde la langue de l'énoncé précédent.

---

## Traitement audio

| Circuit | Traitement |
|---|---|
| Transcription | Passe-haut 80 Hz et rééchantillonnage à 16 kHz. Volontairement peu traité. |
| Fichier enregistré et écoute | Passe-haut, leveler (AGC lent, ±12 dB, ne remonte pas le bruit de fond), compresseur 3:1, limiteur à −1 dBFS. Chaque étape peut être activée ou non. |
| Copie de sécurité | WAV 24 bits brut, sans aucun traitement |

---

## Architecture

```
transcr8/
  audio/      engine (entrée, écoute, vu-mètres, double écriture), dsp, encoder (WAV/MP3), devices
  asr/        whisper_backend (mlx-whisper ; repli faster-whisper), vad (Silero), cleanup, hallucination
  speakers/   embedder (ECAPA), identifier (voix connues, voix de la salle)
  brain/      store (voix, lexiques, corrections), enrollment (enregistrement standardisé)
  export/     writers (docx, pdf, txt, srt, vtt, json), fiche (PDF conférenciers)
  ui/         interface PySide6
  pipeline.py transcription en direct et passe finale
  session.py  modèle de session et sauvegarde continue
packaging/    build_mac.sh, transcr8.spec, download_models.py, entitlements, icône
tests/        python -m pytest -q tests
```

## Limites connues
- **Voix qui se chevauchent** : sur une entrée mono, la phrase est attribuée à la voix dominante.
- **Changement d'intervenant sans pause** : le découpage se fait sur les silences d'environ 0,7 seconde. Un échange très rapide peut être attribué à la même personne. On corrige avec un clic sur la phrase, ou avec Fusionner.
- La **première ouverture** charge les modèles, ce qui prend 10 à 20 secondes.

## Prévu pour la version 2
- Éditeur synchronisé : un clic sur une phrase fait jouer l'audio à cet endroit.
- Résumé ou procès-verbal automatique par une IA locale.
- Chiffrement du cerveau et des sessions.
- Version Windows (.exe).
