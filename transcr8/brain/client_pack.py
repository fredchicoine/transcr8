"""Dossier client standard : ce que le client prépare et que Transcr8 importe en une fois.

Structure attendue (les noms de sous-dossiers sont indicatifs, tout est cherché partout) :

    Client_Evenement/
        Transcr8_Preparation.xlsx    ← classeur modèle rempli
        Voix/NOM_Prenom.m4a          ← enregistrements vocaux (fiche conférencier)
        Logo/logo.png                ← logo du client (PNG ou JPG)
        Documents/…                  ← programme, présentations, glossaires

Les glossaires (.txt, .csv, .docx, .xlsx) dont le nom contient « lexique », « glossaire »,
« glossary », « lexicon » ou « termes » sont ajoutés au lexique du client.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

AUDIO = {".wav", ".mp3", ".m4a", ".aiff", ".aif", ".flac", ".caf", ".aac"}
IMAGES = {".png", ".jpg", ".jpeg"}
GLOSS = re.compile(r"lexique|lexicon|glossaire|glossary|termes|terms", re.I)

SHEET_EVENT, SHEET_SPK, SHEET_LEX = "1 - Événement", "2 - Intervenants", "3 - Lexique"
EVENT_FIELDS = [  # (clé, libellé FR / EN, exemple)
    ("client", "Organisation cliente / Client organization", "Réseau cardiologie Montréal"),
    ("title", "Titre de l'événement / Event title", "Colloque de cardiologie 2026"),
    ("date", "Date(s)", "2026-05-14"),
    ("place", "Lieu / Venue", "Palais des congrès, Montréal"),
    ("language", "Langue(s) : fr, en ou fr+en / Language(s)", "fr+en"),
    ("mode", "Texte épuré ou verbatim / Clean or verbatim", "épuré"),
    ("formats", "Formats voulus / Formats wanted", "PDF, Word, sous-titres"),
    ("deadline", "Livraison souhaitée / Delivery wanted", "Le jour même"),
    ("contact", "Personne-ressource (nom, courriel, tél.) / Contact", ""),
    ("notes", "Remarques / Notes", ""),
]
SPK_HEAD = ["Prénom / First name", "Nom / Last name", "Fonction / Title", "Organisation",
            "Langue / Language", "Heure ou bloc / Time slot", "Voix envoyée ? / Voice sent?",
            "Consentement voix (oui/non) / Voice consent"]
LEX_HEAD = ["Terme (orthographe exacte) / Term (exact spelling)", "Remarque / Note (optionnel)"]


@dataclass
class SpeakerInfo:
    first: str
    last: str
    role: str = ""
    organization: str = ""
    language: str = ""
    consent: str = ""

    @property
    def name(self) -> str:
        return f"{self.first} {self.last}".strip()

    @property
    def file_stem(self) -> str:
        return f"{self.last.upper()}_{self.first}".replace(" ", "-")


@dataclass
class ClientPack:
    folder: Path
    event: dict = field(default_factory=dict)
    speakers: list[SpeakerInfo] = field(default_factory=list)
    terms: list[str] = field(default_factory=list)
    voices: list[Path] = field(default_factory=list)
    logo: Path | None = None
    documents: list[Path] = field(default_factory=list)
    workbook: Path | None = None
    warnings: list[str] = field(default_factory=list)

    @property
    def client(self) -> str:
        return (self.event.get("client") or self.folder.name).strip()

    @property
    def lexicon_name(self) -> str:
        return f"Client — {self.client}"

    def language_code(self) -> str:
        v = (self.event.get("language") or "").lower()
        has_fr, has_en = "fr" in v or "fran" in v, "en" in v or "ang" in v
        return "auto" if has_fr == has_en else ("en" if has_en else "fr")

    def all_terms(self) -> list[str]:
        """Lexique + noms, fonctions et organisations des intervenants + client (sans doublons)."""
        out = list(self.terms)
        for s in self.speakers:
            out += [s.name, s.organization]
        out.append(self.client)
        seen, res = set(), []
        for t in out:
            t = (t or "").strip()
            if t and t.lower() not in seen:
                seen.add(t.lower())
                res.append(t)
        return res

    def missing_voices(self) -> list[SpeakerInfo]:
        stems = {_norm(p.stem) for p in self.voices}
        return [s for s in self.speakers if _norm(s.file_stem) not in stems
                and not any(_norm(s.last) in st and _norm(s.first) in st for st in stems)]

    def summary(self) -> str:
        lines = [f"Client : {self.client}"]
        if self.event.get("title"):
            lines.append(f"Événement : {self.event['title']}")
        lines.append(f"Intervenants listés : {len(self.speakers)}")
        lines.append(f"Enregistrements vocaux : {len(self.voices)}")
        lines.append(f"Termes pour le lexique : {len(self.all_terms())}")
        lines.append(f"Logo : {self.logo.name if self.logo else 'aucun'}")
        if self.documents:
            lines.append(f"Documents de référence : {len(self.documents)}")
        miss = self.missing_voices()
        if miss:
            lines.append("Voix manquantes : " + ", ".join(s.name for s in miss))
        lines += [f"⚠ {w}" for w in self.warnings]
        return "\n".join(lines)


def _norm(s: str) -> str:
    import unicodedata
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]", "", s)


def _cell(v) -> str:
    if v is None:
        return ""
    if hasattr(v, "strftime"):
        return v.strftime("%Y-%m-%d")
    return str(v).strip()


def _data_rows(ws, ncols: int):
    """Lignes de données : saute les titres, en-têtes et lignes d'exemple (commençant par « ex. »)."""
    started = False
    for row in ws.iter_rows(values_only=True):
        vals = [_cell(v) for v in (list(row) + [None] * ncols)[:ncols]]
        if not started:
            if vals[0].lower().startswith(("prénom", "terme", "champ")):
                started = True
            continue
        if not any(vals) or vals[0].lower().startswith(("ex.", "e.g.", "#")):
            continue
        yield vals


