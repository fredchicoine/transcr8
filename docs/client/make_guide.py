"""Génère le guide de préparation client (FR et EN) et le classeur modèle.

    python docs/client/make_guide.py
"""
import sys
from pathlib import Path

from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import letter
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from transcr8.brain.client_pack import make_template  # noqa: E402
from transcr8.brain.enrollment import CONSENT_EN, CONSENT_FR, REF_EN, REF_FR  # noqa: E402

LOGO = ROOT / "transcr8" / "assets" / "captiv8.png"
W, H = letter
M = 50
RED, DARK, GREY, LIGHT = HexColor("#ff0000"), HexColor("#1d1d1b"), HexColor("#5f5f5f"), HexColor("#f4f4f2")
B, R, I = "Helvetica-Bold", "Helvetica", "Helvetica-Oblique"
LANG = "fr"


def t(fr, en):
    return en if LANG == "en" else fr


def text(c, x, y, s, size=10.5, font=R, color=DARK, width=None, lead=1.42):
    c.setFont(font, size)
    c.setFillColor(color)
    for para in s.split("\n"):
        line = ""
        for w in para.split(" "):
            tt = (line + " " + w).strip() if line else w
            if width and c.stringWidth(tt, font, size) > width and line:
                c.drawString(x, y, line)
                y -= size * lead
                line = w
            else:
                line = tt
        c.drawString(x, y, line)
        y -= size * lead
    return y


def heading(c, y, num, title, sub=None):
    c.setFillColor(RED)
    c.roundRect(M, y - 6, 26, 26, 6, stroke=0, fill=1)
    text(c, M + 8.5 if num < 10 else M + 4, y + 1, str(num), 14, B, white)
    text(c, M + 38, y + 1, title, 18, B)
    y -= 26
    if sub:
        y = text(c, M, y, sub, 10.5, R, GREY, width=W - 2 * M) - 4
    return y


def bullets(c, x, y, items, width, size=10):
    for it in items:
        head, _, body = it.partition("|")
        c.setFillColor(RED)
        c.circle(x + 3, y + 3.5, 2.6, stroke=0, fill=1)
        if body:
            c.setFont(B, size)
            c.setFillColor(DARK)
            c.drawString(x + 12, y, head)
            hw = c.stringWidth(head + "  ", B, size)
            y = text(c, x + 12 + hw, y, body, size, R, GREY, width=width - 12 - hw)
        else:
            y = text(c, x + 12, y, head, size, R, DARK, width=width - 12)
        y -= 5
    return y


def box(c, x, y, w, h, fill=LIGHT, accent=True):
    c.setFillColor(fill)
    c.roundRect(x, y - h, w, h, 8, stroke=0, fill=1)
    if accent:
        c.setFillColor(RED)
        c.rect(x, y - h, 3, h, stroke=0, fill=1)


def footer(c, n, total=4):
    c.setFillColor(RED)
    c.rect(0, 0, W, 4, stroke=0, fill=1)
    c.drawImage(ImageReader(str(LOGO)), W - M - 20, 16, 20, 20, mask="auto")
    text(c, M, 23, t("Guide de préparation · Transcr8 par Captiv8 · captiv8.live",
                     "Preparation guide · Transcr8 by Captiv8 · captiv8.live") + f"      {n} / {total}", 8, R, GREY)


def top(c):
    c.setFillColor(RED)
    c.rect(0, H - 5, W, 5, stroke=0, fill=1)


