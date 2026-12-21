"""wizard.py - the setup wizard: choose your printer, then one step
per page until AccessSlice is ready to use.

Asked for by Edis 2026-10-10, before the first public release: a new
user must be told exactly what to do - install the slicer, put the
printer on the network, save one project - and for the Prusa and
Creality printers exactly what AccessSlice needs to reach them. It
replaces the old three-question first-run page (which stays as
Settings) and is reachable again from Help and from Settings.

Only four printers have been tested with AccessSlice so far: the
Bambu Lab X1 Carbon and H2C, the Prusa Core One and the Creality K2
Plus. Every other choice says plainly that it is untested so far -
the wizard must never claim more than has been tried.

The steps per slicer are data here; webui renders them and server
routes them. Step kinds:

- info     text and a "Done - next step" button
- folders  the projects folder and the slicer program (the same save
           as Settings)
- network  the printer's address (and PrusaLink password), tested
           against the printer before it is saved; skippable
- project  save one project from the slicer into the projects
           folder; AccessSlice lists what it finds there
- finish   what AccessSlice found, and Finish

Everything is stdlib-only, like the rest of AccessSlice.
"""

import json
import re
import zipfile
from html import escape as esc
from pathlib import Path

# (id, shown name, slicer id, tested in the house)
PRINTERS = [
    ("x1c", "Bambu Lab X1 Carbon", "bambu", True),
    ("h2c", "Bambu Lab H2C", "bambu", True),
    ("bambu-other", "Другой принтер Bambu Lab (P1S, P1P, A1, A1 mini, "
     "X1E, H2D и другие)", "bambu", False),
    ("coreone", "Prusa Core One", "prusa", True),
    ("prusa-other", "Другой принтер Prusa с PrusaLink (MK4, MK4S, "
     "MK3.9, XL, MINI и другие)", "prusa", False),
    ("k2plus", "Creality K2 Plus", "creality", True),
    ("creality-other", "Другой принтер Creality на Creality OS (K1, "
     "K1 Max, K2, Ender-3 V3, Hi и другие)", "creality", False),
    ("anycubic", "Принтер Anycubic со слайсером Anycubic Slicer Next",
     "anycubic", False),
    ("orca", "Другой принтер со слайсером OrcaSlicer", "orca", False),
]

CONFIG_KEY = "wizard_printer"
DONE_KEY = "wizard_done"

# Where each slicer is downloaded: the maker's own site and where to
# look on it (deep links move; the sites' menus are stable).
DOWNLOADS = {
    "bambu": "bambulab.com, в разделе «Скачать», затем "
             "Bambu Studio",
    "prusa": "prusa3d.com, в разделе «Программы», затем "
             "PrusaSlicer",
    "creality": "creality.com, в разделе «Скачать», затем "
                "Creality Print",
    "anycubic": "anycubic.com, в разделе «Скачать», затем "
                "Anycubic Slicer Next",
    "orca": "github.com/SoftFever/OrcaSlicer, в разделе «Выпуски» "
            "",
}

SLICER_NAMES = {
    "bambu": "Bambu Studio",
    "prusa": "PrusaSlicer",
    "creality": "Creality Print",
    "anycubic": "Anycubic Slicer Next",
    "orca": "OrcaSlicer",
}

# The step lists. Prusa and Creality printers are reached by
# AccessSlice itself over the network, so they get a network step;
# Bambu, Anycubic and OrcaSlicer send through the slicer's own window.
STEPS = {
    "bambu": ["install", "folders", "project", "finish"],
    "prusa": ["install", "printer-network", "folders", "network",
              "project", "finish"],
    "creality": ["install", "folders", "network", "project", "finish"],
    "anycubic": ["install", "folders", "project", "finish"],
    "orca": ["install", "folders", "project", "finish"],
}

KINDS = {
    "install": "info", "printer-network": "info", "folders": "folders",
    "network": "network", "project": "project", "finish": "finish",
}

TITLES = {
    "install": "Установите {slicer} и настройте в нём принтер",
    "printer-network": "Подключите принтер к вашей сети",
    "folders": "Где AccessSlice хранит ваши проекты",
    "network": "Как AccessSlice связывается с принтером",
    "project": "Сохраните первый проект из {slicer}",
    "finish": "Проверка и завершение",
}


