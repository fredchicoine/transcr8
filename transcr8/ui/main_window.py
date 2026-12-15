"""Fenêtre principale de Transcr8."""
from __future__ import annotations

import html
import logging
import tempfile
import threading
import time
from pathlib import Path

import numpy as np
from PySide6.QtCore import QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QDesktopServices, QIcon, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (QApplication, QLineEdit, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog,
                               QGroupBox, QHBoxLayout, QInputDialog, QLabel, QListWidget,
                               QListWidgetItem, QMainWindow, QMessageBox, QProgressBar, QPushButton,
                               QSlider, QSplitter, QTextBrowser, QVBoxLayout, QWidget)

from transcr8 import APP_NAME, COMPANY, __version__
from transcr8.audio import devices
from transcr8.audio.encoder import FORMATS, bytes_per_second
from transcr8.brain.store import Brain, VoiceRecord
from transcr8.config import Settings, asset
from transcr8.export.writers import ExportOptions, export, tc
from transcr8.session import Marker, STATE_FINAL, STATE_RECORDING, STATE_STOPPED, Session, new_session_dir
from transcr8.speakers.identifier import SpeakerIdentifier, Voice
from transcr8.system.mac import SleepGuard, free_bytes
from transcr8.remote import RemoteServer
from transcr8.ui.dialogs import (CorrectionsDialog, EnrollmentReviewDialog, ExportDialog,
                                 LexiconDialog, NewSessionDialog, RecordEnrollmentDialog,
                                 CaptionOutputDialog, FindReplaceDialog, RemoteDialog, SegmentDialog, SpeakerDialog, VoicesDialog)
from transcr8.ui.widgets import Led, VuMeter

MARKERS = [("F1", "Début période de questions"), ("F2", "Fin période de questions"),
           ("F3", "Pause"), ("F4", "Reprise"), ("F5", "Conférencier suivant")]
SPEAKER_COLORS = ["#ff8a65", "#4fc3f7", "#aed581", "#ffd54f", "#ba68c8", "#4db6ac", "#f06292", "#90a4ae"]