def page1(c):
    c.setFillColor(DARK)
    c.rect(0, H - 220, W, 220, stroke=0, fill=1)
    c.setFillColor(white)
    c.roundRect(M, H - 88, 52, 52, 10, stroke=0, fill=1)
    c.drawImage(ImageReader(str(LOGO)), M + 7, H - 81, 38, 38, mask="auto")
    text(c, M, H - 128, t("Préparer votre événement", "Preparing your event"), 28, B, white)
    text(c, M, H - 154, t("Ce dont nous avons besoin, et comment le rassembler facilement.",
                          "What we need, and how to gather it easily."), 13, R, white)
    c.setFillColor(RED)
    c.rect(M, H - 176, 46, 4, stroke=0, fill=1)
    text(c, M, H - 196, t("GUIDE CLIENT · TRANSCR8 PAR CAPTIV8", "CLIENT GUIDE · TRANSCR8 BY CAPTIV8"), 8.5, B,
         HexColor("#bdbdbd"))

    y = H - 252
    y = text(c, M, y, t("Plus nous en savons avant l'événement, plus la transcription est juste : les noms sont "
                        "bien écrits, chaque personne est reconnue à sa voix et le vocabulaire de votre domaine "
                        "est respecté. Comptez environ 30 minutes de préparation de votre côté.",
                        "The more we know before the event, the more accurate the transcript: names are spelled "
                        "right, each person is recognized by voice, and your field's vocabulary is respected. "
                        "Plan about 30 minutes of preparation on your side."),
             11, R, DARK, width=W - 2 * M, lead=1.5) - 10
    text(c, M, y, t("LES 4 CHOSES À NOUS ENVOYER", "THE 4 THINGS TO SEND US"), 9, B, RED)
    y -= 16
    cw = (W - 2 * M - 12) / 2
    cards = [
        (t("Le classeur", "The workbook"),
         t("Un fichier Excel fourni : l'événement et la liste des intervenants.",
           "An Excel file we provide: the event and the list of speakers."), t("10 min", "10 min")),
        (t("Les voix", "The voices"),
         t("Chaque intervenant lit un court texte au téléphone (40 secondes).",
           "Each speaker reads a short text into a phone (40 seconds)."), t("2 min / pers.", "2 min / person")),
        (t("Le lexique", "The glossary"),
         t("Les mots difficiles : médicaments, sigles, produits, noms propres.",
           "Difficult words: drugs, acronyms, products, proper names."), t("10 min", "10 min")),
        (t("Votre logo", "Your logo"),
         t("Pour livrer les documents à vos couleurs.", "So documents are delivered in your colours."),
         t("1 min", "1 min")),
    ]
    for i, (h, b, d) in enumerate(cards):
        x = M + (i % 2) * (cw + 12)
        yy = y - (i // 2) * 84
        box(c, x, yy, cw, 74)
        text(c, x + 16, yy - 22, f"{i + 1}.  {h}", 12.5, B)
        c.setFont(B, 8.5)
        c.setFillColor(RED)
        c.drawRightString(x + cw - 12, yy - 21, d)
        text(c, x + 16, yy - 40, b, 9.8, R, GREY, width=cw - 30)
    y -= 2 * 84 + 14

    text(c, M, y, t("CALENDRIER", "TIMELINE"), 9, B, RED)
    y -= 14
    steps = [
        (t("J – 14", "D – 14"), t("Nous vous envoyons ce guide, le classeur et la fiche pour les conférenciers.",
                                  "We send you this guide, the workbook and the speaker sheet.")),
        (t("J – 7", "D – 7"), t("Vous nous retournez le classeur, le lexique et votre logo.",
                                "You return the workbook, the glossary and your logo.")),
        (t("J – 3", "D – 3"), t("Dernières voix reçues. Nous préparons tout dans Transcr8.",
                                "Last voices received. We set everything up in Transcr8.")),
        (t("Jour J", "Event day"), t("Les voix manquantes s'enregistrent sur place, au test de son (2 min).",
                                     "Missing voices are recorded on site at the sound check (2 min).")),
    ]
    c.setStrokeColor(HexColor("#d0d0cc"))
    c.setLineWidth(1.5)
    c.line(M + 4, y - 2, M + 4, y - 3 * 30 - 2)
    for i, (d, s) in enumerate(steps):
        yy = y - i * 30
        c.setFillColor(RED if i in (1, 3) else DARK)
        c.circle(M + 4, yy + 3, 4.5, stroke=0, fill=1)
        text(c, M + 18, yy, d, 10.5, B)
        text(c, M + 82, yy, s, 10, R, DARK, width=W - 2 * M - 82)
    y -= 4 * 30 + 2
    box(c, M, y, W - 2 * M, 98, fill=DARK, accent=False)
    text(c, M + 20, y - 24, t("Ce que ça vous apporte", "What you get from it"), 13, B, white)
    cw = (W - 2 * M - 40 - 24) / 3
    for i, (h, b) in enumerate([
        (t("Des noms justes", "Names spelled right"),
         t("Chaque prise de parole porte le bon nom, bien écrit.", "Every contribution carries the right name, "
           "correctly spelled.")),
        (t("Un vocabulaire exact", "Exact vocabulary"),
         t("Vos termes techniques et sigles sont respectés.", "Your technical terms and acronyms are respected.")),
        (t("Une livraison rapide", "Fast delivery"),
         t("Moins de corrections après l'événement.", "Fewer corrections after the event.")),
    ]):
        x = M + 20 + i * (cw + 12)
        c.setFillColor(RED)
        c.rect(x, y - 86, 3, 44, stroke=0, fill=1)
        text(c, x + 12, y - 50, h, 10.5, B, white)
        text(c, x + 12, y - 64, b, 9, R, HexColor("#d0d0d0"), width=cw - 14)
    footer(c, 1)


def page2(c):
    top(c)
    y = heading(c, H - 54, 1, t("Le classeur", "The workbook"),
                t("Fichier « Transcr8_Preparation.xlsx », fourni avec ce guide. Trois onglets, exemples en gris.",
                  "File “Transcr8_Preparation.xlsx”, provided with this guide. Three tabs, examples in grey."))
    y = bullets(c, M, y, [
        t("Événement :|titre, date, lieu, langue (français, anglais ou les deux), texte épuré ou verbatim, "
          "formats voulus et personne-ressource.",
          "Event:|title, date, venue, language (French, English or both), clean or verbatim text, "
          "formats wanted and contact person."),
        t("Intervenants :|une ligne par personne qui parlera au micro. Écrivez les noms exactement comme ils "
          "doivent apparaître (accents, traits d'union), avec la fonction et l'organisation.",
          "Speakers:|one row per person who will speak. Write names exactly as they should appear "
          "(accents, hyphens), with title and organization."),
        t("Lexique :|voir la section 3.", "Glossary:|see section 3."),
    ], W - 2 * M) - 14

    y = heading(c, y, 2, t("Les voix", "The voices"),
                t("Grâce à un court enregistrement, Transcr8 reconnaît chaque intervenant et écrit son nom "
                  "automatiquement. Sans enregistrement, la personne est identifiée au fil de la séance.",
                  "With a short recording, Transcr8 recognizes each speaker and writes their name automatically. "
                  "Without one, the person is identified during the session."))
    colw = (W - 2 * M - 16) / 2
    box(c, M, y, colw, 196)
    text(c, M + 16, y - 20, t("Comment enregistrer", "How to record"), 11.5, B)
    yy = bullets(c, M + 16, y - 40, [
        t("Téléphone :|Dictaphone (iPhone) ou Enregistreur (Android).",
          "Phone:|Voice Memos (iPhone) or Recorder (Android)."),
        t("Pièce calme,|sans musique ni ventilation bruyante.", "Quiet room,|no music or loud fans."),
        t("À 20 cm|de la bouche, voix normale, une seule personne.",
          "20 cm|from the mouth, normal voice, one person only."),
        t("Lire le texte|ci-contre, sans se presser.", "Read the text|opposite, without rushing."),
        t("Nommer le fichier|NOM_Prenom, par exemple BELANGER_Julie.",
          "Name the file|LASTNAME_Firstname, e.g. BELANGER_Julie."),
    ], colw - 30, 9.5)
    text(c, M + 16, yy - 2, t("Pas le temps ? 2 minutes au test de son, sur place.",
                              "No time? 2 minutes at the sound check, on site."), 9, I, RED, width=colw - 30)

    x2 = M + colw + 16
    c.setStrokeColor(RED)
    c.setLineWidth(1)
    c.setFillColor(white)
    c.roundRect(x2, y - 196, colw, 196, 8, stroke=1, fill=1)
    text(c, x2 + 14, y - 20, t("Texte à lire (environ 40 s)", "Text to read (about 40 s)"), 11.5, B, RED)
    yy = y - 38
    for line in [
        t("1. « Je m'appelle Prénom Nom, j'épelle : N-O-M. Je suis [fonction] chez [organisation]. »",
          "1. “My name is First Last, spelled: L-A-S-T. I am [title] at [organization].”"),
        f"2. « {CONSENT_FR} »" if LANG == "fr" else f"2. “{CONSENT_EN}”",
        f"3. « {REF_FR} »",
        f"4. « My name is … {REF_EN} »",
    ]:
        yy = text(c, x2 + 14, yy, line, 8.6, R, DARK, width=colw - 28, lead=1.35) - 4
    y -= 214

    box(c, M, y, W - 2 * M, 66, fill=HexColor("#fff4f4"))
    text(c, M + 16, y - 20, t("Consentement et vie privée (Loi 25)", "Consent and privacy (Law 25)"), 11, B)
    text(c, M + 16, y - 36, t("La voix sert uniquement à identifier la personne dans la transcription. Elle reste "
                              "sur notre ordinateur, n'est jamais envoyée sur Internet et est supprimée à la date "
                              "convenue. Chacun est libre de refuser : son nom sera alors ajouté à la main.",
                              "The voice is used only to identify the person in the transcript. It stays on our "
                              "computer, is never sent over the Internet and is deleted on the agreed date. "
                              "Anyone may decline: their name will then be added by hand."),
         9.3, R, GREY, width=W - 2 * M - 32)
    y -= 90
    box(c, M, y, W - 2 * M, 120)
    text(c, M + 16, y - 22, t("Pour faciliter la tâche des intervenants", "To make it easy for speakers"), 11.5, B)
    bullets(c, M + 16, y - 42, [
        t("La fiche conférencier|(PDF bilingue d'une page, fournie) contient le texte à lire et les consignes : "
          "transmettez-la simplement par courriel.",
          "The speaker sheet|(one-page bilingual PDF, provided) contains the text to read and the instructions: "
          "simply forward it by email."),
        t("Les fichiers|peuvent nous être envoyés directement par chaque intervenant ou regroupés par vous.",
          "Files|can be sent to us directly by each speaker or gathered by you."),
        t("Un enregistrement par personne|suffit, d'un événement à l'autre (avec son accord).",
          "One recording per person|is enough, from one event to the next (with their consent)."),
    ], W - 2 * M - 32, 9.5)
    footer(c, 2)


def page3(c):
    top(c)
    y = heading(c, H - 54, 3, t("Le lexique", "The glossary"),
                t("Les mots que personne ne devine : c'est ce qui fait la différence entre un bon et un excellent "
                  "document. Inutile de mettre les mots courants.",
                  "Words nobody can guess: this is what makes the difference between a good and an excellent "
                  "document. No need for common words."))
    cw = (W - 2 * M - 24) / 3
    cats = [
        (t("Noms propres", "Proper names"), t("Personnes citées, organisations, lieux, établissements.",
                                              "People mentioned, organizations, places, institutions.")),
        (t("Sigles", "Acronyms"), t("FA, AVC, CHUM, OMS… avec leur forme développée si utile.",
                                    "AF, CHUM, WHO… with the full form if helpful.")),
        (t("Termes techniques", "Technical terms"), t("Médicaments, maladies, produits, logiciels, normes.",
                                                      "Drugs, diseases, products, software, standards.")),
    ]
    for i, (h, b) in enumerate(cats):
        x = M + i * (cw + 12)
        box(c, x, y, cw, 78)
        text(c, x + 14, y - 22, h, 11.5, B)
        text(c, x + 14, y - 40, b, 9.4, R, GREY, width=cw - 26)
    y -= 100
    text(c, M, y, t("OÙ LES TROUVER", "WHERE TO FIND THEM"), 9, B, RED)
    y = bullets(c, M, y - 16, [
        t("Le programme|de l'événement et les résumés des présentations.",
          "The event program|and presentation abstracts."),
        t("Les présentations|PowerPoint ou PDF des conférenciers : envoyez-les telles quelles.",
          "Speakers' slides|(PowerPoint or PDF): send them as they are."),
        t("Un glossaire existant|(Word, Excel, texte) : nommez le fichier « lexique » ou « glossaire ».",
          "An existing glossary|(Word, Excel, text): name the file “glossary” or “lexicon”."),
    ], W - 2 * M) - 4
    text(c, M, y, t("Formats acceptés : onglet Lexique du classeur, .xlsx, .docx, .csv ou .txt (un terme par ligne).",
                    "Accepted formats: Glossary tab of the workbook, .xlsx, .docx, .csv or .txt (one term per line)."),
         9.5, I, GREY, width=W - 2 * M)
    y -= 40

    y = heading(c, y, 4, t("Votre logo", "Your logo"),
                t("Les documents livrés (PDF et Word) peuvent porter votre logo, et leurs couleurs s'accordent "
                  "automatiquement à celui-ci.",
                  "Delivered documents (PDF and Word) can carry your logo, and their colours automatically "
                  "match it."))
    y = bullets(c, M, y, [
        t("Format :|PNG (idéalement sur fond transparent) ou JPG.", "Format:|PNG (ideally transparent) or JPG."),
        t("Taille :|au moins 1000 pixels de large.", "Size:|at least 1000 pixels wide."),
        t("Version horizontale|de préférence, si vous en avez une.", "Horizontal version|preferred, if you have one."),
    ], W - 2 * M) - 18

    text(c, M, y, t("BON À SAVOIR", "GOOD TO KNOW"), 9, B, RED)
    y = bullets(c, M, y - 16, [
        t("Épuré ou verbatim ?|Épuré : sans « euh » ni répétitions, idéal pour lire et diffuser. Verbatim : "
          "mot à mot, pour les besoins juridiques ou de recherche.",
          "Clean or verbatim?|Clean: no “uhs” or repetitions, ideal for reading and sharing. Verbatim: word "
          "for word, for legal or research needs."),
        t("Questions de la salle :|les personnes du public sont indiquées « Question de la salle 1, 2… ». "
          "Si elles se nomment au micro, nous pouvons les nommer.",
          "Questions from the floor:|audience members appear as “Question from the floor 1, 2…”. If they "
          "state their name, we can name them."),
        t("Micro :|une bonne transcription commence par un bon son. Demandez aux intervenants de parler "
          "au micro, y compris pendant les questions.",
          "Microphone:|a good transcript starts with good sound. Ask everyone to speak into the microphone, "
          "including during Q&A."),
    ], W - 2 * M)
    footer(c, 3)


def page4(c):
    top(c)
    y = heading(c, H - 54, 5, t("Comment nous l'envoyer", "How to send it"),
                t("Un seul dossier, rangé comme ci-dessous, puis partagé par WeTransfer, Google Drive, "
                  "Dropbox, OneDrive ou courriel. Transcr8 l'importe en une seule fois.",
                  "One folder, organized as below, then shared via WeTransfer, Google Drive, Dropbox, "
                  "OneDrive or email. Transcr8 imports it in one go."))
    box(c, M, y, W - 2 * M, 182, fill=DARK, accent=False)
    mono = "Courier"
    rows = [
        (0, t("📁", "📁"), t("VotreOrganisation_Evenement/", "YourOrganization_Event/"), ""),
        (1, "", "Transcr8_Preparation.xlsx", t("le classeur rempli", "the completed workbook")),
        (1, "", t("Voix/", "Voices/"), ""),
        (2, "", "BELANGER_Julie.m4a", t("une voix par fichier", "one voice per file")),
        (2, "", "TREMBLAY_Marc-Andre.m4a", ""),
        (1, "", "Logo/logo.png", t("votre logo", "your logo")),
        (1, "", "Documents/", t("programme, présentations, glossaire", "program, slides, glossary")),
    ]
    yy = y - 26
    for lvl, _, name, note in rows:
        x = M + 24 + lvl * 22
        if lvl:
            c.setStrokeColor(HexColor("#6b6b6b"))
            c.setLineWidth(0.8)
            c.line(x - 14, yy + 3, x - 4, yy + 3)
        is_dir = name.endswith("/")
        text(c, x, yy, name, 11, "Courier-Bold" if is_dir else mono, HexColor("#ffcc00") if is_dir else white)
        if note:
            text(c, M + 330, yy, "← " + note, 9.5, R, HexColor("#bdbdbd"))
        yy -= 22
    y -= 204

    text(c, M, y, t("LISTE DE VÉRIFICATION", "CHECKLIST"), 9, B, RED)
    y -= 18
    checks = [
        t("Le classeur est rempli (onglets Événement et Intervenants).",
          "The workbook is filled in (Event and Speakers tabs)."),
        t("Les noms sont écrits exactement comme ils doivent apparaître.",
          "Names are written exactly as they should appear."),
        t("Une voix par intervenant, fichier nommé NOM_Prenom.", "One voice per speaker, file named LASTNAME_Firstname."),
        t("Chaque intervenant a accepté que sa voix soit utilisée (ou refusé, c'est noté).",
          "Each speaker agreed to the use of their voice (or declined, and it is noted)."),
        t("Le lexique et les présentations sont joints.", "The glossary and slides are attached."),
        t("Le logo est en PNG ou JPG, au moins 1000 pixels.", "The logo is PNG or JPG, at least 1000 pixels."),
    ]
    for ch in checks:
        c.setStrokeColor(DARK)
        c.setLineWidth(1)
        c.rect(M, y - 2, 11, 11, stroke=1, fill=0)
        y = text(c, M + 22, y, ch, 10.5, R, DARK, width=W - 2 * M - 22) - 6
    y -= 14

    box(c, M, y, W - 2 * M, 112, fill=DARK, accent=False)
    text(c, M + 20, y - 26, t("Et ensuite ?", "What happens next?"), 14, B, white)
    text(c, M + 20, y - 46, t("Nous importons votre dossier dans Transcr8 : les voix sont vérifiées, les noms et "
                              "le lexique sont chargés, votre logo est prêt. Le jour de l'événement, il ne reste "
                              "qu'à brancher et enregistrer. Vous recevez vos documents à la fin de la séance.",
                              "We import your folder into Transcr8: voices are checked, names and glossary are "
                              "loaded, your logo is ready. On event day, we simply plug in and record. You "
                              "receive your documents at the end of the session."),
         10, R, HexColor("#d0d0d0"), width=W - 2 * M - 40, lead=1.5)
    text(c, M + 20, y - 100, t("Une question ? captiv8.live", "Questions? captiv8.live"), 10, B, white)
    footer(c, 4)


def build(lang):
    global LANG
    LANG = lang
    out = HERE / ("Transcr8_Guide_preparation_client.pdf" if lang == "fr" else "Transcr8_Client_preparation_guide.pdf")
    c = canvas.Canvas(str(out), pagesize=letter)
    c.setTitle(t("Transcr8 — Guide de préparation client", "Transcr8 — Client preparation guide"))
    c.setAuthor("Captiv8")
    for p in (page1, page2, page3, page4):
        p(c)
        c.showPage()
    c.save()
    print(out)


if __name__ == "__main__":
    build("fr")
    build("en")
    print(make_template(HERE / "Transcr8_Preparation.xlsx"))
