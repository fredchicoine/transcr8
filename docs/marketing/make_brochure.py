"""Génère docs/marketing/Transcr8_Brochure_client.pdf (2 pages, format lettre).

    python docs/marketing/make_brochure.py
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
    text(c, M, 26, f"Transcr8 · un service Captiv8 · captiv8.live      {n} / 2", 8, R, GREY)


def build():
    c = canvas.Canvas(str(OUT), pagesize=letter)
    c.setTitle("Transcr8 — transcription de vos événements")
    c.setAuthor("Captiv8")

    # ---------- Page 1 ----------
    c.setFillColor(DARK)
    c.rect(0, H - 214, W, 214, stroke=0, fill=1)
    c.setFillColor(white)
    c.roundRect(M, H - 92, 56, 56, 10, stroke=0, fill=1)
    c.drawImage(ImageReader(str(LOGO)), M + 8, H - 84, 40, 40, mask="auto")
    text(c, M, H - 130, "Vos conférences, mot pour mot.", 30, B, white)
    text(c, M, H - 156, "Chaque intervenant nommé. Un document prêt à lire, le jour même.", 14, R, white)
    c.setFillColor(RED)
    c.rect(M, H - 180, 50, 4, stroke=0, fill=1)
    text(c, M, H - 198, "TRANSCR8 · PAR CAPTIV8", 9, B, HexColor("#bdbdbd"))

    y = heading(c, H - 244, "C'est quoi ?", "Une transcription professionnelle, en direct")
    y = text(c, M, y, "Pendant votre événement, nous captons le son de la régie et le transformons en texte, "
             "en direct, en français, en anglais ou dans les deux langues. Chaque prise de parole est "
             "attribuée à la bonne personne : conférenciers, animateurs et questions de la salle. "
             "À la fin, vous recevez un document clair, mis en page et prêt à diffuser.",
             11.5, R, DARK, width=W - 2 * M, lead=1.5) - 14

    # Trois étapes
    cw = (W - 2 * M - 24) / 3
    for i, (h_, b_) in enumerate([
        ("Nous captons", "Un simple branchement sur la console de son. Rien à installer chez vous."),
        ("Nous transcrivons", "Le texte se construit en direct ; chaque voix est reconnue et nommée."),
        ("Vous recevez", "Une version révisée et mise en page, aux couleurs de votre organisation."),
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

    y = heading(c, y, "Le résultat", "Fini le texte en un seul bloc")
    box_w = (W - 2 * M - 16) / 2
    top = y
    c.setFillColor(LIGHT)
    c.roundRect(M, top - 172, box_w, 172, 8, stroke=0, fill=1)
    text(c, M + 14, top - 22, "SANS TRANSCR8", 8.5, B, GREY)
    text(c, M + 14, top - 42, "bonjour à tous euh merci d'être là alors aujourd'hui on va parler de "
         "l'insuffisance cardiaque euh oui merci docteur ma question porte sur la posologie est-ce "
         "qu'on ajuste chez le patient âgé alors oui en fait euh on commence plus bas…",
         10, R, GREY, width=box_w - 28, lead=1.5)
    x2 = M + box_w + 16
    c.setFillColor(white)
    c.setStrokeColor(RED)
    c.setLineWidth(1.2)
    c.roundRect(x2, top - 172, box_w, 172, 8, stroke=1, fill=1)
    text(c, x2 + 14, top - 22, "AVEC TRANSCR8", 8.5, B, RED)
    yy = top - 42
    for who, said in [("Dre Sophie Tremblay", "Bonjour à tous, merci d'être là. Aujourd'hui, on va parler "
                                                 "de l'insuffisance cardiaque."),
                      ("Question de la salle 1", "Ma question porte sur la posologie : est-ce qu'on ajuste "
                                                 "chez le patient âgé ?"),
                      ("Dre Sophie Tremblay", "Oui. On commence plus bas et on monte progressivement.")]:
        text(c, x2 + 14, yy, who, 9.5, B)
        yy = text(c, x2 + 14, yy - 14, said, 9.5, R, DARK, width=box_w - 28, lead=1.4) - 6
    footer(c, 1)
    c.showPage()

    # ---------- Page 2 ----------
    c.setFillColor(RED)
    c.rect(0, H - 5, W, 5, stroke=0, fill=1)
    y = heading(c, H - 50, "Ce que vous recevez", "Des livrables prêts à diffuser")
    x = M
    for f, lab in [("pdf_client.png", "PDF à vos couleurs"), ("word_captiv8.png", "Word modifiable")]:
        w = picture(c, IMG / f, x, y - 230, 230)
        text(c, x, y - 246, lab, 10, B, RED)
        x += w + 22
    items = [("PDF et Word", "Mis en page, paginés, avec votre logo."),
             ("Sous-titres", "Fichiers SRT et VTT pour vos vidéos."),
             ("Texte brut", "Pour archiver, indexer ou traduire."),
             ("L'audio", "L'enregistrement complet de la séance.")]
    yy = y - 6
    for h_, b_ in items:
        c.setFillColor(RED)
        c.circle(x + 4, yy + 4, 3.5, stroke=0, fill=1)
        text(c, x + 16, yy, h_, 11, B)
        yy = text(c, x + 16, yy - 15, b_, 9.5, R, GREY, width=W - M - x - 16) - 10
    y -= 275

    y = heading(c, y, "Les résultats escomptés", "Ce que ça change pour vous")
    results = [
        ("Un texte lisible du premier coup", "Paragraphes aérés, ponctuation soignée, nom de "
         "l'intervenant au-dessus de chaque prise de parole."),
        ("Le bon niveau de détail", "Version épurée (sans « euh » ni répétitions) pour lire et "
         "diffuser, ou verbatim (mot à mot) pour les besoins juridiques ou de recherche."),
        ("Le vocabulaire de votre domaine", "Termes techniques, médicaux et noms propres fournis à "
         "l'avance pour être bien écrits."),
        ("Des repères utiles", "Périodes de questions, pauses et changements de conférencier "
         "indiqués dans le texte, avec l'heure si vous le souhaitez."),
        ("Livré rapidement", "Le document est produit dès la fin de la séance, après une passe de "
         "révision automatique."),
        ("Une fiabilité honnête", "Les passages incertains sont repérés plutôt qu'inventés."),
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
    text(c, M + 20, y - 28, "Confidentiel par conception", 14, B, white)
    text(c, M + 20, y - 48, "Tout le traitement se fait sur place, sur notre ordinateur : aucun son ni aucun "
         "texte n'est envoyé sur Internet. Les empreintes vocales ne sont conservées qu'avec "
         "consentement, conformément à la Loi 25.", 9.5, R, HexColor("#d0d0d0"),
         width=W - 2 * M - 40, lead=1.45)
    footer(c, 2)
    c.showPage()
    c.save()
    print(OUT)


if __name__ == "__main__":
    build()