def choice(printer_id):
    """(id, name, slicer, tested) for a printer id, or None."""
    for entry in PRINTERS:
        if entry[0] == printer_id:
            return entry
    return None


def steps_for(printer_id):
    """The step names for a printer id ([] for an unknown one)."""
    found = choice(printer_id)
    return list(STEPS[found[2]]) if found else []


def title(step, slicer):
    return TITLES[step].format(slicer=SLICER_NAMES.get(slicer, slicer))


# ------------------------------------------------------------ texts

def _sighted_help_note(slicer_name):
    return (f"<p>Часть экранов первого запуска самого "
            f"{esc(slicer_name)} трудно или невозможно использовать с "
            "программой чтения экрана. Если вы там застряли, это тот "
            "единственный случай, когда стоит попросить зрячего "
            "помощника: он нужен один раз, а дальше всё делает "
            "AccessSlice.</p>")


def install_html(printer_id):
    """The first step's text for a printer choice."""
    _pid, name, slicer, tested = choice(printer_id)
    slicer_name = SLICER_NAMES[slicer]
    url = DOWNLOADS[slicer]
    tested_html = (
        f"<p><strong>{esc(name)}</strong> проверен с "
        "AccessSlice от начала до конца.</p>" if tested else
        f"<p><strong>{esc(name)}</strong> с AccessSlice ещё не "
        "проверялся. Он использует тот же слайсер и тот же способ "
        "связи с принтером, что и проверенный, поэтому должен "
        "работать, но его ещё никто не пробовал. Если что-то не "
        "работает, на странице «Диагностика» есть подробности для "
        "отчёта.</p>")
    common = (f"<li>Скачайте {esc(slicer_name)} с сайта производителя: "
              f"<strong>{esc(url)}</strong>. Установите со "
              "стандартными параметрами. AccessSlice сам находит "
              "программу в стандартной папке установки.")
    if slicer == "bambu":
        steps = f"""
<ol>
{common}</li>
<li>Один раз запустите Bambu Studio. Войдите в учётную запись Bambu Lab
и дождитесь окончания вопросов первого запуска (регион, модели
принтеров, филаменты).</li>
<li>Убедитесь, что Bambu Studio может отправлять задания на ваш
принтер: на странице <strong>«Устройство»</strong> ваш
принтер есть в списке. Если вы уже печатаете из Bambu Studio, это
уже сделано. Новый принтер привязывается к вашей учётной записи с
экрана самого принтера или через приложение Bambu Handy. Принтер в
режиме работы только в локальной сети добавляется по коду доступа.</li>
<li>Закройте Bambu Studio (<kbd>Alt+F4</kbd>).</li>
</ol>
<h2>Что AccessSlice делает с принтером Bambu Lab</h2>
<p>Все настройки, стол, нарезка, отчёт о нарезке и просмотр слоёв
происходят в AccessSlice, на собственном движке Bambu Studio. Для
окончательной отправки AccessSlice открывает нарезанное задание в
Bambu Studio и подсказывает, какие клавиши нажать (<kbd>Ctrl+R</kbd>,
затем <kbd>Ctrl+Shift+G</kbd>): сетевую часть выполняет окно отправки
Bambu Studio. AccessSlice не читает состояние принтера Bambu и не
управляет им. Это остаётся в Bambu Studio и в приложении Bambu Handy.</p>"""
    elif slicer == "prusa":
        steps = f"""
<ol>
{common}</li>
<li>Один раз запустите PrusaSlicer. Его «Мастер настройки» откроется сам: выберите модель принтера
(например, <strong>Core One</strong>) и филаменты, которыми вы
пользуетесь, затем завершите мастер.</li>
<li>Закройте PrusaSlicer (<kbd>Alt+F4</kbd>).</li>
</ol>
<h2>Что AccessSlice делает с принтером Prusa</h2>
<p>Всё: настройки, стол, нарезку, отчёт и просмотр слоёв. Затем он
отправляет печать прямо на принтер по вашей сети через PrusaLink, без
окна PrusaSlicer. Он также сообщает ход печати вслух и может выполнить
преднагрев, загрузить и выгрузить филамент, переместить оси, поставить
печать на паузу, остановить её и управлять файлами на USB-накопителе
принтера. Следующий шаг подключает принтер к сети.</p>"""
    elif slicer == "creality":
        steps = f"""
<ol>
{common} AccessSlice проверен с Creality Print 7.</li>
<li>Один раз запустите Creality Print и выберите модель принтера в
вопросах первого запуска.</li>
<li>Включите принтер и подключите его к той же сети, что и этот
компьютер (на экране принтера: «Настройки», затем «Сеть», затем Wi-Fi — или сетевой кабель). На странице
<strong>«Устройство»</strong> в Creality Print добавьте
принтер: Creality Print ищет его в вашей сети. Позже AccessSlice
читает адрес принтера из собственного списка устройств Creality Print,
поэтому вам не придётся его вводить.</li>
<li>Закройте Creality Print (<kbd>Alt+F4</kbd>).</li>
</ol>
<p>Принтер остаётся на обычной прошивке Creality. Менять прошивку и
получать на принтере полный доступ не нужно.</p>
<h2>Что AccessSlice делает с принтером Creality</h2>
<p>Всё: настройки, стол, нарезку, отчёт и просмотр слоёв. Затем он
отправляет печать прямо на принтер по вашей сети, без окна Creality
Print. Он также сообщает ход печати вслух и может выполнить преднагрев,
загрузить и выгрузить филамент (включая CFS), переместить оси,
поставить печать на паузу, остановить её и управлять файлами
принтера.</p>"""
    else:
        steps = f"""
<ol>
{common}</li>
<li>Один раз запустите {esc(slicer_name)}, выберите модель принтера в
вопросах первого запуска и убедитесь, что печать из него идёт обычным
способом.</li>
<li>Закройте {esc(slicer_name)} (<kbd>Alt+F4</kbd>).</li>
</ol>
<h2>Что AccessSlice делает с этим принтером</h2>
<p>Настройки, стол, нарезка, отчёт и просмотр слоёв происходят в
AccessSlice, на собственном движке {esc(slicer_name)}. Для
окончательной отправки AccessSlice открывает нарезанное задание в
{esc(slicer_name)} и подсказывает, какие клавиши нажать. Сетевую часть
выполняет его собственная отправка.</p>"""
    return tested_html + steps + _sighted_help_note(slicer_name)


