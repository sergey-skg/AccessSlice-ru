"""backends.bambu_texts - what the UI says about Bambu Studio's GUI.

Part 5 of the backend interface: the keyboard shortcuts and the
sentences that describe THIS slicer's own observed behaviour (the
fresh-project quirk of a sliced file, the second-window behaviour,
the printer preselected in the send dialog - all verified hands-on,
see docs\\test-results.md 2026-08-31). webui composes its pages from
these; a future backend ships its own module with the same names.

Functions return small HTML snippets: fixed sentences with <kbd>
markup, plus the slicer's display name already escaped by the caller.
Nothing user-typed ever flows through here.
"""

# The slicer's own keyboard shortcuts, spoken in the guided flow.
SHORTCUTS = {
    "import": "Ctrl+I",           # Import model file(s)
    "save_project_as": "Ctrl+Shift+S",
    "slice": "Ctrl+R",            # Slice plate
    "send": "Ctrl+Shift+G",       # Send print job
}

# The build plate types this slicer's engine really honours, as
# (curr_bed_type value, words, the filament's bed temperature key).
# Verified 2026-12-05 by slicing with each value and reading the bed
# temperature from the G-code: any other name is silently sliced as a
# Cool Plate, so only these are ever offered.
BED_TYPES = (
    ("Textured PEI Plate", "Текстурированный PEI-стол", "textured_plate_temp"),
    ("High Temp Plate", "Гладкий PEI-стол (высокотемпературный)",
     "hot_plate_temp"),
    ("Supertack Plate", "Холодный стол SuperTack", "supertack_plate_temp"),
    ("Cool Plate", "Холодный стол", "cool_plate_temp"),
    ("Engineering Plate", "Инженерный стол", "eng_plate_temp"),
)

# Shown on the setup page as the path example.
EXE_EXAMPLE = "C:\\Program Files\\Bambu Studio\\bambu-studio.exe"


def slice_and_send_html(name):
    """How to slice and send inside the slicer's own window."""
    return (f"{name} открывает этот проект. Там нажмите "
            f"<kbd>{SHORTCUTS['slice']}</kbd>, чтобы нарезать, и "
            f"<kbd>{SHORTCUTS['send']}</kbd>, чтобы отправить его на "
            "принтер.")


def send_sliced_html(name):
    """What happens when the sliced .gcode.3mf is opened to send.

    Verified 2026-08-31: Studio opens it as a fresh project, the send
    key is a silent no-op until the plate is sliced in that window,
    and the send dialog preselects the last-used printer.
    """
    return (f"{name} открывает файл, в котором уже всё настроено, но "
            "считает его новым проектом (проверено 2026-08-31: клавиша "
            "отправки ничего не делает, пока стол не нарезан в этом "
            f"окне). Поэтому нажмите <kbd>{SHORTCUTS['slice']}</kbd> "
            "один раз — повторная нарезка проходит быстро, с теми же "
            "настройками и с тем же результатом, что в этом отчёте, — "
            f"затем <kbd>{SHORTCUTS['send']}</kbd>, чтобы отправить. "
            "В окне отправки проверьте имя принтера вверху: "
            f"{name} предлагает принтер, которым пользовались в прошлый "
            "раз, а неверный показывает ошибку несовместимости — "
            "выберите свой, если имя другое.")


def handoff_sliced_html(name):
    """The handoff page's instructions for a sliced file."""
    return ("Файл открывается как новый проект, поэтому нажмите "
            f"<kbd>{SHORTCUTS['slice']}</kbd> один раз (быстрая "
            "повторная нарезка, те же настройки и тот же результат), "
            f"затем <kbd>{SHORTCUTS['send']}</kbd>, чтобы отправить. "
            "В окне отправки проверьте имя принтера вверху — "
            f"{name} предлагает тот, которым пользовались в прошлый "
            "раз. Выберите свой, если имя другое, иначе отправка "
            "покажет ошибку несовместимости.")


def handoff_project_html(name):
    """The handoff page's instructions for an editable project."""
    return (f"Затем нажмите <kbd>{SHORTCUTS['slice']}</kbd>, чтобы "
            f"нарезать, и <kbd>{SHORTCUTS['send']}</kbd>, чтобы "
            "отправить на принтер.")


def second_window_html(name):
    """A send while the slicer was already open (observed 2026-08-31):
    a SECOND window opens; the old one keeps showing the stale file."""
    return (f"{name} уже был открыт, поэтому открылось второе окно "
            f"{name} со свежим файлом. Старое окно по-прежнему "
            "показывает предыдущую версию проекта. Когда новое окно "
            "появится, закройте старое (<kbd>Alt+F4</kbd> в его окне), "
            "чтобы устаревшая версия не была нарезана по ошибке.")


