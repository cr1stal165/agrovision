from __future__ import annotations

import sys
import json
import platform
import subprocess
from threading import Lock
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QThread, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
    QFileDialog, QFormLayout, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QMainWindow, QMessageBox, QPushButton, QScrollArea, QSpinBox, QStackedWidget, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget)

from . import __version__
from .store import Store
from .theme import THEME

try:
    import cv2
except ImportError:  # The rest of the UI remains usable without OpenCV.
    cv2 = None

try:
    from ultralytics import YOLO
except ImportError:  # Video remains available when the optional model stack is absent.
    YOLO = None

try:
    from AVFoundation import AVCaptureDevice, AVMediaTypeVideo
except ImportError:
    AVCaptureDevice = None
    AVMediaTypeVideo = None

_MODEL = None
_MODEL_LOCK = Lock()


def get_person_model():
    global _MODEL
    if YOLO is None:
        return None
    with _MODEL_LOCK:
        if _MODEL is None:
            _MODEL = YOLO("yolo11n.pt")
    return _MODEL


def camera_names() -> list[str]:
    """Return OS camera names where the platform exposes them."""
    if platform.system() == "Darwin":
        if AVCaptureDevice is not None:
            try:
                devices = AVCaptureDevice.devicesWithMediaType_(AVMediaTypeVideo)
                names = [str(device.localizedName()) for device in devices]
                if names:
                    return names
            except Exception:
                pass
        try:
            result = subprocess.run(["system_profiler", "SPCameraDataType", "-json"], capture_output=True, text=True, timeout=5, check=False)
            data = json.loads(result.stdout or "{}")
            return [str(item.get("_name")) for item in data.get("SPCameraDataType", []) if item.get("_name")]
        except (OSError, ValueError, subprocess.TimeoutExpired):
            return []
    if platform.system() == "Linux":
        names = []
        for path in sorted(Path("/sys/class/video4linux").glob("video*/name")):
            try: names.append(path.read_text(encoding="utf-8").strip())
            except OSError: names.append(path.parent.parent.name)
        return names
    return []


def open_camera(index: int):
    if platform.system() == "Darwin" and hasattr(cv2, "CAP_AVFOUNDATION"):
        return cv2.VideoCapture(index, cv2.CAP_AVFOUNDATION)
    return cv2.VideoCapture(index)


def available_cameras() -> list[dict]:
    """Probe camera indexes without keeping devices open."""
    if cv2 is None:
        return []
    names = camera_names()
    devices = []
    failed = 0
    for index in range(6):
        capture = open_camera(index)
        opened = capture.isOpened()
        if opened:
            devices.append({"index": index, "name": names[len(devices)] if len(devices) < len(names) else f"USB-камера {index + 1}"})
            failed = 0
        else:
            failed += 1
        capture.release()
        if devices and failed >= 2:
            break
    return devices