PRUSA_NETWORK_HTML = """
<p>AccessSlice отправляет печать на принтер Prusa через
<strong>PrusaLink</strong>, собственное подключение принтера в вашей
домашней сети. Оно встроено в Core One, MK4, MK3.9, XL и MINI
(для MINI нужен сетевой модуль Prusa или кабель).</p>
<ol>
<li>На экране принтера откройте <strong>«Настройки»</strong>,
затем <strong>«Сеть»</strong>, и подключите его к сети Wi-Fi
или вставьте сетевой кабель.</li>
<li>Там же, в <strong>«Настройки»</strong> и
<strong>«Сеть»</strong>, откройте <strong>PrusaLink</strong>
и убедитесь, что он включён. На этом экране есть две вещи, которые
AccessSlice попросит на следующем шаге: <strong>адрес</strong> принтера
(четыре числа через точки, например 192.0.2.25) и его
<strong>пароль</strong>. Запишите оба или попросите кого-нибудь
прочитать их вам.</li>
<li>Вставьте USB-накопитель в принтер и оставьте его там. Принтеры
Prusa хранят файлы печати на нём, поэтому именно туда AccessSlice
помещает каждую печать.</li>
</ol>
<p>Вы уже добавили этот принтер в PrusaSlicer как физический принтер
с PrusaLink? Тогда AccessSlice прочитает адрес и пароль из
PrusaSlicer, и на следующем шаге они уже будут заполнены.</p>
"""


