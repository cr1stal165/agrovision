# AgroVision

AgroVision — локальное десктопное приложение для мониторинга безопасности рабочих зон. Программа написана на Python и PySide6, показывает видеопотоки с камер и обнаруживает людей с помощью YOLO11n.

Это исследовательский прототип. Он не является сертифицированной системой предотвращения несчастных случаев.

## Возможности

- подключение USB- и встроенных камер;
- отображение живого видео;
- обнаружение только класса `person`;
- зелёные рамки вокруг людей и подписи уверенности модели;
- подсчёт людей по каждой камере и общий счётчик;
- сохранение камер и настроек в SQLite;
- демонстрационные разделы опасных зон, инцидентов, аналитики, оценки рисков и надёжности конструкций;
- сборка Windows-приложения без установки Python у конечного пользователя.

## Системные требования

- Windows 10/11, macOS или Linux;
- Python 3.12;
- доступ к интернету при первой установке зависимостей и первой загрузке YOLO;
- камера для работы видеомониторинга.

Модель `yolo11n.pt` не хранится в GitHub-репозитории. При первом запуске Ultralytics скачает её автоматически. После загрузки модель используется локально.

## Установка на Windows

### 1. Установите Python

Скачайте Python 3.12 с официального сайта:

<https://www.python.org/downloads/windows/>

Во время установки обязательно включите опцию **Add Python to PATH**.

Проверьте установку в PowerShell:

```powershell
python --version
```

Должно отображаться что-то вроде:

```text
Python 3.12.x
```

### 2. Установите uv

В PowerShell выполните:

```powershell
python -m pip install uv
```

Проверьте:

```powershell
uv --version
```

### 3. Скачайте проект

```powershell
git clone https://github.com/cr1stal165/agrovision.git
cd agrovision
```

Если Git не установлен, скачайте ZIP-архив через кнопку **Code → Download ZIP** на GitHub и распакуйте его.

### 4. Создайте виртуальное окружение

```powershell
uv venv .venv --python 3.12
```

Активируйте его:

```powershell
.venv\Scripts\activate
```

В начале строки PowerShell появится `(.venv)`.

### 5. Установите зависимости

```powershell
uv pip install -r requirements.txt
```

Для запуска приложения достаточно runtime-зависимостей. Для сборки `.exe` дополнительно установите:

```powershell
uv pip install -r requirements-build.txt
```

### 6. Запустите приложение

```powershell
uv run python app.py
```

Или:

```powershell
uv run python -m agrovision
```

При первом запуске YOLO может скачать файл модели. Дождитесь окончания загрузки.

## Установка на macOS

Откройте Terminal и выполните:

```bash
brew install python@3.12
brew install uv
```

Скачайте проект:

```bash
git clone https://github.com/cr1stal165/agrovision.git
cd agrovision
```

Создайте и активируйте окружение:

```bash
uv venv .venv --python 3.12
source .venv/bin/activate
```

Установите зависимости и запустите программу:

```bash
uv pip install -r requirements.txt
uv run python app.py
```

При первом запуске разрешите приложению доступ к камере:

**System Settings → Privacy & Security → Camera**.

## Установка на Linux

Для Ubuntu/Debian:

```bash
sudo apt update
sudo apt install python3.12 python3.12-venv git
```

Установите `uv`:

```bash
python3.12 -m pip install --user uv
```

Скачайте проект, создайте окружение и установите зависимости:

```bash
git clone https://github.com/cr1stal165/agrovision.git
cd agrovision
uv venv .venv --python 3.12
source .venv/bin/activate
uv pip install -r requirements.txt
uv run python app.py
```

## Добавление камеры

1. Откройте раздел **Мониторинг**.
2. Нажмите **Добавить камеру**.
3. Выберите тип **USB / встроенная камера**.
4. Нажмите **Обновить** в списке устройств.
5. Выберите камеру по названию.
6. Проверьте или измените название и местоположение.
7. Нажмите **Save / Сохранить**.

После добавления поток запускается автоматически. Для обработки людей оставьте включённым переключатель **Обнаружение людей**.

Если камера не отображается, проверьте, что она не занята Zoom, FaceTime, Microsoft Teams или другим приложением.

## Где хранятся настройки

Настройки камер и параметры приложения сохраняются в SQLite в системной папке пользователя:

- Windows: `%LOCALAPPDATA%\AgroVision\agrovision.sqlite3`;
- macOS: `~/Library/Application Support/AgroVision/agrovision.sqlite3`;
- Linux: `~/.local/share/AgroVision/agrovision.sqlite3`.

Файл базы не нужно добавлять в GitHub.

## Сборка Windows-приложения

Собирать Windows `.exe` нужно на Windows-компьютере или через GitHub Actions. Сборка macOS не превращается напрямую в Windows `.exe`.

### Локальная сборка на Windows

```powershell
uv pip install -r requirements.txt
uv pip install -r requirements-build.txt
uv run pyinstaller --clean --noconfirm --windowed --name AgroVision app.py
```

Готовое приложение появится в:

```text
dist\AgroVision\AgroVision.exe
```

Передавать пользователю нужно всю папку `dist\AgroVision`, а не только один файл `.exe`.

### Сборка через GitHub Actions

1. Откройте репозиторий на GitHub.
2. Перейдите во вкладку **Actions**.
3. Выберите **Build Windows application**.
4. Нажмите **Run workflow**.
5. После завершения скачайте artifact `AgroVision-Windows`.

## Типичные проблемы

### `ModuleNotFoundError: No module named 'PySide6'`

Активируйте окружение и установите зависимости:

```bash
uv pip install -r requirements.txt
```

### YOLO не загружается

Проверьте подключение к интернету и повторите запуск. Видеопоток может работать без детекции, если модель ещё не скачана.

### Камера не найдена

Закройте приложения, которые используют камеру, нажмите **Обновить** в диалоге добавления камеры и проверьте системные разрешения.

### Окно закрывается во время первого запуска камеры

Не прерывайте приложение во время первой загрузки `yolo11n.pt`. Загрузка выполняется один раз, последующие запуски используют локальный кэш модели.

## Лицензии

Проект использует Python, PySide6, OpenCV, Ultralytics YOLO и PyTorch. Перед распространением готового установщика проверьте лицензии соответствующих библиотек и модели.