def read_workbook(path: Path, pack: ClientPack) -> None:
    from openpyxl import load_workbook
    wb = load_workbook(path, read_only=True, data_only=True)
    names = {ws.title: ws for ws in wb.worksheets}
    if SHEET_EVENT in names:
        labels = {lab: key for key, lab, _ in EVENT_FIELDS}
        for row in names[SHEET_EVENT].iter_rows(values_only=True):
            if row and len(row) > 1 and _cell(row[0]) in labels and _cell(row[1]):
                pack.event[labels[_cell(row[0])]] = _cell(row[1])
    if SHEET_SPK in names:
        for v in _data_rows(names[SHEET_SPK], len(SPK_HEAD)):
            if v[0] or v[1]:
                pack.speakers.append(SpeakerInfo(v[0], v[1], v[2], v[3], v[4], v[7]))
    if SHEET_LEX in names:
        pack.terms += [v[0] for v in _data_rows(names[SHEET_LEX], 2) if v[0]]
    wb.close()


def read_pack(folder: Path) -> ClientPack:
    from transcr8.brain.store import read_terms
    folder = Path(folder)
    pack = ClientPack(folder)
    files = sorted(p for p in folder.rglob("*") if p.is_file() and not p.name.startswith((".", "~$")))
    for p in files:
        ext = p.suffix.lower()
        if ext in AUDIO:
            pack.voices.append(p)
        elif ext in IMAGES:
            if pack.logo is None or "logo" in p.name.lower():
                pack.logo = p
        elif ext == ".xlsx" and pack.workbook is None and _is_template(p):
            pack.workbook = p
            try:
                read_workbook(p, pack)
            except Exception as e:   # classeur abîmé : on continue avec le reste
                pack.warnings.append(f"{p.name} illisible ({e})")
        elif ext in (".txt", ".csv", ".docx", ".xlsx") and GLOSS.search(p.stem):
            try:
                pack.terms += read_terms(p)
            except Exception as e:
                pack.warnings.append(f"{p.name} illisible ({e})")
        elif ext in (".pdf", ".pptx", ".key", ".docx", ".doc", ".xlsx"):
            pack.documents.append(p)
    if pack.workbook is None:
        pack.warnings.append("Pas de classeur : ajoutez les noms et les mots difficiles dans Cerveau > Lexiques")
    for s in pack.speakers:
        if s.consent and s.consent.lower().startswith(("non", "no")):
            pack.warnings.append(f"{s.name} : pas de consentement pour la voix (sera « Intervenant » nommé à la main)")
    return pack


def _is_template(p: Path) -> bool:
    try:
        from openpyxl import load_workbook
        wb = load_workbook(p, read_only=True)
        ok = SHEET_SPK in wb.sheetnames
        wb.close()
        return ok
    except Exception:
        return False