def project_html(slicer, projects_dir, texts, model_file_available=True):
    """The save-one-project step's text. model_file_available: the
    slicer's engine can build a new job from a model file (not
    Creality Print's - its raw-model import crashes upstream)."""
    slicer_name = SLICER_NAMES[slicer]
    shortcuts = getattr(texts, "SHORTCUTS", {}) or {}
    import_keys = shortcuts.get("import", "Ctrl+I")
    save_keys = shortcuts.get("save_project_as", "Ctrl+Shift+S")
    if model_file_available:
        later = ("<p>Дальше новое задание начинается в AccessSlice "
                 "просто из файла модели, и окно слайсера, чтобы "
                 "создавать проекты, не нужно.</p>")
    else:
        # Edis, 2026-10-11: "every new job starts this same way" read
        # as if sending went through the slicer too - it does not.
        later = (f"<p>С {esc(slicer_name)} одно отличие: его движок не "
                 "может сам превратить файл модели в проект, поэтому "
                 "<strong>только создание проекта</strong> происходит в "
                 f"{esc(slicer_name)}, для каждого нового задания. "
                 "Когда вы начинаете новое задание печати, открывается "
                 f"{esc(slicer_name)}: вы импортируете модель и "
                 "сохраняете проект, а AccessSlice открывает сохранённый "
                 "проект, как только он появляется.</p>"
                 "<p><strong>Всё после этого происходит в "
                 "AccessSlice</strong>: настройки, нарезка, отчёт, "
                 "отправка печати прямо на принтер по вашей сети, а "
                 "также наблюдение за принтером и управление им. "
                 f"{esc(slicer_name)} не нужен ни для нарезки, ни для "
                 "отправки.</p>")
    return f"""
<p>AccessSlice строит каждое новое задание печати на проекте, который
вы сохранили в {esc(slicer_name)} для этого принтера. Оттуда берутся
настройки принтера, профиль печати и ваши филаменты. Поэтому самый
первый проект делается в {esc(slicer_name)} один раз:</p>
<ol>
<li>Запустите {esc(slicer_name)} (это сделает кнопка ниже). Окно может
появляться не сразу. Проверьте сочетанием <kbd>Alt+Tab</kbd>.</li>
<li>Проверьте, что выбран именно ваш принтер.</li>
<li>Нажмите <kbd>{esc(import_keys)}</kbd> и выберите любой файл модели
(STL, 3MF, STEP или OBJ). Это обычное диалоговое окно выбора файла
Windows.</li>
<li>Нажмите <kbd>{esc(save_keys)}</kbd> («Сохранить проект как») и сохраните проект в папку проектов AccessSlice:
<strong>{esc(projects_dir)}</strong></li>
<li>Закройте {esc(slicer_name)} (<kbd>Alt+F4</kbd>).</li>
<li>Вернитесь сюда и нажмите <strong>Проверить папку проектов</strong>.
</li>
</ol>
{later}
"""


# ------------------------------------------------------------ checks

_PRUSA_PRINTER = re.compile(r"^;\s*printer_settings_id\s*=\s*(.+)$",
                            re.MULTILINE)


def project_printer(path):
    """The printer a saved project was made for, read from the 3MF
    (Bambu, Orca, Creality, Anycubic: Metadata/project_settings.config;
    PrusaSlicer: Metadata/Slic3r_PE.config); "" when unreadable."""
    try:
        with zipfile.ZipFile(path) as z:
            names = set(z.namelist())
            if "Metadata/project_settings.config" in names:
                data = json.loads(z.read("Metadata/project_settings.config")
                                  .decode("utf-8", "replace"))
                value = data.get("printer_settings_id", "")
                if isinstance(value, list):
                    value = value[0] if value else ""
                return str(value).strip()
            if "Metadata/Slic3r_PE.config" in names:
                text = z.read("Metadata/Slic3r_PE.config").decode(
                    "utf-8", "replace")
                found = _PRUSA_PRINTER.search(text)
                return found.group(1).strip() if found else ""
    except (OSError, ValueError, zipfile.BadZipFile, KeyError):
        return ""
    return ""


def saved_projects(projects_dir, limit=5):
    """[(file name, printer)] for the newest project files in the
    folder - sliced results (.gcode.3mf) left out."""
    try:
        folder = Path(projects_dir)
        files = [p for p in folder.glob("*.3mf")
                 if not p.name.lower().endswith(".gcode.3mf")]
        files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    except OSError:
        return []
    return [(p.name, project_printer(p)) for p in files[:limit]]
