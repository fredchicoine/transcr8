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


def page_simple(c):
    c.setFillColor(DARK)
    c.rect(0, H - 200, W, 200, stroke=0, fill=1)
    c.setFillColor(white)
    c.roundRect(M, H - 84, 48, 48, 9, stroke=0, fill=1)
    c.drawImage(ImageReader(str(LOGO)), M + 6, H - 78, 36, 36, mask="auto")
    text(c, M, H - 122, t("Préparer votre événement", "Preparing your event"), 28, B, white)
    text(c, M, H - 148, t("Un seul courriel. On s'occupe du reste.", "One email. We take care of the rest."),
         14, R, white)
    c.setFillColor(RED)
    c.rect(M, H - 170, 46, 4, stroke=0, fill=1)

    y = H - 228
    y = text(c, M, y, t("Environ une semaine avant l'événement, envoyez-nous simplement ce que vous avez déjà. "
                        "Rien à installer, rien à enregistrer.",
                        "About a week before the event, just send us what you already have. "
                        "Nothing to install, nothing to record."), 12, R, DARK, width=W - 2 * M, lead=1.5) - 14
    items = [
        (t("La liste des intervenants", "The list of speakers"),
         t("Noms bien écrits, avec la fonction et l'organisation. Le programme de l'événement fait très "
           "bien l'affaire.",
           "Names spelled correctly, with title and organization. The event program works perfectly.")),
        (t("Les mots difficiles", "The difficult words"),
         t("Sigles, noms de produits ou de médicaments, termes techniques. Une simple liste, ou vos "
           "présentations PowerPoint telles quelles.",
           "Acronyms, product or drug names, technical terms. A simple list, or your PowerPoint slides "
           "as they are.")),
        (t("Votre logo", "Your logo"),
         t("Si vous voulez les documents à vos couleurs. PNG ou JPG.",
           "If you want the documents in your colours. PNG or JPG.")),
    ]
    for i, (h, b) in enumerate(items):
        box(c, M, y, W - 2 * M, 82)
        c.setFillColor(RED)
        c.circle(M + 34, y - 41, 17, stroke=0, fill=1)
        text(c, M + 28.5, y - 47, str(i + 1), 17, B, white)
        text(c, M + 66, y - 30, h, 13.5, B)
        text(c, M + 66, y - 50, b, 10.5, R, GREY, width=W - 2 * M - 86)
        y -= 90
    text(c, M, y - 2, t("Tout est facultatif : plus vous en envoyez, plus le résultat est juste.",
                        "Everything is optional: the more you send, the more accurate the result."),
         10.5, I, RED, width=W - 2 * M)
    y -= 26

    box(c, M, y, W - 2 * M, 150, fill=DARK, accent=False)
    text(c, M + 20, y - 28, t("Et nous, on s'occupe de…", "And we take care of…"), 14, B, white)
    yy = y - 52
    for line in [
        t("Reconnaître les voix : chaque conférencier dit quelques phrases au micro pendant le test de son. "
          "30 secondes, avec son accord.",
          "Recognizing voices: each speaker says a few sentences into the microphone during the sound check. "
          "30 seconds, with their consent."),
        t("Nommer chaque intervenant dans le texte, y compris les questions de la salle.",
          "Naming every speaker in the text, including questions from the floor."),
        t("Vous livrer le document mis en page à la fin de la séance.",
          "Delivering the formatted document at the end of the session."),
    ]:
        c.setFillColor(RED)
        c.circle(M + 26, yy + 3.5, 2.8, stroke=0, fill=1)
        yy = text(c, M + 38, yy, line, 10.5, R, HexColor("#e0e0e0"), width=W - 2 * M - 60, lead=1.45) - 6
    text(c, M + 20, y - 136, t("Une question ? captiv8.live", "Questions? captiv8.live"), 10.5, B, white)
    footer(c, 1, 1)


def build(lang):
    global LANG
    LANG = lang
    out = HERE / ("Transcr8_Guide_preparation_client.pdf" if lang == "fr" else "Transcr8_Client_preparation_guide.pdf")
    c = canvas.Canvas(str(out), pagesize=letter)
    c.setTitle(t("Transcr8 — Guide de préparation client", "Transcr8 — Client preparation guide"))
    c.setAuthor("Captiv8")
    for p in (page_simple,):
        p(c)
        c.showPage()
    c.save()
    print(out)


if __name__ == "__main__":
    build("fr")
    build("en")
    print(make_template(HERE / "Transcr8_Preparation.xlsx"))   # facultatif, pour les gros événements
