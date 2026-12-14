"""Boîtes de dialogue de Transcr8."""
from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

from PySide6.QtCore import QDate, Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDateEdit, QDialog, QDialogButtonBox,
                               QDoubleSpinBox, QFileDialog, QFormLayout, QHBoxLayout, QHeaderView,
                               QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMessageBox, QPlainTextEdit, QPushButton, QSpinBox, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from transcr8.brain.enrollment import SCRIPT_FR
from transcr8.export.writers import EXPORTERS, ExportOptions

LANGS = [("Français + anglais (détection auto)", "auto"), ("Français seulement", "fr"),
         ("Anglais seulement", "en")]


def _buttons(dlg: QDialog, ok_text: str = "OK") -> QDialogButtonBox:
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    bb.button(QDialogButtonBox.Ok).setText(ok_text)
    bb.button(QDialogButtonBox.Cancel).setText("Annuler")
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    return bb


class NewSessionDialog(QDialog):
    def __init__(self, lexicons: list[str], active: list[str], language: str, parent=None,
                 defaults: dict | None = None):
        super().__init__(parent)
        self.setWindowTitle("Nouvelle session")
        self.setMinimumWidth(460)
        f = QFormLayout(self)
        self.title = QLineEdit()
        self.title.setPlaceholderText("ex. Colloque de cardiologie — bloc 2")
        self.client = QLineEdit()
        self.place = QLineEdit()
        self.lang = QComboBox()
        for label, code in LANGS:
            self.lang.addItem(label, code)
        self.lang.setCurrentIndex([c for _, c in LANGS].index(language) if language in dict((c, 1) for _, c in LANGS) else 0)
        self.lex = QListWidget()
        for name in lexicons:
            if name == "Noms des intervenants":
                continue
            it = QListWidgetItem(name)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if name in active else Qt.Unchecked)
            self.lex.addItem(it)
        self.lex.setMaximumHeight(130)
        f.addRow("Titre", self.title)
        f.addRow("Client", self.client)
        f.addRow("Lieu", self.place)
        f.addRow("Langue", self.lang)
        f.addRow("Lexiques actifs", self.lex)
        d = defaults or {}   # pré-rempli par le dernier dossier client importé
        self.title.setText(d.get("title", ""))
        self.client.setText(d.get("client", ""))
        self.place.setText(d.get("place", ""))
        f.addRow(_buttons(self, "Créer"))

    def values(self) -> dict:
        lex = [self.lex.item(i).text() for i in range(self.lex.count())
               if self.lex.item(i).checkState() == Qt.Checked]
        return {"title": self.title.text().strip() or "Session", "client": self.client.text().strip(),
                "place": self.place.text().strip(), "language": self.lang.currentData(), "lexicons": lex}


class SegmentDialog(QDialog):
    """Modifier un passage : texte, intervenant, et apprendre une correction."""

    def __init__(self, seg, speakers: list, parent=None, play=None):
        super().__init__(parent)
        self.setWindowTitle("Modifier le passage")
        self._play = play
        self.setMinimumWidth(560)
        v = QVBoxLayout(self)
        self.text = QPlainTextEdit(seg.text)
        self.speaker = QComboBox()
        for sp in speakers:
            self.speaker.addItem(sp.name, sp.id)
        idx = self.speaker.findData(seg.speaker)
        self.speaker.setCurrentIndex(max(0, idx))
        f = QFormLayout()
        f.addRow("Intervenant", self.speaker)
        v.addLayout(f)
        if play is not None:
            row = QHBoxLayout()
            b = QPushButton("▶  Écouter le passage   (⌘ R)")
            b.clicked.connect(lambda: self._play(False))
            b.setShortcut("Ctrl+R")
            s = QPushButton("■  Arrêter")
            s.clicked.connect(lambda: self._play(True))
            row.addWidget(b)
            row.addWidget(s)
            row.addStretch(1)
            v.addLayout(row)
            if seg.flagged:          # passage douteux : on l'entend tout de suite
                QTimer.singleShot(250, lambda: self._play(False))
        v.addWidget(QLabel("Texte (verbatim) — le mode épuré est recalculé automatiquement :"))
        v.addWidget(self.text)
        box = QHBoxLayout()
        self.wrong = QLineEdit()
        self.wrong.setPlaceholderText("mot mal reconnu")
        self.right = QLineEdit()
        self.right.setPlaceholderText("bonne orthographe")
        box.addWidget(QLabel("Apprendre :"))
        box.addWidget(self.wrong)
        box.addWidget(QLabel("→"))
        box.addWidget(self.right)
        v.addLayout(box)
        v.addWidget(QLabel("La correction apprise sera appliquée partout, dans cette session et les suivantes.",
                           objectName="muted"))
        v.addWidget(_buttons(self, "Enregistrer"))

    def done(self, r):
        if self._play is not None:
            self._play(True)
        super().done(r)

    def values(self) -> dict:
        return {"text": self.text.toPlainText().strip(), "speaker": self.speaker.currentData(),
                "learn": (self.wrong.text().strip(), self.right.text().strip())}


