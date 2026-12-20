"""LIPVISION desktop shell. No sources are opened at construction."""
from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import QEvent, Qt, QTimer, QSize, QSignalBlocker
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication, QFrame, QMainWindow, QStackedWidget, QWidget

from ..diagnostics import Monitor
from ..registry import Catalogue, FACE, MODELS, MOTION_ONLY, ModelError
from ..settings import Settings, load
from .actions import LibraryActions, confirm
from .editor import Editor, HistoryPage
from .management import Diagnostics, ModelManager, Preferences, locale, model_choices, set_cameras
from .playback import Playback
from .theme import DARK, LIGHT, configure_fonts, icon, stylesheet, update_icons
from .widgets import Chart, Feed, SignalArt, button, choose, column, glyph, label, row, rule, scroll, set_role
from .workspace import Laboratory, Overview, Performance, SourceView

NAV = {
    "home": ("Tổng quan", "home"),
    "live": ("Camera trực tiếp", "camera"),
    "video": ("Phân tích video", "video"),
    "lab": ("Chuyển động môi", "lab"),
    "models": ("Kho mô hình", "model"),
    "editor": ("Phụ đề", "text"),
    "history": ("Lịch sử", "history"),
    "perf": ("Hiệu năng", "performance"),
    "preferences": ("Cài đặt", "settings"),
    "diagnostics": ("Chẩn đoán", "diag"),
}


