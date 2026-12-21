"""backends.creality_texts - what the UI says about Creality Print.

Part 5 of the backend interface for Creality Print. Verified against
the real 7.2.2 GUI (Claude drove it hands-on, screenshots, 2026-09-01
- details in docs\\log.md): the File menu lists New Project Ctrl+N,
Open Project Ctrl+O, Save Project Ctrl+S, Save Project as
Ctrl+Shift+S (same save-as key as Bambu Studio); Ctrl+I imports a
model (Creality's quick-start guide). SLICE AND SEND HAVE NO
KEYBOARD SHORTCUTS - they are the two buttons in the window's bottom
right corner ("Slice plate" and "Send print"). An AccessSlice-saved
project opens cleanly, and an AccessSlice-sliced .gcode.3mf opens as
a project with the model on the plate.

Whether "Send print" works on an opened sliced file without a
re-slice is still being verified - until then the send texts keep
the sure USB path beside it.
"""

SHORTCUTS = {
    "import": "Ctrl+I",             # Creality quick-start guide
    "save_project_as": "Ctrl+Shift+S",  # File menu, verified 2026-09-01
    # slice / send deliberately absent: NO shortcuts exist - they are
    # the bottom-right buttons (verified 2026-09-01).
}

EXE_EXAMPLE = ("C:\\Program Files\\Creality\\Creality Print 7.0"
               "\\CrealityPrint.exe")

# The build plate types Creality Print's engine honours, as
# (curr_bed_type value, words, the filament's bed temperature key).
# Verified 2026-12-06 on Creality Print 7.3.3 by slicing with each
# value and reading the plate type the engine wrote into the G-code:
# "Supertack Plate", "Textured Cool Plate", "Smooth PEI Plate" and
# "Cool Plate (SuperTack)" are sliced as a Cool Plate without a word,
# so only these are offered.
BED_TYPES = (
    ("Textured PEI Plate", "Текстурированный PEI-стол", "textured_plate_temp"),
    ("High Temp Plate", "Гладкий PEI-стол (высокотемпературный)",
     "hot_plate_temp"),
    ("Epoxy Resin Plate", "Стол из эпоксидной смолы", "epoxy_resin_plate_temp"),
    ("Cool Plate", "Холодный стол", "cool_plate_temp"),
    ("Engineering Plate", "Инженерный стол", "eng_plate_temp"),
)


def slice_and_send_html(name):
    return (f"{name} открывает этот проект. Сочетаний клавиш для "
            "нарезки и отправки там нет. Это две кнопки в правом "
            "нижнем углу окна: «Нарезать стол» и "
            "«Отправить на печать».")


def send_sliced_html(name):
    return (f"{name} открывает нарезанный файл с моделью на столе. "
            "Сочетания клавиш для отправки нет. Это кнопка "
            "«Отправить на печать» в правом нижнем углу "
            "окна. Если до неё трудно добраться, скопируйте готовый "
            "к печати файл по пути выше на USB-накопитель. Он уже "
            "полный, и его можно печатать как есть.")


def handoff_sliced_html(name):
    return ("Нажмите кнопку «Отправить на печать» в "
            "правом нижнем углу окна. Если она не предлагает печатать "
            "файл сразу, используйте путь через USB-накопитель. Файл "
            "уже полный, и его можно печатать как есть.")


def handoff_project_html(name):
    return ("Нарежьте кнопкой «Нарезать стол» и "
            "отправьте кнопкой «Отправить на печать». "
            "Обе кнопки в правом нижнем углу окна. Сочетаний клавиш "
            "для них нет.")


def second_window_html(name):
    return (f"{name} уже был открыт. Пока не проверено, использует ли "
            "он прежнее окно или открывает второе. Если окон два, "
            "закройте старое (<kbd>Alt+F4</kbd>), чтобы устаревшая "
            "версия не была нарезана по ошибке.")


def limits_body_html(name):
    return f"""
<p>AccessSlice работает с текстом внутри сохранённого файла проекта.
Некоторые вещи в проекте {name} хранятся не как текст, поэтому никакой
текстовый инструмент, включая AccessSlice, не может их изменить. На
этой странице они перечислены честно, и у каждого пункта есть
практический обходной путь.</p>

<h2>Нарисованные поддержки и швы</h2>
<p>Инструменты рисования хранят штрихи как двоичные данные по каждому
треугольнику самой сетки. Текста для правки нет. Обходные пути:
страница настроек объекта и вкладка «Поддержки» покрывают почти всё,
для чего рисуют поддержки, а настройка положения шва (вкладка
«Качество») выбирает ближайшее, выровненное, сзади или случайное без
рисования.</p>

<h2>Запуск задания из файла модели</h2>
<p>В Creality Print это пока не работает: командная строка самого
движка аварийно завершается, если ей передать сырой файл модели
(ошибка на стороне {name}, проверено 2026-09-01). Один раз
импортируйте модель в {name} и сохраните проект в папку проектов.
Всё дальнейшее, включая нарезку, происходит здесь.</p>

<h2>Какой стол нарезается</h2>
<p>В проекте с несколькими столами выбранный стол в файле не записан.
Стол выбирается в момент нарезки. AccessSlice сообщает об этом на
странице отправки, чтобы это не было неожиданностью.</p>

<h2>Сами формы</h2>
<p>AccessSlice перемещает, поворачивает, меняет масштаб и расставляет
объекты, но не лепит и не чинит сетки. Чинить модель
нужно в той программе, в которой она была создана.</p>
"""