class CameraWorker(QThread):
    frame_ready = Signal(QImage, int, int, int)
    camera_error = Signal(str)
    detector_error = Signal(str)

    def __init__(self, source: int, detect_people: bool = True, parent=None) -> None:
        super().__init__(parent); self.source = source; self.detect_people = detect_people; self._stop = False; self._frame_number = 0; self._detector_message_sent = False; self._last_boxes = []; self._last_count = 0

    def run(self) -> None:
        if cv2 is None:
            self.camera_error.emit("OpenCV не установлен"); return
        capture = open_camera(self.source)
        if not capture.isOpened():
            self.camera_error.emit("Камера недоступна или занята другим приложением"); capture.release(); return
        try:
            while not self._stop and not self.isInterruptionRequested():
                ok, frame = capture.read()
                if not ok:
                    self.camera_error.emit("Не удалось получить кадр с камеры"); break
                height, width = frame.shape[:2]
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                image = QImage(rgb.data, width, height, rgb.strides[0], QImage.Format_RGB888).copy()
                if not self.detect_people:
                    self._last_boxes = []; self._last_count = 0
                if self.detect_people and self._frame_number % 6 == 0:
                    try:
                        model = get_person_model()
                        if model is not None:
                            result = model.predict(frame, imgsz=640, conf=0.5, iou=0.45, classes=[0], verbose=False)[0]
                            boxes = result.boxes
                            self._last_boxes = [(tuple(int(value) for value in box), float(confidence)) for box, confidence in zip(boxes.xyxy.cpu().tolist(), boxes.conf.cpu().tolist())]
                            self._last_count = len(self._last_boxes)
                        elif not self._detector_message_sent:
                            self.detector_error.emit("Ultralytics не установлен — видео работает без детекции")
                            self._detector_message_sent = True
                    except Exception as error:  # Model download/backend errors must not stop video.
                        if not self._detector_message_sent:
                            self.detector_error.emit(f"Модель YOLO недоступна: {error}")
                            self._detector_message_sent = True
                if self.detect_people and self._last_boxes:
                    painter = QPainter(image); painter.setPen(QPen(QColor("#22C55E"), max(2, width // 500)))
                    font = QFont("Arial", max(10, width // 70)); painter.setFont(font)
                    for (x1, y1, x2, y2), confidence in self._last_boxes:
                        painter.drawRect(x1, y1, x2 - x1, y2 - y1)
                        painter.drawText(x1, max(20, y1 - 7), f"Человек {confidence * 100:.0f}%")
                    painter.end()
                self.frame_ready.emit(image, width, height, self._last_count)
                self._frame_number += 1
                self.msleep(30)
        finally:
            capture.release()

    def stop(self) -> None:
        self._stop = True; self.requestInterruption()


class Metric(QFrame):
    def __init__(self, caption: str, value: str, color: str = "#F1F5F9") -> None:
        super().__init__(); self.setObjectName("Card")
        layout = QVBoxLayout(self); layout.setContentsMargins(16, 13, 16, 13)
        self.value = QLabel(value); self.value.setObjectName("MetricValue"); self.value.setStyleSheet(f"color:{color}")
        label = QLabel(caption); label.setObjectName("MetricCaption")
        layout.addWidget(self.value); layout.addWidget(label)


class CameraDialog(QDialog):
    def __init__(self, parent=None, camera: dict | None = None) -> None:
        super().__init__(parent); self.setWindowTitle("Камера"); self.setMinimumWidth(440)
        form = QFormLayout(self); self.name = QLineEdit(camera.get("name", "") if camera else "Камера")
        self.location = QLineEdit(camera.get("location", "") if camera else "Производственный корпус")
        self.kind = QComboBox(); self.kind.addItems(["USB / встроенная камера", "RTSP-видеопоток", "HTTP/HTTPS-поток", "Локальный видеофайл"])
        self.devices = QComboBox(); self.devices.addItem("Поиск подключённых камер…", None)
        self.refresh = QPushButton("Обновить")
        device_row = QHBoxLayout(); device_row.addWidget(self.devices); device_row.addWidget(self.refresh)
        self.source = QLineEdit(camera.get("source", "0") if camera else "0")
        browse = QPushButton("Выбрать файл")
        browse.clicked.connect(self.pick_file)
        source_row = QHBoxLayout(); source_row.addWidget(self.source); source_row.addWidget(browse)
        self.source_container = QWidget(); self.source_container.setLayout(source_row)
        self.loop = QCheckBox("Циклическое воспроизведение файла")
        form.addRow("Название", self.name); form.addRow("Местоположение", self.location); form.addRow("Тип источника", self.kind)
        form.addRow("Камера устройства", device_row)
        form.addRow("Источник", self.source_container); form.addRow("", self.loop)
        buttons = QDialogButtonBox(QDialogButtonBox.Cancel | QDialogButtonBox.Save); buttons.accepted.connect(self.accept); buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        self.kind.currentIndexChanged.connect(self.update_source_mode)
        self.devices.currentIndexChanged.connect(self.select_device)
        self.refresh.clicked.connect(self.scan_devices)
        if camera:
            self.kind.setCurrentText(camera["source_type"]); self.loop.setChecked(bool(camera["loop"]))
        self.scan_devices()
        self.update_source_mode()

    def scan_devices(self) -> None:
        self.devices.clear(); found = available_cameras()
        if not found:
            self.devices.addItem("Камеры не найдены", None)
            return
        for device in found: self.devices.addItem(f"{device['name']}  ·  устройство {device['index']}", device)
        if self.kind.currentIndex() == 0: self.select_device()

    def select_device(self) -> None:
        device = self.devices.currentData()
        if device:
            self.source.setText(str(device["index"]))
            if not self.name.text().strip() or self.name.text() == "Камера": self.name.setText(device["name"])

    def update_source_mode(self) -> None:
        usb = self.kind.currentIndex() == 0
        self.devices.setEnabled(usb); self.refresh.setEnabled(usb); self.source_container.setVisible(not usb)

    def pick_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Выберите видеофайл", "", "Видео (*.mp4 *.avi *.mov *.mkv)")
        if path: self.source.setText(path)

    def values(self) -> dict:
        return {"name": self.name.text().strip(), "location": self.location.text().strip(), "source_type": self.kind.currentText(), "source": self.source.text().strip(), "loop": self.loop.isChecked()}

    def accept(self) -> None:
        if not self.name.text().strip() or not self.source.text().strip():
            QMessageBox.warning(self, "Проверка данных", "Укажите название камеры и источник."); return
        super().accept()


class CameraCard(QFrame):
    remove_requested = Signal(int)
    people_count_changed = Signal(int)
    stream_changed = Signal(bool)
    def __init__(self, camera: dict, parent=None) -> None:
        super().__init__(parent); self.camera = camera; self.setObjectName("VideoCard"); self.running = False; self.detect_enabled = True; self.worker: CameraWorker | None = None; self.last_image: QImage | None = None; self.people_count = 0
        layout = QVBoxLayout(self); layout.setContentsMargins(10, 10, 10, 10)
        head = QHBoxLayout(); title = QLabel(f"●  {camera['name']}"); title.setStyleSheet("color:#22C55E;font-weight:600")
        menu = QPushButton("···"); menu.setFixedWidth(36); menu.clicked.connect(self.menu)
        head.addWidget(title); head.addStretch(); head.addWidget(menu); layout.addLayout(head)
        surface = QFrame(); surface.setObjectName("VideoSurface"); surface.setMinimumHeight(155); box = QVBoxLayout(surface)
        self.video = QLabel("Видеопоток не запущен"); self.video.setAlignment(Qt.AlignCenter); self.video.setObjectName("Muted"); self.video.setMinimumSize(300, 150); box.addWidget(self.video); layout.addWidget(surface)
        foot = QHBoxLayout(); info = QLabel("— × —   ·   0 FPS   ·   Людей: 0"); info.setObjectName("Muted")
        self.info = info; self.toggle_button = QPushButton("Запустить"); self.toggle_button.clicked.connect(self.toggle)
        snapshot = QPushButton("Снимок"); snapshot.clicked.connect(self.snapshot)
        foot.addWidget(info); foot.addStretch(); foot.addWidget(snapshot); foot.addWidget(self.toggle_button); layout.addLayout(foot)

    def toggle(self) -> None:
        if self.running: self.stop(); return
        if self.camera["source_type"] != "USB / встроенная камера":
            self.video.setText("Для живого просмотра выберите USB-камеру\nRTSP и файлы подключаются следующим этапом"); return
        try: source = int(self.camera["source"])
        except ValueError: self.video.setText("Некорректный индекс камеры"); return
        self.worker = CameraWorker(source, self.detect_enabled, self); self.worker.frame_ready.connect(self.show_frame); self.worker.camera_error.connect(self.show_error); self.worker.detector_error.connect(self.show_detector_error); self.worker.finished.connect(self.worker_finished); self.worker.start(); self.running = True; self.toggle_button.setText("Остановить"); self.stream_changed.emit(True)

    def stop(self) -> None:
        self.running = False; self.toggle_button.setText("Запустить"); self.stream_changed.emit(False)
        if self.worker and self.worker.isRunning():
            self.worker.stop()
            # Do not destroy a QThread while YOLO is downloading or running inference.
            self.worker.wait()
        self.worker = None

    def worker_finished(self) -> None:
        if self.running: self.running = False; self.toggle_button.setText("Запустить")

    def show_frame(self, image: QImage, width: int, height: int, count: int) -> None:
        self.last_image = image; self.people_count = count; pixmap = QPixmap.fromImage(image).scaled(self.video.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation); self.video.setPixmap(pixmap); self.info.setText(f"{width} × {height}   ·   поток активен   ·   Людей: {count}"); self.people_count_changed.emit(count)

    def show_error(self, message: str) -> None:
        self.video.setText(f"Ошибка камеры\n{message}"); self.stop()

    def show_detector_error(self, message: str) -> None:
        self.video.setToolTip(message)

    def set_detection(self, enabled: bool) -> None:
        self.detect_enabled = enabled
        if self.worker and self.worker.isRunning():
            self.worker.detect_people = enabled

    def snapshot(self) -> None:
        if self.last_image is None: QMessageBox.information(self, "Снимок", "Сначала запустите видеопоток и дождитесь кадра."); return
        target, _ = QFileDialog.getSaveFileName(self, "Сохранить снимок", "agrovision_snapshot.png", "PNG (*.png);;JPEG (*.jpg)")
        if target: self.last_image.save(target)

    def menu(self) -> None:
        answer = QMessageBox.question(self, "Удаление камеры", f"Удалить «{self.camera['name']}»?", QMessageBox.Yes | QMessageBox.No)
        if answer == QMessageBox.Yes: self.stop(); self.remove_requested.emit(self.camera["id"])

    def closeEvent(self, event) -> None:
        self.stop(); super().closeEvent(event)


class MonitoringPage(QWidget):
    cameras_changed = Signal()
    def __init__(self, store: Store, parent=None) -> None:
        super().__init__(parent); self.store = store; self.grid = QGridLayout(); self.grid.setSpacing(12); self.cards: list[CameraCard] = []
        outer = QVBoxLayout(self); outer.setContentsMargins(22, 18, 22, 18)
        controls = QHBoxLayout(); add = QPushButton("Добавить камеру"); add.setObjectName("Primary"); add.clicked.connect(self.add_camera)
        self.detect = QCheckBox("Обнаружение людей"); self.detect.setChecked(True); all_start = QPushButton("Запустить все"); all_stop = QPushButton("Остановить все")
        self.detect.toggled.connect(self.set_detection)
        all_start.clicked.connect(lambda: self.broadcast(True)); all_stop.clicked.connect(lambda: self.broadcast(False))
        controls.addWidget(add); controls.addWidget(self.detect); controls.addWidget(all_start); controls.addWidget(all_stop); controls.addStretch(); outer.addLayout(controls)
        cards = QHBoxLayout(); self.metrics = [Metric("Камеры в сети", "0"), Metric("Обнаружено людей", "0", "#3B82F6"), Metric("Активные потоки", "0", "#22C55E"), Metric("Средняя частота обработки", "—")]
        for card in self.metrics: cards.addWidget(card)
        outer.addLayout(cards); outer.addLayout(self.grid); outer.addStretch(); self.reload()

    def reload(self) -> None:
        for card in self.cards: card.stop()
        self.cards = []
        while self.grid.count():
            item = self.grid.takeAt(0); widget = item.widget()
            if widget: widget.deleteLater()
        cameras = self.store.cameras()
        for index, camera in enumerate(cameras):
            card = CameraCard(camera); card.remove_requested.connect(self.remove_camera); card.people_count_changed.connect(self.update_people_count); card.stream_changed.connect(lambda _state: self.update_stream_count()); card.set_detection(self.detect.isChecked()); self.cards.append(card); self.grid.addWidget(card, index // 2, index % 2)
        for index in range(len(cameras), 4):
            empty = QFrame(); empty.setObjectName("VideoSurface"); empty.setMinimumHeight(210); box = QVBoxLayout(empty)
            label = QLabel("＋\nДобавьте камеру" if index == len(cameras) else "Камера не настроена"); label.setAlignment(Qt.AlignCenter); label.setObjectName("Muted"); box.addWidget(label); self.grid.addWidget(empty, index // 2, index % 2)
        self.metrics[0].value.setText(str(len(cameras))); self.update_people_count(); self.update_stream_count()

    def set_detection(self, enabled: bool) -> None:
        for card in self.cards: card.set_detection(enabled)

    def update_people_count(self, _count: int = 0) -> None:
        self.metrics[1].value.setText(str(sum(card.people_count for card in self.cards)))

    def update_stream_count(self) -> None:
        self.metrics[2].value.setText(str(sum(card.running for card in self.cards)))

    def add_camera(self) -> None:
        if len(self.store.cameras()) >= 6: QMessageBox.information(self, "Лимит камер", "Максимально можно добавить 6 камер."); return
        dialog = CameraDialog(self)
        if dialog.exec():
            camera_id = self.store.add_camera(dialog.values()); self.reload(); self.cameras_changed.emit()
            for card in self.cards:
                if card.camera["id"] == camera_id: card.toggle(); break

    def remove_camera(self, camera_id: int) -> None:
        self.store.delete_camera(camera_id); self.reload(); self.cameras_changed.emit()

    def broadcast(self, running: bool) -> None:
        for card in self.cards:
            if card.running != running: card.toggle()


def demo_table(headers: list[str], rows: list[list[str]]) -> QTableWidget:
    table = QTableWidget(len(rows), len(headers)); table.setHorizontalHeaderLabels(headers); table.setEditTriggers(QAbstractItemView.NoEditTriggers); table.horizontalHeader().setStretchLastSection(True)
    for r, row in enumerate(rows):
        for c, value in enumerate(row): table.setItem(r, c, QTableWidgetItem(value))
    return table


class DemoPage(QWidget):
    def __init__(self, title: str, subtitle: str, headers: list[str], rows: list[list[str]], parent=None) -> None:
        super().__init__(parent); layout = QVBoxLayout(self); layout.setContentsMargins(22, 18, 22, 18)
        line = QHBoxLayout(); label = QLabel(title); label.setObjectName("PageTitle"); demo = QLabel("Демо-данные"); demo.setObjectName("Demo"); line.addWidget(label); line.addStretch(); line.addWidget(demo); layout.addLayout(line)
        caption = QLabel(subtitle); caption.setObjectName("Muted"); caption.setWordWrap(True); layout.addWidget(caption); layout.addWidget(demo_table(headers, rows));


class SettingsPage(QWidget):
    def __init__(self, store: Store, parent=None) -> None:
        super().__init__(parent); self.store = store; saved = store.get_settings()
        layout = QVBoxLayout(self); layout.setContentsMargins(22, 18, 22, 18)
        title = QLabel("Настройки"); title.setObjectName("PageTitle"); layout.addWidget(title)
        caption = QLabel("Параметры сохраняются локально в SQLite. Значения компьютерного зрения применяются после перезапуска потока."); caption.setObjectName("Muted"); layout.addWidget(caption)
        card = QFrame(); card.setObjectName("Card"); form = QFormLayout(card); form.setContentsMargins(18, 18, 18, 18)
        self.conf = QLineEdit(str(saved.get("confidence", 0.5))); self.iou = QLineEdit(str(saved.get("iou", 0.45)))
        self.inference = QSpinBox(); self.inference.setRange(1, 30); self.inference.setValue(int(saved.get("inference_fps", 5)))
        self.device = QComboBox(); self.device.addItems(["Auto", "CPU", "CUDA", "MPS"]); self.device.setCurrentText(saved.get("device", "Auto"))
        self.boxes = QCheckBox("Показывать рамки обнаружений"); self.boxes.setChecked(saved.get("show_boxes", True))
        self.confidence = QCheckBox("Показывать уверенность модели"); self.confidence.setChecked(saved.get("show_confidence", True))
        form.addRow("Порог уверенности YOLO", self.conf); form.addRow("IoU threshold", self.iou); form.addRow("Частота инференса, FPS", self.inference); form.addRow("Вычислительное устройство", self.device); form.addRow("", self.boxes); form.addRow("", self.confidence)
        buttons = QHBoxLayout(); save = QPushButton("Сохранить"); save.setObjectName("Primary"); save.clicked.connect(self.save); defaults = QPushButton("Восстановить значения по умолчанию"); defaults.clicked.connect(self.defaults); buttons.addWidget(save); buttons.addWidget(defaults); buttons.addStretch(); form.addRow(buttons); layout.addWidget(card); layout.addStretch()

    def save(self) -> None:
        self.store.set_settings({"confidence": self.conf.text(), "iou": self.iou.text(), "inference_fps": self.inference.value(), "device": self.device.currentText(), "show_boxes": self.boxes.isChecked(), "show_confidence": self.confidence.isChecked()})
        QMessageBox.information(self, "Настройки", "Настройки сохранены.")

    def defaults(self) -> None:
        self.conf.setText("0.5"); self.iou.setText("0.45"); self.inference.setValue(5); self.device.setCurrentText("Auto"); self.boxes.setChecked(True); self.confidence.setChecked(True)


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__(); self.setWindowTitle("AgroVision — система безопасности рабочих зон"); self.resize(1600, 950); self.setMinimumSize(1200, 720); self.store = Store()
        root = QWidget(); self.setCentralWidget(root); main = QHBoxLayout(root); main.setContentsMargins(0, 0, 0, 0); main.setSpacing(0)
        sidebar = QFrame(); sidebar.setObjectName("Sidebar"); sidebar.setFixedWidth(228); side = QVBoxLayout(sidebar); side.setContentsMargins(14, 22, 14, 16)
        brand = QLabel("◈ AgroVision"); brand.setObjectName("Brand"); sub = QLabel("Система безопасности\nрабочих зон"); sub.setObjectName("BrandSub"); side.addWidget(brand); side.addWidget(sub); side.addSpacing(24)
        pages = ["Мониторинг", "Опасные зоны", "Инциденты", "Аналитика", "Оценка рисков", "Надёжность конструкций"]
        self.stack = QStackedWidget(); self.nav = []
        monitoring = MonitoringPage(self.store); self.stack.addWidget(monitoring); monitoring.cameras_changed.connect(self.update_header)
        data = {
            "Опасные зоны": ("Опасные зоны", "Условные полигоны контроля рабочей зоны и назначенные камеры.", ["Зона", "Тип опасности", "Камера", "Уровень риска"], [["Слепая зона трактора", "Движение техники", "Камера 1", "Повышенный"], ["Вращающиеся механизмы", "Механическая", "Камера 2", "Контроль"]]),
            "Инциденты": ("Инциденты", "Журнал событий безопасности. Записи ниже являются синтетическими.", ["ID", "Дата и время", "Камера", "Событие", "Уровень", "Статус"], [[f"INC-{i:03d}", f"30.12.2026  {10+i%9:02d}:{i%60:02d}", f"Камера {i%3+1}", ["Человек в опасной зоне", "Потеря видимости", "Опасное сближение"][i%3], ["Критическая", "Повышенная", "Предупреждение"][i%3], "Новое" if i%4 else "Обработано"] for i in range(1, 31)]),
            "Аналитика": ("Аналитика", "Сводные показатели и тенденции за выбранный период.", ["Показатель", "Сегодня", "7 дней", "30 дней"], [["Инциденты", "4", "23", "86"], ["Критические события", "1", "5", "17"], ["Доля обработанных", "75 %", "82 %", "88 %"]]),
            "Оценка рисков": ("Оценка рисков", "Демонстрационная оценка факторов риска; не является сертифицированной методикой.", ["Фактор", "Вероятность", "Последствия", "Состояние"], [["Присутствие в опасной зоне", "Средняя", "Высокие", "Контроль"], ["Ограниченная видимость", "Высокая", "Средние", "Требует внимания"], ["Техническое состояние оборудования", "Низкая", "Высокие", "Норма"]]),
            "Надёжность конструкций": ("Надёжность конструкций", "Условные показатели для исследовательской демонстрации и будущего подключения модели.", ["ID", "Объект", "Тип", "Надёжность", "Состояние"], [["К-01", "Несущая конструкция ангара", "Колонна", "0.94", "Исправно"], ["К-02", "Опорная рама транспортёра", "Рама", "0.81", "Обследование"], ["К-03", "Зернохранилище", "Перекрытие", "0.67", "Повышенное внимание"]]),
        }
        for title in pages:
            button = QPushButton(title); button.setObjectName("Nav"); button.setCheckable(True); button.clicked.connect(lambda checked=False, t=title: self.select(t)); side.addWidget(button); self.nav.append(button)
            if title in data: self.stack.addWidget(DemoPage(*data[title]))
        side.addStretch(); settings = QPushButton("Настройки"); settings.setObjectName("Nav"); settings.clicked.connect(lambda: self.select("Настройки")); side.addWidget(settings)
        about = QLabel(f"AgroVision\nВерсия {__version__}"); about.setObjectName("Muted"); side.addWidget(about); main.addWidget(sidebar)
        settings_page = SettingsPage(self.store); self.settings_index = self.stack.addWidget(settings_page)
        body = QVBoxLayout(); body.setContentsMargins(0, 0, 0, 0); top = QFrame(); top.setObjectName("Topbar"); top_layout = QHBoxLayout(top); top_layout.setContentsMargins(22, 12, 22, 12); self.header = QLabel("Мониторинг"); self.header.setObjectName("PageTitle"); top_layout.addWidget(self.header); top_layout.addStretch(); self.status = QLabel("● Система работает   ·   0 камер   ·   "+datetime.now().strftime("%d.%m.%Y %H:%M")); self.status.setStyleSheet("color:#22C55E"); top_layout.addWidget(self.status); body.addWidget(top); body.addWidget(self.stack, 1)
        statusbar = QFrame(); statusbar.setObjectName("Statusbar"); sl = QHBoxLayout(statusbar); sl.setContentsMargins(22, 8, 22, 8); sl.addWidget(QLabel("CPU: —")); sl.addWidget(QLabel("Память: —")); sl.addWidget(QLabel("Устройство: CPU")); sl.addStretch(); sl.addWidget(QLabel("YOLO: не загружена")); body.addWidget(statusbar); main.addLayout(body, 1); self.timer = QTimer(self); self.timer.timeout.connect(self.update_header); self.timer.start(1000); self.select("Мониторинг")

    def select(self, title: str) -> None:
        mapping = {"Мониторинг": 0, "Опасные зоны": 1, "Инциденты": 2, "Аналитика": 3, "Оценка рисков": 4, "Надёжность конструкций": 5}
        if title in mapping: self.stack.setCurrentIndex(mapping[title]); self.header.setText(title); [button.setChecked(button.text() == title) for button in self.nav]
        elif title == "Настройки": self.stack.setCurrentIndex(self.settings_index); self.header.setText(title); [button.setChecked(False) for button in self.nav]

    def update_header(self) -> None:
        count = len(self.store.cameras()); self.status.setText(f"● Система работает   ·   {count} камер   ·   {datetime.now().strftime('%d.%m.%Y %H:%M:%S')}")

    def closeEvent(self, event) -> None:
        monitoring = self.stack.widget(0)
        if isinstance(monitoring, MonitoringPage):
            for card in monitoring.cards: card.stop()
        event.accept()


def main() -> int:
    app = QApplication(sys.argv); app.setStyleSheet(THEME); window = MainWindow(); window.show(); return app.exec()