class SpeakerDialog(QDialog):
    def __init__(self, sp, can_save_voice: bool, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Intervenant")
        self.setMinimumWidth(440)
        f = QFormLayout(self)
        self.name = QLineEdit(sp.name if not sp.is_unknown else "")
        self.name.setPlaceholderText(sp.name)
        self.role = QLineEdit(sp.role)
        self.org = QLineEdit(sp.organization)
        f.addRow("Nom", self.name)
        f.addRow("Fonction", self.role)
        f.addRow("Organisation", self.org)
        self.save_voice = QCheckBox("Ajouter cette voix au cerveau (reconnaissance aux prochaines sessions)")
        self.consent = QCheckBox("J'ai obtenu le consentement de cette personne")
        self.save_voice.setEnabled(can_save_voice and not sp.voice_id)
        self.consent.setEnabled(False)
        self.save_voice.toggled.connect(self.consent.setEnabled)
        f.addRow(self.save_voice)
        f.addRow(self.consent)
        f.addRow(_buttons(self, "Appliquer"))

    def accept(self):
        if self.save_voice.isChecked() and not self.consent.isChecked():
            QMessageBox.warning(self, "Consentement requis",
                                "Une empreinte vocale est une donnée biométrique : le consentement de la "
                                "personne est obligatoire avant de l'enregistrer.")
            return
        if not self.name.text().strip():
            QMessageBox.warning(self, "Nom manquant", "Indiquez un nom.")
            return
        super().accept()


class EnrollmentReviewDialog(QDialog):
    """Fiche à valider après l'analyse d'un enregistrement standardisé."""

    def __init__(self, res, source: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Valider l'intervenant — {Path(source).name}")
        self.setMinimumWidth(560)
        v = QVBoxLayout(self)
        q = res.quality
        if q is not None:
            rep = (f"Durée {q.duration:.0f} s · signal/bruit {q.snr_db:.0f} dB · "
                   f"voix détectée {q.speech_ratio * 100:.0f} %")
            v.addWidget(QLabel(rep, objectName="muted"))
            for pb in q.problems:
                lab = QLabel("⚠ " + pb)
                lab.setStyleSheet("color:#ff6b5a;")
                v.addWidget(lab)
        if res.name_mismatch:
            lab = QLabel(f"⚠ Le nom entendu ne correspond pas au nom du fichier ({res.filename_hint}).")
            lab.setStyleSheet("color:#f1c40f;")
            v.addWidget(lab)
        f = QFormLayout()
        self.name = QLineEdit(res.name)
        self.spelled = QLineEdit(res.spelled)
        self.role = QLineEdit(res.role)
        self.org = QLineEdit(res.organization)
        self.expires = QDateEdit(QDate.fromString((date.today() + timedelta(days=365)).isoformat(), Qt.ISODate))
        self.expires.setCalendarPopup(True)
        self.no_expiry = QCheckBox("Pas d'expiration")
        f.addRow("Nom complet", self.name)
        f.addRow("Épellation entendue", self.spelled)
        f.addRow("Fonction", self.role)
        f.addRow("Organisation", self.org)
        row = QHBoxLayout()
        row.addWidget(self.expires)
        row.addWidget(self.no_expiry)
        w = QWidget()
        w.setLayout(row)
        f.addRow("Supprimer le", w)
        v.addLayout(f)
        if res.consent:
            lab = QLabel("✔ Consentement enregistré dans le fichier : « " + res.consent_text + " »")
            lab.setStyleSheet("color:#2ecc71;")
            lab.setWordWrap(True)
            v.addWidget(lab)
        self.consent = QCheckBox("Consentement obtenu (enregistré ou écrit)")
        self.consent.setChecked(res.consent)
        v.addWidget(self.consent)
        self.force = QCheckBox("Ignorer les avertissements de qualité")
        self.force.setVisible(bool(q and q.problems))
        v.addWidget(self.force)
        if res.transcript:
            t = QPlainTextEdit(res.transcript)
            t.setReadOnly(True)
            t.setMaximumHeight(110)
            v.addWidget(QLabel("Ce qui a été entendu :"))
            v.addWidget(t)
        self.q = q
        v.addWidget(_buttons(self, "Ajouter au cerveau"))

    def accept(self):
        if not self.consent.isChecked():
            QMessageBox.warning(self, "Consentement requis", "Le consentement de la personne est obligatoire.")
            return
        if self.q and self.q.problems and not self.force.isChecked():
            QMessageBox.warning(self, "Qualité insuffisante",
                                "Corrigez l'enregistrement ou cochez « Ignorer les avertissements ».")
            return
        if not self.name.text().strip():
            return
        super().accept()

    def values(self) -> dict:
        return {"name": self.name.text().strip(), "spelled": self.spelled.text().strip(),
                "role": self.role.text().strip(), "organization": self.org.text().strip(),
                "consent": self.consent.isChecked(),
                "expires": "" if self.no_expiry.isChecked() else self.expires.date().toString(Qt.ISODate)}


class RecordEnrollmentDialog(QDialog):
    """Enregistrer un intervenant au soundcheck, à travers la matrice (même chaîne que la session)."""

    def __init__(self, engine, parent=None):
        super().__init__(parent)
        self.engine = engine
        self.chunks = []
        self.setWindowTitle("Enregistrer un intervenant")
        self.setMinimumWidth(620)
        v = QVBoxLayout(self)
        v.addWidget(QLabel("Faites lire ce texte à l'intervenant, au micro, à travers la matrice :"))
        t = QPlainTextEdit(SCRIPT_FR)
        t.setReadOnly(True)
        t.setMinimumHeight(170)
        v.addWidget(t)
        self.timer_lbl = QLabel("00 s", objectName="time")
        v.addWidget(self.timer_lbl, alignment=Qt.AlignCenter)
        self.btn = QPushButton("● Démarrer l'enregistrement", objectName="rec")
        self.btn.setCheckable(True)
        self.btn.toggled.connect(self._toggle)
        v.addWidget(self.btn)
        v.addWidget(_buttons(self, "Analyser"))
        self._t = QTimer(self, interval=250, timeout=self._tick)

    def _toggle(self, on: bool):
        if on:
            self.chunks = []
            self.engine.tap = self.chunks.append
            self._t.start()
            self.btn.setText("■ Arrêter")
        else:
            self.engine.tap = None
            self._t.stop()
            self.btn.setText("● Recommencer")

    def _tick(self):
        n = sum(len(c) for c in self.chunks) / self.engine.sr
        self.timer_lbl.setText(f"{n:02.0f} s")

    def reject(self):
        self.engine.tap = None
        super().reject()

    def accept(self):
        self.engine.tap = None
        if not self.chunks:
            return
        super().accept()


class LexiconDialog(QDialog):
    def __init__(self, brain, parent=None):
        super().__init__(parent)
        self.brain = brain
        self.setWindowTitle("Lexiques")
        self.resize(720, 480)
        h = QHBoxLayout(self)
        left = QVBoxLayout()
        self.list = QListWidget()
        self.list.addItems(sorted(brain.lexicons))
        self.list.currentTextChanged.connect(self._show)
        left.addWidget(self.list)
        for txt, fn in (("Nouveau lexique", self._new), ("Importer un fichier…", self._import),
                        ("Supprimer le lexique", self._delete)):
            b = QPushButton(txt)
            b.clicked.connect(fn)
            left.addWidget(b)
        h.addLayout(left, 1)
        right = QVBoxLayout()
        right.addWidget(QLabel("Un terme par ligne (noms propres, médicaments, sigles, jargon) :"))
        self.edit = QPlainTextEdit()
        right.addWidget(self.edit)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Close)
        bb.button(QDialogButtonBox.Save).setText("Enregistrer")
        bb.button(QDialogButtonBox.Close).setText("Fermer")
        bb.accepted.connect(self._save)
        bb.rejected.connect(self.reject)
        right.addWidget(bb)
        h.addLayout(right, 2)
        if self.list.count():
            self.list.setCurrentRow(0)

    def _show(self, name: str):
        self.edit.setPlainText("\n".join(self.brain.lexicons.get(name, [])))

    def _save(self):
        it = self.list.currentItem()
        if it is None:
            return
        terms = [t.strip() for t in self.edit.toPlainText().splitlines() if t.strip()]
        self.brain.lexicons[it.text()] = list(dict.fromkeys(terms))
        self.brain.save()

    def _new(self):
        name, ok = QInputDialog.getText(self, "Nouveau lexique", "Nom (ex. Médical, Juridique, Client X) :")
        if ok and name.strip() and name.strip() not in self.brain.lexicons:
            self.brain.lexicons[name.strip()] = []
            self.brain.save()
            self.list.addItem(name.strip())
            self.list.setCurrentRow(self.list.count() - 1)

    def _import(self):
        it = self.list.currentItem()
        if it is None:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Importer", "", "Listes (*.txt *.csv *.xlsx *.docx)")
        if path:
            try:
                n = self.brain.import_lexicon(it.text(), Path(path))
                self._show(it.text())
                QMessageBox.information(self, "Import", f"{n} terme(s) ajouté(s).")
            except Exception as e:
                QMessageBox.critical(self, "Import impossible", str(e))

    def _delete(self):
        it = self.list.currentItem()
        if it and QMessageBox.question(self, "Supprimer", f"Supprimer le lexique « {it.text()} » ?") == QMessageBox.Yes:
            self.brain.lexicons.pop(it.text(), None)
            self.brain.save()
            self.list.takeItem(self.list.row(it))


class CorrectionsDialog(QDialog):
    def __init__(self, brain, parent=None):
        super().__init__(parent)
        self.brain = brain
        self.setWindowTitle("Corrections apprises")
        self.resize(560, 420)
        v = QVBoxLayout(self)
        self.t = QTableWidget(0, 2)
        self.t.setHorizontalHeaderLabels(["Entendu", "Remplacé par"])
        self.t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        for w, r in sorted(brain.corrections.items()):
            self._add(w, r)
        v.addWidget(self.t)
        row = QHBoxLayout()
        for txt, fn in (("Ajouter", lambda: self._add("", "")), ("Supprimer", self._del)):
            b = QPushButton(txt)
            b.clicked.connect(fn)
            row.addWidget(b)
        v.addLayout(row)
        v.addWidget(_buttons(self, "Enregistrer"))

    def _add(self, w, r):
        i = self.t.rowCount()
        self.t.insertRow(i)
        self.t.setItem(i, 0, QTableWidgetItem(w))
        self.t.setItem(i, 1, QTableWidgetItem(r))

    def _del(self):
        for r in sorted({i.row() for i in self.t.selectedIndexes()}, reverse=True):
            self.t.removeRow(r)

    def accept(self):
        d = {}
        for i in range(self.t.rowCount()):
            w, r = self.t.item(i, 0), self.t.item(i, 1)
            if w and r and w.text().strip() and r.text().strip():
                d[w.text().strip()] = r.text().strip()
        self.brain.corrections = d
        self.brain.save()
        super().accept()


class VoicesDialog(QDialog):
    """Liste des voix enregistrées dans le cerveau."""

    def __init__(self, brain, parent=None):
        super().__init__(parent)
        self.brain = brain
        self.setWindowTitle("Voix enregistrées")
        self.resize(760, 420)
        v = QVBoxLayout(self)
        self.t = QTableWidget(0, 5)
        self.t.setHorizontalHeaderLabels(["Nom", "Fonction", "Organisation", "Consentement", "Expire le"])
        self.t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.t.setSelectionBehavior(QTableWidget.SelectRows)
        self.t.setEditTriggers(QTableWidget.NoEditTriggers)
        v.addWidget(self.t)
        row = QHBoxLayout()
        b = QPushButton("Supprimer définitivement")
        b.clicked.connect(self._delete)
        row.addWidget(b)
        row.addStretch(1)
        v.addLayout(row)
        v.addWidget(QLabel("La suppression efface l'empreinte vocale et l'enregistrement de consentement.",
                           objectName="muted"))
        self.refresh()

    def refresh(self):
        self.t.setRowCount(0)
        for rec in sorted(self.brain.voices.values(), key=lambda r: r.name):
            i = self.t.rowCount()
            self.t.insertRow(i)
            for j, val in enumerate([rec.name, rec.role, rec.organization,
                                     "Oui" if rec.consent else "Non", rec.expires or "—"]):
                it = QTableWidgetItem(val)
                it.setData(Qt.UserRole, rec.id)
                self.t.setItem(i, j, it)

    def _delete(self):
        rows = {i.row() for i in self.t.selectedIndexes()}
        if not rows:
            return
        names = [self.t.item(r, 0).text() for r in rows]
        if QMessageBox.question(self, "Supprimer", "Supprimer définitivement : " + ", ".join(names) + " ?") \
                == QMessageBox.Yes:
            for r in rows:
                self.brain.delete_voice(self.t.item(r, 0).data(Qt.UserRole))
            self.refresh()


class ExportDialog(QDialog):
    def __init__(self, settings, mode: str, parent=None, client: str = "", lang: str = "fr"):
        super().__init__(parent)
        self.setWindowTitle("Exporter la transcription")
        self.setMinimumWidth(460)
        f = QFormLayout(self)
        self.checks = {}
        box = QVBoxLayout()
        for k in EXPORTERS:
            c = QCheckBox(k)
            c.setChecked(k in ("Word (.docx)", "PDF"))
            self.checks[k] = c
            box.addWidget(c)
        w = QWidget()
        w.setLayout(box)
        f.addRow("Formats", w)
        from transcr8.export.pdf_brand import STYLES
        self.style = QComboBox()
        for code, label in STYLES.items():
            self.style.addItem(label, code)
        self.style.setCurrentIndex(max(0, self.style.findData(settings.export_style)))
        f.addRow("Mise en page Captiv8", self.style)
        self.lang = QComboBox()
        self.lang.addItem("Français", "fr")
        self.lang.addItem("English", "en")
        self.lang.setCurrentIndex(1 if lang == "en" else 0)
        self.lang.setToolTip("Langue des titres et mentions du document (le texte transcrit n'est pas traduit).")
        f.addRow("Langue du document", self.lang)
        self.mode = QComboBox()
        self.mode.addItem("Épuré (texte propre et lisible)", "epure")
        self.mode.addItem("Verbatim (avec les « euh »)", "verbatim")
        self.mode.setCurrentIndex(0 if mode == "epure" else 1)
        f.addRow("Mode", self.mode)
        self.ts = QCheckBox("Inclure l'horodatage")
        self.ts.setChecked(settings.export_timestamps)
        f.addRow(self.ts)
        self.markers = QCheckBox("Inclure les marqueurs")
        self.markers.setChecked(True)
        f.addRow(self.markers)
        self.unc = QCheckBox("Surligner les passages incertains (version de travail)")
        f.addRow(self.unc)
        self.offset = QDoubleSpinBox()
        self.offset.setRange(-86400, 86400)
        self.offset.setSuffix(" s")
        self.offset.setValue(settings.timecode_offset)
        f.addRow("Décalage timecode (vidéo)", self.offset)
        lrow = QHBoxLayout()
        self.brand = QComboBox()
        self.brand.addItem("Captiv8", "captiv8")
        self.brand.addItem("Logo du client (à la place de Captiv8)", "client")
        self.brand.addItem("Logo du client + Captiv8 discret en pied de page", "both")
        self.brand.setCurrentIndex(max(0, self.brand.findData(settings.export_brand)))
        f.addRow("Logo affiché", self.brand)
        remembered = settings.client_logos.get(client, "") if client else ""
        self.logo = QLineEdit(remembered or settings.export_logo)
        self.logo.setPlaceholderText("PNG ou JPG du client")
        b = QPushButton("…")
        b.clicked.connect(self._logo)
        lrow.addWidget(self.logo)
        lrow.addWidget(b)
        lw = QWidget()
        lw.setLayout(lrow)
        f.addRow("Logo du client", lw)
        self.client_color = QCheckBox("Utiliser la couleur du logo du client")
        self.client_color.setChecked(settings.export_client_color)
        f.addRow(self.client_color)
        self.brand.currentIndexChanged.connect(
            lambda: self.client_color.setEnabled(self.brand.currentData() != "captiv8"))
        self.client_color.setEnabled(self.brand.currentData() != "captiv8")
        self.brand.currentIndexChanged.connect(lambda: lw.setEnabled(self.brand.currentData() != "captiv8"))
        lw.setEnabled(self.brand.currentData() != "captiv8")
        from transcr8.export.house_style import CHOICES, LABELS
        house = settings.client_styles.get(client, {}) if client else {}
        sep = QLabel(f"<b>Style du client</b>{' — ' + client if client else ''} "
                     "<span style='color:gray'>(retenu pour ce client)</span>")
        f.addRow(sep)
        self.house = {}
        for key, opts in CHOICES.items():
            cb = QComboBox()
            for val, lab in opts:
                cb.addItem(lab, val)
            cb.setCurrentIndex(max(0, cb.findData(house.get(key, "keep"))))
            self.house[key] = cb
            f.addRow(LABELS[key], cb)
        f.addRow(_buttons(self, "Exporter"))

    def _logo(self):
        p, _ = QFileDialog.getOpenFileName(self, "Logo", "", "Images (*.png *.jpg *.jpeg)")
        if p:
            self.logo.setText(p)

    def accept(self):
        if self.brand.currentData() != "captiv8" and not Path(self.logo.text()).is_file():
            QMessageBox.warning(self, "Logo du client", "Choisissez le fichier du logo du client (PNG ou JPG).")
            return
        super().accept()

    def values(self) -> tuple[list[str], ExportOptions]:
        kinds = [k for k, c in self.checks.items() if c.isChecked()]
        return kinds, ExportOptions(mode=self.mode.currentData(), timestamps=self.ts.isChecked(),
                                    offset=self.offset.value(), markers=self.markers.isChecked(),
                                    highlight_uncertain=self.unc.isChecked(), logo=self.logo.text(),
                                    style=self.style.currentData(), brand=self.brand.currentData(),
                                    client_color=self.client_color.isChecked(), lang=self.lang.currentData(),
                                    house={k: cb.currentData() for k, cb in self.house.items()})


class RemoteDialog(QDialog):
    """Réglages de la télécommande (Stream Deck via Companion)."""

    def __init__(self, s, parent=None):
        super().__init__(parent)
        import secrets
        import socket
        self._secrets = secrets
        self.setWindowTitle("Télécommande — Stream Deck / Companion")
        self.setMinimumWidth(520)
        self.s = s
        f = QFormLayout(self)
        self.enabled = QCheckBox("Activer la télécommande")
        self.enabled.setChecked(s.remote_enabled)
        f.addRow(self.enabled)
        self.port = QSpinBox()
        self.port.setRange(1024, 65535)
        self.port.setValue(s.remote_port)
        f.addRow("Port", self.port)
        self.lan = QCheckBox("Autoriser un autre ordinateur du réseau (Companion ailleurs)")
        self.lan.setChecked(s.remote_lan)
        f.addRow(self.lan)
        self.token = QLineEdit(s.remote_token or secrets.token_urlsafe(9))
        self.token.setReadOnly(True)
        row = QHBoxLayout()
        row.addWidget(self.token)
        b = QPushButton("Nouveau")
        b.clicked.connect(lambda: self.token.setText(secrets.token_urlsafe(9)))
        row.addWidget(b)
        f.addRow("Jeton (réseau)", row)
        ip = "adresse IP du Mac"
        try:   # aucune donnée n'est envoyée : sert seulement à connaître l'interface réseau
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as so:
                so.connect(("192.168.0.1", 9))
                ip = so.getsockname()[0]
        except OSError:
            pass
        self.info = QLabel(objectName="muted", wordWrap=True, textInteractionFlags=Qt.TextSelectableByMouse)
        f.addRow(self.info)
        self._ip = ip
        for w in (self.port.valueChanged, self.lan.toggled):
            w.connect(self._update)
        self._update()
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)

    def _update(self):
        if self.lan.isChecked():
            t = (f"Dans Companion, module « Captiv8 Transcr8 » : hôte <b>{self._ip}</b>, port "
                 f"<b>{self.port.value()}</b>, jeton ci-dessus.")
        else:
            t = (f"Companion sur ce Mac : hôte <b>127.0.0.1</b>, port <b>{self.port.value()}</b> "
                 "(pas de jeton).")
        self.info.setText(t)

    def apply(self):
        self.s.remote_enabled = self.enabled.isChecked()
        self.s.remote_port = self.port.value()
        self.s.remote_lan = self.lan.isChecked()
        self.s.remote_token = self.token.text()
        self.s.save()


