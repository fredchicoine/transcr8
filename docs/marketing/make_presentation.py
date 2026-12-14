"""Génère docs/marketing/Transcr8_Presentation.pdf (présentation 16:9).

    python docs/marketing/make_presentation.py
"""
from pathlib import Path

from reportlab.lib.colors import HexColor, white
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

HERE = Path(__file__).resolve().parent
IMG = HERE / "img"
LOGO = HERE.parents[1] / "transcr8" / "assets" / "captiv8.png"
OUT = HERE / "Transcr8_Presentation.pdf"

W, H = 960, 540
RED, DARK, GREY, LIGHT = HexColor("#ff0000"), HexColor("#1d1d1b"), HexColor("#6b6b6b"), HexColor("#f4f4f2")
B, R = "Helvetica-Bold", "Helvetica"


def img(c, path, x, y, w=None, h=None, shadow=True):
    ir = ImageReader(str(path))
    iw, ih = ir.getSize()
    if w and not h:
        h = w * ih / iw
    elif h and not w:
        w = h * iw / ih
    else:
        s = min(w / iw, h / ih)
        w, h = iw * s, ih * s
    if shadow:
        c.setFillColor(HexColor("#d9d9d6"))
        c.rect(x + 4, y - 4, w, h, stroke=0, fill=1)
    c.drawImage(ir, x, y, w, h, mask="auto")
    if shadow:
        c.setStrokeColor(HexColor("#cfcfcc"))
        c.setLineWidth(0.5)
        c.rect(x, y, w, h, stroke=1, fill=0)
    return w, h


def text(c, x, y, s, size=14, font=R, color=DARK, lead=1.35, width=None):
    """Texte avec retour à la ligne simple ; renvoie le y suivant."""
    c.setFont(font, size)
    c.setFillColor(color)
    for para in s.split("\n"):
        words, line = para.split(), ""
        for w_ in words:
            t = (line + " " + w_).strip()
            if width and c.stringWidth(t, font, size) > width and line:
                c.drawString(x, y, line)
                y -= size * lead
                line = w_
            else:
                line = t
        c.drawString(x, y, line)
        y -= size * lead
    return y


def frame(c, n, title, kicker=None):
    c.setFillColor(white)
    c.rect(0, 0, W, H, stroke=0, fill=1)
    c.setFillColor(RED)
    c.rect(0, H - 6, W, 6, stroke=0, fill=1)
    if kicker:
        text(c, 56, H - 62, kicker.upper(), 11, B, RED)
    text(c, 56, H - 98, title, 30, B, DARK)
    c.drawImage(ImageReader(str(LOGO)), W - 92, 20, 36, 36, mask="auto")
    text(c, 56, 32, f"Transcr8 · Captiv8      {n}", 9, R, GREY)


def bullet_list(c, x, y, items, width, size=15):
    for head, body in items:
        c.setFillColor(RED)
        c.circle(x + 4, y + 5, 4, stroke=0, fill=1)
        text(c, x + 20, y, head, size, B)
        y = text(c, x + 20, y - size * 1.4, body, size - 2, R, GREY, width=width - 20) - 12
    return y


def card(c, x, y, w, h, head, body, num=None):
    c.setFillColor(LIGHT)
    c.roundRect(x, y, w, h, 10, stroke=0, fill=1)
    c.setFillColor(RED)
    c.rect(x, y + h - 5, w, 5, stroke=0, fill=1)
    ty = y + h - 40
    if num:
        text(c, x + 20, ty, num, 30, B, RED)
        ty -= 34
    text(c, x + 20, ty, head, 16, B)
    text(c, x + 20, ty - 26, body, 12, R, GREY, width=w - 40)


