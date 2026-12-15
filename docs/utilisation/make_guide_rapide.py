"""Génère le guide rapide d'utilisation de Transcr8 (FR et EN), 2 pages.

    python docs/utilisation/make_guide_rapide.py
"""
import sys
from pathlib import Path

from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import letter
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "docs" / "client"))
import make_guide as g  # noqa: E402  (mêmes couleurs et mêmes outils que le guide client)

W, H, M = g.W, g.H, g.M
RED, DARK, GREY, LIGHT = g.RED, g.DARK, g.GREY, g.LIGHT
B, R, I = g.B, g.R, g.I
APP_IMG = ROOT / "docs" / "marketing" / "img" / "app.png"
LANG = "fr"


def t(fr, en):
    return en if LANG == "en" else fr


def footer(c, n):
    c.setFillColor(RED)
    c.rect(0, 0, W, 4, stroke=0, fill=1)
    c.drawImage(ImageReader(str(g.LOGO)), W - M - 20, 16, 20, 20, mask="auto")
    g.text(c, M, 23, t("Guide rapide · Transcr8 par Captiv8 · captiv8.live",
                       "Quick guide · Transcr8 by Captiv8 · captiv8.live") + f"      {n} / 2", 8, R, GREY)


def step_block(c, y, num, title, lines, h):
    """Une étape : pastille numérotée, titre, puis lignes « action|détail »."""
    g.box(c, M, y, W - 2 * M, h)
    c.setFillColor(RED)
    c.circle(M + 30, y - 28, 15, stroke=0, fill=1)
    g.text(c, M + 25.5 if num < 10 else M + 21, y - 33.5, str(num), 15, B, white)
    g.text(c, M + 56, y - 34, title, 15, B)
    yy = y - 58
    for ln in lines:
        head, _, body = ln.partition("|")
        c.setFillColor(RED)
        c.circle(M + 62, yy + 3.5, 2.5, stroke=0, fill=1)
        c.setFont(B, 10.5)
        c.setFillColor(DARK)
        c.drawString(M + 72, yy, head)
        hw = c.stringWidth(head + "  ", B, 10.5)
        yy = g.text(c, M + 72 + hw, yy, body, 10.5, R, GREY, width=W - 2 * M - 92 - hw) - 4
    return y - h - 10


def key(s):
    return s


def page1(c):
    c.setFillColor(DARK)
    c.rect(0, H - 170, W, 170, stroke=0, fill=1)
    c.setFillColor(white)
    c.roundRect(M, H - 76, 44, 44, 9, stroke=0, fill=1)
    c.drawImage(ImageReader(str(g.LOGO)), M + 6, H - 70, 32, 32, mask="auto")
    g.text(c, M, H - 112, t("Faire fonctionner Transcr8", "Running Transcr8"), 27, B, white)
    g.text(c, M, H - 136, t("4 étapes. Tout se passe sur le Mac, rien n'est envoyé sur Internet.",
                            "4 steps, all on the Mac. Menus are in French, written as you will see them."),
           12.5, R, white)
    c.setFillColor(RED)
    c.rect(M, H - 154, 46, 4, stroke=0, fill=1)

    y = H - 192
    y = step_block(c, y, 1, t("Installer (une seule fois)", "Install (once)"), [
        t("Télécharger :|sur GitHub, bouton vert « Code » puis « Download ZIP ». Décompressez.",
          "Download:|on GitHub, green “Code” button, then “Download ZIP”. Unzip it."),
        t("Installer :|clic droit sur « Installer Transcr8.command » puis « Ouvrir ». Attendez 10 à 30 min.",
          "Install:|right-click “Installer Transcr8.command”, then “Open”. Wait 10 to 30 min."),
        t("Micro :|au premier enregistrement, cliquez « Autoriser ».",
          "Microphone:|on the first recording, click “Allow”."),
        t("Mettre à jour :|menu Aide > Rechercher une mise à jour. C'est tout.",
          "Update:|menu Aide > Rechercher une mise à jour. That's it."),
    ], 152)

    y = step_block(c, y, 2, t("Avant la session (5 minutes)", "Before the session (5 minutes)"), [
        t("Brancher :|la sortie de la console dans la carte de son du Mac.",
          "Connect:|the mixing console output into the Mac's sound card."),
        t("Nouvelle session :|Cmd + N. Titre de l'événement et nom du client.",
          "New session:|Cmd + N. Event title and client name."),
        t("Entrée :|choisissez la carte de son et le canal. Le vumètre doit bouger quand on parle.",
          "Input:|pick the sound card and the channel. The meter must move when someone speaks."),
        t("Voix :|au test de son, menu Cerveau > Enregistrer un intervenant au micro (30 s par personne).",
          "Voices:|during the sound check, menu Cerveau > Enregistrer un intervenant au micro (30 s each)."),
        t("Mots difficiles :|menu Cerveau > Lexiques, ou Importer un dossier client.",
          "Difficult words:|menu Cerveau > Lexiques, or Importer un dossier client."),
    ], 170)

    if APP_IMG.is_file():
        iw = W - 2 * M
        ih = iw * 908 / 1440
        ih = min(ih, y - 52)
        iw2 = ih * 1440 / 908
        c.drawImage(ImageReader(str(APP_IMG)), M + (iw - iw2) / 2, y - ih, iw2, ih, mask="auto")
    footer(c, 1)