class Window(QMainWindow, LibraryActions, Playback):
    def __init__(self, settings: Settings | None = None):
        super().__init__()
        self.setWindowTitle("LIPVISION  ·  Visual Speech Recognition System")
        self.setWindowIcon(icon("logo", DARK.accent))
        self.setMinimumSize(820, 580)
        available = self.screen().availableGeometry()
        self.resize(min(1360, int(available.width() * 0.94)), min(885, int(available.height() * 0.93)))
        self.catalogue = Catalogue()
        loaded, warning = (settings, "") if settings else load()
        self.cfg = self.valid_settings(loaded)
        self.monitor = Monitor()
        self.cues = []
        self.owner, self.dirty = None, False
        self.camera_names = []
        self.current = "home"
        self.compact = None
        self._build()
        self.connect_media()
        self.connect_library()
        self.home.live.clicked.connect(lambda: self.navigate("live"))
        self.home.video.clicked.connect(self.open_video)
        self.home.manage.clicked.connect(lambda: self.navigate("models"))
        self.home.editor.clicked.connect(lambda: self.navigate("editor"))
        self.lab.live.clicked.connect(lambda: self.navigate("live"))
        self.lab.video.clicked.connect(lambda: self.navigate("video"))
        QShortcut(QKeySequence("Ctrl+O"), self, activated=self.open_video)
        self.configure()
        self.navigate("home")
        self._density()
        self.heartbeat = QTimer(self, interval=120)
        self.heartbeat.setTimerType(Qt.TimerType.PreciseTimer)
        self.heartbeat.timeout.connect(self.tick)
        self.heartbeat.start()
        self.monitor_timer = QTimer(self, interval=1200)
        self.monitor_timer.timeout.connect(self.resources)
        self.monitor_timer.start()
        self.resources()
        if warning:
            self.tell(warning, "warning")
        elif self.catalogue.errors:
            self.tell(self.catalogue.errors[0], "warning")
        else:
            try:
                FACE.check(MODELS, full=False)
                if self.cfg.model != loaded.model:
                    self.tell("Chưa có mô hình phù hợp. Đang dùng chế độ phân tích môi. "
                              "Có thể thêm mô hình trong Kho mô hình.", "warning")
            except (ModelError, OSError) as exc:
                self.tell(f"Chỉ xem hình. {exc}", "warning")

    def valid_settings(self, settings: Settings) -> Settings:
        if settings.model != MOTION_ONLY:
            try:
                self.catalogue.require(settings.model, settings.language).check(full=False)
            except (ModelError, OSError):
                return replace(settings, model=MOTION_ONLY)
        return settings

    def _build(self):
        body = QWidget()
        body.setObjectName("body")
        self.setCentralWidget(body)
        outer = row(body, gap=0)
        self.sidebar = QWidget()
        self.sidebar.setObjectName("sidebar")
        nav = column(self.sidebar, gap=4)
        nav.setContentsMargins(12, 18, 12, 14)
        logo_row = row(gap=8)
        self.logo = glyph("logo", 37)
        logo_row.addWidget(self.logo)
        self.brand = label("LIPVISION", "brand")
        logo_row.addWidget(self.brand)
        logo_row.addStretch()
        nav.addLayout(logo_row)
        nav.addSpacing(14)
        self.buttons, self.headings = {}, []
        for key, (name, symbol) in NAV.items():
            if key in {"home", "models", "perf"}:
                title = label({"home": "PHÂN TÍCH", "models": "THƯ VIỆN", "perf": "HỆ THỐNG"}[key], "group")
                title.setContentsMargins(12, 8, 0, 4)
                self.headings.append(title)
                nav.addWidget(title)
            item = button(" " + name, symbol, hint=name)
            item.setIconSize(QSize(19, 19))
            item.setProperty("nav", True)
            item.setCheckable(True)
            item.clicked.connect(lambda _=False, k=key: self.navigate(k))
            self.buttons[key] = item
            nav.addWidget(item)
        nav.addStretch()
        self.footer = QWidget()
        foot = column(self.footer, gap=8, pad=6)
        foot.addWidget(rule())
        local = row(gap=6)
        local.addWidget(glyph("lock", 16))
        local.addWidget(label("Xử lý trên máy", "hint"))
        local.addStretch()
        foot.addLayout(local)
        foot.addWidget(label("Không dùng micro", "detail"))
        nav.addWidget(self.footer)
        outer.addWidget(self.sidebar)

        main = column(gap=0)
        self.top = QWidget()
        self.top.setObjectName("top")
        heading = row(self.top, gap=12)
        heading.setContentsMargins(22, 12, 22, 12)
        self.title = label("Tổng quan", "title")
        heading.addWidget(self.title)
        heading.addStretch()
        self.status = label("Chờ nguồn", "badge")
        self.emergency = button("Dừng", "stop", "danger")
        self.indicator = label("CHỈ HÌNH ẢNH", "group")
        heading.addWidget(self.indicator)
        heading.addWidget(self.status)
        heading.addWidget(self.emergency)
        main.addWidget(self.top)
        self.content = column(gap=12, pad=18)
        self.notice = QFrame()
        self.notice.setObjectName("notice")
        banner = row(self.notice, gap=10, pad=8)
        self.message = label("", "hint", True)
        self.message.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        banner.addWidget(self.message, 1)
        self.dismiss = button("", "close", "flat", hint="Đóng thông báo")
        self.dismiss.clicked.connect(self.notice.hide)
        banner.addWidget(self.dismiss)
        self.content.addWidget(self.notice)
        self.notice.hide()
        self.stack = QStackedWidget()
        self.home = Overview()
        self.live, self.video = SourceView(True), SourceView(False)
        self.lab = Laboratory()
        self.models = ModelManager(self.catalogue)
        self.editor = Editor()
        self.history = HistoryPage()
        self.perf = Performance()
        self.preferences = Preferences(self.catalogue)
        self.diagnostics = Diagnostics()
        self.views = {}
        for key in NAV:
            view = self.views[key] = scroll(getattr(self, key))
            self.stack.addWidget(view)
        self.content.addWidget(self.stack, 1)
        main.addLayout(self.content, 1)
        outer.addLayout(main, 1)

    def configure(self):
        self.colors = DARK if self.cfg.theme == "dark" else LIGHT
        self.setStyleSheet(stylesheet(self.colors))
        for cls in (Feed, SignalArt, Chart):
            for widget in self.findChildren(cls):
                widget.colors = self.colors
                if cls == Feed:
                    widget.show_landmarks = self.cfg.landmarks
                widget.update()
        for widget in (self.live.plot, self.video.plot, self.lab.display, self.perf.display):
            widget.setVisible(self.cfg.chart)
        set_cameras(self.live.camera, self.camera_names, self.cfg.camera)
        self.preferences.populate(self.cfg, self.camera_names)
        self.models.configure(self.cfg)
        selected = self.catalogue.models.get(self.cfg.model)
        if selected:
            self.mode_text = f"{selected.name}  ·  {selected.language.upper()}"
            self.home.model.setText(f"{selected.name}   ·   {locale(selected.language)}")
            self.home.state.setText(f"{selected.license}. Chỉ nạp khi bắt đầu nhận diện.")
        else:
            self.mode_text = "Chỉ đo môi  ·  Không tạo chữ"
            self.home.model.setText(self.mode_text)
            self.home.state.setText("Theo dõi và đo chuyển động môi. Không tự động tạo phụ đề.")
        self.configure_recognition()
        self.update_cues()
        self.sync_controls()
        update_icons(self, self.colors)

    def configure_recognition(self):
        for view in (self.live, self.video):
            with QSignalBlocker(view.quick_model), QSignalBlocker(view.short_phrases):
                view.quick_model.clear()
                for key, name in model_choices(self.catalogue).items():
                    view.quick_model.addItem(name, key)
                choose(view.quick_model, self.cfg.model)
                view.short_phrases.setChecked(self.cfg.short_phrases)
            preview = self.running == "preview" and view is self.video
            view.mode.setText("Xem trước  ·  Chưa phân tích" if preview else self.mode_text)
            set_role(view.mode, "warning" if self.cfg.model == MOTION_ONLY else "hint")

    def tell(self, message: str, role="good"):
        self.message.setText(str(message)[:620])
        set_role(self.message, role)
        self.notice.show()

    def navigate(self, key: str):
        if key not in NAV:
            return
        if self.running == "preview" and key not in {"video", "lab", "perf", "editor"}:
            self.stop_task()
        self.current = key
        if key == "perf":
            self.resources()
        elif self.monitor.card is not None:
            self.monitor.close()
        self.stack.setCurrentWidget(self.views[key])
        self.title.setText(NAV[key][0])
        for name, item in self.buttons.items():
            item.setChecked(name == key)
            item.setIcon(icon(NAV[name][1], self.colors.accent if name == key else self.colors.dim))
        if key == "history":
            self.refresh_history()
        if key == "diagnostics" and not self.diagnostics.grid.rowCount():
            self.scan()
        if key in {"live", "preferences"} and not self.camera_names and not self.running:
            self.find_cameras()

    def _density(self):
        compact = self.width() < 1100
        short = self.height() < 740
        if self.compact == (compact, short):
            return
        self.compact = compact, short
        self.sidebar.setFixedWidth(72 if compact else 218)
        self.brand.setVisible(not compact)
        self.footer.setVisible(not compact and not short)
        self.indicator.setVisible(not compact)
        for heading in self.headings:
            heading.setVisible(not compact and not short)
        for name, item in self.buttons.items():
            item.setText("" if compact else "  " + NAV[name][0])
        self.content.setContentsMargins(*([12 if compact or short else 20] * 4))

    def resizeEvent(self, event: QEvent):
        super().resizeEvent(event)
        if hasattr(self, "buttons") and hasattr(self, "content"):
            self._density()

    def tick(self):
        self.pump_jobs()
        try:
            self.pump_worker()
        except (ValueError, OSError, RuntimeError, KeyError, TypeError, OverflowError) as exc:
            if self.task:
                self.task.close()
            self.finish_pending_cues()
            self.task = self.deferred = None
            self.stopping = self.draining = self.motion_fallback = False
            self.clear_live_caption()
            self.live.reset()
            self.lab.reset()
            self.loaded_name = self.backend = ""
            self.sync_controls()
            self.tell(f"Đã dừng phiên lỗi. {type(exc).__name__} · {str(exc)[:400]}", "error")

    def resources(self):
        pid = self.task.process.pid if self.task and not self.task.closed else None
        self.perf.display_values(self.monitor.sample(pid, gpu=self.current == "perf"))

    def closeEvent(self, event):
        if self.dirty and not confirm(self, "Đóng LIPVISION",
                                      "Phụ đề còn thay đổi chưa lưu. Đóng ứng dụng và bỏ các thay đổi?"):
            event.ignore()
            return
        self.heartbeat.stop()
        self.monitor_timer.stop()
        self.clear_live_caption()
        self.job_cancel.set()
        self.deferred = None
        if self.task:
            self.task.close()
            self.task = None
        self.monitor.close()
        event.accept()


def desktop() -> int:
    app = QApplication([])
    app.setApplicationName("LIPVISION")
    app.setStyle("Fusion")
    configure_fonts(app)
    window = Window()
    window.show()
    return app.exec()
