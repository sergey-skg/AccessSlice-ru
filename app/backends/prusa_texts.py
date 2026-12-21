"""backends.prusa_texts - what the UI says about PrusaSlicer.

Part 5 of the backend interface for PrusaSlicer. The shortcuts are
PrusaSlicer's documented defaults (File menu: Import STL/3MF/STEP/OBJ
Ctrl+I, Save Project Ctrl+S, Save Project as Ctrl+Alt+S; Slice now
Ctrl+R; Export G-code Ctrl+G; Send G-code to print host Ctrl+Shift+G).
None of them has been judged under NVDA on this machine yet, and
PrusaSlicer's own GUI is a wxWidgets application whose main window
is partly readable - that verdict is Edis's (manual Part 4f).
"""

SHORTCUTS = {
    "import": "Ctrl+I",
    "save_project_as": "Ctrl+Alt+S",
    "slice": "Ctrl+R",
    "send": "Ctrl+Shift+G",
}

# PrusaSlicer opens a sliced .bgcode/.gcode in its G-code VIEWER, a
# separate program that can look but never send (Edis hit this dead
# end on his first real Prusa run, 2026-09-07). So the slice report
# hands PrusaSlicer the PROJECT to slice and send, and offers the
# viewer only as "look".
SLICED_OPENS_VIEWER = True

EXE_EXAMPLE = "C:\\Program Files\\Prusa3D\\PrusaSlicer\\prusa-slicer.exe"


def slice_and_send_html(name):
    return (f"{name} открывает этот проект. Нажмите <kbd>Ctrl+R</kbd> "
            "(«Нарезать сейчас»), чтобы нарезать, затем "
            "<kbd>Ctrl+G</kbd>, чтобы экспортировать G-код на "
            "USB-накопитель, или <kbd>Ctrl+Shift+G</kbd>, чтобы "
            "отправить его на Core One по PrusaLink, если там настроен "
            "физический принтер.")


def send_sliced_html(name):
    return (f"{name} может открыть нарезанный файл только в программе "
            "просмотра G-кода, а она не умеет отправлять. Поэтому здесь "
            "открывается сам проект. Нажмите <kbd>Ctrl+R</kbd> "
            "(«Нарезать сейчас»), чтобы нарезать, затем "
            "<kbd>Ctrl+Shift+G</kbd>, чтобы отправить его на Core One "
            f"по PrusaLink. Для этого в {name} должен быть настроен "
            "физический принтер: «Настройки принтера», значок рядом со списком принтеров. Или нажмите "
            "<kbd>Ctrl+G</kbd>, чтобы экспортировать G-код на "
            "накопитель.")


def handoff_sliced_html(name):
    return (f"Программа просмотра G-кода в {name} показывает нарезанный "
            "файл, но не может его отправить. Чтобы печатать, вернитесь "
            "к отчёту о нарезке: отправьте печать сразу на Core One по "
            "PrusaLink или скопируйте файл на USB-накопитель.")


def usb_copy_html(name):
    return ("Core One читает файлы .bgcode с USB-накопителя. Вставьте "
            "накопитель в принтер, выберите файл на его экране и "
            "запустите печать. Файл уже полный, его можно печатать "
            "как есть.")


def handoff_project_html(name):
    return ("Нажмите <kbd>Ctrl+R</kbd> («Нарезать сейчас»), "
            "чтобы нарезать, затем <kbd>Ctrl+G</kbd>, чтобы "
            "экспортировать G-код, или <kbd>Ctrl+Shift+G</kbd>, чтобы "
            "отправить его на принтер.")


def second_window_html(name):
    return (f"{name} уже был открыт, поэтому проект мог открыться в "
            "том же окне, или программа могла спросить, заменить ли "
            "текущий. Если окон два, закройте старое "
            "(<kbd>Alt+F4</kbd>), чтобы устаревшая версия не была "
            "нарезана по ошибке.")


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
для чего рисуют поддержки, а настройка положения шва (вкладка
«Качество») выбирает ближайшее, выровненное, сзади или случайное без
рисования.</p>

<h2>Несколько копий одного объекта</h2>
<p>{name} может печатать один объект несколько раз с одной сетки
(экземпляры). AccessSlice читает и перемещает первую копию. Остальные
остаются на сохранённых местах. Превратите дополнительные копии в
отдельные объекты в {name}, если каждой нужно своё расположение
здесь.</p>

<h2>Переменная высота слоя</h2>
<p>Профиль высоты слоя, нарисованный вдоль высоты объекта, хранится
числами на объекте, а не как настройка. Обычная настройка высоты
слоя (вкладка «Качество») по-прежнему действует во всех остальных
местах.</p>

<h2>Сами формы</h2>
<p>AccessSlice перемещает, поворачивает, меняет масштаб и расставляет
объекты, но не лепит и не чинит сетки. Чинить модель
нужно в той программе, в которой она была создана.</p>
"""