def page2(c):
    g.top(c)
    y = H - 40
    y = step_block(c, y, 3, t("Pendant la session", "During the session"), [
        t("Démarrer :|gros bouton rouge « ENREGISTRER » (ou le Stream Deck).",
          "Start:|big red “ENREGISTRER” button (or the Stream Deck)."),
        t("Le texte arrive en direct,|chaque intervenant dans sa couleur.",
          "Text appears live,|each speaker in their own colour."),
        t("Questions :|F1 au début de la période de questions, F2 à la fin.",
          "Q&A:|F1 when the Q&A starts, F2 when it ends."),
        t("Un nom à corriger ?|Double-clic sur le nom à gauche. Tout le texte suit.",
          "Wrong name?|Double-click the name on the left. The whole text follows."),
        t("Sous-titres à l'écran :|Cmd + T (fond noir ou vert pour le switcher).",
          "On-screen captions:|Cmd + T (black or green background for the switcher)."),
    ], 170)

    y = step_block(c, y, 4, t("Après la session", "After the session"), [
        t("Arrêter :|même bouton. La passe finale (plus précise) se lance seule : attendez la barre.",
          "Stop:|same button. The final, more accurate pass starts on its own: wait for the bar."),
        t("Corriger :|double-clic sur une phrase. Cmd + R pour réécouter, Cmd + F pour remplacer partout.",
          "Correct:|double-click a sentence. Cmd + R to listen again, Cmd + F to replace everywhere."),
        t("Exporter :|Cmd + E. Cochez PDF, Word, SRT… Logo du client si voulu.",
          "Export:|Cmd + E. Tick PDF, Word, SRT… Client logo if wanted."),
        t("En prime :|menu Fichier > Résumé, ou Traduire (FR ↔ EN).",
          "Bonus:|menu Fichier > Résumé, or Traduire (FR ↔ EN)."),
    ], 152)

    g.box(c, M, y, W - 2 * M, 176, fill=DARK, accent=False)
    g.text(c, M + 20, y - 28, t("Si quelque chose ne va pas", "If something goes wrong"), 14, B, white)
    yy = y - 54
    for head, body in [
        (t("Alarme « perte de signal »", "“Signal lost” alarm"),
         t("plus de son de la console : vérifiez le câble et le canal.",
           "no sound from the console: check the cable and the channel.")),
        (t("Carte de son débranchée", "Sound card unplugged"),
         t("rebranchez-la : Transcr8 se reconnecte seul, le temps reste juste.",
           "plug it back in: Transcr8 reconnects on its own, timing stays right.")),
        (t("Mac trop chaud", "Mac too hot"),
         t("branchez-le, dégagez les côtés, fermez les autres applications.",
           "plug it in, clear the sides, close other apps.")),
        (t("Transcr8 a planté", "Transcr8 crashed"),
         t("rouvrez-le : la session est récupérée.", "reopen it: the session is recovered.")),
        (t("Autre problème", "Anything else"),
         t("Aide > Créer un rapport pour le soutien technique, et envoyez-le à Captiv8.",
           "Aide > Créer un rapport pour le soutien technique, and send it to Captiv8.")),
    ]:
        c.setFillColor(RED)
        c.circle(M + 26, yy + 3.5, 2.6, stroke=0, fill=1)
        c.setFont(B, 10.5)
        c.setFillColor(white)
        c.drawString(M + 36, yy, head)
        hw = c.stringWidth(head + "  ", B, 10.5)
        yy = g.text(c, M + 36 + hw, yy, body, 10.5, R, HexColor("#d6d6d6"), width=W - 2 * M - 56 - hw) - 6
    y -= 190

    c.setFillColor(LIGHT)
    c.roundRect(M, y - 92, W - 2 * M, 92, 8, stroke=0, fill=1)
    g.text(c, M + 18, y - 26, t("Raccourcis utiles", "Handy shortcuts"), 12.5, B)
    rows = [("Cmd + N", t("nouvelle session", "new session")), ("Cmd + E", t("exporter", "export")),
            ("Cmd + F", t("rechercher / remplacer", "find / replace")), ("Cmd + T", t("sous-titres", "captions")),
            ("F1 / F2", t("début / fin des questions", "Q&A start / end")), ("F3 / F4", t("pause / reprise", "pause / resume"))]
    for i, (k, v) in enumerate(rows):
        x = M + 18 + (i % 3) * ((W - 2 * M - 36) / 3)
        yy = y - 52 - (i // 3) * 22
        c.setFont(B, 10.5)
        c.setFillColor(RED)
        c.drawString(x, yy, k)
        g.text(c, x + c.stringWidth(k + "  ", B, 10.5), yy, v, 10, R, DARK)
    footer(c, 2)


def build(lang):
    global LANG
    LANG = lang
    g.LANG = lang
    out = HERE / ("Transcr8_Guide_rapide.pdf" if lang == "fr" else "Transcr8_Quick_guide.pdf")
    c = canvas.Canvas(str(out), pagesize=letter)
    c.setTitle(t("Transcr8 — Guide rapide", "Transcr8 — Quick guide"))
    c.setAuthor("Captiv8")
    for p in (page1, page2):
        p(c)
        c.showPage()
    c.save()
    print(out)


if __name__ == "__main__":
    build("fr")
    build("en")
