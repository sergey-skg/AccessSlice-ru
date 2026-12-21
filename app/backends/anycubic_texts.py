"""backends.anycubic_texts - what the UI says about Anycubic Slicer Next.

An Orca fork with Orca's menus; shortcuts are the family defaults
(Import Ctrl+I, Save project as Ctrl+Shift+S, Slice plate Ctrl+R,
send Ctrl+Shift+G). Documented defaults, not judged under NVDA here -
and Edis owns no Anycubic printer, so this slicer is verified to
slicing only (docs\\multi-slicer-plan.md, Phase 5).
"""

SHORTCUTS = {
    "import": "Ctrl+I",
    "save_project_as": "Ctrl+Shift+S",
    "slice": "Ctrl+R",
    "send": "Ctrl+Shift+G",
}

EXE_EXAMPLE = "C:\\Program Files\\AnycubicSlicerNext\\AnycubicSlicerNext.exe"

# The build plate types Anycubic Slicer Next's engine honours, as
# (curr_bed_type value, words, the filament's bed temperature key).
# Verified 2026-12-05 by slicing with each value and reading the bed
# temperature from the G-code; any other name is quietly sliced as the
# project's own plate, so only these are offered.
BED_TYPES = (
    ("Textured PEI Plate", "Текстурированный PEI-стол", "textured_plate_temp"),
    ("High Temp Plate", "Гладкий PEI-стол (высокотемпературный)",
     "hot_plate_temp"),
    ("Supertack Plate", "Холодный стол SuperTack", "supertack_plate_temp"),
    ("Cool Plate", "Холодный стол", "cool_plate_temp"),
    ("Textured Cool Plate", "Текстурированный холодный стол",
     "textured_cool_plate_temp"),
    ("Engineering Plate", "Инженерный стол", "eng_plate_temp"),
)


def slice_and_send_html(name):
    return (f"{name} открывает этот проект. Нажмите <kbd>Ctrl+R</kbd>, "
            "чтобы нарезать стол, затем <kbd>Ctrl+Shift+G</kbd>, чтобы "
            "отправить его на принтер Anycubic, или экспортируйте "
            "G-код из меню «Файл» на USB-накопитель.")


def send_sliced_html(name):
    return (f"{name} открывает нарезанный файл с моделью на столе. "
            "Нажмите <kbd>Ctrl+Shift+G</kbd>, чтобы отправить его, или "
            "скопируйте готовый к печати файл по пути выше на "
            "USB-накопитель. Он уже полный, и его можно печатать как "
            "есть.")


def handoff_sliced_html(name):
    return ("Нажмите <kbd>Ctrl+Shift+G</kbd>, чтобы отправить "
            "нарезанный стол, или используйте путь через "
            "USB-накопитель. Файл уже полный, и его можно печатать "
            "как есть.")


def handoff_project_html(name):
    return ("Нажмите <kbd>Ctrl+R</kbd>, чтобы нарезать, и "
            "<kbd>Ctrl+Shift+G</kbd>, чтобы отправить.")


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

<h2>Нарисованные поддержки, швы и цвета</h2>
<p>Инструменты рисования хранят штрихи как данные по каждому
треугольнику самой сетки. Текста для правки нет. Обходные пути:
страница настроек объекта и вкладка «Поддержки» покрывают почти всё,
для чего рисуют поддержки. Настройка положения шва выбирает ближайшее,
выровненное, сзади или случайное без рисования.</p>

<h2>На принтере Anycubic ещё не проверено</h2>
<p>AccessSlice собирает, правит и нарезает проекты {name}, и
нарезанный файл — это полное готовое к печати задание. Но печать с
него ещё ни разу не запускалась, потому что принтер Anycubic не
проверялся.</p>

<h2>Какой стол нарезается</h2>
<p>В проекте с несколькими столами выбранный стол в файле не записан.
Стол выбирается в момент нарезки. AccessSlice сообщает об этом на
странице отправки, чтобы это не было неожиданностью.</p>

<h2>Сами формы</h2>
<p>AccessSlice перемещает, поворачивает, меняет масштаб и расставляет
объекты, но не лепит и не чинит сетки. Чинить модель
нужно в той программе, в которой она была создана.</p>
"""
