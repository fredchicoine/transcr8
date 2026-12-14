"""Génère docs/marketing/Transcr8_Brochure_client.pdf (2 pages, format lettre).

    python docs/marketing/make_brochure.py   (crée la version FR et la version EN)
"""
from pathlib import Path

from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import letter
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

HERE = Path(__file__).resolve().parent
IMG = HERE / "img"
LOGO = HERE.parents[1] / "transcr8" / "assets" / "captiv8.png"
OUT = HERE / "Transcr8_Brochure_client.pdf"

W, H = letter
M = 48
RED, DARK, GREY, LIGHT = HexColor("#ff0000"), HexColor("#1d1d1b"), HexColor("#5f5f5f"), HexColor("#f4f4f2")
B, R = "Helvetica-Bold", "Helvetica"
LANG = "fr"


def t(fr, en):
    return en if LANG == "en" else fr


def text(c, x, y, s, size=11, font=R, color=DARK, width=None, lead=1.4):
    c.setFont(font, size)
    c.setFillColor(color)
    for para in s.split("\n"):
        line = ""
        for w in para.split():
            t = (line + " " + w).strip()
            if width and c.stringWidth(t, font, size) > width and line:
                c.drawString(x, y, line)
                y -= size * lead
                line = w
            else:
                line = t
        c.drawString(x, y, line)
        y -= size * lead
    return y


def picture(c, path, x, y, h):
    ir = ImageReader(str(path))
    iw, ih = ir.getSize()
    w = h * iw / ih
    c.setFillColor(HexColor("#d9d9d6"))
    c.rect(x + 3, y - 3, w, h, stroke=0, fill=1)
    c.drawImage(ir, x, y, w, h, mask="auto")
    c.setStrokeColor(HexColor("#cfcfcc"))
    c.setLineWidth(0.5)
    c.rect(x, y, w, h, stroke=1, fill=0)
    return w


def heading(c, y, kicker, title):
    text(c, M, y, kicker.upper(), 9, B, RED)
    return text(c, M, y - 22, title, 20, B) - 6


def footer(c, n):
    c.setFillColor(RED)
    c.rect(0, 0, W, 4, stroke=0, fill=1)
    c.drawImage(ImageReader(str(LOGO)), W - M - 22, 18, 22, 22, mask="auto")
    text(c, M, 26, t("Transcr8 · un service Captiv8 · captiv8.live", "Transcr8 · a Captiv8 service · captiv8.live") + f"      {n} / 2", 8, R, GREY)