def device_switched_html(name, printer):
    """The handoff page's line after a send switched Studio's Device
    page (only possible while Studio was closed)."""
    return (f"Перед тем как открылся {name}, AccessSlice переключил "
            f"его страницу «Устройство» на {printer}, поэтому "
            "в окне отправки указан нужный принтер.")


def device_kept_html(name, printer, other):
    """The handoff page's warning when the Device page could not be
    switched: Studio was open (it keeps the choice in memory and
    writes it back over its settings file on exit), or no serial is
    known for the project's printer."""
    on_now = other if other else "другой принтер"
    return (f"Страница «Устройство» в {name} по-прежнему "
            f"показывает {on_now}, а не {printer}, для которого этот "
            f"проект. В окне отправки перед подтверждением выберите "
            f"{printer} вверху: неверный принтер показывает ошибку "
            "несовместимости.")


def device_question_html(name, printer, other):
    """The question page when a send needs the Device page switched
    but Studio is running (seen 2026-09-23: an H2C send while Studio
    watched an X1 Carbon print)."""
    on_now = f"принтере {other}" if other else "другом принтере"
    carries_on = (f"Печать, которая уже идёт на принтере {other}, "
                  f"продолжится: весь файл уже у принтера, а {name} "
                  "только наблюдает за ней. " if other else "")
    return (f"<p>Этот проект для {printer}, но {name} уже открыт, и "
            f"его страница «Устройство» сейчас на {on_now} "
            "(насколько это видно по сохранённым настройкам). "
            "AccessSlice может переключить страницу «Устройство» "
            f" только пока {name} закрыт: {name} хранит этот "
            "выбор в памяти и при выходе записывает его обратно поверх "
            "файла настроек.</p>"
            f"<p>Сначала закройте {name}: <kbd>Alt+Tab</kbd> к его "
            f"окну, затем <kbd>Alt+F4</kbd>. {carries_on}После этого "
            "нажмите первую кнопку.</p>")


def limits_body_html(name):
    """The honest-limits page's sections - per-slicer facts."""
    return f"""
<p>AccessSlice работает с текстом внутри сохранённого файла проекта.
Некоторые вещи в проекте {name} хранятся не как текст, поэтому никакой
текстовый инструмент, включая AccessSlice, не может их изменить. На
этой странице они перечислены честно, и у каждого пункта есть
практический обходной путь.</p>

<h2>Нарисованные поддержки, швы и цвета</h2>
<p>Инструменты рисования Studio (рисование поддержек, рисование шва,
рисование цвета) хранят штрихи как двоичные данные по каждому
треугольнику самой сетки. Текста для правки нет.</p>
<p>Обходные пути: для поддержек страница настроек объекта и вкладка
«Поддержки» покрывают почти всё, для чего обычно рисуют. Можно
включить поддержки только для одного объекта, ограничить их печатным
столом или изменить порог угла свеса. Для швов настройка положения
шва (вкладка «Качество») выбирает ближайшее, выровненное, сзади или
случайное без всякого рисования. Настоящая многоцветная печать с
рисованием требует окна Studio. Если зрячий помощник один раз
нарисует и сохранит, AccessSlice потом сможет править всё остальное
в этом проекте, не затронув рисунок.</p>
<p>Многоцветность совсем без рисования: модель, созданную в OpenSCAD,
можно экспортировать как многоцветный 3MF, который читает {name}.
Оберните геометрию каждого цвета в вызов color() и экспортируйте с
бэкендом manifold. Цвета берутся из самой модели, мышь нигде не
нужна, а Studio сопоставляет их с филаментами. Весь путь от начала
до конца доступен программе чтения экрана.</p>

<h2>Настоящие цвета филамента AMS</h2>
<p>Цвета, записанные в проекте, только для показа. Цвета, которыми
принтер реально печатает, берутся из блоков AMS и синхронизируются
внутри {name}. AccessSlice меняет, какой филамент проекта использует
каждый объект — эта часть настоящая, — но какой слот AMS подаёт
каждый филамент, выбирается в окне отправки {name}. Поэтому филамент
1 здесь может печататься из слота AMS 3.</p>

<h2>Какой стол нарезается</h2>
<p>В проекте с несколькими столами выбранный стол в файле не записан.
Стол выбирается в момент нарезки. AccessSlice сообщает об этом на
странице отправки, чтобы это не было неожиданностью.</p>

<h2>Сами формы</h2>
<p>AccessSlice перемещает, поворачивает, меняет масштаб и расставляет
объекты, но не лепит и не чинит сетки. Чинить модель
нужно в той программе, в которой она была создана.</p>
"""