"""Fiche d'instructions PDF à envoyer aux conférenciers (FR/EN)."""
from __future__ import annotations

from pathlib import Path
from xml.sax.saxutils import escape

from transcr8.config import asset
from transcr8.brain.enrollment import CONSENT_EN, CONSENT_FR, REF_EN, REF_FR


def write_fiche(path: Path) -> Path:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import LETTER
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Image, PageBreak, Paragraph as P, SimpleDocTemplate, Spacer, Table, TableStyle

    ss = getSampleStyleSheet()
    body = ParagraphStyle("b", parent=ss["BodyText"], fontSize=11, leading=15)
    quote = ParagraphStyle("q", parent=body, leftIndent=12, backColor=colors.HexColor("#f3f4f6"),
                           borderPadding=8, spaceBefore=6, spaceAfter=10, fontName="Helvetica-Oblique")

    def section(lang: str) -> list:
        fr = lang == "fr"
        e = escape
        s = [Image(str(asset("captiv8_256.png")), width=2.2 * cm, height=2.2 * cm),
             P("Transcr8 — " + ("Enregistrement de votre voix" if fr else "Voice registration"), ss["Title"]),
             P(e("Pourquoi ? Pour que votre nom apparaisse correctement dans la transcription de la séance, "
                 "au lieu de « Intervenant 1 »." if fr else
                 "Why? So your name appears correctly in the session transcript instead of \"Speaker 1\"."), body),
             Spacer(1, 8), P("Comment" if fr else "How", ss["Heading2"])]
        steps = ([
            "Dans une pièce calme, ouvrez l'app <b>Dictaphone</b> (iPhone) ou <b>Enregistreur</b> (Android).",
            "Tenez le téléphone à environ 20 cm de votre bouche. Parlez normalement.",
            "Lisez le texte ci-dessous en entier (environ 40 secondes), une seule personne à la fois.",
            "Nommez le fichier <b>NOM_Prenom</b> (ex. BELANGER_Julie) et envoyez-le à l'organisateur.",
        ] if fr else [
            "In a quiet room, open the <b>Voice Memos</b> (iPhone) or <b>Recorder</b> (Android) app.",
            "Hold the phone about 20 cm (8 in) from your mouth. Speak normally.",
            "Read the whole text below (about 40 seconds). One person only.",
            "Name the file <b>LASTNAME_Firstname</b> (e.g. BELANGER_Julie) and send it to the organizer.",
        ])
        for i, st in enumerate(steps, 1):
            s.append(P(f"{i}. {st}", body))
        s += [Spacer(1, 8), P("Texte à lire" if fr else "Text to read", ss["Heading2"])]
        s.append(P(e("1. « Je m'appelle [Prénom Nom], j'épelle : [N-O-M]. Je suis [fonction] chez [organisation]. »"
                     if fr else "1. \"Je m'appelle [First Last], j'épelle : [L-A-S-T]. Je suis [title] chez "
                     "[organization].\" (or in English: \"My name is…, I spell… I am … at …\")"), quote))
        s.append(P(e(f"2. « {CONSENT_FR} »" if fr else f"2. \"{CONSENT_EN}\" ({CONSENT_FR})"), quote))
        s.append(P(e(f"3. « {REF_FR} »"), quote))
        s.append(P(e(f"4. « My name is [Prénom Nom]. {REF_EN} »" if fr else f"4. \"My name is [First Last]. {REF_EN}\""), quote))
        s += [Spacer(1, 6), P("Confidentialité" if fr else "Privacy", ss["Heading2"]),
              P(e("Votre empreinte vocale est une donnée biométrique. Elle est traitée uniquement sur l'ordinateur "
                  "de l'organisateur, n'est jamais envoyée sur internet, sert seulement à vous identifier dans les "
                  "transcriptions et est supprimée sur demande ou à la date convenue." if fr else
                  "Your voiceprint is biometric data. It is processed only on the organizer's computer, never sent "
                  "over the internet, used only to identify you in transcripts, and deleted on request or on the "
                  "agreed date."), body)]
        t = Table([["• " + ("Pièce calme" if fr else "Quiet room"), "• " + ("Une seule voix" if fr else "One voice"),
                    "• " + ("Au moins 30 s" if fr else "At least 30 s")]], colWidths=[5.5 * cm] * 3)
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#e8f5e9")),
                               ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#a5d6a7")),
                               ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
        s += [Spacer(1, 12), t]
        return s

    doc = SimpleDocTemplate(str(path), pagesize=LETTER, leftMargin=2 * cm, rightMargin=2 * cm,
                            topMargin=1.8 * cm, bottomMargin=1.8 * cm, title="Transcr8 — Fiche conférencier", author="Captiv8")
    doc.build(section("fr") + [PageBreak()] + section("en"))
    return path
