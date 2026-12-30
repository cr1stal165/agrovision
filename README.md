# AgroVision

AgroVision — локальное десктопное приложение на Python и PySide6 для мониторинга безопасности рабочих зон.

## Возможности

- тёмный промышленный интерфейс на русском языке;
- подключение USB- и встроенных камер;
- отображение живого видеопотока;
- обнаружение людей с помощью YOLO11n;
- зелёные рамки и подписи уверенности детектора;
- счётчик людей по каждой камере и общий счётчик;
- сохранение камер и настроек в SQLite;
- демонстрационные разделы опасных зон, инцидентов, аналитики, оценки рисков и надёжности конструкций.

## Запуск из исходников

```bash
uv venv .venv --python 3.12
source .venv/bin/activate          # macOS/Linux
uv pip install -r requirements.txt
uv run python app.py
```

В Windows вместо `source` используйте:

```powershell
.venv\Scripts\activate
```

При первом запуске Ultralytics может скачать веса `yolo11n.pt`. После этого детекция работает локально.

## Windows-сборка

Windows `.exe` нужно собирать в Windows-среде. В репозитории есть GitHub Actions workflow `Build Windows application`.

1. Откройте вкладку **Actions** на GitHub.
2. Выберите **Build Windows application**.
3. Нажмите **Run workflow**.
4. После завершения скачайте artifact `AgroVision-Windows`.

Архив содержит папку `AgroVision` с файлом `AgroVision.exe` и необходимыми библиотеками. Для передачи пользователю нужно передавать всю папку целиком или ZIP-архив.

Локальная сборка на Windows:

```powershell
uv venv .venv --python 3.12
.venv\Scripts\activate
uv pip install -r requirements.txt
uv pip install -r requirements-build.txt
uv run pyinstaller --clean --noconfirm --windowed --name AgroVision app.py
```

Результат находится в `dist\AgroVision\AgroVision.exe`.

## Ограничения

Это исследовательский прототип, а не сертифицированная система предотвращения несчастных случаев. Демонстрационные разделы используют синтетические данные. Для реального применения требуются калибровка камер, проверка модели и отдельная оценка безопасности.