class FindReplaceDialog(QDialog):
    """Rechercher et remplacer dans toute la session (avec option d'apprentissage)."""

    def __init__(self, count_fn, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Rechercher et remplacer")
        self.setMinimumWidth(460)
        self._count = count_fn
        f = QFormLayout(self)
        self.find = QLineEdit()
        self.repl = QLineEdit()
        self.case = QCheckBox("Respecter les majuscules")
        self.whole = QCheckBox("Mot entier")
        self.whole.setChecked(True)
        self.learn = QCheckBox("Apprendre la correction (sessions suivantes aussi)")
        self.info = QLabel(objectName="muted")
        f.addRow("Rechercher", self.find)
        f.addRow("Remplacer par", self.repl)
        f.addRow(self.whole)
        f.addRow(self.case)
        f.addRow(self.learn)
        f.addRow(self.info)
        for w in (self.find.textChanged, self.case.toggled, self.whole.toggled):
            w.connect(self._update)
        f.addRow(_buttons(self, "Tout remplacer"))
        self._update()

    def _update(self):
        n = self._count(self.find.text(), self.case.isChecked(), self.whole.isChecked()) if self.find.text() else 0
        self.info.setText(f"{n} passage(s) trouvé(s)" if self.find.text() else "")

    def values(self) -> dict:
        return {"find": self.find.text(), "replace": self.repl.text(), "case": self.case.isChecked(),
                "whole": self.whole.isChecked(), "learn": self.learn.isChecked()}


class CaptionOutputDialog(QDialog):
    """Réglages de la sortie sous-titres : écran, résolution/fréquence, fond (key), texte, noms ou CC."""

    def __init__(self, cfg: dict, parent=None, on_apply=None):
        super().__init__(parent)
        from PySide6.QtGui import QGuiApplication

        from transcr8.ui.caption_output import BACKGROUNDS
        self.setWindowTitle("Sortie sous-titres — 2e écran")
        self.setMinimumWidth(560)
        self.cfg = dict(cfg)
        self._on_apply = on_apply
        f = QFormLayout(self)

        self.screen = QComboBox()
        self.mode = QComboBox()
        f.addRow("Écran de sortie", self.screen)
        f.addRow("Résolution / fréquence", self.mode)
        note = QLabel("Les Mac sortent en progressif. Pour du 1080i 59,94 ou 29,97 vers un switcher SDI, choisissez "
                      "1920 × 1080 à 59,94 Hz et réglez le convertisseur HDMI → SDI (Blackmagic, Decimator…) en 1080i. "
                      "Le mode est rétabli à la fermeture de session.", objectName="muted", wordWrap=True)
        f.addRow(note)

        self.bg = QComboBox()
        for label, col, fg in BACKGROUNDS:
            self.bg.addItem(label, (col, fg))
        self.bg.addItem("Autre couleur…", None)
        self.bg_btn = QPushButton()
        self.fg_btn = QPushButton()
        self.name_btn = QPushButton()
        row = QHBoxLayout()
        row.addWidget(self.bg, 1)
        row.addWidget(self.bg_btn)
        f.addRow("Fond", row)
        row = QHBoxLayout()
        row.addWidget(QLabel("Texte"))
        row.addWidget(self.fg_btn)
        row.addWidget(QLabel("Noms"))
        row.addWidget(self.name_btn)
        row.addStretch(1)
        f.addRow("Couleurs", row)

        self.size = QSpinBox()
        self.size.setRange(20, 200)
        self.size.setSuffix(" px (en 1080)")
        self.lines = QSpinBox()
        self.lines.setRange(1, 6)
        row = QHBoxLayout()
        row.addWidget(self.size)
        row.addWidget(QLabel("Lignes"))
        row.addWidget(self.lines)
        row.addStretch(1)
        f.addRow("Taille du texte", row)

        self.names = QComboBox()
        self.names.addItem("Avec le nom des intervenants", True)
        self.names.addItem("CC seulement (sans noms)", False)
        f.addRow("Contenu", self.names)
        self.position = QComboBox()
        for lab, code in (("En bas", "bottom"), ("En haut", "top"), ("Au centre", "middle")):
            self.position.addItem(lab, code)
        self.align = QComboBox()
        for lab, code in (("Aligné à gauche", "left"), ("Centré", "center")):
            self.align.addItem(lab, code)
        row = QHBoxLayout()
        row.addWidget(self.position)
        row.addWidget(self.align)
        f.addRow("Position", row)
        self.margin = QSpinBox()
        self.margin.setRange(0, 20)
        self.margin.setSuffix(" % (zone de sécurité)")
        f.addRow("Marge", self.margin)
        self.upper = QCheckBox("Majuscules (style CC télé)")
        self.outline = QCheckBox("Contour noir autour des lettres (incrustation sur image)")
        f.addRow(self.upper)
        f.addRow(self.outline)

        bb = QDialogButtonBox()
        self.b_apply = bb.addButton("Démarrer / appliquer", QDialogButtonBox.AcceptRole)
        self.b_stop = bb.addButton("Arrêter la sortie", QDialogButtonBox.DestructiveRole)
        bb.addButton("Fermer", QDialogButtonBox.RejectRole)
        self.b_apply.clicked.connect(self._apply)
        self.b_stop.clicked.connect(lambda: self._on_apply and self._on_apply(None))
        bb.rejected.connect(self.reject)
        f.addRow(bb)

        self._load()
        self.screen.currentIndexChanged.connect(self._fill_modes)
        self.bg.currentIndexChanged.connect(self._bg_changed)
        for b, key in ((self.bg_btn, "bg"), (self.fg_btn, "fg"), (self.name_btn, "name_color")):
            b.clicked.connect(lambda _=False, k=key: self._pick(k))
        app = QGuiApplication.instance()
        app.screenAdded.connect(self._fill_screens)
        app.screenRemoved.connect(self._fill_screens)

    # ---- écrans ----
    def _fill_screens(self, *_):
        from PySide6.QtGui import QGuiApplication
        cur = self.screen.currentData() or self.cfg.get("screen", "")
        self.screen.blockSignals(True)
        self.screen.clear()
        self.screen.addItem("Fenêtre d'aperçu (sur cet écran)", "")
        prim = QGuiApplication.primaryScreen()
        for sc in QGuiApplication.screens():
            g = sc.geometry()
            tag = " — écran principal" if sc is prim else ""
            self.screen.addItem(f"{sc.name()}  ({g.width()} × {g.height()}){tag}", sc.name())
        i = self.screen.findData(cur)
        if i < 0 and len(QGuiApplication.screens()) > 1:      # un 2e écran vient d'être branché : on le propose
            i = next((k for k in range(1, self.screen.count()) if self.screen.itemData(k) != prim.name()), 0)
        self.screen.setCurrentIndex(max(0, i))
        self.screen.blockSignals(False)
        self._fill_modes()

    def _screen_obj(self):
        from PySide6.QtGui import QGuiApplication
        name = self.screen.currentData()
        return next((s for s in QGuiApplication.screens() if s.name() == name), None) if name else None

    def _fill_modes(self, *_):
        from transcr8.system import displays
        self.mode.clear()
        sc = self._screen_obj()
        self.mode.addItem("Mode actuel de l'écran", "")
        if sc is None:
            self.mode.setEnabled(False)
            return
        self.mode.setEnabled(True)
        did = displays.display_id_for(sc.geometry())
        cur = displays.current_mode(did)
        self._modes = {m.key: m for m in displays.modes(did)}
        self._did = did
        if cur:
            self.mode.setItemText(0, f"Mode actuel : {cur.label}")
        elif sc.refreshRate():
            self.mode.setItemText(0, f"Mode actuel : {sc.geometry().width()} × {sc.geometry().height()} "
                                     f"à {sc.refreshRate():.2f} Hz".replace(".", ","))
        for k, m in self._modes.items():
            self.mode.addItem(m.label, k)
        i = self.mode.findData(self.cfg.get("mode", ""))
        self.mode.setCurrentIndex(max(0, i))

    # ---- couleurs ----
    def _swatch(self, b, col):
        b.setText(col.upper())
        b.setStyleSheet(f"background:{col}; color:{'#000' if QColor(col).lightness() > 140 else '#fff'};"
                        "min-width:80px;")

    def _bg_changed(self, *_):
        d = self.bg.currentData()
        if d is None:
            self._pick("bg")
            return
        self.cfg["bg"], self.cfg["fg"] = d
        self._swatch(self.bg_btn, self.cfg["bg"])
        self._swatch(self.fg_btn, self.cfg["fg"])

    def _pick(self, key):
        from PySide6.QtWidgets import QColorDialog
        c = QColorDialog.getColor(QColor(self.cfg.get(key, "#000000")), self, "Couleur")
        if c.isValid():
            self.cfg[key] = c.name()
            self._swatch({"bg": self.bg_btn, "fg": self.fg_btn, "name_color": self.name_btn}[key], c.name())

    def _load(self):
        c = self.cfg
        self._fill_screens()
        i = next((k for k in range(self.bg.count() - 1) if self.bg.itemData(k)[0].lower() == c["bg"].lower()),
                 self.bg.count() - 1)
        self.bg.blockSignals(True)
        self.bg.setCurrentIndex(i)
        self.bg.blockSignals(False)
        self._swatch(self.bg_btn, c["bg"])
        self._swatch(self.fg_btn, c["fg"])
        self._swatch(self.name_btn, c["name_color"])
        self.size.setValue(int(c["size"]))
        self.lines.setValue(int(c["lines"]))
        self.names.setCurrentIndex(0 if c["names"] else 1)
        self.position.setCurrentIndex(max(0, self.position.findData(c["position"])))
        self.align.setCurrentIndex(max(0, self.align.findData(c["align"])))
        self.margin.setValue(int(c["margin"]))
        self.upper.setChecked(bool(c["upper"]))
        self.outline.setChecked(bool(c["outline"]))

    def values(self) -> dict:
        c = dict(self.cfg)
        c.update(screen=self.screen.currentData() or "", mode=self.mode.currentData() or "",
                 size=self.size.value(), lines=self.lines.value(), names=self.names.currentData(),
                 position=self.position.currentData(), align=self.align.currentData(),
                 margin=self.margin.value(), upper=self.upper.isChecked(), outline=self.outline.isChecked())
        return c

    def selected_mode(self):
        k = self.mode.currentData()
        return (getattr(self, "_did", None), getattr(self, "_modes", {}).get(k)) if k else (None, None)

    def _apply(self):
        if self._on_apply:
            self._on_apply(self.values(), *self.selected_mode())