class Bridge(QObject):
    """Passe les événements des fils de travail vers l'interface."""
    segment = Signal(object)
    status = Signal(str)
    signal_lost = Signal(bool)
    progress = Signal(float)
    final_done = Signal(object)
    models_ready = Signal(str)
    enrollment = Signal(object, str)
    stopped = Signal()
    remote = Signal(object)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.s = Settings.load()
        self.brain = Brain()
        self.bridge = Bridge()
        self.session: Session | None = None
        self.ident: SpeakerIdentifier | None = None
        self.live = None
        self.live_backend = None
        self.final_backend = None
        self.engine = None
        self.sleep = SleepGuard()
        self._colors: dict[str, str] = {}
        self._alarm_on = False
        self._cancel_final = False
        self._questions = False
        self._paused = False
        self._stop_armed = 0.0
        self.remote: RemoteServer | None = None
        self._pending_event: dict = {}
        self.cap_win = None

        from transcr8.audio.engine import AudioEngine
        self.engine = AudioEngine(self.s)
        self.engine.on_signal_lost = self.bridge.signal_lost.emit

        self.setWindowTitle(f"{APP_NAME} — {COMPANY}")
        self.setWindowIcon(QIcon(str(asset("captiv8.png"))))
        self.resize(1440, 900)
        self._build_ui()
        self._build_menu()
        self._connect()
        self._load_models_async()
        self._restart_input()
        QTimer.singleShot(400, self._check_recovery)
        QApplication.instance().screenAdded.connect(self._screens_changed)
        QApplication.instance().screenRemoved.connect(self._screens_changed)
        self._start_remote()
        gone = self.brain.purge_expired()
        if gone:
            self.status(f"Voix expirées supprimées : {', '.join(gone)}")

    # ================= Interface =================
    def _brand_bar(self) -> QWidget:
        bar = QWidget(objectName="brandbar")
        h = QHBoxLayout(bar)
        h.setContentsMargins(14, 8, 14, 8)
        h.setSpacing(12)
        logo = QLabel()
        logo.setPixmap(QPixmap(str(asset("captiv8_256.png"))).scaled(
            38, 38, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        # pastille claire : le « 8 » noir du logo reste lisible sur le bandeau sombre
        logo.setStyleSheet("background: white; border-radius: 8px; padding: 3px;")
        h.addWidget(logo)
        h.addWidget(QLabel(APP_NAME, objectName="brandname"))
        h.addWidget(QLabel(f"par {COMPANY}  ·  transcription locale", objectName="brandby"))
        h.addStretch(1)
        h.addWidget(QLabel(f"v{__version__}", objectName="brandby"))
        return bar

    def _build_ui(self):
        outer = QWidget()
        ov = QVBoxLayout(outer)
        ov.setContentsMargins(0, 0, 0, 0)
        ov.setSpacing(0)
        ov.addWidget(self._brand_bar())
        root = QSplitter(Qt.Horizontal)
        ov.addWidget(root, 1)
        self.setCentralWidget(outer)
        root.addWidget(self._left_panel())
        center = QWidget()
        cv = QVBoxLayout(center)
        top = QHBoxLayout()
        self.session_lbl = QLabel("Aucune session")
        self.session_lbl.setStyleSheet("font-size:17px; font-weight:700;")
        top.addWidget(self.session_lbl, 1)
        self.mode = QComboBox()
        self.mode.addItem("Affichage épuré", "epure")
        self.mode.addItem("Affichage verbatim", "verbatim")
        self.mode.setCurrentIndex(0 if self.s.view_mode == "epure" else 1)
        top.addWidget(self.mode)
        self.autoscroll = QCheckBox("Défilement auto")
        self.autoscroll.setChecked(True)
        top.addWidget(self.autoscroll)
        cv.addLayout(top)
        self.alarm = QLabel("", objectName="alarm")
        self.alarm.setVisible(False)
        cv.addWidget(self.alarm)
        self.view = QTextBrowser()
        self.view.setOpenLinks(False)
        self.view.setPlaceholderText("Le texte apparaîtra ici pendant la session.")
        cv.addWidget(self.view, 1)
        self.progress = QProgressBar()
        self.progress.setVisible(False)
        cv.addWidget(self.progress)
        root.addWidget(center)
        root.addWidget(self._right_panel())
        root.setSizes([330, 820, 290])

    def _left_panel(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        # --- entrée
        g = QGroupBox("Entrée")
        f = QVBoxLayout(g)
        self.dev = QComboBox()
        self.chan = QComboBox()
        self.sr = QComboBox()
        for r in (44100, 48000, 96000):
            self.sr.addItem(f"{r / 1000:g} kHz", r)
        self.sr.setCurrentIndex(max(0, self.sr.findData(self.s.samplerate)))
        f.addWidget(QLabel("Carte de son"))
        f.addWidget(self.dev)
        row = QHBoxLayout()
        row.addWidget(self.chan, 2)
        row.addWidget(self.sr, 1)
        f.addLayout(row)
        self.gain = QSlider(Qt.Horizontal)
        self.gain.setRange(-24, 24)
        self.gain.setValue(int(self.s.input_gain_db))
        self.gain_lbl = QLabel()
        row = QHBoxLayout()
        row.addWidget(QLabel("Gain"))
        row.addWidget(self.gain, 1)
        row.addWidget(self.gain_lbl)
        f.addLayout(row)
        self.vu_raw = VuMeter("Entrée")
        self.vu_out = VuMeter("Traité")
        self.clip = Led()
        row = QHBoxLayout()
        row.addWidget(self.vu_raw, 1)
        row.addWidget(self.clip)
        f.addLayout(row)
        f.addWidget(self.vu_out)
        v.addWidget(g)
        # --- traitement
        g = QGroupBox("Traitement du fichier enregistré")
        f = QVBoxLayout(g)
        self.c_hp = QCheckBox("Passe-haut 80 Hz")
        self.c_lev = QCheckBox("Leveler (égalise forts et faibles)")
        self.c_comp = QCheckBox("Compresseur doux")
        self.c_lim = QCheckBox("Limiteur −1 dBFS")
        for c, val in ((self.c_hp, self.s.chain_highpass), (self.c_lev, self.s.chain_leveler),
                       (self.c_comp, self.s.chain_compressor), (self.c_lim, self.s.chain_limiter)):
            c.setChecked(val)
            f.addWidget(c)
        f.addWidget(QLabel("La transcription reçoit un son peu traité (meilleure reconnaissance).",
                           objectName="muted", wordWrap=True))
        v.addWidget(g)
        # --- enregistrement
        g = QGroupBox("Enregistrement")
        f = QVBoxLayout(g)
        self.fmt = QComboBox()
        self.fmt.addItems(list(FORMATS))
        self.fmt.setCurrentText(self.s.record_format)
        self.stereo = QComboBox()
        self.stereo.addItems(["Mono", "Stéréo"])
        self.stereo.setCurrentIndex(1 if self.s.stereo else 0)
        row = QHBoxLayout()
        row.addWidget(self.fmt, 2)
        row.addWidget(self.stereo, 1)
        f.addLayout(row)
        self.folder_btn = QPushButton()
        self._update_folder_btn()
        f.addWidget(self.folder_btn)
        f.addWidget(QLabel("+ copie WAV brute de sécurité, toujours.", objectName="muted"))
        self.disk_lbl = QLabel("", objectName="muted")
        f.addWidget(self.disk_lbl)
        v.addWidget(g)
        # --- écoute
        g = QGroupBox("Écoute")
        f = QVBoxLayout(g)
        self.mon_dev = QComboBox()
        f.addWidget(self.mon_dev)
        row = QHBoxLayout()
        self.mon_on = QCheckBox("Écouter")
        self.mon_on.setChecked(self.s.monitor_enabled)
        self.mon_proc = QCheckBox("Son traité")
        self.mon_proc.setChecked(self.s.monitor_processed)
        self.mon_vol = QSlider(Qt.Horizontal)
        self.mon_vol.setRange(0, 100)
        self.mon_vol.setValue(int(self.s.monitor_volume * 100))
        row.addWidget(self.mon_on)
        row.addWidget(self.mon_proc)
        row.addWidget(self.mon_vol, 1)
        f.addLayout(row)
        v.addWidget(g)
        # --- transport
        self.time_lbl = QLabel("00:00:00", objectName="time")
        self.time_lbl.setAlignment(Qt.AlignCenter)
        v.addWidget(self.time_lbl)
        self.rec = QPushButton("●  ENREGISTRER", objectName="rec")
        self.rec.setCheckable(True)
        v.addWidget(self.rec)
        self.lag_lbl = QLabel("", objectName="muted")
        v.addWidget(self.lag_lbl)
        v.addStretch(1)
        self._fill_devices()
        return w

    def _right_panel(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        g = QGroupBox("Intervenants")
        f = QVBoxLayout(g)
        self.spk_list = QListWidget()
        f.addWidget(self.spk_list)
        row = QHBoxLayout()
        self.b_rename = QPushButton("Nommer…")
        self.b_merge = QPushButton("Fusionner…")
        row.addWidget(self.b_rename)
        row.addWidget(self.b_merge)
        f.addLayout(row)
        f.addWidget(QLabel("Double-clic sur un nom pour le renommer. Tout le script suit.",
                           objectName="muted", wordWrap=True))
        v.addWidget(g, 2)
        g = QGroupBox("Marqueurs")
        f = QVBoxLayout(g)
        for key, label in MARKERS:
            b = QPushButton(f"{key}   {label}", objectName="marker")
            b.clicked.connect(lambda _=False, lb=label: self.add_marker(lb))
            QShortcut(QKeySequence(key), self, activated=lambda lb=label: self.add_marker(lb))
            f.addWidget(b)
        b = QPushButton("F6   Note libre…", objectName="marker")
        b.clicked.connect(self.add_note)
        QShortcut(QKeySequence("F6"), self, activated=self.add_note)
        f.addWidget(b)
        v.addWidget(g)
        g = QGroupBox("Session")
        f = QVBoxLayout(g)
        self.b_final = QPushButton("Relancer la passe finale")
        self.b_export = QPushButton("Exporter…")
        self.b_export.setStyleSheet("font-weight:700;")
        f.addWidget(self.b_final)
        f.addWidget(self.b_export)
        v.addWidget(g)
        return w

    def _build_menu(self):
        mb = self.menuBar()
        m = mb.addMenu("Fichier")
        for text, fn, sc in (("Nouvelle session…", self.new_session, "Ctrl+N"),
                             ("Ouvrir une session…", self.open_session, "Ctrl+O"),
                             ("Exporter…", self.export_dialog, "Ctrl+E"),
                             ("Résumé de la session…", self.summary_dialog, None),
                             ("Traduire la transcription (FR ↔ EN)…", self.translate_dialog, None),
                             ("Ouvrir le dossier de la session", self.reveal, None)):
            a = QAction(text, self)
            if sc:
                a.setShortcut(sc)
            a.triggered.connect(fn)
            m.addAction(a)
        m = mb.addMenu("Édition")
        a = QAction("Rechercher et remplacer…", self)
        a.setShortcut("Ctrl+F")
        a.triggered.connect(self.find_replace)
        m.addAction(a)
        m = mb.addMenu("Cerveau")
        for text, fn in (("Importer un dossier client…", self.import_client_pack),
                         ("Créer le classeur de préparation client…", self.save_client_template),
                         ("Importer des enregistrements d'intervenants…", self.import_enrollments),
                         ("Enregistrer un intervenant au micro…", self.record_enrollment),
                         ("Voix enregistrées…", lambda: VoicesDialog(self.brain, self).exec()),
                         ("Lexiques…", lambda: LexiconDialog(self.brain, self).exec()),
                         ("Corrections apprises…", lambda: CorrectionsDialog(self.brain, self).exec())):
            a = QAction(text, self)
            a.triggered.connect(fn)
            m.addAction(a)
        m = mb.addMenu("Télécommande")
        a = QAction("Stream Deck / Companion…", self)
        a.triggered.connect(self.remote_dialog)
        m.addAction(a)
        a = QAction("Sortie sous-titres sur un 2e écran (switcher, projecteur)…", self)
        a.setShortcut("Ctrl+T")
        a.triggered.connect(self.caption_output_dialog)
        m.addAction(a)
        a = QAction("Sous-titres dans un navigateur (OBS, vMix, autre ordinateur)…", self)
        a.triggered.connect(self.captions_dialog)
        m.addAction(a)
        m = mb.addMenu("Aide")
        about = QAction(f"À propos de {APP_NAME}", self)
        about.setMenuRole(QAction.AboutRole)   # placé dans le menu « Transcr8 » sur Mac
        about.triggered.connect(self.about)
        m.addAction(about)
        a = QAction("Rechercher une mise à jour…", self)
        a.setMenuRole(QAction.ApplicationSpecificRole)
        a.triggered.connect(self.check_update)
        m.addAction(a)
        a = QAction("Créer un rapport pour le soutien technique…", self)
        a.triggered.connect(self.support_report)
        m.addAction(a)
        a = QAction("Fiche d'instructions pour les conférenciers (PDF)…", self)
        a.triggered.connect(self.export_fiche)
        m.addAction(a)

    def _connect(self):
        b = self.bridge
        b.segment.connect(self._on_segment)
        b.status.connect(self.status)
        b.signal_lost.connect(self._on_signal_lost)
        b.progress.connect(lambda p: self.progress.setValue(int(p * 100)))
        b.final_done.connect(self._on_final_done)
        b.models_ready.connect(self.status)
        b.enrollment.connect(self._review_enrollment)
        b.stopped.connect(self._after_stop)
        b.remote.connect(self._run_remote_job, Qt.QueuedConnection)
        self.rec.toggled.connect(self._toggle_rec)
        self.dev.currentIndexChanged.connect(self._on_device)
        self.chan.currentIndexChanged.connect(self._restart_input)
        self.sr.currentIndexChanged.connect(self._restart_input)
        self.gain.valueChanged.connect(self._on_gain)
        self._on_gain(self.gain.value())
        for c in (self.c_hp, self.c_lev, self.c_comp, self.c_lim):
            c.toggled.connect(self._on_chain)
        self.fmt.currentTextChanged.connect(self._save_rec_settings)
        self.stereo.currentIndexChanged.connect(self._save_rec_settings)
        self.folder_btn.clicked.connect(self._choose_folder)
        self.mon_on.toggled.connect(self._on_monitor)
        self.mon_dev.currentIndexChanged.connect(lambda: self._on_monitor(self.mon_on.isChecked()))
        self.mon_proc.toggled.connect(lambda v: setattr(self.s, "monitor_processed", v))
        self.mon_vol.valueChanged.connect(lambda v: setattr(self.s, "monitor_volume", v / 100))
        self.mode.currentIndexChanged.connect(self._on_mode)
        self.view.anchorClicked.connect(self._on_anchor)
        self.spk_list.itemDoubleClicked.connect(lambda it: self.rename_speaker(it.data(Qt.UserRole)))
        self.b_rename.clicked.connect(lambda: self.spk_list.currentItem() and
                                      self.rename_speaker(self.spk_list.currentItem().data(Qt.UserRole)))
        self.b_merge.clicked.connect(self.merge_speakers)
        self.b_final.clicked.connect(self.run_final_pass)
        self.b_export.clicked.connect(self.export_dialog)
        self._ui_timer = QTimer(self, interval=50, timeout=self._tick)
        self._ui_timer.start()
        self._slow_timer = QTimer(self, interval=2000, timeout=self._slow_tick)
        self._slow_timer.start()

    # ================= Modèles =================
    def _load_models_async(self):
        def load():
            from transcr8.asr.whisper_backend import make_backend
            from transcr8.speakers.embedder import get_embedder
            try:
                self.bridge.status.emit("Chargement des modèles…")
                self.live_backend = make_backend(self.s.live_model)
                get_embedder()
                self.bridge.models_ready.emit("Modèles prêts — tout fonctionne en local.")
            except Exception as e:
                self.bridge.status.emit(f"Modèles introuvables : {e}")
        threading.Thread(target=load, daemon=True).start()

    def _final(self):
        if self.final_backend is None:
            from transcr8.asr.whisper_backend import make_backend
            self.final_backend = make_backend(self.s.final_model)
        return self.final_backend

    # ================= Audio =================
    def _fill_devices(self):
        self.dev.blockSignals(True)
        self.dev.clear()
        for d in devices.input_devices():
            self.dev.addItem(f"{d.name}  ({d.inputs} entrées)", d.name)
        i = self.dev.findData(self.s.input_device)
        self.dev.setCurrentIndex(max(0, i))
        self.dev.blockSignals(False)
        self._fill_channels()
        self.mon_dev.blockSignals(True)
        self.mon_dev.clear()
        for d in devices.output_devices():
            self.mon_dev.addItem(d.name, d.name)
        self.mon_dev.setCurrentIndex(max(0, self.mon_dev.findData(self.s.monitor_device)))
        self.mon_dev.blockSignals(False)

    def _fill_channels(self):
        d = devices.find(self.dev.currentData() or "", True)
        self.chan.blockSignals(True)
        self.chan.clear()
        for i in range(d.inputs if d else 1):
            self.chan.addItem(f"Canal {i + 1}", i)
        self.chan.setCurrentIndex(min(self.s.input_channel, max(0, self.chan.count() - 1)))
        self.chan.blockSignals(False)

    def _on_device(self):
        self._fill_channels()
        self._restart_input()

    def _restart_input(self):
        if self.engine.recording:
            return
        self.s.input_device = self.dev.currentData() or ""
        self.s.input_channel = self.chan.currentData() or 0
        self.s.samplerate = self.sr.currentData() or 48000
        self.s.save()
        try:
            self.engine.start()
            self.status(f"Entrée : {self.s.input_device} — canal {self.s.input_channel + 1}")
        except Exception as e:
            self.status(f"Entrée audio indisponible : {e}")

    def _on_gain(self, v):
        self.s.input_gain_db = float(v)
        self.gain_lbl.setText(f"{v:+d} dB")

    def _on_chain(self):
        from transcr8.audio.dsp import RecordChain
        self.s.chain_highpass, self.s.chain_leveler = self.c_hp.isChecked(), self.c_lev.isChecked()
        self.s.chain_compressor, self.s.chain_limiter = self.c_comp.isChecked(), self.c_lim.isChecked()
        self.engine.rec_chain = RecordChain(self.engine.sr, self.s.chain_highpass, self.s.chain_leveler,
                                            self.s.chain_compressor, self.s.chain_limiter)
        self.s.save()

    def _on_monitor(self, on: bool):
        self.s.monitor_device = self.mon_dev.currentData() or ""
        try:
            self.engine.set_monitor(on)
        except Exception as e:
            self.status(f"Écoute impossible : {e}")
        self.s.save()

    def _save_rec_settings(self):
        self.s.record_format = self.fmt.currentText()
        self.s.stereo = self.stereo.currentIndex() == 1
        self.s.save()

    def _update_folder_btn(self):
        p = Path(self.s.output_dir)
        self.folder_btn.setText("📁  " + (p.name or str(p)))
        self.folder_btn.setToolTip(str(p))

    def _choose_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Dossier des sessions", self.s.output_dir)
        if d:
            self.s.output_dir = d
            self.s.save()
            self._update_folder_btn()

    def _tick(self):
        m = self.engine.meter
        self.vu_raw.set_levels(m.raw_rms, m.raw_peak)
        self.vu_out.set_levels(m.out_rms, m.out_peak)
        self.clip.set(m.clip)
        if self.engine.recording:
            self.time_lbl.setText(tc(self.engine.elapsed))

    def _slow_tick(self):
        try:
            bps = bytes_per_second(self.s.record_format, self.s.samplerate, 2 if self.s.stereo else 1) \
                + bytes_per_second("WAV 24 bits", self.s.samplerate, 1)
            hours = free_bytes(Path(self.s.output_dir)) / bps / 3600
            self.disk_lbl.setText(f"Espace disque : environ {hours:.0f} h d'enregistrement")
            self.disk_lbl.setStyleSheet("color:#ff6b5a;" if hours < 2 else "")
        except Exception:
            pass
        if self.live is not None and self.engine.recording:
            self.lag_lbl.setText(f"Délai de transcription : {self.live.lag:.1f} s")
        if self.session is not None and self.ident is not None and self.engine.recording:
            self.ident.save(self.session.dir)
        self._watch_input()
        from transcr8.system.support import thermal_state
        th = thermal_state()
        if th >= 2 and self.engine.recording:
            msg = ("Mac très chaud : le texte en direct peut prendre du retard. "
                   "L'audio est en sécurité, et la passe finale rattrapera tout.")
            if getattr(self, "_thermal_warned", 0) < th:
                logging.getLogger("transcr8").warning("Température élevée : état %s, retard %.1f s", th,
                                                      self.live.lag if self.live else 0)
                self._thermal_warned = th
            self.lag_lbl.setText(msg)
            self.lag_lbl.setStyleSheet("color:#ffb347;")
        elif getattr(self, "_thermal_warned", 0):
            self._thermal_warned = 0
            self.lag_lbl.setStyleSheet("")
        if self._alarm_on:
            QApplication.beep()

    def _watch_input(self):
        """Carte de son débranchée : alarme, puis reprise automatique dès qu'elle revient."""
        try:
            st = self.engine.check_input()
        except Exception:
            return
        if st == "lost":
            self._alarm_on = True
            self.alarm.setText("⚠  CARTE DE SON DÉCONNECTÉE — rebranchez-la : l'enregistrement reprendra tout seul")
            self.alarm.setVisible(True)
        elif st == "back":
            self._alarm_on = False
            self.alarm.setVisible(False)
            self.status("Carte de son reconnectée. L'enregistrement continue ; la coupure est comblée par du silence.")
            if self.session and self.engine.recording:
                self.session.add_marker(self.engine.elapsed, "⚠ Carte de son reconnectée")
                self.render()

    def _on_signal_lost(self, lost: bool):
        self._alarm_on = lost
        self.alarm.setText("⚠  PERTE DE SIGNAL — aucun son ne provient de la matrice" if lost else "")
        self.alarm.setVisible(lost)
        if lost and self.session:
            self.session.add_marker(self.engine.elapsed, "⚠ Perte de signal")
            self.render()

    # ================= Session =================
    def new_session(self, auto: bool = False) -> bool:
        if self.engine.recording:
            return False
        if auto:   # télécommande : pas de fenêtre, titre daté, renommable ensuite
            ev = self._pending_event
            v = {"title": ev.get("title") or time.strftime("Session %Y-%m-%d %Hh%M"),
                 "client": ev.get("client", ""), "place": ev.get("place", ""),
                 "language": self.s.language, "lexicons": list(self.s.active_lexicons)}
        else:
            dlg = NewSessionDialog(sorted(self.brain.lexicons), self.s.active_lexicons, self.s.language, self,
                                   defaults=self._pending_event)
            if not dlg.exec():
                return False
            v = dlg.values()
        self.s.language, self.s.active_lexicons = v["language"], v["lexicons"]
        self.s.save()
        d = new_session_dir(Path(self.s.output_dir), v["title"])
        self.session = Session(d, v["title"], v["client"], v["place"])
        self.session.language, self.session.lexicons = v["language"], v["lexicons"]
        self.session.save(force=True)
        self._make_identifier()
        self._colors.clear()
        self._questions = self._paused = False
        self.render()
        return True

    def _make_identifier(self):
        voices = [Voice(r.id, e, r.name, r.role, r.organization) for r, e in self.brain.active_voices()]
        self.ident = SpeakerIdentifier(self.session, voices, self.s.speaker_threshold, self.s.cluster_threshold,
                                       self.s.unknown_label, self.s.number_unknowns)
        self.ident.load(self.session.dir)

    def open_session(self, path: str | None = None):
        if self.engine.recording:
            return
        d = path or QFileDialog.getExistingDirectory(self, "Ouvrir une session", self.s.output_dir)
        if not d:
            return
        try:
            self.session = Session.load(Path(d))
        except Exception as e:
            QMessageBox.critical(self, "Ouverture impossible", str(e))
            return
        self._make_identifier()
        self._colors.clear()
        self.render()

    def _check_recovery(self):
        for d in Session.find_interrupted(Path(self.s.output_dir)):
            r = QMessageBox.question(
                self, "Session interrompue",
                f"La session « {d.name} » a été interrompue (plantage ou panne).\n\n"
                "L'audio et le texte ont été sauvegardés en continu. Voulez-vous la récupérer ?")
            if r == QMessageBox.Yes:
                self.open_session(str(d))
                self.session.state = STATE_STOPPED
                self.session.save(force=True)
                if (d / "audio_brut.wav").exists() and QMessageBox.question(
                        self, "Passe finale", "Lancer la passe finale sur l'audio récupéré ?") == QMessageBox.Yes:
                    self.run_final_pass()
                return
            s = Session.load(d)
            s.state = STATE_STOPPED
            s.save(force=True)

    def _toggle_rec(self, on: bool):
        if on:
            if not self._start_recording():
                self.rec.blockSignals(True)
                self.rec.setChecked(False)
                self.rec.blockSignals(False)
        else:
            if QMessageBox.question(self, "Arrêter", "Arrêter l'enregistrement ?") != QMessageBox.Yes:
                self.rec.blockSignals(True)
                self.rec.setChecked(True)
                self.rec.blockSignals(False)
                return
            self._stop_recording()

    def _start_problem(self) -> str | None:
        if self.engine.recording:
            return "Déjà en enregistrement."
        if not self.rec.isEnabled():
            return "Fin de la session précédente en cours."
        if self.live_backend is None:
            return "Les modèles de transcription ne sont pas encore chargés."
        if self._in_stream_missing():
            return "Aucune entrée audio active. Vérifiez la carte de son."
        return None

    def _start_recording(self, auto: bool = False) -> bool:
        err = self._start_problem()
        if err:
            if auto:
                self.status(f"Télécommande : {err}")
            else:
                QMessageBox.warning(self, "Enregistrement", err)
            return False
        if self.session is None or self.session.segments or self.session.state != STATE_STOPPED:
            if not self.new_session(auto=auto):
                return False
        from transcr8.pipeline import LiveTranscriber
        self.session.state = STATE_RECORDING
        self.session.save(force=True)
        self.live = LiveTranscriber(self.session, self.ident, self.live_backend, self.brain, self.s,
                                    self.bridge.segment.emit, self.bridge.status.emit)
        self.live.start()
        self.engine.asr_sink = self.live.feed
        self.engine.start_recording(self.session.dir)
        self.sleep.start()
        self.rec.setText("■  ARRÊTER")
        for w in (self.dev, self.chan, self.sr, self.fmt, self.stereo, self.folder_btn):
            w.setEnabled(False)
        self.status("Enregistrement en cours — sauvegarde continue active.")
        return True

    def _in_stream_missing(self) -> bool:
        return self.engine._in_stream is None

    def _stop_recording(self):
        self.engine.stop_recording()
        self.engine.asr_sink = None
        self.sleep.stop()
        self.rec.setText("●  ENREGISTRER")
        self.rec.setEnabled(False)
        self.status("Fin de la transcription en direct…")

        def finish():
            self.live.stop(wait=True)
            self.bridge.stopped.emit()
        threading.Thread(target=finish, daemon=True).start()

    def _after_stop(self):
        self.rec.setEnabled(True)
        for w in (self.dev, self.chan, self.sr, self.fmt, self.stereo, self.folder_btn):
            w.setEnabled(True)
        self.session.duration = max(self.session.duration, self.engine.elapsed)
        self.session.state = STATE_STOPPED
        self.session.save(force=True)
        self.ident.save(self.session.dir)
        self.live = None
        self.status("Enregistrement terminé.")
        if self.s.final_pass:
            self.run_final_pass()

    def run_final_pass(self):
        if self.session is None or self.engine.recording:
            return
        src = self.session.dir / "audio_brut.wav"
        if not src.exists():
            QMessageBox.warning(self, "Passe finale", "Aucun enregistrement brut dans cette session.")
            return
        if any(s.edited for s in self.session.segments) and QMessageBox.question(
                self, "Passe finale",
                "La passe finale remplace le texte en direct, y compris vos modifications manuelles.\n"
                "Les corrections apprises par le cerveau seront réappliquées. Continuer ?") != QMessageBox.Yes:
            return
        self.progress.setVisible(True)
        self.progress.setValue(0)
        self.b_final.setEnabled(False)
        self._cancel_final = False
        self.status("Passe finale en cours (modèle le plus précis)…")
        sess, ident = self.session, self.ident

        def work():
            from transcr8.pipeline import final_pass
            try:
                segs = final_pass(sess, src, ident, self._final(), self.brain, sess.language,
                                  self.bridge.progress.emit, lambda: self._cancel_final)
                self.bridge.final_done.emit((sess, segs, None))
            except Exception as e:
                self.bridge.final_done.emit((sess, None, e))
        threading.Thread(target=work, daemon=True).start()

    def _on_final_done(self, payload):
        sess, segs, err = payload
        self.progress.setVisible(False)
        self.b_final.setEnabled(True)
        if err is not None:
            self.status(f"Passe finale interrompue : {err}")
            return
        sess.replace_segments(segs)
        sess.state = STATE_FINAL
        sess.save(force=True)
        if self.ident:
            self.ident.save(sess.dir)
        n = sum(1 for s in segs if s.flagged)
        self.status(f"Passe finale terminée — {len(segs)} passages, {n} à vérifier (surlignés).")
        if sess is self.session:
            self.render()

    # ================= Transcription affichée =================
    def _color(self, sid: str) -> str:
        if sid not in self._colors:
            self._colors[sid] = SPEAKER_COLORS[len(self._colors) % len(SPEAKER_COLORS)]
        return self._colors[sid]

    def render(self):
        """Affichage aéré : nom de l'intervenant, puis paragraphes de 1 à 3 phrases."""
        from transcr8.export.writers import ExportOptions, build
        if self.session is None:
            self.view.clear()
            self.session_lbl.setText("Aucune session")
            return
        s = self.session
        self.session_lbl.setText(s.title + (f" — {s.client}" if s.client else ""))
        opt = ExportOptions(mode=self.mode.currentData(), speaker_roles=False)
        parts = []
        for b in build(s, opt):
            if isinstance(b, Marker):
                parts.append(f'<p style="color:#ff0000; text-align:center; font-size:12px; font-weight:700; '
                             f'margin:18px 0;">——  {html.escape(b.label.upper())} · {tc(b.time)}  ——</p>')
                continue
            parts.append(f'<p style="margin-top:22px; margin-bottom:6px;">'
                         f'<a href="spk:{b.speaker_id}" style="color:{self._color(b.speaker_id)}; '
                         f'font-weight:700; text-decoration:none;">{html.escape(b.speaker)}</a>'
                         f'&nbsp;&nbsp;<span style="color:#6b7280; font-size:12px;">{tc(b.start)}</span></p>')
            for block, keys in zip(b.blocks, b.para.keys):
                sents = []
                for (txt, unc), key in zip(block, keys):
                    t = html.escape(txt)
                    if unc:
                        t = f'<span style="background:#5a4a12;">{t}</span>'
                    sents.append(f'<a href="seg:{key}" style="color:#e8eaed; text-decoration:none;">{t}</a>')
                parts.append('<p style="margin:0 0 12px 14px; line-height:150%;">' + " ".join(sents) + "</p>")
        sb = self.view.verticalScrollBar()
        pos = sb.value()
        self.view.setHtml("".join(parts))
        if self.autoscroll.isChecked():
            sb.setValue(sb.maximum())
        else:
            sb.setValue(pos)
        self._refresh_speakers()

    def _on_segment(self, seg):
        if seg in self.session.segments:
            self.render()

    def _refresh_speakers(self):
        cur = self.spk_list.currentItem().data(Qt.UserRole) if self.spk_list.currentItem() else None
        self.spk_list.clear()
        if not self.session:
            return
        counts: dict[str, float] = {}
        for s in self.session.segments:
            counts[s.speaker] = counts.get(s.speaker, 0) + (s.end - s.start)
        for sp in self.session.speakers.values():
            if sp.id not in counts:
                continue
            tag = " ★" if sp.voice_id else ""
            m, sec = divmod(int(counts[sp.id]), 60)
            it = QListWidgetItem(f"{sp.name}{tag}   ·  {m}:{sec:02d}")
            it.setData(Qt.UserRole, sp.id)
            it.setForeground(Qt.white)
            it.setToolTip("Voix reconnue par le cerveau" if sp.voice_id else "Voix de la session")
            self.spk_list.addItem(it)
            if sp.id == cur:
                self.spk_list.setCurrentItem(it)

    def _on_mode(self):
        self.s.view_mode = self.mode.currentData()
        self.s.save()
        self.render()

    def _on_anchor(self, url: QUrl):
        kind, _, ident = url.toString().partition(":")
        if kind == "spk":
            self.rename_speaker(ident)
        elif kind == "seg":
            self.edit_segment(ident)

    def edit_segment(self, sid: str):
        seg = self.session.find_segment(sid)
        if seg is None:
            return
        def play(stop: bool):
            from transcr8.audio import playback
            if stop:
                playback.stop()
                return
            try:
                playback.play(self.session.dir, seg.start, seg.end, self.s.monitor_device)
            except Exception as e:
                self.status(f"Écoute impossible : {e}")
        dlg = SegmentDialog(seg, list(self.session.speakers.values()), self, play=play)
        if not dlg.exec():
            return
        v = dlg.values()
        wrong, right = v["learn"]
        if wrong and right:
            self.brain.learn(wrong, right)
            for s in self.session.segments:
                s.text = self.brain.apply_corrections(s.text)
        if v["text"] != seg.text:
            seg.text, seg.edited = v["text"], True
        if v["speaker"] and v["speaker"] != seg.speaker:
            seg.speaker = v["speaker"]
        seg.flagged = False
        self.session.save(force=True)
        self.render()

    def find_replace(self):
        if self.session is None:
            return
        dlg = FindReplaceDialog(self.session.count_matches, self)
        if not dlg.exec():
            return
        v = dlg.values()
        n = self.session.replace_all(v["find"], v["replace"], v["case"], v["whole"])
        if v["learn"] and v["find"].strip() and v["replace"].strip():
            self.brain.learn(v["find"].strip(), v["replace"].strip())
        self.render()
        self.status(f"{n} remplacement(s)." + (" Correction apprise." if v["learn"] else ""))

    def rename_speaker(self, sid: str):
        sp = self.session.speaker(sid) if self.session else None
        if sp is None:
            return
        centroid = self.ident.centroid(sid) if self.ident else None
        dlg = SpeakerDialog(sp, centroid is not None, self)
        if not dlg.exec():
            return
        self.session.rename_speaker(sid, dlg.name.text().strip(), dlg.role.text().strip(), dlg.org.text().strip())
        if dlg.save_voice.isChecked() and centroid is not None:
            rec = self.brain.add_voice(VoiceRecord("", sp.name, sp.role, sp.organization, consent=True,
                                                   consent_text="Consentement confirmé par l'opérateur"),
                                       centroid)
            sp.voice_id = rec.id
            self.session.save(force=True)
        self.render()

    def merge_speakers(self):
        it = self.spk_list.currentItem()
        if it is None or self.session is None:
            return
        absorb = it.data(Qt.UserRole)
        others = [s for s in self.session.speakers.values() if s.id != absorb]
        if not others:
            return
        name, ok = QInputDialog.getItem(self, "Fusionner",
                                        f"« {self.session.speakers[absorb].name} » est en fait :",
                                        [s.name for s in others], 0, False)
        if ok:
            keep = next(s.id for s in others if s.name == name)
            self.session.merge_speakers(keep, absorb)
            if self.ident:
                self.ident.merge(keep, absorb)
                self.ident.save(self.session.dir)
            self.render()

    def add_marker(self, label: str):
        if self.session is None:
            return
        if label == MARKERS[0][1]:
            self._questions = True
        elif label == MARKERS[1][1]:
            self._questions = False
        elif label == MARKERS[2][1]:
            self._paused = True
        elif label == MARKERS[3][1]:
            self._paused = False
        t = self.engine.elapsed if self.engine.recording else self.session.duration
        self.session.add_marker(t, label)
        self.render()

    def add_note(self):
        text, ok = QInputDialog.getText(self, "Note", "Note à insérer (ex. diapo 12) :")
        if ok and text.strip():
            self.add_marker(f"[{text.strip()}]")

    # ================= Télécommande =================
    def _start_remote(self):
        if self.remote:
            self.remote.stop()
            self.remote = None
        if not self.s.remote_enabled:
            return
        try:
            self.remote = RemoteServer(self._remote_call, self._remote_status_safe, self.s.remote_port,
                                       self.s.remote_lan, self.s.remote_token, captions=self._captions_safe)
            self.remote.start()
        except (OSError, ValueError) as e:
            self.remote = None
            self.status(f"Télécommande indisponible (port {self.s.remote_port}) : {e}")

    def remote_dialog(self):
        dlg = RemoteDialog(self.s, self)
        if dlg.exec():
            dlg.apply()
            self._start_remote()
            self.status("Télécommande active." if self.remote else "Télécommande désactivée.")

    def _remote_call(self, name: str, params: dict) -> dict:
        """Fil du serveur → fil de l'interface, avec attente du résultat."""
        job = {"fn": lambda: self._remote_action(name, params), "done": threading.Event()}
        self.bridge.remote.emit(job)
        if not job["done"].wait(5):
            raise TimeoutError("l'application ne répond pas")
        if "error" in job:
            raise job["error"]
        return job["result"]

    def _remote_status_safe(self) -> dict:
        job = {"fn": self.remote_status, "done": threading.Event()}
        self.bridge.remote.emit(job)
        if not job["done"].wait(2):
            return {"app": APP_NAME, "busy": True}
        return job.get("result", {"app": APP_NAME, "busy": True})

    def _captions_safe(self, n: int) -> list:
        job = {"fn": lambda: self.captions(n), "done": threading.Event()}
        self.bridge.remote.emit(job)
        return job.get("result", []) if job["done"].wait(2) else []

    def captions(self, n: int = 8) -> list:
        """Derniers passages pour les sous-titres en direct (texte épuré, nom au changement de voix)."""
        s = self.session
        if s is None or not s.segments:
            return []
        all_segs = s.segments
        start = max(0, len(all_segs) - n)
        out = []
        for i in range(start, len(all_segs)):
            seg = all_segs[i]
            text = seg.display("epure")
            if not text:
                continue
            sp = s.speakers.get(seg.speaker)
            out.append({"text": text, "speaker": sp.name if sp else "",
                        "new_speaker": i == 0 or all_segs[i - 1].speaker != seg.speaker, "id": seg.id})
        return out

    def _caption_cfg(self) -> dict:
        from transcr8.config import Settings
        return {**Settings().captions_out, **(self.s.captions_out or {})}

    def caption_output_dialog(self):
        dlg = CaptionOutputDialog(self._caption_cfg(), self, on_apply=self._apply_caption_output)
        dlg.exec()

    def _apply_caption_output(self, cfg, display_id=None, mode=None):
        """cfg None : arrêter la sortie. Sinon : enregistrer, changer le mode d'écran au besoin, afficher."""
        from PySide6.QtGui import QGuiApplication

        from transcr8.system import displays
        from transcr8.ui.caption_output import CaptionWindow
        if cfg is None:
            if self.cap_win:
                self.cap_win.close()
                self.cap_win = None
            self.status("Sortie sous-titres arrêtée.")
            return
        self.s.captions_out = cfg
        self.s.save()
        if mode is not None and display_id is not None:
            if displays.set_mode(display_id, mode):
                self.status(f"Écran réglé en {mode.label}.")
            else:
                self.status("Changement de mode impossible : l'écran garde son mode actuel.")
        screen = next((sc for sc in QGuiApplication.screens() if sc.name() == cfg.get("screen")), None)
        if self.cap_win is None:
            self.cap_win = CaptionWindow(cfg, self.captions)
            self.cap_win.destroyed.connect(lambda *_: setattr(self, "cap_win", None))
            self.cap_win.setAttribute(Qt.WA_DeleteOnClose)
        self.cap_win.configure(cfg)

        def place():
            w = self.cap_win
            if w is None:
                return
            if screen is None:            # aperçu : fenêtre ordinaire, déplaçable
                w.setWindowFlags(Qt.Window)
                w.setCursor(Qt.ArrowCursor)
                w.resize(960, 540)
                w.show()
            else:
                w.setWindowFlags(Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
                w.setCursor(Qt.BlankCursor)
                w.setScreen(screen)
                w.setGeometry(screen.geometry())
                w.show()
                displays.raise_above_menu_bar(w)
            self.activateWindow()          # le clavier reste à l'opérateur
        QTimer.singleShot(1500 if mode is not None else 0, place)   # laisse l'écran changer de mode
        self.status("Sortie sous-titres active" + (f" sur {screen.name()}" if screen else " (aperçu)")
                    + ". Échap sur la sortie ou Ctrl+T pour la régler.")

    def _screens_changed(self, *_):
        from PySide6.QtGui import QGuiApplication
        n = len(QGuiApplication.screens())
        self.status(f"Écrans détectés : {n}. Menu Télécommande → Sortie sous-titres pour l'utiliser."
                    if n > 1 else "Un seul écran détecté.")
        if self.cap_win and self.cap_win.screen() not in QGuiApplication.screens():
            self.cap_win.close()

    def captions_dialog(self):
        if not self.remote:
            QMessageBox.information(self, "Sous-titres en direct",
                                    "Activez d'abord la télécommande (menu Télécommande), qui sert aussi les sous-titres.")
            return
        host = "127.0.0.1"
        tok = f"&token={self.s.remote_token}" if self.s.remote_lan else ""
        base = f"http://{host}:{self.s.remote_port}/captions"
        box = QMessageBox(self)
        box.setWindowTitle("Sous-titres en direct")
        box.setTextFormat(Qt.RichText)
        box.setTextInteractionFlags(Qt.TextSelectableByMouse)
        box.setText(
            "<b>Écran ou projecteur</b> (plein écran dans le navigateur) :<br>"
            f"<code>{base}?size=56{tok}</code><br><br>"
            "<b>OBS / vMix</b> (source navigateur, 1920 × 1080, fond transparent) :<br>"
            f"<code>{base}?bg=transparent&size=52&lines=2{tok}</code><br><br>"
            "<b>Incrustation sur fond vert</b> :<br>"
            f"<code>{base}?bg=green&lines=2{tok}</code><br><br>"
            "Réglages : <code>size</code> (taille), <code>lines</code> (lignes), <code>names=0</code> (sans noms), "
            "<code>align=center</code>, <code>color</code>.<br>"
            + ("Depuis un autre ordinateur, remplacez 127.0.0.1 par l'adresse IP de ce Mac."
               if self.s.remote_lan else "Pour un autre ordinateur, autorisez le réseau dans le menu Télécommande."))
        b_open = box.addButton("Ouvrir dans le navigateur", QMessageBox.AcceptRole)
        box.addButton("Fermer", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is b_open:
            QDesktopServices.openUrl(QUrl(f"{base}?size=56{tok}"))

    def _run_remote_job(self, job):
        try:
            job["result"] = job["fn"]()
        except Exception as e:
            job["error"] = e
        finally:
            job["done"].set()

    def _set_rec_button(self, on: bool):
        self.rec.blockSignals(True)
        self.rec.setChecked(on)
        self.rec.blockSignals(False)

    def _remote_action(self, name: str, p: dict) -> dict:
        armed = time.monotonic() - self._stop_armed < 3
        if name == "rec_toggle":
            name = "rec_stop" if self.engine.recording else "rec_start"
        if name == "rec_start":
            if self._start_recording(auto=True):
                self._set_rec_button(True)
                return {"message": "Enregistrement démarré"}
            return {"ok": False, "message": self._start_problem() or "Impossible de démarrer"}
        if name == "rec_stop":
            if not self.engine.recording:
                return {"ok": False, "message": "Pas d'enregistrement en cours"}
            if str(p.get("confirm", "")).lower() in ("1", "true") or armed:
                self._stop_armed = 0.0
                self._set_rec_button(False)
                self._stop_recording()
                return {"message": "Enregistrement arrêté"}
            self._stop_armed = time.monotonic()
            self.status("Télécommande : appuyez de nouveau dans les 3 s pour arrêter.")
            return {"armed": True, "message": "Appuyez encore pour arrêter"}
        if self.session is None and name in ("questions_start", "questions_end", "questions_toggle", "pause",
                                             "resume", "pause_toggle", "next_speaker", "note"):
            return {"ok": False, "message": "Aucune session"}
        if name == "questions_toggle":
            name = "questions_end" if self._questions else "questions_start"
        if name == "pause_toggle":
            name = "resume" if self._paused else "pause"
        idx = {"questions_start": 0, "questions_end": 1, "pause": 2, "resume": 3, "next_speaker": 4}
        if name in idx:
            self.add_marker(MARKERS[idx[name]][1])
            return {"message": MARKERS[idx[name]][1]}
        if name == "note":
            text = str(p.get("text", "")).strip()
            if not text:
                return {"ok": False, "message": "Texte de note vide"}
            self.add_marker(f"[{text[:200]}]")
            return {"message": "Note ajoutée"}
        if name == "mute_alarm":
            self._alarm_on = False
            return {"message": "Alarme coupée"}
        if name == "monitor_toggle":
            self.mon_on.setChecked(not self.mon_on.isChecked())
            return {"message": "Écoute " + ("active" if self.mon_on.isChecked() else "coupée")}
        if name in ("captions_on", "captions_off", "captions_toggle"):
            on = name == "captions_on" or (name == "captions_toggle" and self.cap_win is None)
            if on and self.cap_win is None:
                self._apply_caption_output(self._caption_cfg())
            elif not on:
                self._apply_caption_output(None)
            return {"message": "Sous-titres " + ("affichés" if on else "masqués")}
        if name == "view_toggle":
            self.mode.setCurrentIndex(1 - self.mode.currentIndex())
            return {"message": self.mode.currentText()}
        return {"ok": False, "message": "Action non prise en charge"}

    def remote_status(self) -> dict:
        s = self.session
        rec = bool(self.engine.recording)
        speaker = ""
        if s and s.segments:
            sp = s.speakers.get(s.segments[-1].speaker)
            speaker = sp.name if sp else ""
        el = self.engine.elapsed if rec else (s.duration if s else 0.0)
        return {
            "app": APP_NAME, "version": __version__,
            "ready": self.live_backend is not None,
            "recording": rec,
            "stop_armed": rec and time.monotonic() - self._stop_armed < 3,
            "stopping": not self.rec.isEnabled(),
            "elapsed": round(el, 1), "elapsed_tc": tc(el),
            "questions": self._questions, "paused": self._paused,
            "signal_lost": self.alarm.isVisible(),
            "alarm": self._alarm_on,
            "monitor": self.mon_on.isChecked(),
            "captions_out": self.cap_win is not None,
            "view": self.mode.currentData(),
            "session": s.title if s else "",
            "speaker": speaker,
            "speakers": len({x.speaker for x in s.segments}) if s else 0,
            "level_dbfs": round(float(self.engine.meter.raw_rms), 1),
            "lag": round(self.live.lag, 1) if (self.live is not None and rec) else 0.0,
        }

    # ================= Export =================
    def export_dialog(self):
        if self.session is None or not self.session.segments:
            QMessageBox.information(self, "Exporter", "Aucune transcription à exporter.")
            return
        lang = self.session.language
        if lang not in ("fr", "en"):   # « auto » : langue la plus parlée
            en = sum(x.end - x.start for x in self.session.segments if x.language == "en")
            lang = "en" if en > sum(x.end - x.start for x in self.session.segments) / 2 else "fr"
        dlg = ExportDialog(self.s, self.mode.currentData(), self, client=self.session.client, lang=lang)
        if not dlg.exec():
            return
        kinds, opt = dlg.values()
        self.s.export_logo, self.s.export_timestamps, self.s.timecode_offset = opt.logo, opt.timestamps, opt.offset
        self.s.export_style, self.s.export_brand = opt.style, opt.brand
        self.s.export_client_color = opt.client_color
        if opt.brand != "captiv8" and self.session.client and opt.logo:
            self.s.client_logos[self.session.client] = opt.logo   # retrouvé à la prochaine session de ce client
        if self.session.client:
            self.s.client_styles[self.session.client] = opt.house
        self.s.save()
        base = self.session.dir / ("Transcription - " + "".join(
            c if c.isalnum() or c in " -_" else "_" for c in self.session.title))
        done = []
        for k in kinds:
            try:
                done.append(export(self.session, k, base, opt).name)
            except Exception as e:
                QMessageBox.critical(self, "Export", f"{k} : {e}")
        if done:
            self.status("Exporté : " + ", ".join(done))
            self.reveal()

    # ================= Résumé et traduction (modèle local) =================
    def _ui(self, fn):
        """Exécute fn dans le fil de l'interface (depuis un fil de travail)."""
        self.bridge.remote.emit({"fn": fn, "done": threading.Event()})

    def _ai_ready(self, what: str) -> bool:
        from transcr8 import llm
        if self.session is None or not self.session.segments:
            QMessageBox.information(self, what, "Aucune transcription.")
            return False
        if self.engine.recording:
            QMessageBox.information(self, what, "Arrêtez l'enregistrement d'abord : le modèle de langue "
                                    "ralentirait la transcription en direct.")
            return False
        if not llm.available():
            QMessageBox.warning(self, what, "Le modèle de résumé et de traduction n'est pas installé.\n\n"
                                "Relancez « Installer Transcr8 » (connexion Internet requise une seule fois).")
            return False
        return True

    def _ai_run(self, title: str, work, done):
        from PySide6.QtWidgets import QProgressDialog
        dlg = QProgressDialog(title + "… (sur ce Mac, rien n'est envoyé)", "Annuler", 0, 100, self)
        dlg.setWindowTitle(title)
        dlg.setMinimumDuration(0)
        dlg.setAutoClose(False)
        dlg.setValue(0)
        state = {"cancel": False}
        dlg.canceled.connect(lambda: state.update(cancel=True))

        def progress(i, n):
            if state["cancel"]:
                raise InterruptedError
            self._ui(lambda: dlg.setValue(int(100 * i / max(1, n))))

        def run():
            try:
                res, err = work(progress), None
            except InterruptedError:
                res, err = None, None
            except Exception as e:
                logging.getLogger(__name__).exception(title)
                res, err = None, e

            def finish():
                dlg.close()
                if err is not None:
                    QMessageBox.critical(self, title, str(err))
                elif res is not None:
                    done(res)
            self._ui(finish)
        threading.Thread(target=run, daemon=True).start()

    def _doc_lang(self) -> str:
        segs = self.session.segments
        en = sum(x.end - x.start for x in segs if x.language == "en")
        return "en" if en > sum(x.end - x.start for x in segs) / 2 else "fr"

    def _ai_base(self):
        return self.session.dir / ("Transcription - " + "".join(
            c if c.isalnum() or c in " -_" else "_" for c in self.session.title))

    def summary_dialog(self):
        if not self._ai_ready("Résumé"):
            return
        langs = ["Français", "English"]
        cur = 1 if self._doc_lang() == "en" else 0
        choice, ok = QInputDialog.getItem(self, "Résumé", "Langue du résumé :", langs, cur, False)
        if not ok:
            return
        lang = "en" if choice == "English" else "fr"
        from transcr8 import llm
        from transcr8.export.ai_docs import summarize, write_summary
        session, base = self.session, self._ai_base()

        def work(progress):
            summ = summarize(session, llm.get_backend(), lang, progress)
            return write_summary(session, summ, base, lang)

        def done(files):
            self.status("Résumé : " + ", ".join(p.name for p in files))
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(files[-1])))
        self._ai_run("Résumé", work, done)

    def translate_dialog(self):
        if not self._ai_ready("Traduction"):
            return
        src = self._doc_lang()
        target = "en" if src == "fr" else "fr"
        kinds = ["Word (.docx)", "PDF", "Sous-titres SRT", "Sous-titres VTT", "Texte (.txt)"]
        choice, ok = QInputDialog.getItem(
            self, "Traduction", f"Traduire vers {'l’anglais' if target == 'en' else 'le français'} "
            "(segment par segment, timecodes conservés).\nFormat :", ["Tous"] + kinds, 0, False)
        if not ok:
            return
        chosen = kinds if choice == "Tous" else [choice]
        from transcr8 import llm
        from transcr8.export.ai_docs import translate_session
        from transcr8.export.writers import ExportOptions, export
        session, base, s = self.session, self._ai_base(), self.s
        mode = self.mode.currentData()
        opt = ExportOptions(mode="verbatim", lang=target, logo=s.export_logo, style=s.export_style,
                            brand=s.export_brand, client_color=s.export_client_color,
                            timestamps=s.export_timestamps, offset=s.timecode_offset,
                            house=s.client_styles.get(session.client, {}) if session.client else {})
        out = base.with_name(base.name + (" (EN)" if target == "en" else " (FR)"))

        def work(progress):
            tr = translate_session(session, llm.get_backend(), target, mode, progress)
            return [export(tr, k, out, opt).name for k in chosen]

        def done(names):
            self.status("Traduction : " + ", ".join(names))
            self.reveal()
        self._ai_run("Traduction", work, done)

    def reveal(self):
        if self.session:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.session.dir)))

    def export_fiche(self):
        from transcr8.export.fiche import write_fiche
        p, _ = QFileDialog.getSaveFileName(self, "Fiche conférencier",
                                           str(Path.home() / "Fiche_conferencier_Transcr8.pdf"), "PDF (*.pdf)")
        if p:
            write_fiche(Path(p))
            QDesktopServices.openUrl(QUrl.fromLocalFile(p))

    # ================= Enregistrement d'intervenants =================
    def import_enrollments(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Enregistrements d'intervenants", "",
                                                "Audio (*.wav *.mp3 *.m4a *.aiff *.aif *.flac *.caf)")
        for f in files:
            self._analyze_enrollment(Path(f))

    def save_client_template(self):
        from transcr8.brain.client_pack import make_template
        path, _ = QFileDialog.getSaveFileName(self, "Classeur de préparation client",
                                              str(Path.home() / "Desktop" / "Transcr8_Preparation.xlsx"),
                                              "Excel (*.xlsx)")
        if path:
            make_template(Path(path))
            self.status(f"Classeur créé : {Path(path).name} — à envoyer au client avec le guide.")

    def import_client_pack(self):
        from transcr8.brain.client_pack import read_pack
        d = QFileDialog.getExistingDirectory(self, "Dossier reçu du client", str(Path.home() / "Downloads"))
        if not d:
            return
        pack = read_pack(Path(d))
        box = QMessageBox(self)
        box.setWindowTitle("Dossier client")
        box.setText("Voici ce que Transcr8 a trouvé :")
        box.setInformativeText(pack.summary() + "\n\nTout importer ?")
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.Cancel)
        if box.exec() != QMessageBox.Yes:
            return
        terms = pack.all_terms()
        self.brain.add_terms(pack.lexicon_name, terms)
        self.brain.add_terms("Noms des intervenants", [s.name for s in pack.speakers])
        if pack.lexicon_name not in self.s.active_lexicons:
            self.s.active_lexicons.append(pack.lexicon_name)
        if pack.logo:
            import shutil
            from transcr8.config import app_support_dir
            dst = app_support_dir() / "logos" / f"{pack.client}{pack.logo.suffix.lower()}".replace("/", "-")
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(pack.logo, dst)
            self.s.client_logos[pack.client] = str(dst)
        lang = pack.language_code()
        self.s.language = lang if lang != "auto" else self.s.language
        self._pending_event = {"title": pack.event.get("title", ""), "client": pack.client,
                               "place": pack.event.get("place", "")}
        self.s.save()
        msg = f"{pack.client} : {len(terms)} termes ajoutés au lexique « {pack.lexicon_name} »."
        if pack.voices:
            if self.live_backend is None:
                msg += " Les voix seront à importer quand les modèles seront chargés (Cerveau > Importer des enregistrements)."
            else:
                msg += f" Analyse de {len(pack.voices)} voix…"
                self._analyze_many(pack.voices, pack.speakers)
        self.status(msg)

    def _analyze_many(self, paths: list[Path], speakers: list):
        """Analyse les voix une à une ; le classeur fait foi pour l'orthographe, la fonction et l'organisation."""
        from transcr8.brain.client_pack import _norm

        def match(p: Path):
            st = _norm(p.stem)
            for sp in speakers:
                if _norm(sp.last) and _norm(sp.last) in st and _norm(sp.first) in st:
                    return sp
            return None

        def work():
            from transcr8.brain.enrollment import enroll_file
            for p in paths:
                try:
                    res = enroll_file(p, self.live_backend)
                    sp = match(p)
                    if sp:
                        res.name = sp.name
                        res.role = sp.role or res.role
                        res.organization = sp.organization or res.organization
                        res.name_mismatch = False
                    self.bridge.enrollment.emit(res, str(p))
                except Exception as e:
                    self.bridge.status.emit(f"{p.name} : analyse impossible ({e})")
        threading.Thread(target=work, daemon=True).start()

    def record_enrollment(self):
        if self.engine._in_stream is None:
            QMessageBox.warning(self, "Entrée", "Aucune entrée audio active.")
            return
        dlg = RecordEnrollmentDialog(self.engine, self)
        if not dlg.exec():
            return
        import soundfile as sf
        audio = np.concatenate(dlg.chunks)
        name, ok = QInputDialog.getText(self, "Nom du fichier", "NOM_Prenom de l'intervenant :")
        stem = (name.strip() if ok and name.strip() else f"intervenant_{int(time.time())}").replace(" ", "_")
        path = Path(tempfile.gettempdir()) / f"{stem}.wav"
        sf.write(str(path), audio, self.engine.sr, subtype="PCM_24")
        self._analyze_enrollment(path)

    def _analyze_enrollment(self, path: Path):
        self.status(f"Analyse de {path.name}…")

        def work():
            from transcr8.brain.enrollment import enroll_file
            try:
                res = enroll_file(path, self.live_backend)
                self.bridge.enrollment.emit(res, str(path))
            except Exception as e:
                self.bridge.status.emit(f"{path.name} : analyse impossible ({e})")
        threading.Thread(target=work, daemon=True).start()

    def _review_enrollment(self, res, path: str):
        dlg = EnrollmentReviewDialog(res, path, self)
        if not dlg.exec():
            return
        v = dlg.values()
        rec = VoiceRecord("", v["name"], v["role"], v["organization"], spelled=v["spelled"],
                          consent=v["consent"], consent_text=res.consent_text or "Consentement écrit",
                          expires=v["expires"], languages=res.languages,
                          quality={"snr_db": round(res.quality.snr_db, 1),
                                   "duration": round(res.quality.duration, 1)} if res.quality else {})
        self.brain.add_voice(rec, res.embedding, Path(path))
        if self.ident is not None:
            self.ident.voices.append(Voice(rec.id, res.embedding, rec.name, rec.role, rec.organization))
        self.status(f"« {rec.name} » ajouté au cerveau.")

    # ================= Divers =================
    def check_update(self):
        from transcr8.system import updater
        if self.engine.recording:
            QMessageBox.information(self, "Mise à jour", "Arrêtez l'enregistrement avant de mettre à jour.")
            return
        token = updater.get_token()
        if not token:
            try:   # dépôt public : pas de jeton à demander
                updater.latest("")
                token = ""
            except updater.UpdateError:
                token = None
        if token is None:
            token, ok = QInputDialog.getText(
                self, "Mise à jour — accès au dépôt",
                "Collez le jeton GitHub de Captiv8 (lecture seule).\n\n"
                "Pour le créer : GitHub > Settings > Developer settings > Fine-grained tokens,\n"
                "dépôt « transcr8 » seulement, permission Contents : Read-only.\n\n"
                "Il est rangé dans le trousseau du Mac et n'est demandé qu'une fois.",
                QLineEdit.Password)
            token = token.strip()
            if not ok or not token:
                return
            remember = True
        else:
            remember = False
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            last = updater.latest(token)
            mine = updater.installed_sha()
            notes = updater.changes_since(token, mine, last.sha) if mine and mine != last.sha else []
        except updater.UpdateError as e:
            QApplication.restoreOverrideCursor()
            if "jeton" in str(e).lower() and not remember:
                updater.forget_token()
            QMessageBox.warning(self, "Mise à jour", str(e))
            return
        finally:
            if QApplication.overrideCursor():
                QApplication.restoreOverrideCursor()
        if remember:
            updater.set_token(token)
        if mine == last.sha:
            QMessageBox.information(self, "Mise à jour", f"Transcr8 est à jour ({__version__}, {last.date}).")
            return
        detail = "\n".join("• " + n for n in notes[:12]) if notes else f"• {last.message}"
        q = QMessageBox.question(
            self, "Mise à jour disponible",
            f"Une nouvelle version est disponible ({last.date}) :\n\n{detail}\n\n"
            "Transcr8 va se fermer, s'installer dans le Terminal (quelques minutes) puis se rouvrir.\n"
            "Vos sessions, voix, lexiques et réglages sont conservés.\n\nMettre à jour maintenant ?")
        if q != QMessageBox.Yes:
            return
        if self.session is not None:
            self.session.save(force=True)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            src = updater.download(token, last.sha)
            updater.launch_installer(src)
        except Exception as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.critical(self, "Mise à jour", f"Téléchargement impossible : {e}")
            return
        QApplication.restoreOverrideCursor()
        logging.getLogger(__name__).info("Mise à jour vers %s lancée", last.sha[:8])
        QApplication.quit()

    def support_report(self):
        from transcr8.system.support import make_report
        extra = {"recording": self.engine.recording, "reconnects": self.engine.reconnects,
                 "dropped_blocks": self.engine.meter.dropped_blocks,
                 "lag": round(self.live.lag, 1) if self.live is not None else None}
        try:
            path = make_report(Path.home() / "Desktop", extra)
        except Exception as e:
            QMessageBox.warning(self, "Rapport", f"Création impossible : {e}")
            return
        QMessageBox.information(self, "Rapport pour le soutien",
                                f"Le rapport est sur le Bureau :\n{path.name}\n\n"
                                "Il contient le journal d'activité, les réglages et la configuration du Mac. "
                                "Aucun audio ni texte de client. Envoyez-le à Captiv8.")
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))

    def about(self):
        box = QMessageBox(self)
        box.setWindowTitle(f"À propos de {APP_NAME}")
        box.setIconPixmap(QPixmap(str(asset("captiv8_256.png"))).scaled(
            96, 96, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        box.setText(f"<h2>{APP_NAME}</h2><p>Version {__version__}</p>"
                    f"<p>Enregistrement et transcription multi-intervenants,<br>entièrement sur cet ordinateur.</p>"
                    f"<p>© {COMPANY} — captiv8.live</p>")
        box.exec()

    def status(self, msg: str):
        self.statusBar().showMessage(msg)

    def closeEvent(self, e):
        if self.engine.recording:
            if QMessageBox.question(self, "Quitter", "Un enregistrement est en cours. Arrêter et quitter ?") \
                    != QMessageBox.Yes:
                e.ignore()
                return
            self.engine.stop_recording()
            if self.live:
                self.live.stop(wait=True)
            if self.session:
                self.session.state = STATE_STOPPED
                self.session.save(force=True)
        self._cancel_final = True
        if self.remote:
            self.remote.stop()
        self.sleep.stop()
        self.engine.stop()
        self.s.save()
        e.accept()