def build(lang="fr"):
    global LANG
    LANG = lang
    out = OUT if lang == "fr" else HERE / "Transcr8_Brochure_client_EN.pdf"
    c = canvas.Canvas(str(out), pagesize=letter)
    c.setTitle(t("Transcr8 — transcription de vos événements", 'Transcr8 — transcription for your events'))
    c.setAuthor("Captiv8")

    # ---------- Page 1 ----------
    c.setFillColor(DARK)
    c.rect(0, H - 214, W, 214, stroke=0, fill=1)
    c.setFillColor(white)
    c.roundRect(M, H - 92, 56, 56, 10, stroke=0, fill=1)
    c.drawImage(ImageReader(str(LOGO)), M + 8, H - 84, 40, 40, mask="auto")
    text(c, M, H - 130, t("Vos conférences, mot pour mot.", 'Your conferences, word for word.'), 30, B, white)
    text(c, M, H - 156, t("Chaque intervenant nommé. Un document prêt à lire, le jour même.", 'Every speaker named. A ready-to-read document, the same day.'), 14, R, white)
    c.setFillColor(RED)
    c.rect(M, H - 180, 50, 4, stroke=0, fill=1)
    text(c, M, H - 198, t("TRANSCR8 · PAR CAPTIV8", 'TRANSCR8 · BY CAPTIV8'), 9, B, HexColor("#bdbdbd"))

    y = heading(c, H - 244, t("C'est quoi ?", 'What is it?'), t("Une transcription professionnelle, en direct", 'Professional transcription, live'))
    y = text(c, M, y, t("Pendant votre événement, nous captons le son de la régie et le transformons en texte, "
             "en direct, en français, en anglais ou dans les deux langues. Chaque prise de parole est "
             "attribuée à la bonne personne : conférenciers, animateurs et questions de la salle. "
             "À la fin, vous recevez un document clair, mis en page et prêt à diffuser.", 'During your event, we capture the sound from the control room and turn it into text, live, in English, French or both. Every contribution is attributed to the right person: speakers, hosts and questions from the floor. At the end, you receive a clear, formatted document ready to share.'),
             11.5, R, DARK, width=W - 2 * M, lead=1.5) - 14

    # Trois étapes
    cw = (W - 2 * M - 24) / 3
    for i, (h_, b_) in enumerate([
        (t("Nous captons", 'We capture'), t("Un simple branchement sur la console de son. Rien à installer chez vous.", 'A single connection to the sound desk. Nothing to install on your side.')),
        (t("Nous transcrivons", 'We transcribe'), t("Le texte se construit en direct ; chaque voix est reconnue et nommée.", 'The text builds up live; each voice is recognized and named.')),
        (t("Vous recevez", 'You receive'), t("Une version révisée et mise en page, aux couleurs de votre organisation.", "A reviewed, formatted version in your organization's colours.")),
    ]):
        x = M + i * (cw + 12)
        c.setFillColor(LIGHT)
        c.roundRect(x, y - 114, cw, 114, 8, stroke=0, fill=1)
        c.setFillColor(RED)
        c.rect(x, y - 4, cw, 4, stroke=0, fill=1)
        text(c, x + 14, y - 34, f"0{i + 1}", 22, B, RED)
        text(c, x + 14, y - 58, h_, 12.5, B)
        text(c, x + 14, y - 76, b_, 10, R, GREY, width=cw - 28)
    y -= 140

    y = heading(c, y, t("Le résultat", 'The result'), t("Fini le texte en un seul bloc", 'No more wall of text'))
    box_w = (W - 2 * M - 16) / 2
    top = y
    c.setFillColor(LIGHT)
    c.roundRect(M, top - 172, box_w, 172, 8, stroke=0, fill=1)
    text(c, M + 14, top - 22, t("SANS TRANSCR8", 'WITHOUT TRANSCR8'), 8.5, B, GREY)
    text(c, M + 14, top - 42, t("bonjour à tous euh merci d'être là alors aujourd'hui on va parler de "
         "l'insuffisance cardiaque euh oui merci docteur ma question porte sur la posologie est-ce "
         "qu'on ajuste chez le patient âgé alors oui en fait euh on commence plus bas…", "good morning everyone uh thanks for being here so today we'll talk about heart failure uh yes thank you doctor my question is about dosage do we adjust it in elderly patients so yes actually uh we start lower…"),
         10, R, GREY, width=box_w - 28, lead=1.5)
    x2 = M + box_w + 16
    c.setFillColor(white)
    c.setStrokeColor(RED)
    c.setLineWidth(1.2)
    c.roundRect(x2, top - 172, box_w, 172, 8, stroke=1, fill=1)
    text(c, x2 + 14, top - 22, t("AVEC TRANSCR8", 'WITH TRANSCR8'), 8.5, B, RED)
    yy = top - 42
    for who, said in [(t("Dre Sophie Tremblay", "Dr. Sophie Tremblay"), t("Bonjour à tous, merci d'être là. Aujourd'hui, on va parler "
                                                 "de l'insuffisance cardiaque.", "Good morning everyone, thanks for being here. Today, we'll talk about heart failure.")),
                      (t("Question de la salle 1", 'Question from the floor 1'), t("Ma question porte sur la posologie : est-ce qu'on ajuste "
                                                 "chez le patient âgé ?", 'My question is about dosage: do we adjust it in elderly patients?')),
                      (t("Dre Sophie Tremblay", "Dr. Sophie Tremblay"), t("Oui. On commence plus bas et on monte progressivement.", 'Yes. We start lower and increase gradually.'))]:
        text(c, x2 + 14, yy, who, 9.5, B)
        yy = text(c, x2 + 14, yy - 14, said, 9.5, R, DARK, width=box_w - 28, lead=1.4) - 6
    footer(c, 1)
    c.showPage()

    # ---------- Page 2 ----------
    c.setFillColor(RED)
    c.rect(0, H - 5, W, 5, stroke=0, fill=1)
    y = heading(c, H - 50, t("Ce que vous recevez", 'What you receive'), t("Des livrables prêts à diffuser", 'Deliverables ready to share'))
    x = M
    for f, lab in [("pdf_client.png", t("PDF à vos couleurs", 'PDF in your colours')), ("word_captiv8.png", t("Word modifiable", 'Editable Word'))]:
        w = picture(c, IMG / (f.replace(".png", "_en.png") if LANG == "en" else f), x, y - 230, 230)
        text(c, x, y - 246, lab, 10, B, RED)
        x += w + 22
    items = [(t("PDF et Word", 'PDF and Word'), t("Mis en page, paginés, avec votre logo.", 'Formatted, paginated, with your logo.')),
             (t("Sous-titres", 'Subtitles'), t("Fichiers SRT et VTT pour vos vidéos.", 'SRT and VTT files for your videos.')),
             (t("Texte brut", 'Plain text'), t("Pour archiver, indexer ou traduire.", 'To archive, index or translate.')),
             (t("L'audio", 'The audio'), t("L'enregistrement complet de la séance.", 'The full recording of the session.'))]
    yy = y - 6
    for h_, b_ in items:
        c.setFillColor(RED)
        c.circle(x + 4, yy + 4, 3.5, stroke=0, fill=1)
        text(c, x + 16, yy, h_, 11, B)
        yy = text(c, x + 16, yy - 15, b_, 9.5, R, GREY, width=W - M - x - 16) - 10
    y -= 275

    y = heading(c, y, t("Les résultats escomptés", 'Expected results'), t("Ce que ça change pour vous", 'What it changes for you'))
    results = [
        (t("Un texte lisible du premier coup", 'Readable at first glance'), t("Paragraphes aérés, ponctuation soignée, nom de "
         "l'intervenant au-dessus de chaque prise de parole.", "Airy paragraphs, careful punctuation, the speaker's name above each contribution.")),
        (t("Le bon niveau de détail", 'The right level of detail'), t("Version épurée (sans « euh » ni répétitions) pour lire et "
         "diffuser, ou verbatim (mot à mot) pour les besoins juridiques ou de recherche.", 'Clean version (no “uhs” or repetitions) for reading and sharing, or verbatim (word for word) for legal or research needs.')),
        (t("Le vocabulaire de votre domaine", "Your field's vocabulary"), t("Termes techniques, médicaux et noms propres fournis à "
         "l'avance pour être bien écrits.", 'Technical and medical terms and proper names provided in advance, so they are spelled right.')),
        (t("Des repères utiles", 'Useful landmarks'), t("Périodes de questions, pauses et changements de conférencier "
         "indiqués dans le texte, avec l'heure si vous le souhaitez.", 'Q&A periods, breaks and speaker changes marked in the text, with timestamps if you wish.')),
        (t("Livré rapidement", 'Delivered quickly'), t("Le document est produit dès la fin de la séance, après une passe de "
         "révision automatique.", 'The document is produced right after the session, following an automatic review pass.')),
        (t("Une fiabilité honnête", 'Honest reliability'), t("Les passages incertains sont repérés plutôt qu'inventés.", 'Uncertain passages are flagged, never invented.')),
    ]
    cw = (W - 2 * M - 16) / 2
    for i, (h_, b_) in enumerate(results):
        x = M + (i % 2) * (cw + 16)
        top = y - (i // 2) * 70
        c.setFillColor(RED)
        c.rect(x, top - 52, 3, 56, stroke=0, fill=1)
        text(c, x + 14, top - 6, h_, 11, B)
        text(c, x + 14, top - 22, b_, 9.5, R, GREY, width=cw - 20)
    y -= 3 * 70

    c.setFillColor(DARK)
    c.roundRect(M, y - 92, W - 2 * M, 92, 10, stroke=0, fill=1)
    text(c, M + 20, y - 28, t("Confidentiel par conception", 'Confidential by design'), 14, B, white)
    text(c, M + 20, y - 48, t("Tout le traitement se fait sur place, sur notre ordinateur : aucun son ni aucun "
         "texte n'est envoyé sur Internet. Les empreintes vocales ne sont conservées qu'avec "
         "consentement, conformément à la Loi 25.", "All processing happens on site, on our computer: no audio or text is ever sent over the Internet. Voiceprints are kept only with consent, in line with Quebec's Law 25."), 9.5, R, HexColor("#d0d0d0"),
         width=W - 2 * M - 40, lead=1.45)
    footer(c, 2)
    c.showPage()
    c.save()
    print(out)


if __name__ == "__main__":
    build("fr")
    build("en")