def build():
    c = canvas.Canvas(str(OUT), pagesize=(W, H))
    c.setTitle("Transcr8 — présentation")
    c.setAuthor("Captiv8")

    # 1. Couverture
    c.setFillColor(DARK)
    c.rect(0, 0, W, H, stroke=0, fill=1)
    c.setFillColor(white)
    c.roundRect(64, 330, 110, 110, 16, stroke=0, fill=1)
    c.drawImage(ImageReader(str(LOGO)), 79, 345, 80, 80, mask="auto")
    text(c, 64, 240, "Transcr8", 64, B, white)
    text(c, 64, 196, "Vos conférences, transcrites en direct.", 24, R, white)
    text(c, 64, 166, "Chaque intervenant nommé. Un document prêt à livrer.", 24, R, HexColor("#bdbdbd"))
    c.setFillColor(RED)
    c.rect(64, 120, 60, 5, stroke=0, fill=1)
    text(c, 64, 88, "par Captiv8 · captiv8.live", 13, B, white)
    c.showPage()

    # 2. Avant / après
    frame(c, 2, "Fini le texte en un seul bloc", "Le problème")
    c.setFillColor(LIGHT)
    c.roundRect(56, 90, 400, 330, 10, stroke=0, fill=1)
    text(c, 76, 392, "AVANT", 11, B, GREY)
    text(c, 76, 364, "bonjour à tous euh merci d'être là alors aujourd'hui on va parler de "
         "l'insuffisance cardiaque euh et des nouveaux traitements oui merci docteur ma "
         "question porte sur la posologie est-ce qu'on ajuste chez le patient âgé alors "
         "oui en fait euh on commence plus bas et on monte progressivement…",
         12, R, GREY, width=360, lead=1.5)
    c.setFillColor(white)
    c.setStrokeColor(RED)
    c.setLineWidth(1.5)
    c.roundRect(504, 90, 400, 330, 10, stroke=1, fill=1)
    text(c, 524, 392, "APRÈS, AVEC TRANSCR8", 11, B, RED)
    y = 360
    for who, said in [("Dre Sophie Tremblay · 00:00:04",
                       "Bonjour à tous, merci d'être là. Aujourd'hui, on va parler de "
                       "l'insuffisance cardiaque et des nouveaux traitements."),
                      ("Question de la salle 1 · 00:12:31",
                       "Ma question porte sur la posologie : est-ce qu'on ajuste chez le patient âgé ?"),
                      ("Dre Sophie Tremblay · 00:12:40",
                       "Oui. On commence plus bas et on monte progressivement.")]:
        text(c, 524, y, who, 12, B, DARK)
        y = text(c, 524, y - 20, said, 12, R, DARK, width=360, lead=1.45) - 16
    c.showPage()

    # 3. Trois étapes
    frame(c, 3, "Aussi simple que 1, 2, 3", "Comment ça marche")
    cw = (W - 112 - 40) / 3
    for i, (h_, b_) in enumerate([
        ("Branchez", "La sortie de la console de son entre dans le Mac. On choisit la carte, "
                     "le canal et le format d'enregistrement (WAV ou MP3)."),
        ("Enregistrez", "Le texte apparaît en direct à l'écran, en français, en anglais ou les deux. "
                        "L'opérateur marque les périodes de questions d'un clic ou au Stream Deck."),
        ("Livrez", "Une passe finale plus précise, puis l'export : PDF, Word, texte, "
                   "sous-titres. Le document est prêt à envoyer."),
    ]):
        card(c, 56 + i * (cw + 20), 100, cw, 300, h_, b_, num=f"0{i + 1}")
    c.showPage()

    # 4. Qui parle
    frame(c, 4, "On sait qui parle", "Reconnaissance des voix")
    bullet_list(c, 56, 400, [
        ("Les conférenciers sont nommés automatiquement",
         "Un court enregistrement d'environ 40 secondes suffit pour reconnaître une voix."),
        ("Les questions de la salle sont repérées",
         "Une voix inconnue devient « Question de la salle 1, 2, 3… »."),
        ("Corrigé en direct",
         "On renomme ou on fusionne un intervenant en deux clics, pendant la session."),
        ("Avec consentement",
         "Chaque empreinte vocale est enregistrée avec le consentement de la personne."),
    ], 380)
    img(c, IMG / "app.png", 470, 110, w=440)
    c.showPage()

    # 5. Ce que le client reçoit
    frame(c, 5, "Ce que votre client reçoit", "Les livrables")
    x = 56
    for f, lab in [("pdf_captiv8.png", "PDF"), ("word_captiv8.png", "Word")]:
        img(c, IMG / f, x, 70, h=330)
        text(c, x, 412, lab, 13, B, RED)
        x += 275
    bullet_list(c, 640, 400, [
        ("PDF et Word mis en page", "Prêts à envoyer, avec en-tête et pagination."),
        ("Texte et JSON", "Pour archiver ou réutiliser."),
        ("Sous-titres SRT / VTT", "Pour la vidéo de la conférence."),
        ("L'audio", "WAV ou MP3, plus une copie de sécurité brute."),
    ], 270, size=14)
    c.showPage()

    # 6. Lisibilité
    frame(c, 6, "Lisible dès la première lecture", "Verbatim ou épuré")
    for i, (h_, ex, b_) in enumerate([
        ("Verbatim", "« Alors euh, on commence, on commence plus bas, euh, et on monte. »",
         "Mot à mot, hésitations comprises. Pour les besoins juridiques ou de recherche."),
        ("Épuré", "« Alors, on commence plus bas et on monte. »",
         "Sans hésitations ni répétitions, avec une ponctuation soignée. Pour lire facilement."),
    ]):
        x = 56 + i * 434
        c.setFillColor(LIGHT)
        c.roundRect(x, 190, 414, 220, 10, stroke=0, fill=1)
        text(c, x + 24, 375, h_, 22, B, RED if i else DARK)
        text(c, x + 24, 335, ex, 14, R, DARK, width=366)
        text(c, x + 24, 260, b_, 13, R, GREY, width=366)
    text(c, 56, 140, "Dans les deux cas, le texte est aéré : un paragraphe par idée, de l'espace "
         "entre les phrases, le nom de l'intervenant au-dessus de ce qu'il dit.", 15, R, DARK, width=848)
    c.showPage()

    # 7. Couleurs du client
    frame(c, 7, "Aux couleurs de votre client", "Image de marque")
    img(c, IMG / "pdf_captiv8.png", 56, 70, h=330)
    text(c, 56, 412, "Signature Captiv8", 13, B, RED)
    img(c, IMG / "pdf_client.png", 331, 70, h=330)
    text(c, 331, 412, "Logo et couleur du client", 13, B, HexColor("#1f5fa8"))
    bullet_list(c, 620, 400, [
        ("Le logo du client", "Remplace le nôtre, ou les deux côte à côte."),
        ("La couleur suit le logo", "Les accents du document prennent la couleur du client, automatiquement."),
        ("Mémorisé", "Le logo de chaque client est retenu pour la prochaine fois."),
    ], 290, size=14)
    c.showPage()

    # 8. Confidentialité
    frame(c, 8, "Confidentiel par conception", "Sécurité et Loi 25")
    bullet_list(c, 56, 400, [
        ("100 % local", "Tout se passe sur le Mac. Aucun son ni aucun texte n'est envoyé sur Internet."),
        ("Fonctionne hors ligne", "Pas besoin de réseau dans la salle."),
        ("Données biométriques encadrées", "Consentement écrit, date d'expiration et suppression "
                                           "sur demande des empreintes vocales (Loi 25)."),
        ("Rien ne se perd", "Sauvegarde continue et reprise après une panne de courant ou un plantage."),
    ], 820)
    c.showPage()

    # 9. Fonctions
    frame(c, 9, "Pensé pour le terrain", "En bref")
    feats = [
        ("Bilingue", "Français, anglais, ou les deux dans la même phrase."),
        ("Lexiques", "Termes médicaux et noms propres du client, appris d'une session à l'autre."),
        ("Anti-hallucination", "Le texte douteux est filtré ou signalé, jamais inventé."),
        ("Alarme de signal", "Alerte si le son de la console disparaît."),
        ("Stream Deck", "Démarrer, marquer les questions, pauses : un bouton chacun."),
        ("Mémoire", "Voix, lexiques et corrections conservés d'une session à l'autre."),
    ]
    cw, ch = (W - 112 - 40) / 3, 140
    for i, (h_, b_) in enumerate(feats):
        card(c, 56 + (i % 3) * (cw + 20), 250 - (i // 3) * (ch + 20), cw, ch, h_, b_)
    c.showPage()

    # 10. Contact
    c.setFillColor(DARK)
    c.rect(0, 0, W, H, stroke=0, fill=1)
    c.setFillColor(white)
    c.roundRect(W / 2 - 55, 320, 110, 110, 16, stroke=0, fill=1)
    c.drawImage(ImageReader(str(LOGO)), W / 2 - 40, 335, 80, 80, mask="auto")
    c.setFillColor(white)
    c.setFont(B, 40)
    c.drawCentredString(W / 2, 240, "Parlons de votre prochain événement")
    c.setFont(R, 20)
    c.setFillColor(HexColor("#bdbdbd"))
    c.drawCentredString(W / 2, 200, "Transcription en direct, livrée le jour même.")
    c.setFillColor(RED)
    c.rect(W / 2 - 30, 170, 60, 4, stroke=0, fill=1)
    c.setFont(B, 22)
    c.setFillColor(white)
    c.drawCentredString(W / 2, 128, "captiv8.live")
    c.showPage()
    c.save()
    print(OUT)


if __name__ == "__main__":
    build()