# ---------------------------------------------------------------- modèle Excel
def make_template(path: Path) -> Path:
    """Crée le classeur à remplir par le client (FR/EN)."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.worksheet.datavalidation import DataValidation

    red, dark, light = "FF0000", "1D1D1B", "F4F4F2"
    title_f = Font(bold=True, size=16, color="FFFFFF")
    head_f = Font(bold=True, color="FFFFFF")
    note_f = Font(italic=True, color="6B6B6B")
    ex_f = Font(italic=True, color="9A9A96")
    fill_dark = PatternFill("solid", fgColor=dark)
    fill_red = PatternFill("solid", fgColor=red)
    fill_light = PatternFill("solid", fgColor=light)
    thin = Border(bottom=Side(style="thin", color="D9D9D6"))
    wrap = Alignment(wrap_text=True, vertical="top")

    def banner(ws, text, note, width):
        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=width)
        ws.cell(1, 1, text).font = title_f
        for c in range(1, width + 1):
            ws.cell(1, c).fill = fill_dark
            ws.cell(2, c).fill = fill_red
        ws.row_dimensions[1].height = 32
        ws.row_dimensions[2].height = 4
        ws.merge_cells(start_row=3, start_column=1, end_row=3, end_column=width)
        ws.cell(3, 1, note).font = note_f
        ws.cell(3, 1).alignment = wrap
        ws.row_dimensions[3].height = 46

    def header(ws, row, cols):
        for i, h in enumerate(cols, 1):
            c = ws.cell(row, i, h)
            c.font, c.fill, c.alignment = head_f, fill_dark, wrap
        ws.row_dimensions[row].height = 32
        ws.freeze_panes = ws.cell(row + 1, 1)

    wb = Workbook()
    ws = wb.active
    ws.title = SHEET_EVENT
    banner(ws, "Transcr8 · Captiv8 — Préparation / Preparation",
           "Remplissez la colonne B. Les lignes grises en italique sont des exemples.\n"
           "Fill in column B. Grey italic text shows examples.", 3)
    header(ws, 5, ["Champ / Field", "Votre réponse / Your answer", "Exemple / Example"])
    for i, (_, lab, ex) in enumerate(EVENT_FIELDS, 6):
        ws.cell(i, 1, lab).font = Font(bold=True)
        ws.cell(i, 2).fill = fill_light
        ws.cell(i, 3, ex).font = ex_f
        for c in range(1, 4):
            ws.cell(i, c).border = thin
            ws.cell(i, c).alignment = wrap
        ws.row_dimensions[i].height = 22
    for col, w in zip("ABC", (44, 46, 34)):
        ws.column_dimensions[col].width = w

    ws = wb.create_sheet(SHEET_SPK)
    banner(ws, "Intervenants / Speakers",
           "Une ligne par personne qui prendra la parole au micro (conférenciers, animateurs, panélistes). "
           "Écrivez les noms exactement comme ils doivent apparaître.\n"
           "One row per person who will speak (speakers, hosts, panelists), spelled exactly as it should appear.",
           len(SPK_HEAD))
    header(ws, 5, SPK_HEAD)
    ex = ["ex. Julie", "Bélanger", "Cardiologue", "CHUM", "fr", "9 h 00 – Bloc 1", "oui", "oui"]
    for i, v in enumerate(ex, 1):
        ws.cell(6, i, v).font = ex_f
    for r in range(7, 57):
        for c in range(1, len(SPK_HEAD) + 1):
            ws.cell(r, c).border = thin
    for col, w in zip("ABCDEFGH", (18, 20, 26, 28, 14, 20, 16, 20)):
        ws.column_dimensions[col].width = w
    for col, opts in (("E", '"fr,en,fr+en"'), ("G", '"oui,non"'), ("H", '"oui,non"')):
        dv = DataValidation(type="list", formula1=opts, allow_blank=True)
        ws.add_data_validation(dv)
        dv.add(f"{col}7:{col}56")

    ws = wb.create_sheet(SHEET_LEX)
    banner(ws, "Lexique / Glossary",
           "Un terme par ligne : noms de médicaments, sigles, produits, noms propres, mots techniques. "
           "Vous pouvez aussi coller une liste existante.\n"
           "One term per row: drug names, acronyms, products, proper names, technical words. "
           "You may paste an existing list.", 2)
    header(ws, 5, LEX_HEAD)
    for i, (t, n) in enumerate([("ex. Xarelto", "médicament"), ("ex. FA", "fibrillation auriculaire"),
                                ("ex. CHUM", "Centre hospitalier de l'Université de Montréal")], 6):
        ws.cell(i, 1, t).font = ex_f
        ws.cell(i, 2, n).font = ex_f
    for r in range(9, 309):
        ws.cell(r, 1).border = thin
    ws.column_dimensions["A"].width = 46
    ws.column_dimensions["B"].width = 50

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path
