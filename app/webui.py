"""webui.py - every AccessSlice screen as server-rendered HTML.

Design rules (from docs/v1-screens-and-workflow.md), applied everywhere:

- One h1 per page saying where you are; h2/h3 below - navigable by
  screen-reader heading keys.
- Landmarks: banner (app header), nav (editor tabs), main (content).
- Only real HTML controls with programmatic labels; no click-only divs.
- Status messages appear in a live region (role="status") near the top,
  so screen readers announce them after each action, AND visibly.
- Plain language first, raw setting keys as secondary detail.

Pages are ordinary full page loads (forms + redirects); the only
JavaScript in the app is the waiting screen's poll for the folder
watcher. Server-rendered pages are the sturdiest thing a screen reader
can meet, which is why AccessSlice is built this way.
"""

from html import escape as esc
from urllib.parse import quote as urlquote

import json

import engine_driver
import geometry
import layer_events
from version import VERSION
import step_mesh
import toolpath
import updater
import viewport
# The settings catalog is reached through session.catalog: each
# backend brings its own (Bambu's for the Orca family,
# PrusaSlicer's for its own key names).

# Spoken names for shortcut actions when no backend texts are at hand
# (direct render calls in tests); with texts the slicer's real keys
# from texts.SHORTCUTS are used.
_SHORTCUT_FALLBACKS = {
    "import": "сочетание клавиш импорта",
    "save_project_as": "сочетание клавиш «сохранить проект как»",
    "slice": "сочетание клавиш нарезки",
    "send": "сочетание клавиш отправки",
}


def _shortcut(texts, action):
    """The slicer's keyboard shortcut for an action (part 5 texts)."""
    table = getattr(texts, "SHORTCUTS", None)
    if table and action in table:
        return table[action]
    return _SHORTCUT_FALLBACKS.get(action, action)


# The editor's tab list: (url part, shown name).
EDITOR_TABS = [
    ("quality", "Качество"),
    ("strength", "Прочность"),
    ("support", "Поддержки"),
    ("speed", "Скорость"),
    ("adhesion", "Адгезия"),
    ("others", "Прочее"),
    ("filaments", "Филаменты"),
    ("presets", "Принтер и пресеты"),
    ("placement", "Расположение"),
    ("layers", "Паузы и смена филамента"),
    ("all", "Все настройки"),
    ("backups", "Резервные копии"),
]


# ------------------------------------------------------------- page shell


def page(title, body, msg=None, project=None, wide=False, scripts=(),
         head=""):
    """Wrap body HTML in the full document: banner, status region, main.

    wide: the editor pages that carry the 3D view use the wider
    two-column measure; every other page keeps the reading width.
    scripts: extra static scripts (the 3D viewport, the toolpath
    preview) loaded after app.js - only the pages that need them pay
    for them. head: extra head markup (the preview's self-refresh
    while its parse runs).
    """
    # The message is rendered visibly right away (works without any
    # JavaScript); app.js additionally re-inserts it into the live region
    # a moment after load, because screen readers only announce live
    # region CHANGES, not content that was already on the page.
    # tabindex="-1" lets app.js move focus here when the control the
    # user was on no longer exists after an action (e.g. the Save button
    # goes disabled once everything is saved) - landing on the result
    # message instead of the top of the page.
    status = (f'<div role="status" class="status" id="status" tabindex="-1" '
              f'data-msg="{esc(msg or "")}">{esc(msg or "")}</div>')
    project_note = (
        f'<span class="project-note">Редактирование: {esc(project)}</span>'
        if project else ""
    )
    extra = "".join('\n<script src="/static/' + esc(name) + '"></script>'
                    for name in scripts)
    main_class = ' class="wide"' if wide else ""
    return f"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>{esc(title)} - AccessSlice</title>
<link rel="stylesheet" href="/static/style.css">{head}
</head>
<body>
<header class="banner">
  <a class="app-name" href="/"><span class="app-mark" aria-hidden="true"></span>AccessSlice</a>
  {project_note}
  <nav aria-label="AccessSlice">
    <ul>
      <li><a href="/">Главная</a></li>
      <li><a href="/files">Открыть проект</a></li>
      <li><a href="/setup">Настройки</a></li>
      <li><a href="/tour">Справка и обзор</a></li>
      <li><a href="/diagnostics">Диагностика</a></li>
    </ul>
  </nav>
</header>
{status}
<main{main_class}>
{body}
</main>
<script src="/static/app.js"></script>{extra}
</body>
</html>"""


def browse_button(field_id, kind, what):
    """A Browse button for a path field: app.js shows it and, when it is
    pressed, opens Windows' Open dialog (POST /browse) and puts the
    chosen path into the field. Hidden without script, where the field
    still takes a typed or pasted path as always."""
    return (f'<button type="button" class="browse-button" hidden '
            f'data-browse-for="{esc(field_id)}" '
            f'data-browse-kind="{esc(kind)}">Обзор: {esc(what)}'
            '</button>')


def _empty_plates_html(session, return_to):
    """The empty-plate warning with its Remove button, or "".

    A form of its own - pages place it outside their other forms.
    Objects the file lists on no plate come first: they make their
    plate look empty, and putting them on it is the fix."""
    unplaced_html = _unplaced_objects_html(session, return_to)
    finder = getattr(session, "empty_plates", None)
    empty = finder() if finder else []
    if not empty:
        return unplaced_html
    if len(empty) == 1:
        which = f"На столе {esc(empty[0])} ничего нет"
    else:
        which = ("На столах " + ", ".join(esc(p) for p in empty[:-1])
                 + f" и {esc(empty[-1])} ничего нет")
    return (unplaced_html
            + f'<div class="unsaved-note"><p>{which}. Пустой стол '
            "не даёт слайсеру ничего нарезать, а когда проект "
            "открывают в слайсере для отправки, его клавиши "
            "нарезки и отправки (Slice и Send) могут попасть на этот "
            "стол, и задание нельзя отправить. При удалении следующие "
            "столы сдвигаются на одно место вверх.</p>"
            + _button_form("/project/remove-empty-plates",
                           "Удалить пустые столы",
                           hidden={"return_to": return_to})
            + "</div>")


def _unplaced_objects_html(session, return_to):
    """The warning for objects no plate lists, with its button, or ""."""
    finder = getattr(session, "unplaced_objects", None)
    unplaced = finder() if finder else []
    if not unplaced:
        return ""
    names = {o["id"]: o["name"] for o in session.objects()}
    listed = ", ".join(esc(names.get(i, i)) for i in unplaced)
    one = len(unplaced) == 1
    return (f'<div class="unsaved-note"><p>{listed} '
            + ("не числится" if one else "не числятся")
            + " ни на одном столе в файле, поэтому стол выглядит "
            "пустым, слайсер не находит там ничего для нарезки, а "
            "перемещение или копирование отклоняется. Помещение "
            + ("этого объекта" if one else "этих объектов")
            + " на стол, где "
            + ("он стоит" if one else "они стоят")
            + ", исправляет файл; ничего не сдвигается.</p>"
            + _button_form("/project/place-unplaced",
                           "Поместить объекты на их столы",
                           hidden={"return_to": return_to})
            + "</div>")


def _button_form(action, label, hidden=None, cls="", confirm_note=None):
    """A one-button POST form - the accessible way to make action links."""
    fields = "".join(
        f'<input type="hidden" name="{esc(k)}" value="{esc(str(v))}">'
        for k, v in (hidden or {}).items()
    )
    note = f'<p class="hint">{esc(confirm_note)}</p>' if confirm_note else ""
    return (f'<form method="post" action="{esc(action)}" class="inline-form">'
            f'{fields}{note}<button class="{cls}">{esc(label)}</button></form>')


# ---------------------------------------------------------------- screens


def render_setup(config, detected_exe, slicers, configured=False,
                 texts=None, paths=None):
    """Screen 1 - first-run setup, later reachable as Settings.

    paths: slicer id -> the program path to put in the field when
    that radio is chosen (the last saved one, else detected, else
    ""); app.js swaps the field the moment the choice changes, and
    the save does the same swap without script."""
    paths = paths or {}
    slicer_current = config.get("slicer", "bambu")
    current_name = next((name for value, name, _s in slicers
                         if value == slicer_current), "ваш слайсер")
    radios = []
    for value, name, supported in slicers:
        checked = ' checked' if value == slicer_current and supported else ""
        disabled = "" if supported else " disabled"
        note = "" if supported else \
            ' <span class="hint">(появится позже — пока не поддерживается)</span>'
        radios.append(
            f'<label class="radio-row"><input type="radio" name="slicer" '
            f'value="{value}"{checked}{disabled} '
            f'data-exe="{esc(paths.get(value, ""))}" '
            f'data-name="{esc(name)}"> {esc(name)}{note}</label>'
        )
    exe_value = config.get("slicer_exe") or detected_exe or ""
    example = getattr(texts, "EXE_EXAMPLE", "")
    exe_note = (
        f"AccessSlice нашёл {esc(current_name)} по пути {esc(detected_exe)}. "
        "Если это верно, оставьте поле как есть."
        if detected_exe and not config.get("slicer_exe")
        else "Полный путь к программе слайсера"
             + (f", например {esc(example)}" if example else "")
    )
    supported_names = [name for _v, name, s in slicers if s]
    only = " и ".join(supported_names) or "ни один слайсер"
    only_verb = "поддерживается" if len(supported_names) == 1 else "поддерживаются"
    projects_value = config.get("projects_dir", "")

    if configured:
        heading = "<h1>Настройки AccessSlice</h1>"
        intro = ("<p>Меняйте любой из этих пунктов, когда захотите — "
                 "здесь ничего не задано навсегда. Ваш выбор действует "
                 "со следующего действия.</p>"
                 '<p><a href="/welcome">Запустить мастер настройки снова</a> '
                 "— шаг за шагом для принтера, включая установку "
                 "слайсера и подключение принтера.</p>")
        finish = "Сохранить настройки"
    else:
        heading = "<h1>Добро пожаловать в AccessSlice — настройка за минуту</h1>"
        intro = ("<p>Три вопроса, чтобы начать. Любой ответ можно позже "
                 "изменить в любое время, в разделе «Настройки» на главной "
                 "странице.</p>")
        finish = "Завершить настройку"
    body = f"""
{heading}
{intro}
<form method="post" action="/setup">
  <fieldset>
    <legend><h2>1. Какой слайсер вы используете?</h2></legend>
    {''.join(radios)}
    <p class="hint">Пока {only_verb} только {esc(only)}; остальные
    слайсеры в планах и появятся здесь как варианты, когда будут
    готовы. Сменить слайсер позже всегда можно.</p>
  </fieldset>
  <fieldset>
    <legend><h2>2. Где хранить проекты печати?</h2></legend>
    <p>Это папка, за которой следит AccessSlice. Когда вы сохраняете
    в неё проект из слайсера, AccessSlice замечает это и предлагает
    его открыть. Если папки нет, она будет создана.</p>
    <label for="projects_dir">Папка проектов</label>
    <input type="text" id="projects_dir" name="projects_dir"
           value="{esc(projects_value)}" size="60" required>
    {browse_button("projects_dir", "folder", "папка")}
  </fieldset>
  <fieldset>
    <legend><h2>3. Где установлен ваш слайсер?</h2></legend>
    <p id="exe-note" aria-live="polite">{exe_note}</p>
    <label for="slicer_exe">Путь к программе слайсера</label>
    <input type="text" id="slicer_exe" name="slicer_exe"
           value="{esc(exe_value)}" size="60" required>
    {browse_button("slicer_exe", "exe", "программа")}
  </fieldset>
  <button class="primary" id="btn-finish-setup">{esc(finish)}</button>
</form>
"""
    return page("Настройки" if configured else "Настройка", body)


# ---------------------------------------------------------------- wizard


def render_wizard_choose(printers, current="", configured=False, msg=None):
    """The setup wizard's first page: which printer is this for.

    printers: wizard.PRINTERS rows (id, name, slicer, tested); the
    tested ones are said to be tested, the rest untested so far."""
    def radio(pid, name, tested):
        checked = " checked" if pid == current else ""
        note = "" if tested else " — ещё не проверен"
        return (f'<label class="radio-row"><input type="radio" '
                f'name="printer" value="{esc(pid)}"{checked} required> '
                f"{esc(name)}{note}</label>")
    tested = "".join(radio(p, n, t) for p, n, _s, t in printers if t)
    others = "".join(radio(p, n, t) for p, n, _s, t in printers if not t)
    leave = ('<p><a href="/">Выйти из мастера и перейти на главную</a> — '
             "ранее настроенное не изменится.</p>" if configured else "")
    body = f"""
<h1>Добро пожаловать в AccessSlice — мастер настройки</h1>
<p>Этот мастер проводит вас через всё, что нужно AccessSlice, по шагу
на страницу: установка слайсера, подключение принтера там, где
AccessSlice обращается к нему напрямую, и сохранение первого проекта.
На каждой странице точно сказано, что делать, и есть кнопка следующего
шага. Это занимает около десяти минут, большую часть — установщик
слайсера.</p>
<form method="post" action="/welcome">
<fieldset>
  <legend><h2>Для какого принтера это?</h2></legend>
  <h3>Проверено с AccessSlice</h3>
  {tested}
  <h3>Ещё не проверено — ожидается, что работает так же</h3>
  {others}
</fieldset>
<p class="hint">Принтеров больше одного? Выберите один сейчас; этот
мастер можно запустить снова для следующего из раздела «Справка и обзор»
или из «Настроек».</p>
<button class="primary" id="wizard-start">Запустить мастер</button>
</form>
{leave}
"""
    return page("Мастер настройки", body, msg=msg)


def _wizard_button(number, action, label, cls="", button_id=""):
    ident = f' id="{esc(button_id)}"' if button_id else ""
    klass = f' class="{esc(cls)}"' if cls else ""
    return (f'<form method="post" action="/welcome/{number}" '
            f'class="inline-form"><input type="hidden" name="action" '
            f'value="{esc(action)}"><button{klass}{ident}>{esc(label)}'
            "</button></form>")


def render_wizard_step(printer_name, number, total, title, kind,
                       text_html="", values=None, configured=False,
                       msg=None):
    """One step of the setup wizard. kind is wizard.KINDS' value; the
    text is the step's own HTML from wizard.py; values carries what
    the step's form needs (paths, address, found projects, checks)."""
    v = values or {}
    if kind == "folders":
        exe_note = (f"AccessSlice нашёл {esc(v.get('slicer_name', ''))} по пути "
                    f"{esc(v.get('detected', ''))}. Если это верно, "
                    "оставьте поле как есть."
                    if v.get("detected") else
                    f"AccessSlice не нашёл {esc(v.get('slicer_name', ''))}"
                    " в стандартной папке установки. Введите полный путь "
                    "к его программе"
                    + (f", например {esc(v['example'])}"
                       if v.get("example") else "")
                    + " — или сначала установите его и вернитесь на эту "
                    "страницу.")
        action = f"""
<p>AccessSlice хранит ваши проекты печати в одной папке на этом
компьютере. Если её ещё нет, она будет создана; предложенное место
подходит почти всем.</p>
<form method="post" action="/welcome/{number}">
<input type="hidden" name="action" value="folders">
<div class="setting-row">
  <label for="projects_dir">Папка проектов</label>
  <input type="text" id="projects_dir" name="projects_dir"
         value="{esc(v.get('projects_dir', ''))}" size="60" required>
  {browse_button("projects_dir", "folder", "папка")}
</div>
<h2>Где установлен {esc(v.get('slicer_name', 'слайсер'))}?</h2>
<p id="exe-note">{exe_note}</p>
<div class="setting-row">
  <label for="slicer_exe">Путь к программе слайсера</label>
  <input type="text" id="slicer_exe" name="slicer_exe"
         value="{esc(v.get('slicer_exe', ''))}" size="60">
  {browse_button("slicer_exe", "exe", "программа")}
</div>
<button class="primary" id="wizard-next">Сохранить и перейти к следующему
шагу</button>
</form>"""
    elif kind == "network":
        key_html = ""
        if v.get("needs_key"):
            key_html = f"""
<div class="setting-row">
  <label for="wizard-key">{esc(v.get('key_label', 'Пароль'))}</label>
  <input type="text" id="wizard-key" name="key"
         value="{esc(v.get('key', ''))}" size="20"
         aria-describedby="wizard-key-help" autocomplete="off">
  <p class="hint" id="wizard-key-help">{esc(v.get('key_help', ''))}</p>
</div>"""
        found = v.get("found_note", "")
        action = f"""
<p>AccessSlice сам отправляет задания на этот принтер по вашей домашней
сети и читает ход печати вслух. Для этого нужен адрес принтера{' и его пароль PrusaLink' if v.get('needs_key') else ''}.
Принтер должен быть включён и находиться в той же сети, что и этот
компьютер.</p>
{f'<p>{esc(found)}</p>' if found else ''}
<form method="post" action="/welcome/{number}">
<input type="hidden" name="action" value="network">
<div class="setting-row">
  <label for="wizard-ip">Адрес принтера</label>
  <input type="text" id="wizard-ip" name="ip"
         value="{esc(v.get('ip', ''))}" size="30"
         aria-describedby="wizard-ip-help">
  <p class="hint" id="wizard-ip-help">Четыре числа через точки, как на
  экране принтера в сетевых настройках, или сетевое имя
  принтера.</p>
</div>
{key_html}
<button class="primary" id="wizard-test">Проверить соединение и
сохранить</button>
</form>
<p>Принтера сейчас нет под рукой? Пропустите этот шаг: AccessSlice спросит
адрес при первой отправке или в разделе «Управление принтером».</p>
{_wizard_button(number, 'skip', 'Пока пропустить этот шаг', button_id='wizard-skip')}"""
    elif kind == "project":
        found = v.get("projects") or []
        if found:
            items = "".join(
                f"<li>{esc(name)}"
                + (f" — для принтера {esc(printer)}" if printer else "")
                + "</li>" for name, printer in found)
            found_html = (f"<h2>Найдено в папке проектов</h2>"
                          f"<ul>{items}</ul><p>Этого AccessSlice "
                          "достаточно. Переходите к последнему шагу.</p>")
        else:
            found_html = ("<h2>Найдено в папке проектов</h2><p>Проекта "
                          "пока нет. Сохраните один из слайсера, как "
                          "описано выше, затем проверьте снова.</p>")
        action = f"""
{found_html}
<div class="actions">
{_wizard_button(number, 'launch', 'Открыть ' + v.get('slicer_name', 'слайсер') + ' сейчас', button_id='wizard-launch')}
{_wizard_button(number, 'check', 'Проверить папку проектов', button_id='wizard-check')}
{_wizard_button(number, 'next', 'Готово — следующий шаг', cls='primary', button_id='wizard-next')}
</div>"""
    elif kind == "finish":
        checks = "".join(f"<li>{esc(line)}</li>"
                         for line in v.get("checks", []))
        action = f"""
<h2>Что нашёл AccessSlice</h2>
<ul>{checks}</ul>
<p>Всё, чего ещё не хватает, можно доделать позже: «Настройки» меняют
папку и слайсер, «Управление принтером» задаёт адрес принтера,
а этот мастер запускается снова из раздела «Справка и обзор».</p>
{_wizard_button(number, 'finish', 'Завершить настройку', cls='primary', button_id='wizard-finish')}"""
    else:
        action = _wizard_button(number, "next", "Готово — следующий шаг",
                                cls="primary", button_id="wizard-next")
    back = ("/welcome" if number <= 1 else f"/welcome/{number - 1}")
    leave = (' <a href="/">Выйти из мастера и перейти на главную</a>'
             if configured else "")
    body = f"""
<h1>{esc(title)}</h1>
<p class="hint">Мастер настройки для {esc(printer_name)}: шаг {number}
из {total}.</p>
{text_html}
{action}
<p><a href="{back}">Назад к предыдущему шагу</a>{leave}</p>
"""
    return page(f"Мастер настройки, шаг {number} из {total}", body, msg=msg)


def coffee_dialog():
    """The monthly buy-me-a-coffee pop-up (coffee.py has the rules).

    Rendered open, so it is on the page even without script; app.js
    reopens it as a modal dialog, which screen readers announce and
    which holds the focus until it is answered. Escape counts as
    "Not now" (app.js posts that form), so a dismissed pop-up does
    not come back on the next visit to Home."""
    return f"""
<dialog open class="coffee" id="coffee-dialog"
        aria-labelledby="coffee-heading" aria-describedby="coffee-text">
<h2 id="coffee-heading">Купить мне кофе?</h2>
<p id="coffee-text">AccessSlice бесплатный и сделан одним человеком. Если
он помогает вам печатать, кофе на buymeacoffee.com/accessible3d
поддерживает разработку. Кнопка открывает страницу в веб-браузере.</p>
<div class="actions">
<form method="post" action="/coffee/open" class="inline-form"><button
class="primary" id="coffee-open" autofocus>Купить мне кофе</button></form>
<form method="post" action="/coffee/later" class="inline-form"
id="coffee-later-form"><button id="coffee-later">Не сейчас</button></form>
</div>
<p class="hint">AccessSlice спрашивает примерно раз в месяц, только
когда он открывается на главной странице.</p>
</dialog>
"""


def usage_dialog():
    """The one-time question about anonymous usage statistics
    (online.py has the rules). A modal like the coffee pop-up; Escape
    counts as "No, thank you" - nothing is sent unless the user says
    yes."""
    return """
<dialog open class="coffee" id="usage-dialog"
        aria-labelledby="usage-heading" aria-describedby="usage-text">
<h2 id="usage-heading">Поможете улучшить AccessSlice?</h2>
<p id="usage-text">Может ли AccessSlice раз в неделю отправлять
разработчику короткий анонимный отчёт? В нём считается, как используется
AccessSlice — сколько заданий печати, нарезок и отправок, модели
слайсера и принтера и сколько возникло проблем — чтобы работа шла туда,
где она нужнее всего. Имена файлов, папки, серийные номера принтеров и
любые сведения о вас не отправляются. Страница «Конфиденциальность» на
главной показывает, что именно отправляется, и ответ можно изменить в
любое время.</p>
<div class="actions">
<form method="post" action="/usage/answer" class="inline-form"><input
type="hidden" name="answer" value="yes"><button class="primary"
id="usage-yes" autofocus>Да, отправлять анонимные отчёты</button></form>
<form method="post" action="/usage/answer" class="inline-form"
id="usage-no-form"><input type="hidden" name="answer" value="no"><button
id="usage-no">Нет, спасибо</button></form>
</div>
</dialog>
"""


def _update_note_text(notes):
    """Translate known short release-note headings; keep unknown notes intact."""
    known = {
        "Tilt and plate types.": "Наклон и типы печатных столов.",
    }
    return known.get(str(notes).strip(), notes)


def _update_error_text(error):
    """Turn known English updater fallback messages into Russian."""
    known = {
        "the download stopped": "Загрузка остановлена",
        "the download stopped.": "Загрузка остановлена",
    }
    return known.get(str(error).strip().lower(), error)


def update_notice(found, in_app=None, download=None):
    """The Home page's "a newer version is out" section.
    found: (version, url, notes) from online.update_available;
    in_app: (version, sha256, notes) from updater.offer when the
    installer can be downloaded and installed from here; download:
    the snapshot of this run's download, if one was started."""
    version, _url, notes = found
    notes = _update_note_text(notes)
    notes_html = f"<p>{esc(notes)}</p>" if notes else ""
    browser = _button_form(
        '/update/open',
        f'Скачать AccessSlice {version} (откроется браузер)',
        cls='' if in_app else 'primary')
    if in_app and download and download["version"] == version:
        if download["status"] == "ready":
            action = (f'<p>Новая версия скачана и проверена.</p>'
                      f'<p><a class="button primary" href="/update">'
                      f'Установить AccessSlice {esc(version)}</a></p>')
        elif download["status"] == "downloading":
            action = (f'<p><a class="button primary" href="/update">'
                      f'Идёт скачивание — следить за ходом</a></p>')
        else:
            action = (f'<p>Последнее скачивание не удалось: '
                      f'{esc(download["error"])}.</p>'
                      + _button_form('/update/download',
                                     'Повторить скачивание',
                                     cls='primary') + browser)
    elif in_app:
        action = (_button_form('/update/download',
                               f'Скачать и установить AccessSlice '
                               f'{version}', cls='primary')
                  + '<p class="hint">AccessSlice скачивает установщик, '
                  'проверяет его и спрашивает перед установкой. Или откройте '
                  'веб-страницу:</p>' + browser)
    else:
        action = browser
    return f"""
<section class="update-notice" aria-labelledby="update-heading">
<h2 id="update-heading">Доступна версия AccessSlice {esc(version)}</h2>
<p>У вас версия {esc(VERSION)}. При установке новой версии
настройки сохраняются.</p>
{notes_html}
{action}
</section>
"""


def render_update(offer, download, unsaved=False, msg=None):
    """The update page: the download's progress, then the question
    "Install now?" (asked for by Edis 2026-12-05), or why it failed.
    offer: (version, sha256, notes) or None; download: the snapshot of
    this run's download or None; unsaved: an open project has staged
    changes that installing would lose."""
    if offer is None:
        body = """
<h1>Нет обновления для установки</h1>
<p>Сейчас у AccessSlice нет более новой версии, чтобы установить её
отсюда. Главная страница сообщит о ней, когда ежедневная проверка
обновлений её найдёт.</p>
<p><a class="button" href="/">На главную</a></p>"""
        return page("Обновление", body, msg=msg)
    version = offer[0]
    snap = download if download and download["version"] == version else None
    if snap is None:
        body = f"""
<h1>Обновление до AccessSlice {esc(version)}</h1>
<p>Скачивание ещё не началось.</p>
{_button_form('/update/download', f'Скачать AccessSlice {version}', cls='primary')}
<p><a class="button" href="/">На главную</a></p>"""
        return page("Обновление", body, msg=msg)
    if snap["status"] == "downloading":
        body = f"""
<h1>Скачивание AccessSlice {esc(version)}</h1>
<p>Установщик берётся из официального выпуска AccessSlice на GitHub.
Когда скачивание завершится, AccessSlice проверит файл и спросит,
устанавливать ли его сейчас. Пока можно продолжать работу и вернуться
на эту страницу с главной.</p>
<p id="update-line" aria-live="polite">{esc(updater.progress_words(snap))}</p>
<p><a class="button" href="/update">Проверить ход</a>
<a class="button" href="/">На главную</a></p>"""
        return page("Скачивание обновления", body, msg=msg)
    if snap["status"] == "failed":
        body = f"""
<h1>Не удалось скачать обновление</h1>
<p>{esc(_update_error_text(snap['error'])[:1].upper() + _update_error_text(snap['error'])[1:])}.</p>
<p>Ничего не установлено, AccessSlice не изменился.</p>
{_button_form('/update/download', 'Повторить скачивание', cls='primary')}
{_button_form('/update/open', f'Открыть страницу загрузки в браузере')}
<p><a class="button" href="/">На главную</a></p>"""
        return page("Обновление не удалось", body, msg=msg)
    unsaved_html = ("<p><strong>У открытого проекта есть изменения, "
                    "ещё не сохранено. Сначала сохраните их "
                    "(«Сохранить все изменения»), иначе они пропадут, "
                    "когда AccessSlice закроется.</strong></p>"
                    if unsaved else "")
    body = f"""
<h1 tabindex="-1" autofocus>AccessSlice {esc(version)} скачан —
установить сейчас?</h1>
<p>Скачанное проверено: отпечаток совпадает с опубликованным
для версии {esc(version)}.</p>
<p>Установка закрывает AccessSlice. Установщик показывает небольшое окно
хода и ни о чём не спрашивает; когда всё готово, AccessSlice запускается
снова сам, с вашими настройками и проектами как есть. Это занимает
около минуты.</p>
{unsaved_html}
<div class="actions">
{_button_form('/update/install', 'Да, установить сейчас', cls='primary')}
<a class="button" href="/">Не сейчас</a>
</div>
<p class="hint">«Не сейчас» оставляет скачанное: главная страница
предлагает установку, пока вы её не выберете.</p>"""
    return page("Установить обновление?", body, msg=msg)


def render_installing(version):
    """The last page before AccessSlice closes for the installer."""
    body = f"""
<h1>Установка AccessSlice {esc(version)}</h1>
<p>AccessSlice сейчас закроется, чтобы установщик мог его заменить.
Установщик показывает ход в небольшом окне. Когда всё готово,
AccessSlice запускается снова сам.</p>
<p>Если AccessSlice не вернулся через две минуты, запустите его из
меню «Пуск».</p>"""
    return page("Установка обновления", body)


def render_home(config, recents, msg=None, slicer_name="ваш слайсер",
                coffee=False, printer=False, control=False,
                usage_question=False, update=None, in_app=None,
                download=None):
    """Screen 2 - home. recents: list of (path, display_line);
    coffee: show the monthly buy-me-a-coffee pop-up; printer: the active
    slicer's printer can be asked directly (the Printer status page
    is offered, so a running print can be followed after a restart);
    usage_question: ask the one-time usage-statistics question (never
    together with the coffee pop-up); update: (version, url, notes)
    of a newer AccessSlice to announce, or None; in_app and download:
    see update_notice."""
    printer_html = (
        '<li><a href="/printer"><strong>Состояние принтера</strong> Что '
        "принтер делает сейчас — ход и оставшееся время текущей "
        "печати; читается снова каждые полминуты.</a></li>") if printer else ""
    if control:
        printer_html += (
            '<li><a href="/printer/control"><strong>Управление принтером'
            "</strong> Преднагрев, загрузка и выгрузка филамента, "
            "перемещение и возврат в начало координат, калибровка, "
            "пауза или остановка печати и файлы на его USB-накопителе "
            "— отсюда, без сенсорного экрана.</a></li>")
    recent_html = ""
    if recents:
        items = "".join(
            "<li>"
            + _button_form("/open", display, hidden={"path": path})
            + "</li>"
            for path, display in recents
        )
        recent_html = f"""
<h2>Недавние проекты</h2>
<ul class="plain-list">{items}</ul>"""

    body = f"""
<div class="hero">
<h1>AccessSlice</h1>
<p>Ваш доступный слайсер. Задания печати создаются, правятся и
нарезаются прямо здесь; собственное окно слайсера нужно только для
последней отправки на принтер.</p>
<p>Активный слайсер: <strong>{esc(slicer_name)}</strong> — можно
сменить в любое время в разделе <a href="/setup">Настройки</a>.</p>
<h2>Начало</h2>
<div class="actions">
<a class="button primary" href="/start">Начать новое задание печати</a>
<a class="button" href="/files">Открыть файл проекта</a>
</div>
</div>
{update_notice(update, in_app, download) if update else ""}
{coffee_dialog() if coffee else ""}
{usage_dialog() if usage_question and not coffee else ""}
{recent_html}
<h2>Ещё</h2>
<ul class="link-cards">
{printer_html}<li><a href="/tour"><strong>Справка и обзор</strong> Как устроен AccessSlice
и как по нему перемещаться — можно прочитать в любое время.</a></li>
<li><a href="/setup"><strong>Настройки</strong> В любое время смените
слайсер, папку проектов или путь к слайсеру.</a></li>
<li><a href="/welcome"><strong>Мастер настройки</strong> Шаг за шагом
для принтера: слайсер, подключение принтера и первый
проект.</a></li>
<li><a href="/diagnostics"><strong>Диагностика</strong> Что
делал AccessSlice, если что-то идёт не так.</a></li>
<li><a href="/limits"><strong>Что AccessSlice не может редактировать</strong>
Честные ограничения и обходные пути.</a></li>
<li><a href="/privacy"><strong>Конфиденциальность и обновления</strong> Что
AccessSlice отправляет через интернет — проверка обновлений и
анонимные отчёты об использовании — и переключатели для обоих.</a></li>
{_button_form('/coffee/open', 'Поддержать AccessSlice — купить мне кофе (откроется браузер)') if not coffee else ''}
</ul>
"""
    return page("Главная", body, msg=msg)


def render_privacy(update_on, usage_on, usage_asked, payload, state,
                   events, msg=None):
    """The Privacy page: everything AccessSlice sends, and the two
    switches. payload: the exact next usage report (shown when usage
    statistics are on); state: online.json's contents; events: the
    counted events with their plain descriptions."""
    checked = (state.get("last_update_check") or "")[:16].replace("T", " ")
    latest = (state.get("latest") or {}).get("version")
    if update_on:
        update_status = (
            "<p>Проверка обновлений <strong>включена</strong>. Раз в день "
            "AccessSlice спрашивает у accessible3d.io самую новую версию, "
            "отправляя только свой номер версии (" + esc(VERSION)
            + "). Более новая версия объявляется на главной странице; "
            "ничего не скачивается и не устанавливается без вас.</p>"
            + (f"<p>Последняя проверка: {esc(checked)}"
               + (f". Самая новая версия: {esc(latest)}." if latest else ".")
               + "</p>" if checked else
               "<p>Ещё не проверялось.</p>")
            + _button_form("/privacy/update-check", "Выключить проверку "
                           "обновлений", hidden={"on": "no"}))
    else:
        update_status = (
            "<p>Проверка обновлений <strong>выключена</strong>. AccessSlice "
            "не ищет новые версии; время от времени проверяйте "
            "accessible3d.io/software/accessslice сами.</p>"
            + _button_form("/privacy/update-check", "Включить проверку "
                           "обновлений", hidden={"on": "yes"}))

    event_items = "".join(f"<li>{esc(text)}</li>"
                          for text in events.values())
    if usage_on:
        since = (state.get("period_start") or "")[:10]
        sent = (state.get("last_report_sent") or "")[:10]
        usage_status = (
            "<p>Анонимные отчёты об использовании <strong>включены</strong>. "
            "Спасибо! Счёт идёт с " + esc(since) + "; отчёт отправляется "
            "примерно раз в неделю"
            + (f", последний — {esc(sent)}" if sent else "") + ".</p>"
            "<h3>Что именно содержит следующий отчёт</h3>"
            '<pre class="diagnostics-log">'
            + esc(json.dumps(payload, indent=2)) + "</pre>"
            + _button_form("/privacy/usage", "Выключить отчёты об использовании и "
                           "удалить подсчитанное", hidden={"on": "no"}))
    else:
        usage_status = (
            "<p>Анонимные отчёты об использовании <strong>выключены</strong>"
            + ("" if usage_asked else " — вас ещё не спрашивали")
            + ". Ничего о том, как вы пользуетесь AccessSlice, не считается "
            "и не отправляется.</p>"
            + _button_form("/privacy/usage", "Включить анонимные отчёты "
                           "об использовании", hidden={"on": "yes"}))

    body = f"""
<h1>Конфиденциальность и обновления</h1>
<p>AccessSlice работает на вашем компьютере. Кроме общения с вашим
принтером и открытия веб-страниц, которые вы сами просите, по интернету
отправляются только две вещи с этой страницы — и только на accessible3d.io,
домашний сайт AccessSlice.</p>
<h2 id="tab-heading" tabindex="-1">Проверка обновлений</h2>
{update_status}
<h2>Анонимные отчёты об использовании</h2>
<p>Когда они включены, отчёт уходит примерно раз в неделю со
случайным номером установки (он не связан с вами и меняется, если
выключить отчёты и включить снова), версиями AccessSlice и Windows,
активным слайсером, использованными моделями принтеров (профиль
принтера, который вы назвали сами, передаётся только как «пользовательский профиль») и
такими счётчиками:</p>
<ul>{event_items}</ul>
{usage_status}
<h2>Никогда не отправляется</h2>
<p>Имена файлов, папки, модели, проекты, серийные номера принтеров,
адреса и пароли принтеров, всё, что вы вводите, а также ваше имя или
адрес электронной почты. Сайт не сохраняет интернет-адрес, с которого
приходят отчёты.</p>
<p><a href="/">Главная</a></p>
"""
    return page("Конфиденциальность и обновления", body, msg=msg)


# ---------------------------------------------------------------- tour

TOUR_TABS = {
    "quality": ("Высота слоя, стенки, верхние и нижние слои, швы, качество "
                "поверхности — настройки, от которых зависят вид печати и "
                "время."),
    "strength": ("Шаблон и плотность заполнения, количество стенок — то, "
                 "что делает деталь прочной или лёгкой."),
    "support": ("Включены ли поддержки, их тип (обычные или древовидные), "
                "угол свеса, при котором они появляются, и насколько легко "
                "они отделяются."),
    "speed": ("Скорости печати и ускорения по видам линий. Медленнее обычно "
              "красивее; значения по умолчанию безопасны."),
    "adhesion": ("Кайма, юбка и подложка — как первый слой держится на "
                 "столе."),
    "others": ("Порядок печати, спиральная ваза, таймлапс, нечёткая оболочка "
               "и другие редкие настройки."),
    "filaments": ("Каким филаментом печатается каждый объект (номера как в "
                  "списке филаментов проекта), температуры, поток, "
                  "прочистка и башня очистки."),
    "presets": ("Принтер, профиль печати и пресет каждого филамента из "
                "библиотеки вашего слайсера — те же варианты, что в верхней "
                "панели слайсера."),
    "placement": ("Где каждый объект стоит на столе, в миллиметрах и "
                  "словами: поворот, масштаб, расстановка, автоориентация, "
                  "выбор стороны вниз (самая большая плоская сторона, "
                  "вверх дном и другие) и перенос на стол — в том числе на "
                  "новый — и кнопка, которая убирает пустые столы. Копии "
                  "объекта, удаление объекта и добавление другого файла "
                  "модели тоже здесь; то, что не помещается на стол, "
                  "может перейти на новые столы. Трёхмерный вид повторяет "
                  "это для зрячих помощников; ничего не существует только "
                  "на картинке."),
    "layers": ("Пауза после заданной высоты, чтобы вложить магнит, гайку, "
               "монету или бирку, или смена филамента начиная с высоты — "
               "с номером слоя, на который это попадает, и тем, что "
               "печатается сразу до и после, словами, а также поиск высот, "
               "где у скрытой полости появляется крыша."),
    "all": ("Все настройки проекта, поиск обычными словами или собственным "
            "именем ключа слайсера — ничего не остаётся недоступным."),
    "backups": ("Все прежние версии, которые сохранил AccessSlice; любую "
                "можно вернуть одной кнопкой. Восстановление само можно "
                "отменить."),
}


def render_tour(slicer_name="ваш слайсер", first=False, msg=None):
    """The guided tour: what AccessSlice is, how a job flows, how to
    move around it with a screen reader, what every page and tab is
    for, and where to look when something is off. Shown once after
    setup (skippable) and reachable any time from Help and tour."""
    if first:
        top = ("<p>Этот обзор занимает несколько минут. Его можно пропустить "
               "сейчас и вернуться в любой момент по ссылке "
               "<strong>Справка и обзор</strong> в верхней навигации.</p>"
               + _button_form("/tour/done", "Пропустить обзор"))
        bottom = _button_form("/tour/done", "Начать работу с AccessSlice",
                              cls="primary")
    else:
        top = ""
        bottom = '<p><a href="/">Главная</a></p>'
    tabs = "".join(
        f'<h3 id="tab-{tab_id}">{esc(name)}</h3><p>{esc(TOUR_TABS[tab_id])}'
        f' <a href="/project/{tab_id}#tab-heading">Открыть вкладку '
        f'{esc(name)}</a> (когда проект открыт).</p>'
        for tab_id, name in EDITOR_TABS)
    body = f"""
<h1>Добро пожаловать в AccessSlice</h1>
{top}
<h2 id="tour-what">Что такое AccessSlice</h2>
<p>AccessSlice готовит трёхмерную печать без экранов слайсера, которые
работают только мышью. Проект слайсера — это файл с обычным текстом,
поэтому каждую настройку в нём — высоту слоя, стенки, заполнение,
поддержки, филаменты, положение каждого объекта — можно прочитать и
изменить как текст. AccessSlice показывает всё это обычными страницами,
которые читает программа чтения экрана, нарезает проект собственным
движком {esc(slicer_name)} и отправляет результат на ваш принтер.
{esc(slicer_name)} должен быть установлен: AccessSlice не заменяет его
движок, только его экраны.</p>

<h2 id="tour-flow">Как проходит задание печати</h2>
<ol>
<li><strong>Начать новое задание печати</strong> с главной страницы:
выберите принтер и укажите путь к файлу модели (STL, 3MF или похожий).
AccessSlice сам собирает проект. Или <strong>откройте файл проекта</strong>,
который сохранили раньше.</li>
<li><strong>Правка</strong> на вкладках — качество, прочность, поддержки,
адгезия, филаменты, расположение и всё остальное. Изменения сначала
подготавливаются и сохраняются вместе, с резервной копией исходного
файла.</li>
<li><strong>Нарезать сейчас</strong> на странице «Нарезка и отправка».
Сначала словами звучат предупреждения, которые стоит услышать; затем
идёт нарезка, и отчёт сообщает время печати, расход филамента и всё, на
что пожаловался движок. Послойный предпросмотр — по одной ссылке.</li>
<li><strong>Отправка</strong>: прямо на принтер по вашей сети, если
принтер это умеет, или на USB-накопитель одной кнопкой, или передайте
проект в {esc(slicer_name)} и нажмите его собственное сочетание
отправки — AccessSlice в этот момент скажет, какие клавиши.</li>
<li><strong>Печать</strong>. Если принтер доступен по сети, страница
принтера зачитывает ход каждые полминуты и объявляет окончание.</li>
</ol>

<h2 id="tour-navigation">Как двигаться с программой чтения экрана</h2>
<ul>
<li><strong>Ориентиры.</strong> На каждой странице есть шапка (имя
программы и верхняя навигация, ориентир с именем «AccessSlice») и
основная область. На страницах редактора есть вторая навигация
«Разделы проекта» — вкладки. Клавиша ориентиров переключает между
ними.</li>
<li><strong>Заголовки.</strong> У каждой страницы один заголовок первого
уровня; разделы ниже — второго, группы настроек — третьего. Клавиша
заголовков — самый быстрый путь по длинной вкладке.</li>
<li><strong>Вкладки.</strong> Ссылки вкладок переносят сразу на заголовок
содержимого следующей вкладки, минуя сводку и список вкладок.</li>
<li><strong>Кнопки и результат.</strong> После любой кнопки результат
произносится и показывается в строке состояния вверху, а фокус остаётся
на нажатом элементе — или переходит на строку состояния, если элемента
уже нет. Вы не оказываетесь в начале страницы.</li>
<li><strong>Поля.</strong> У каждого поля есть подпись, единица измерения,
где она нужна, и пояснение, которое читается вместе с полем. Значения
остаются ровно такими, как их хранит слайсер («0.2», «15%»): ничего не
переформатируется без вас.</li>
<li><strong>Вопросы.</strong> Там, где слайсер спросил бы вас в диалоге
(выбор при заполнении 100%, миллиметры или проценты), AccessSlice задаёт
тот же вопрос страницей с ответами «Да» и «Нет».</li>
<li><strong>Картинки.</strong> Трёхмерный вид и предпросмотр нарезки —
зеркала для зрячих помощников. Каждый факт из них есть и словами на той
же странице, и ничто внутри картинки не может забрать фокус.</li>
<li><strong>Масштаб и темы.</strong> Страницы перестраиваются до масштаба
400% без горизонтальной прокрутки и следуют вашей светлой или тёмной
теме.</li>
</ul>

<h2 id="tour-pages">Страницы</h2>
<ul>
<li><strong>Главная</strong> — две кнопки начала работы, недавние проекты
и ссылки ниже.</li>
<li><strong>Начать новое задание печати</strong> — выбор принтера и файл
модели, затем сразу редактор.</li>
<li><strong>Открыть файл проекта</strong> — папка проектов, за которой
следит AccessSlice, сначала новые, плюс любой путь, который вы введёте.</li>
<li><strong>Настройки</strong> — какой слайсер, какая папка проектов, где
лежит программа слайсера. Здесь ничего не закреплено навсегда.</li>
<li><strong>Мастер настройки</strong> — по шагам для принтера: слайсер,
связь с принтером, первый проект. Запустите его снова для каждого нового
принтера.</li>
<li><strong>Нарезка и отправка</strong> — из нижней панели редактора:
предупреждения, «Нарезать сейчас», отчёт, кнопки отправки.</li>
<li><strong>Принтер</strong> — ход идущей печати, если принтер доступен
по сети.</li>
<li><strong>Диагностика</strong> — журнал с датами: что сделал
AccessSlice, и технические подробности любой ошибки, готовые для вставки
в сообщение об ошибке.</li>
<li><strong>Что AccessSlice не может править</strong> — честные пределы
(нарисованные поддержки и швы, собственные предпросмотры слайсера) и
обходной путь для каждого.</li>
</ul>

<h2 id="tour-tabs">Вкладки редактора</h2>
<p>На каждой вкладке сначала настройки, которые важнее всего для её темы,
простым языком, затем раздел «Всё остальное» с остальными настройками
этой темы, так что ничего не спрятано. У заголовка каждой вкладки есть
ссылка назад к этому разделу.</p>
{tabs}
<h3 id="tab-review">Проверить изменения</h3>
<p>Все подготовленные изменения одним списком, каждое со старым и новым
значением. Их можно отменить по одному или все сразу, затем сохранить.
Сохранение делает резервную копию исходного файла, записывает новый и
проверяет его структуру, прежде чем сообщить об успехе. Если проверка
не проходит, исходный файл возвращается без изменений.</p>

<h2 id="tour-safety">Что бережёт ваши файлы</h2>
<ul>
<li>Каждое сохранение оставляет резервную копию; последние десять — на
вкладке «Резервные копии».</li>
<li>Каждый сохранённый файл проверяется, прежде чем AccessSlice сообщит
об успехе; неудачная проверка восстанавливает оригинал байт в байт.</li>
<li>Если файл изменился на диске за спиной AccessSlice (его сохранил
слайсер), сохранение останавливается и появляется кнопка перезагрузки.</li>
<li>Ничего не уходит с вашего компьютера. AccessSlice говорит только сам
с собой и, когда вы нажимаете отправку, с вашим принтером.</li>
</ul>

<h2 id="tour-trouble">Если что-то кажется не так</h2>
<p>Откройте <strong>Диагностику</strong> в верхней навигации. Там по
порядку, что сделал AccessSlice, и подробности любой неожиданной
ошибки — ошибка никогда не меняет ваш файл. Сообщая о проблеме, напишите,
что вы нажали, что услышали, чего ожидали, и вставьте конец этого
журнала.</p>

<h2 id="tour-again">Прочитать ещё раз</h2>
<p><strong>Справка и обзор</strong> в верхней навигации открывает эту
страницу снова в любой момент, из любого места AccessSlice. Мастер
настройки тоже запускается отсюда:
<a href="/welcome">Запустить мастер настройки</a>.</p>
{bottom}
"""
    return page("Справка и обзор", body, msg=msg)


def render_start(slicer_name, known, current_printer, matches=None,
                 search="", msg=None, texts=None,
                 model_file_available=True):
    """Screen 3a - printer choice + explainer before launching the slicer.

    known: the user's own printers (learned from use, a short list);
    current_printer: the one the slicer would open with today, always
    preselected so doing nothing keeps everything as it is. matches:
    results for the search field, for the rare day a new printer model
    is needed - the full library list was overwhelming as radios or a
    select (Edis, 2026-08-26).
    """
    def radio(name, note=""):
        checked = " checked" if name == current_printer else ""
        return (f'<label class="radio-row"><input type="radio" '
                f'name="printer" value="{esc(name)}"{checked}> '
                f"{esc(name)}{esc(note)}</label>")

    choices = list(known)
    if current_printer and current_printer not in choices:
        choices.insert(0, current_printer)
    radios = "".join(
        radio(name, " (текущий)" if name == current_printer else "")
        for name in choices)

    if matches is None:
        results = ""
    elif matches:
        results = ("<h3>Результаты поиска</h3>"
                   + "".join(radio(name) for name in matches))
    else:
        results = (f"<h3>Результаты поиска</h3><p>Ни один принтер не "
                   f"подошёл под запрос {esc(search)}.</p>")

    if choices or matches is not None:
        printer_field = f"""
<fieldset>
  <legend>Для какого принтера это задание?</legend>
  {radios}
  {results}
</fieldset>
<p class="help">AccessSlice настраивает {esc(slicer_name)} на этот
принтер перед открытием: сам принтер, профиль печати и пресеты
филамента (версии для этого принтера), а также выбранный принтер на
странице устройства, чтобы сохранённый проект сразу был правильным.
Оставьте текущий — и ничего не изменится. Принтер, выбранный из
поиска, попадёт в этот короткий список на следующий раз.</p>
"""
    else:
        # An empty short list must say so, never just vanish (Edis,
        # 2026-09-01, first Creality start page).
        printer_field = f"""
<fieldset>
  <legend>Для какого принтера это задание?</legend>
  <p>В коротком списке {esc(slicer_name)} пока нет принтеров.
  Найдите нужный в полном списке ниже на этой странице и выберите его —
  он попадёт в этот список на следующий раз. Если открыть проект,
  сохранённый для принтера, этот принтер добавится сам.</p>
</fieldset>
"""

    search_form = f"""
<form method="get" action="/start">
  <p><label for="printer-search">Нужен принтер, которого нет в списке?
  Поиск по полному списку принтеров слайсера</label><br>
  <input type="text" id="printer-search" name="printer_search"
         value="{esc(search)}">
  <button>Искать принтеры</button></p>
</form>"""
    if model_file_available:
        model_file_html = f"""
<h2>Начать с файла модели</h2>
<p>Дайте AccessSlice модель (файл STL, STEP или OBJ), и программа сама
создаст проект — без окна слайсера и без ручного импорта. Новый проект
откроется здесь же, на настройках вашего последнего сохранённого
проекта для этого принтера.</p>
<div class="setting-row">
  <label for="model-path">Полный путь к файлу модели</label>
  <input type="text" id="model-path" name="model_path" size="70">
  {browse_button("model-path", "model", "файл модели")}
</div>
<button class="primary" formaction="/new-job" id="btn-new-job">Создать
проект и открыть его</button>
<h2>Или создать проект в {esc(slicer_name)}</h2>
<p>Первое задание для совсем нового принтера начинается так (AccessSlice
нужен один сохранённый проект как основа). Так же поступают форматы
моделей, которые движок не умеет импортировать. Что происходит:</p>"""
    else:
        model_file_html = f"""
<h2>Создать проект в {esc(slicer_name)}</h2>
<p>Начать сразу с файла модели для {esc(slicer_name)} нельзя: его движок
аварийно завершается, если ему дать сырой файл модели (ошибка самого
слайсера). Один раз импортируйте модель в его окне и сохраните проект;
всё дальнейшее, включая нарезку, происходит здесь. Что происходит:</p>"""
    body = f"""
<h1>Начать новое задание печати</h1>
<form method="post" action="/start">
{printer_field}
{model_file_html}
<ol>
  <li>Запускается {esc(slicer_name)}. Окно может появиться не сразу —
      это зависит от компьютера. Время от времени нажимайте
      <kbd>Alt+Tab</kbd>, пока оно не появится. AccessSlice всё это время
      следит, спешить не нужно.</li>
  <li>В слайсере нажмите <kbd>{esc(_shortcut(texts, 'import'))}</kbd>
      и выберите файл модели (STL, STEP, OBJ и другие). Это обычный
      диалог Windows, он работает с программой чтения экрана.</li>
  <li>Нажмите <kbd>{esc(_shortcut(texts, 'save_project_as'))}</kbd>
      («Сохранить проект как») и сохраните проект в
      папку проектов AccessSlice. Это тоже обычный диалог.</li>
  <li>Как только файл сохранён, AccessSlice замечает его и спрашивает,
      открывать ли его — без вашего согласия ничего не открывается.
      Дальше всё происходит здесь. После этого {esc(slicer_name)} можно
      просто закрыть: AccessSlice откроет его снова в момент нарезки,
      уже с этим проектом.</li>
</ol>
<p><strong>Пока не нарезайте.</strong> Сначала настройки выбираются в
AccessSlice; нарезка — в конце.</p>
<button id="btn-open-slicer-start">Хорошо, открыть слайсер</button>
</form>
{search_form}
<p><a class="button" href="/">Отмена</a></p>
"""
    return page("Начать новое задание печати", body, msg=msg)


def render_waiting(projects_dir, msg=None, texts=None):
    """Screen 3b - watching the projects folder. The one JS-driven page."""
    body = f"""
<h1>Ожидание сохранённого проекта</h1>
<p>Слайсер запускается — это может занять время в зависимости от вашего
компьютера. Переключайтесь клавишами <kbd>Alt+Tab</kbd>, пока не появится
его окно; спешить не нужно, AccessSlice продолжает следить. Затем в слайсере:</p>
<ol>
  <li>Нажмите <kbd>{esc(_shortcut(texts, 'import'))}</kbd> и выберите
      модель.</li>
  <li>Нажмите <kbd>{esc(_shortcut(texts, 'save_project_as'))}</kbd>
      («Сохранить проект как») и сохраните
      проект в:
      <strong>{esc(projects_dir)}</strong></li>
</ol>
<p>После сохранения слайсер можно закрыть — AccessSlice
откроет его снова при нарезке, уже с этим проектом.</p>
<p id="watch-line" aria-live="polite">Идёт наблюдение за папкой проектов.
Ещё ничего не сохранено.</p>
<p><a class="button primary" id="open-found-link" href="/open-found"
      hidden>Открыть найденный проект</a></p>
<p><a class="button" href="/files">Открыть другой файл проекта</a></p>
<p><a class="button" href="/">Отменить и перейти на главную</a></p>
"""
    return page("Ожидание сохранённого проекта", body, msg=msg)


def render_files(projects_dir, files, msg=None):
    """Open-a-project page: list of 3MFs in the folder + a path field."""
    if files:
        items = "".join(
            "<li>"
            + _button_form("/open", display, hidden={"path": path})
            + "</li>"
            for path, display in files
        )
        listing = f'<ul class="plain-list">{items}</ul>'
    else:
        listing = "<p>В папке проектов файлов пока нет.</p>"

    body = f"""
<h1>Открыть проект</h1>
<h2>Проекты в {esc(str(projects_dir))}</h2>
{listing}
<h2>Открыть из другого места</h2>
<form method="post" action="/open">
  <label for="path">Полный путь к файлу проекта 3MF</label>
  <input type="text" id="path" name="path" size="70" required>
  {browse_button("path", "project", "файл проекта")}
  <button>Открыть этот файл</button>
</form>
<p><a href="/">На главную</a></p>
"""
    return page("Открыть проект", body, msg=msg)


# ------------------------------------------------------------ the editor


def render_diagnostics(entries_text, log_path, msg=None):
    """The diagnostics page - the app's recent activity in plain text.

    One dated line per event, oldest first, so reading top to bottom
    tells the story. Unexpected errors appear here with their technical
    details, ready to paste into a bug report.
    """
    if entries_text.strip():
        log_html = (f'<pre class="diagnostics-log">{esc(entries_text)}'
                    "</pre>")
    else:
        log_html = ("<p>Журнал пуст — пока не произошло ничего заметного.</p>")
    if step_mesh.load_kernel() is not None:
        step_line = ("Файлы STEP: AccessSlice умеет их читать (превращает "
                     "их в сетку, прежде чем движок слайсера "
                     "соберёт проект).")
    else:
        step_line = ("Файлы STEP: часть, которая их читает, отсутствует "
                     "в этой установке — переустановите AccessSlice.")
    body = f"""
<h1>Диагностика</h1>
<p>Датированная запись того, что сделал AccessSlice: открытые проекты,
сохранения, переключения принтеров и любые проблемы — включая технические
подробности неожиданных ошибок, готовые для вставки в отчёт об ошибке.
Самые новые записи внизу.</p>
<p>Путь к журналу: {esc(log_path)}</p>
<p>Версия AccessSlice: {esc(VERSION)}.</p>
<p>{esc(step_line)}</p>
<h2 id="tab-heading" tabindex="-1">Последние записи</h2>
{log_html}
{_button_form('/diagnostics/clear', 'Очистить журнал',
              confirm_note='Очистка удаляет все записи; делайте это после '
                           'того, как о проблеме сообщили и её исправили.')}
<p><a href="/">Главная</a></p>
"""
    return page("Диагностика", body, msg=msg)


def _tab_nav(active):
    links = []
    for tab_id, name in EDITOR_TABS:
        current = ' aria-current="page"' if tab_id == active else ""
        # The #tab-heading fragment drops focus straight onto the
        # content heading of the next page - no arrowing through the
        # summary and tab list after every tab switch.
        links.append(f'<li><a href="/project/{tab_id}#tab-heading"'
                     f'{current}>{esc(name)}</a></li>')
    return ('<nav aria-label="Разделы проекта"><ul class="tabs">'
            + "".join(links) + "</ul></nav>")


def _bottom_bar(session, return_to="/project/review"):
    """The always-present action bar.

    return_to: where the save action should land afterwards - the page
    the user is currently on, so saving never teleports them elsewhere.
    Stable ids on every control let app.js put focus back on the same
    control after the page reloads.
    """
    n = len(session.pending)
    if not n:
        pending_text = "Проверить изменения (ожидающих нет)"
    elif n % 10 == 1 and n % 100 != 11:
        pending_text = f"Проверить изменения ({n} изменение ожидает)"
    elif n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14):
        pending_text = f"Проверить изменения ({n} изменения ожидают)"
    else:
        pending_text = f"Проверить изменения ({n} изменений ожидают)"
    save_note = "" if n else " disabled"
    return f"""
<div class="bottom-bar">
  <a class="button" id="nav-review" href="/project/review">
    {esc(pending_text)}</a>
  <form method="post" action="/project/save" class="inline-form">
    <input type="hidden" name="return_to" value="{esc(return_to)}">
    <button class="primary" id="btn-save-all"{save_note}>Сохранить все изменения</button>
  </form>
  <a class="button" id="nav-send" href="/project/send">Нарезка и отправка</a>
  {_button_form('/project/close', 'Закрыть проект')}
</div>"""


def _stale_html(session, active_tab):
    """The changed-on-disk warning, on every editor page while it holds.

    Shown when something else (usually Bambu Studio) rewrote the 3MF
    after AccessSlice read it. Saving and restoring refuse on their own
    while stale; this banner explains why and offers the way forward.
    The reload lands back on the same tab.
    """
    if not session.is_stale():
        return ""
    n = len(session.pending)
    if n % 10 == 1 and n % 100 != 11:
        change_words = f"{n} подготовленное изменение: оно описывает"
    elif n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14):
        change_words = f"{n} подготовленных изменения: они описывают"
    else:
        change_words = f"{n} подготовленных изменений: они описывают"
    dropped = (f" Перезагрузка отбрасывает {change_words} "
               "более старую версию." if n else "")
    outside = getattr(session, "slicer_name", "слайсер")
    return (
        '<div class="unsaved-note"><p>Предупреждение: файл проекта был '
        f"изменён вне AccessSlice — вероятно, сохранён из "
        f"{esc(outside)}. Показанные здесь значения относятся к более "
        "старой версии, и сохранение приостановлено, чтобы случайно не "
        f"перезаписать более новый файл.{esc(dropped)}</p>"
        + _button_form("/project/reload", "Перезагрузить файл с диска",
                       hidden={"return_to": f"/project/{active_tab}"})
        + "</div>")


def _structure_html(session):
    """The load-time project notes, visible on every editor page.

    These are the sanity-check findings from opening the file (extra
    plates, unreadable objects, missing metadata) - static per load,
    unlike advice(), which tracks the staged values.
    """
    return "".join(f'<p class="unsaved-note">{esc(n)}</p>'
                   for n in getattr(session, "structure_notes", []))


def _advice_html(session, active_tab):
    """Slicer-rule warnings shown on every editor page while they hold.

    The 100%-infill conflict links to the same yes/no question Studio
    would pop, so an already-saved bad combination (found in a fresh
    project, say) can be resolved the Studio way at any time.
    """
    notes = "".join(f'<p class="unsaved-note">{esc(w)}</p>'
                    for w in session.advice())
    if session.infill_conflict():
        notes += (f'<p><a class="button" href="/project/infill-question'
                  f'?return_to=/project/{esc(active_tab)}">Ответить на '
                  "вопрос слайсера об этом</a></p>")
    return notes


def _editor_page(session, active_tab, inner, msg=None, wide=False,
                 scripts=()):
    summary = "".join(f"<li>{esc(line)}</li>" for line in session.summary())
    unsaved = ""
    if session.pending:
        n = len(session.pending)
        if n % 10 == 1 and n % 100 != 11:
            change_words = "изменение подготовлено"
        elif n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14):
            change_words = "изменения подготовлены"
        else:
            change_words = "изменений подготовлено"
        unsaved = (f'<p class="unsaved-note">{n} {change_words}, '
                   "ещё не сохранено — используйте «Проверить изменения» "
                   "ниже.</p>")
    tab_name = dict(EDITOR_TABS).get(active_tab, "Проверить изменения")
    # The h2 right above the content lets a screen-reader user jump
    # straight past the summary and tab list with one press of the
    # heading key, instead of arrowing through them on every page.
    body = f"""
<h1>Редактирование {esc(session.path.name)} — {esc(tab_name)}</h1>
<ul class="summary">{summary}</ul>
{unsaved}
{_tab_nav(active_tab)}
<section class="tab-content">
<h2 id="tab-heading" tabindex="-1">{esc(tab_name)}</h2>
<p class="tab-help"><a href="/tour#tab-{esc(active_tab)}">Для чего нужна вкладка «{esc(tab_name)}»</a></p>
{_stale_html(session, active_tab)}
{_structure_html(session)}
{_advice_html(session, active_tab)}
{inner}
</section>
{_bottom_bar(session, return_to=f"/project/{active_tab}")}
"""
    return page(f"{tab_name} — {session.path.name}", body,
                msg=msg, project=session.path.name, wide=wide,
                scripts=scripts)


def _control_html(key, value, control, options, field_name=None,
                  described_by=None):
    """One accessible form control for a setting's current value."""
    name = field_name or key
    described = f' aria-describedby="{described_by}"' if described_by else ""
    if control == "checkbox":
        checked = " checked" if str(value) == "1" else ""
        # The hidden marker lets the server see unchecked boxes too.
        return (f'<input type="hidden" name="__present" value="{esc(name)}">'
                f'<input type="checkbox" id="f-{esc(name)}" '
                f'name="{esc(name)}" value="1"{checked}{described}>')
    if control == "select":
        opts = list(options or [])
        if not any(v == str(value) for v, _ in opts):
            opts.insert(0, (str(value), f"Текущее значение: {value}"))
        rendered = "".join(
            f'<option value="{esc(v)}"'
            + (" selected" if v == str(value) else "")
            + f">{esc(text)}</option>"
            for v, text in opts
        )
        return (f'<select id="f-{esc(name)}" name="{esc(name)}"{described}>'
                f"{rendered}</select>")
    # "number" and "text" both render as text inputs: slicer values are
    # strings with formats like "15%" that a strict number input would
    # reject. inputmode still brings up the right keyboard where relevant.
    inputmode = ' inputmode="decimal"' if control == "number" else ""
    return (f'<input type="text" id="f-{esc(name)}" name="{esc(name)}" '
            f'value="{esc(str(value))}" size="20"{inputmode}{described}>')


def _bed_type_row(session):
    """The build plate type chooser at the top of the Adhesion tab:
    only the plate types this slicer's engine is verified to honour,
    each with the bed temperature every filament gets on it. Empty
    when the project or slicer has no such choice (PrusaSlicer)."""
    choices = (session.bed_type_choices()
               if hasattr(session, "bed_type_choices") else [])
    if not choices:
        return ""
    key = session.BED_TYPE_KEY
    value = str(session.effective_setting(key))
    opts = []
    if not any(v == value for v, _w, _t in choices):
        opts.append(f'<option value="" selected>Текущий: {esc(value)} (оставить)</option>')
    for v, words, temps in choices:
        sel = " selected" if v == value else ""
        opts.append(f'<option value="{esc(v)}"{sel}>{esc(words)} — температура стола: '
                    f"{esc(session.bed_temperature_words(temps))}"
                    "</option>")
    staged = any(c["kind"] == "setting" and c["key"] == key
                 for c in session.pending)
    staged_note = (' <span class="staged">изменено, ещё не сохранено</span>'
                   if staged else "")
    return f"""
<div class="setting-row">
  <label for="f-bed_type">Тип печатного стола{staged_note}</label>
  <p class="hint" id="h-bed_type">Стол, на котором вы печатаете. Температура
     стола следует из этого выбора: у каждого филамента своя температура
     для каждого типа стола, она названа в списке. Выберите стол,
     который установлен на принтере.
     <span class="raw-key">Ключ настройки: {esc(key)}</span></p>
  <select id="f-bed_type" name="bed_type" aria-describedby="h-bed_type">
    {"".join(opts)}
  </select>
</div>"""


def render_curated_tab(session, tab_id, entries, msg=None):
    """Quality / Strength / Support / Adhesion: a form of curated settings."""
    rows = []
    for key, label, help_text, unit, control, options in entries:
        if key not in session.settings:
            continue  # different printer/profile: skip missing keys quietly
        value = session.effective_setting(key)
        varies = False
        if isinstance(value, list):
            # A uniform list edits as one value; a list whose entries
            # genuinely differ (per nozzle variant) must NOT be flattened
            # by a single field - it links to the per-value editor.
            varies = bool(value) and any(v != value[0] for v in value)
            value = value[0] if value else ""
        unit_text = f" ({unit})" if unit else ""
        staged = any(c["kind"] == "setting" and c["key"] == key
                     for c in session.pending)
        staged_note = (' <span class="staged">изменено, ещё не сохранено</span>'
                       if staged else "")
        if varies:
            widget = (f'<a href="/project/setting/{esc(key)}">Значения различаются '
                      f"по вариантам сопла — открыть подробный редактор</a>")
            label_attr = ""   # no single control for the label to point at
        else:
            widget = _control_html(key, value, control, options,
                                   described_by=f"h-{key}")
            label_attr = f' for="f-{esc(key)}"'
        rows.append(f"""
<div class="setting-row">
  <label{label_attr}>{esc(label)}{esc(unit_text)}{staged_note}</label>
  <p class="hint" id="h-{esc(key)}">{esc(help_text)}
     <span class="raw-key">Ключ настройки: {esc(key)}</span></p>
  {widget}
</div>""")
    if tab_id == "adhesion":
        rows.insert(0, _bed_type_row(session))
    inner = f"""
<form method="post" action="/project/{tab_id}">
  {''.join(rows)}
  <button class="primary" id="btn-apply-{esc(tab_id)}">Применить изменения на этой вкладке</button>
  <p class="hint">Применение подготавливает правки к проверке; в файл ничего не
  записывается, пока вы не нажмёте «Сохранить все изменения».</p>
</form>
{_more_settings(session, tab_id)}"""
    return _editor_page(session, tab_id, inner, msg=msg)


def _more_settings(session, tab_id):
    """Every remaining setting of this tab's topic, as edit-page links.

    The fields above are the curated, plain-language selection; this
    section guarantees the tab still shows EVERYTHING that belongs to
    its topic, so no setting hides behind the curation.
    """
    tab_name = dict(EDITOR_TABS).get(tab_id, tab_id)
    keys = [
        key for key in sorted(session.settings)
        if key not in session.catalog.CURATED_KEYS
        and session.scope_of(key) == "process"
        and session.catalog.tab_for(key) == tab_id
    ]
    if not keys:
        return ""
    rows = "".join(_setting_link(session, key) for key in keys)
    return f"""
<h3>Все остальные настройки «{esc(tab_name)}» ({len(keys)})</h3>
<p class="hint">Всё остальное в этой категории. Каждая настройка открывает свою
страницу правки.</p>
<ul class="plain-list">{rows}</ul>"""


def _object_filament_html(session):
    """The "print this object with filament N" control.

    This is THE answer to "print my model with filament 3" - the
    numbers are the project's filament list, NOT the AMS slots: the
    slicer's send window decides which AMS slot feeds each filament
    (a user's only filament, in AMS Lite slot 3, read as "slot 1"
    here - 2026-11). They line up only after syncing AMS in the
    slicer. Shared by the
    Filaments and Printer-and-presets tabs (both forms post the same
    ext__ fields), so the choice is at hand wherever filaments are on
    screen.
    """
    names = session.filament_names()
    _mode, fmap = session.filament_map()
    objs = session.effective_objects()    # staged choices shown
    if not objs:
        return ""
    rows = []
    for o in objs:
        opts = "".join(
            f'<option value="{i + 1}"'
            + (" selected" if str(i + 1) == (o["extruder"] or "") else "")
            + f">Филамент {i + 1} — {esc(names[i] if i < len(names) else '')}"
              "</option>"
            for i in range(max(len(names), len(fmap) or 1))
        )
        rows.append(f"""
<div class="setting-row">
  <label for="f-ext__{esc(o['id'])}">Печатать {esc(o['name'])}
  филаментом</label>
  <select id="f-ext__{esc(o['id'])}" name="ext__{esc(o['id'])}">{opts}</select>
</div>""")
    return ("<h3>Каким филаментом печатается каждый объект</h3>"
            "<p class='hint'>Номера филаментов — это собственный "
            "список филаментов проекта, а не слоты AMS. Какой слот AMS "
            "подаёт каждый филамент, выбирается в окне отправки слайсера: "
            "они сопоставляются по типу и цвету. Проект с одним филаментом "
            "печатает его из того слота, в котором он установлен. "
            "После синхронизации AMS в слайсере список следует порядку "
            "AMS, поэтому филамент 3 здесь соответствует слоту 3 "
            "AMS.</p>"
            + "".join(rows))


def _number_or_text(value):
    """A number field only for values that ARE numbers - a filament
    type ("PLA") or colour ("#FF8000") on PrusaSlicer's Filaments tab
    needs a text field, or the browser refuses the value."""
    try:
        float(str(value).strip().rstrip("%"))
        return "number" if not str(value).strip().endswith("%") else "text"
    except ValueError:
        return "text"


def render_filaments_tab(session, msg=None):
    """Filaments: per-filament values, nozzle map, per-object filament."""
    names = session.filament_names()
    sections = []

    # Per-filament list settings, ONE labelled field per filament.
    # Two shapes exist: one value per filament (length n), or one block
    # of k values per filament (length k*n - e.g. the H2C keeps three
    # nozzle-variant values per filament). For blocks we show one field
    # per filament and write the whole block, which is what the Studio
    # GUI's single per-filament field does too.
    n = session.filament_count()
    for key, label, help_text, unit in session.catalog.FILAMENTS:
        values = session.effective_setting(key)
        if not isinstance(values, list) or n == 0 or len(values) % n != 0:
            continue
        k = len(values) // n
        fields = []
        for i in range(n):
            block = values[i * k:(i + 1) * k]
            shown = block[0]
            varies = ("" if all(v == block[0] for v in block) else
                      f" (сейчас различается по варианту сопла: "
                      f"{', '.join(block)})")
            who = names[i] if i < len(names) else f"филамент {i + 1}"
            fields.append(f"""
<div class="setting-row">
  <label for="f-{esc(key)}__{i}">{esc(label)} для филамента {i + 1} из
  {n} — {esc(who)}{(' (' + esc(unit) + ')') if unit else ''}{esc(varies)}</label>
  {_control_html(key, shown, _number_or_text(shown), None,
                 field_name=f"{key}__{i}")}
</div>""")
        sections.append(f"<h3>{esc(label)}</h3><p class='hint'>"
                        f"{esc(help_text)} Ключ настройки: {esc(key)}</p>"
                        + "".join(fields))

    # Filament-to-nozzle maps (dual-nozzle printers), one per plate.
    plates = session.plates()
    multi_plate = len(plates) > 1
    map_sections = []
    for plate_entry in (plates or [{"id": None, "name": ""}]):
        pid = plate_entry["id"]
        mode, fmap = session.filament_map(pid)
        if not fmap:
            continue
        staged = next((c for c in session.pending
                       if c["kind"] == "filament_map"
                       and c.get("plate_id") == pid), None)
        shown_map = staged["new"] if staged else fmap
        prefix = f"map__{pid}__" if multi_plate else "map__"
        rows = []
        for i, v in enumerate(shown_map):
            who = names[i] if i < len(names) else f"Филамент {i + 1}"
            left = " checked" if v == "1" else ""
            right = " checked" if v == "2" else ""
            rows.append(f"""
<fieldset class="map-row">
  <legend>Филамент {i + 1} — {esc(who)}</legend>
  <label class="radio-row"><input type="radio" name="{prefix}{i}"
    value="1"{left}> Левое сопло</label>
  <label class="radio-row"><input type="radio" name="{prefix}{i}"
    value="2"{right}> Правое сопло</label>
</fieldset>""")
        title = ("Какое сопло печатает каждый филамент"
                 + (f" на столе {esc(pid)}" if multi_plate else ""))
        map_sections.append(f"""
<h3>{title}</h3>
<p class="hint">Текущий режим сопоставления: {esc(mode or 'неизвестно')}. Сохранение
изменения здесь всегда устанавливает режим Manual — единственный режим,
который
{esc(getattr(session, 'slicer_name', 'слайсер'))}
надёжно соблюдает.</p>
{''.join(rows)}""")
    map_html = "".join(map_sections)

    # Which project filament each object uses - the shared chooser,
    # at the very top of the tab.
    obj_html = _object_filament_html(session)

    # Everything filament-scoped that the curated fields above miss.
    more_keys = [
        key for key in sorted(session.settings)
        if key not in session.catalog.CURATED_KEYS
        and session.scope_of(key) == "filament"
    ]
    more_html = ""
    if more_keys:
        rows = "".join(_setting_link(session, key) for key in more_keys)
        more_html = f"""
<h3>Все остальные настройки филаментов ({len(more_keys)})</h3>
<p class="hint">Всё остальное о поведении материала. Каждая настройка открывает свою
страницу правки с одним полем на филамент.</p>
<ul class="plain-list">{rows}</ul>"""

    flushing_link = ""
    if session.catalog.FLUSH_MATRIX_KEY in session.settings:
        flushing_link = (
            '<h3>Прочистка и башня очистки</h3>'
            '<p><a class="button" href="/project/flushing">Объёмы '
            "прочистки и башня очистки — сколько продувается при каждой "
            "смене филамента и куда уходят отходы</a></p>")

    inner = f"""
<form method="post" action="/project/filaments">
  {obj_html}
  {''.join(sections)}
  {map_html}
  <button class="primary" id="btn-apply-filaments">Применить изменения на этой вкладке</button>
  <p class="hint">Применение подготавливает правки к проверке; ничего не
  записывается, пока вы не нажмёте «Сохранить все изменения».</p>
</form>
{flushing_link}
{more_html}"""
    return _editor_page(session, "filaments", inner, msg=msg)


def render_flushing_page(session, msg=None):
    """Flushing volumes and prime tower - the friendly matrix editor.

    flush_volumes_matrix holds one N x N grid of purge volumes PER
    EXTRUDER, flattened (N = project filaments): the value at row i,
    column j is how much is flushed when changing FROM filament i TO
    filament j. The diagonal is always 0 and is not editable. Verified
    against the committed H2C test project (2 extruders x 4 x 4 = 32).
    """
    names = session.filament_names()
    n = session.filament_count()
    matrix = session.effective_setting(session.catalog.FLUSH_MATRIX_KEY)
    title = "Прочистка и башня очистки"

    legend_html = ""
    grid_fields = []
    if not isinstance(matrix, list) or not n or len(matrix) % (n * n):
        legend_html = (
            "<p>Таблица прочистки в этом проекте имеет неожиданную "
            "форму, поэтому удобный редактор не показывается. Исходное "
            f'значение можно изменить на <a href="/project/setting/'
            f'{esc(session.catalog.FLUSH_MATRIX_KEY)}">отдельной странице</a>.</p>')
        extruders = 0
    else:
        extruders = len(matrix) // (n * n)
        who = "".join(
            f"<li>Филамент {i + 1}: "
            f"{esc(names[i] if i < len(names) else '(без имени)')}</li>"
            for i in range(n))
        legend_html = f"<ul class='plain-list'>{who}</ul>"
        if n == 1:
            legend_html += ("<p>В этом проекте один филамент, поэтому "
                            "смен филамента для прочистки нет.</p>")
        for e in range(extruders):
            if extruders > 1:
                # Extruder order matches the filament map: 1 = left.
                side = "левое" if e == 0 else "правое"
                grid_fields.append(f"<h3>Сопло {e + 1} ({side})</h3>")
            for i in range(n):
                for j in range(n):
                    if i == j:
                        continue
                    v = matrix[e * n * n + i * n + j]
                    fid = f"flush__{e}_{i}_{j}"
                    grid_fields.append(f"""
<div class="setting-row">
  <label for="f-{fid}">С филамента {i + 1} на филамент {j + 1}
  (кубические миллиметры)</label>
  {_control_html(session.catalog.FLUSH_MATRIX_KEY, v, "number", None, field_name=fid)}
</div>""")

    multiplier = session.effective_setting(session.catalog.FLUSH_MULTIPLIER_KEY)
    mult_html = ""
    if isinstance(multiplier, list) and multiplier:
        fields = []
        for e, v in enumerate(multiplier):
            side = ("" if len(multiplier) == 1 else
                    (" (левое)" if e == 0 else " (правое)"))
            fid = f"flushmult__{e}"
            fields.append(f"""
<div class="setting-row">
  <label for="f-{fid}">Множитель прочистки, сопло {e + 1}{side}</label>
  {_control_html(session.catalog.FLUSH_MULTIPLIER_KEY, v, "number", None,
                 field_name=fid)}
</div>""")
        mult_html = ("<h3>Множитель прочистки</h3><p class='hint'>Масштабирует "
                     "каждый объём в таблице выше. 1 — нейтральное значение; "
                     "меньшее значение экономит материал, но повышает риск смешения цветов.</p>"
                     + "".join(fields))

    def staged_note(key):
        staged = any(c["kind"] == "setting" and c["key"] == key
                     for c in session.pending)
        return (' <span class="staged">изменено, ещё не сохранено</span>'
                if staged else "")

    toggles = []
    for key, label, help_text in session.catalog.FLUSH_TOGGLES:
        if key not in session.settings:
            continue
        value = session.effective_setting(key)
        toggles.append(f"""
<div class="setting-row">
  <label for="f-{esc(key)}">{esc(label)}{staged_note(key)}</label>
  <p class="hint" id="h-{esc(key)}">{esc(help_text)}
     <span class="raw-key">Ключ настройки: {esc(key)}</span></p>
  {_control_html(key, value, "checkbox", None, described_by=f"h-{key}")}
</div>""")
    toggles_html = ("<h3>Куда уходят отходы</h3>" + "".join(toggles)
                    if toggles else "")

    prime_rows = []
    for key, label, help_text, unit, control, options in session.catalog.PRIME_TOWER:
        if key not in session.settings:
            continue
        value = session.effective_setting(key)
        if isinstance(value, list):
            value = value[0] if value else ""
        unit_text = f" ({unit})" if unit else ""
        prime_rows.append(f"""
<div class="setting-row">
  <label for="f-{esc(key)}">{esc(label)}{esc(unit_text)}{staged_note(key)}</label>
  <p class="hint" id="h-{esc(key)}">{esc(help_text)}
     <span class="raw-key">Ключ настройки: {esc(key)}</span></p>
  {_control_html(key, value, control, options, described_by=f"h-{key}")}
</div>""")
    prime_html = ("<h3>Башня очистки</h3>" + "".join(prime_rows)
                  if prime_rows else "")

    staged_grid_note = ""
    if staged_note(session.catalog.FLUSH_MATRIX_KEY) or staged_note(session.catalog.FLUSH_MULTIPLIER_KEY):
        staged_grid_note = ('<p class="unsaved-note">Значения прочистки '
                            "ниже включают подготовленные изменения, ещё "
                            "не сохранено.</p>")

    body = f"""
<h1>{esc(title)}</h1>
<p>Когда принтер меняет филамент, он продувает старый цвет, прежде чем
новый начнёт печатать чисто. На этой странице задаётся, сколько
продувать при каждой смене и для чего используются отходы.</p>
{legend_html}
{staged_grid_note}
<form method="post" action="/project/flushing">
  {''.join(grid_fields)}
  {mult_html}
  {toggles_html}
  {prime_html}
  <button class="primary" id="btn-apply-flushing">Применить изменения на этой
  странице</button>
  <p class="hint">Применение подготавливает правки к проверке; ничего не
  записывается, пока вы не нажмёте «Сохранить все изменения».</p>
</form>
<p><a href="/project/filaments">Назад к вкладке «Филаменты»</a></p>
{_bottom_bar(session, return_to="/project/flushing")}
"""
    return page(title, body, msg=msg, project=session.path.name)


def render_limits_page(slicer_name="слайсер", texts=None):
    """The honest-limits page: what AccessSlice cannot edit, and the way
    around each limit. Linked from Home; needs no open project. The
    sections are the backend's - which data is not text is a per-slicer
    fact."""
    if texts is not None and hasattr(texts, "limits_body_html"):
        sections = texts.limits_body_html(esc(slicer_name))
    else:
        sections = ("<p>AccessSlice работает с текстом внутри сохранённого "
                    "файла проекта; всё, что слайсер хранит не как текст, "
                    "здесь изменить нельзя.</p>")
    body = ("<h1>Что AccessSlice не может изменить — и что делать "
            "вместо этого</h1>"
            + sections
            + '\n<p><a href="/">На главную</a></p>\n')
    return page("Что AccessSlice не может изменить", body)


def _preset_select(field_id, label_text, current, options, hint=None):
    """A labelled dropdown of preset names, current value always present."""
    opts = list(options)
    if current and current not in opts:
        opts.insert(0, current)
    rendered = "".join(
        f'<option value="{esc(name)}"'
        + (" selected" if name == current else "")
        + f">{esc(name)}</option>"
        for name in opts
    )
    hint_html = f'<p class="hint">{esc(hint)}</p>' if hint else ""
    return f"""
<div class="setting-row">
  <label for="{esc(field_id)}">{esc(label_text)}</label>
  {hint_html}
  <select id="{esc(field_id)}" name="{esc(field_id)}">{rendered}</select>
</div>"""


def _search_form(action, field_name, label_text, value):
    """A small GET form that re-renders the page with search results."""
    return f"""
<form method="get" action="{esc(action)}">
  <p><label for="{esc(field_name)}">{esc(label_text)}</label><br>
  <input type="text" id="{esc(field_name)}" name="{esc(field_name)}"
         value="{esc(value)}">
  <button>Найти</button></p>
</form>"""


def render_presets_tab(session, view, msg=None):
    """Printer and presets: switch printer, print profile, and each
    filament preset - showing the user's OWN short lists, with search
    for the rare new preset (the full library lists were overwhelming -
    Edis, 2026-08-26).

    view: {"process": [...],
           "filament_options": [...], "filament_matches": None | [...],
           "filament_search": "",
           "machine_options": [...], "machine_matches": None | [...],
           "printer_search": ""}
    Options are the presets in this project plus everything the user has
    used before; matches (when a search ran) are appended to the selects.
    """
    names = session.filament_names()
    n = session.filament_count()

    # Show staged preset switches as the current choice right away,
    # marked as not saved yet - the tab must never look like a choice
    # did nothing.
    def with_staged(saved, scope, filament_index=None):
        staged = session.staged_preset(scope, filament_index)
        if staged and staged != saved:
            return staged, f"{staged} (подготовлено, не сохранено)"
        return saved, saved

    printer, printer_shown = with_staged(
        session.settings.get("printer_settings_id", "(неизвестно)"), "machine")
    process, process_shown = with_staged(
        session.settings.get("print_settings_id", "(неизвестно)"), "process")
    saved_fil_ids = session.settings.get("filament_settings_id") or []
    fil_ids, fil_shown = [], []
    for i in range(n):
        saved = saved_fil_ids[i] if i < len(saved_fil_ids) else ""
        current, shown = with_staged(saved, "filament", i)
        fil_ids.append(current)
        fil_shown.append(shown)

    fil_opts = list(view.get("filament_options", []))
    for m in view.get("filament_matches") or []:
        if m not in fil_opts:
            fil_opts.append(m)
    mach_opts = list(view.get("machine_options", []))
    for m in view.get("machine_matches") or []:
        if m not in mach_opts:
            mach_opts.append(m)

    def result_note(matches, search, what):
        if matches is None:
            return ""
        kind = "филамента" if what == "filament" else "принтера"
        if not matches:
            return (f"<p>Ни один пресет {kind} не совпал с "
                    f"{esc(search)}.</p>")
        n = len(matches)
        if n % 10 == 1 and n % 100 != 11:
            return (f"<p>{n} пресет {kind}, совпадающий с {esc(search)}, "
                    "добавлен в списки ниже.</p>")
        if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14):
            return (f"<p>{n} пресета {kind}, совпадающих с {esc(search)}, "
                    "добавлены в списки ниже.</p>")
        return (f"<p>{n} пресетов {kind}, совпадающих с {esc(search)}, "
                "добавлено в списки ниже.</p>")

    filament_selects = "".join(
        _preset_select(
            f"filament_preset__{i}",
            f"Филамент {i + 1} из {n} — сейчас "
            f"{fil_shown[i] or '(нет)'}",
            fil_ids[i],
            fil_opts,
        )
        for i in range(n)
    )

    library_note = ""
    if not view.get("process") and not fil_opts:
        library_note = ("<p class='hint'>Библиотека пресетов слайсера не "
                        "найдена рядом с указанной программой слайсера, "
                        "поэтому показаны только текущие пресеты. Проверьте "
                        "путь к слайсеру на странице «Настройки».</p>")

    inner = f"""
<p>Это те же пресеты, что предлагает ваш слайсер: системная библиотека
и пресеты, которые вы сами сохранили в слайсере. Выбор здесь
подготавливает переключение; чтобы оно вступило в силу, сохраните. Все
отдельно изменённые настройки этой области сбрасываются к значениям
нового пресета, как и в слайсере.</p>
<p class="hint">В списках — пресеты этого проекта и те, которыми вы уже
пользовались. Всё остальное из библиотеки слайсера находится полями
поиска и после использования попадает в ваши списки.</p>
{library_note}
<form method="post" action="/project/presets">
  <h3>Профиль печати</h3>
  {_preset_select("process_preset",
                  f"Профиль печати — сейчас {process_shown}",
                  process, view.get("process", []),
                  hint="Высота слоя, скорости и качество одним пакетом, "
                       "например «0.20mm Standard».")}
  <h3>Филаменты</h3>
  {result_note(view.get("filament_matches"),
               view.get("filament_search", ""), "filament")}
  {filament_selects}
  {_object_filament_html(session)}
  <h3>Принтер</h3>
  {result_note(view.get("machine_matches"),
               view.get("printer_search", ""), "printer")}
  {_preset_select("machine_preset",
                  f"Принтер — сейчас {printer_shown}",
                  printer, mach_opts,
                  hint="Смена принтера — серьёзный шаг: профили и "
                       "совместимость филаментов следуют за ним. Обычно "
                       "принтер, выбранный в слайсере, уже верный.")}
  <button class="primary" id="btn-apply-presets">Применить изменения на этой вкладке</button>
  <p class="hint">Применение подготавливает ваш выбор к проверке; ничего не
  записывается, пока вы не нажмёте «Сохранить все изменения».</p>
</form>
<h3>Найти другие пресеты</h3>
{_search_form("/project/presets", "filament_search",
              "Искать по полному списку пресетов филамента", "")}
{_search_form("/project/presets", "printer_search",
              "Искать по полному списку принтеров", "")}"""
    return _editor_page(session, "presets", inner, msg=msg)


def render_infill_question(session, return_to, msg=None):
    """Bambu Studio's 100%-infill dialog, as an accessible page.

    Mirrors Studio's own wording and its two actions exactly (screenshot
    2026-08-26): Yes switches the pattern to rectilinear (stored value
    zig-zag), No resets the density to the print profile's default.
    Yes is focused first, like Studio's dialog.
    """
    conflict = session.infill_conflict()
    if not conflict:
        return page("Вопрос о заполнении", "<h1>Вопрос о заполнении</h1>"
                    "<p>Сочетание заполнения сейчас в порядке — отвечать "
                    f"не на что.</p><p><a href='{esc(return_to)}'>Назад к "
                    "редактору</a></p>")
    default = session.default_infill_density()
    pattern = conflict["pattern"].capitalize()
    body = f"""
<h1>Вопрос от слайсера</h1>
<p>Шаблон заполнения «{esc(pattern)}» не поддерживает плотность 100%.<br>
Переключить на прямолинейный шаблон?</p>
<form method="post" action="/project/infill-answer">
  <input type="hidden" name="return_to" value="{esc(return_to)}">
  <p><button class="primary" name="answer" value="yes" autofocus>
    Да — переключить на прямолинейный шаблон</button></p>
  <p><button name="answer" value="no">
    Нет — вернуть плотность к значению по умолчанию, не равному 100% ({esc(default)})
  </button></p>
</form>
<p class="hint">Это тот же вопрос, который
{esc(getattr(session, 'slicer_name', 'слайсер'))} задаёт в этой
ситуации. Ваш ответ подготовлен, как любое другое изменение — ничего не
записывается, пока вы не сохраните.</p>
"""
    return page("Вопрос о заполнении — " + session.path.name, body,
                msg=msg, project=session.path.name)


def render_unit_question(session, key, return_to, msg=None):
    """Bambu Studio's mm-or-% validation dialog, as an accessible page.

    Mirrors "Parameter validation: <key>" exactly (screenshot
    2026-08-26): "Is it N% or N mm? YES for N%, NO for N mm."
    """
    conflict = session.unit_conflict()
    if not conflict or conflict["key"] != key:
        return page("Проверка параметра",
                    "<h1>Проверка параметра</h1><p>Уточнять нечего — "
                    f"значение однозначно.</p><p><a "
                    f"href='{esc(return_to)}'>Назад к редактору</a></p>")
    v = conflict["value"]
    body = f"""
<h1>Проверка параметра: {esc(session.catalog.label_for(key))}</h1>
<p>Это {esc(v)}% или {esc(v)} мм?<br>
ДА — если {esc(v)}%, НЕТ — если {esc(v)} мм.</p>
<form method="post" action="/project/unit-answer">
  <input type="hidden" name="key" value="{esc(key)}">
  <input type="hidden" name="return_to" value="{esc(return_to)}">
  <p><button class="primary" name="answer" value="yes" autofocus>
    Да — это {esc(v)} процентов</button></p>
  <p><button name="answer" value="no">
    Нет — это {esc(v)} миллиметров</button></p>
</form>
<p class="hint">Это тот же вопрос, который
{esc(getattr(session, 'slicer_name', 'слайсер'))} задаёт, когда
большое простое число попадает в поле, принимающее миллиметры или
проценты. Ваш ответ подготовлен, как любое другое изменение.</p>
"""
    return page("Проверка параметра — " + session.path.name, body,
                msg=msg, project=session.path.name)


def placement_anchor(session, o):
    """The item anchor (translation X, Y) of an object as it will be
    once the staged changes are saved - a staged tilt or stretch moves
    the anchor to keep the object's centre where it is. Falls back to
    a staged move, then to the file's own position."""
    nums = session.effective_item_nums(o["id"], shift=False)
    if nums:
        return nums[9], nums[10]
    staged = next((c for c in session.pending
                   if c["kind"] == "move" and c["objectid"] == o["id"]),
                  None)
    return staged["new"] if staged else (o["x"], o["y"])


def _axis_size_html(session, o):
    """The width, depth and height fields of one object (millimetres
    or a percentage), with the keep-proportions box. Empty when the
    mesh cannot be read - the percent field still works then."""
    size = session.object_size(o["id"])
    if not size:
        return ""
    oid = esc(o["id"])
    rows = []
    for axis, word, value in zip("xyz", ("Ширина (X)", "Глубина (Y)",
                                         "Высота (Z)"), size):
        shown = f"{value:.2f}"
        rows.append(f"""
  <div class="setting-row">
    <label for="f-size{axis}__{oid}">{word} в миллиметрах (сейчас
    {shown} мм; введите миллиметры или проценты, например 150%)</label>
    <input type="text" inputmode="decimal" id="f-size{axis}__{oid}"
           name="size{axis}__{oid}" value="{shown}" size="10">
    <input type="hidden" name="basesize{axis}__{oid}" value="{shown}">
  </div>""")
    return f"""
  <p>Размер по направлениям стола, как объект лежит сейчас:
  ширина {size[0]:.1f} мм, глубина {size[1]:.1f} мм и высота
  {size[2]:.1f} мм. Изменённая ширина, глубина или высота меняет только
  это направление, пока вы не отметите сохранение пропорций.</p>
  {''.join(rows)}
  <label class="radio-row"><input type="checkbox"
    name="keepprop__{oid}" value="1"> Сохранять пропорции: изменённая
    ширина, глубина или высота масштабирует весь объект</label>"""


def _ru_count(n, one, few, many):
    """Russian nominative plural: 1 object, 2 objects, 5 objects."""
    n = abs(int(n))
    n10, n100 = n % 10, n % 100
    if n10 == 1 and n100 != 11:
        return one
    if 2 <= n10 <= 4 and not 12 <= n100 <= 14:
        return few
    return many


def _ru_of(n, genitive_singular, genitive_plural):
    """Russian genitive after a count introduced by 'of'."""
    n = abs(int(n))
    if n % 10 == 1 and n % 100 != 11:
        return genitive_singular
    return genitive_plural


def render_placement_tab(session, msg=None):
    """Placement: object positions in words plus editable X/Y fields.

    Multi-plate projects group the objects under one heading per
    plate, with positions in that PLATE's own coordinates (X 0 to
    width, front-left corner is 0,0) - the numbers a person actually
    thinks in. A move-to-plate chooser appears when the plate layout
    read reliably.
    """
    plate = session.plate_size()
    plate_note = (f"Печатный стол: {plate[0]:g} на {plate[1]:g} мм; "
                  f"центр в точке X {plate[0] / 2:g}, Y {plate[1] / 2:g}."
                  if plate else
                  "Размер стола для этого профиля принтера неизвестен.")
    plates = session.plates()
    multi = len(plates) > 1
    grid_ok = session.plate_grid()["reliable"]
    plates_ok = bool(getattr(session, "supports_plates", False))
    plate_of = {oid: p["id"] for p in plates for oid in p["object_ids"]}
    origins = {p["id"]: session.plate_origin(p["id"]) for p in plates}

    def object_fieldset(o):
        x, y = placement_anchor(session, o)
        # Show positions in the object's own plate's coordinates.
        origin = origins.get(plate_of.get(o["id"])) or (0.0, 0.0)
        # ...and as the model's real centre, not the item's anchor
        # point (they differ for a model whose own origin is a corner).
        (fw, fd), (cx_off, cy_off), readable = session.object_footprint(
            o["id"])
        x, y = x - origin[0] + cx_off, y - origin[1] + cy_off
        where = _describe_position(x, y, plate,
                                   (fw, fd) if readable else None)
        facts = session.object_transform_facts(o["id"])
        transform_html = ""
        if facts:
            # Staged rotations and scalings must be VISIBLE before the
            # save, like every other staged change - showing only the
            # saved state read as "typing 45 did nothing" (Edis,
            # 2026-08-27).
            staged_rot = next(
                (c for c in session.pending if c["kind"] == "rotate"
                 and c["objectid"] == o["id"]), None)
            staged_scale = next(
                (c for c in session.pending if c["kind"] == "scale"
                 and c["objectid"] == o["id"]), None)
            if facts["z_rotation_degrees"] is not None:
                base_deg = facts["z_rotation_degrees"]
                rot_now = (f"Сейчас повёрнут на {base_deg:.1f} градусов "
                           "вокруг вертикальной оси.")
                if staged_rot:
                    after = (base_deg + staged_rot["degrees"]) % 360
                    rot_now += (f" Поворот на {staged_rot['degrees']:g} "
                                "градусов — подготовлено, не сохранено. "
                                f"После сохранения будет {after:.1f} градусов.")
            else:
                rot_now = ("У этого объекта объёмный поворот (из "
                           "слайсера, наклон или автоориентация); поле "
                           "поворота ниже всё равно доворачивает его "
                           "вокруг вертикальной оси.")
                if staged_rot:
                    rot_now += (f" Поворот на {staged_rot['degrees']:g} "
                                "градусов — подготовлено, не сохранено.")
            for tilt in session.pending:
                if tilt["kind"] == "tilt" and tilt["objectid"] == o["id"]:
                    rot_now += (f" Наклон на {tilt['degrees']:g} градусов "
                                f"вокруг оси {tilt['axis'].upper()} — "
                                "подготовлено, не сохранено.")
            if session.orient_is_drop(o["id"]):
                rot_now += (" Опускание объекта на стол — "
                            "подготовлено, не сохранено.")
            else:
                turn = next((c for c in session.pending
                             if c["kind"] == "orient"
                             and c["objectid"] == o["id"]), None)
                if turn:
                    rot_now += (f" Поворот ({turn['new']}) — подготовлено, "
                                "не сохранено.")
            if staged_scale:
                size_now = str(staged_scale["new"]).rstrip("%")
                rot_now += (f" Изменение размера до {staged_scale['new']}"
                            " — подготовлено, не сохранено (сохранённый "
                            f"размер: {facts['scale_percent']:.1f}).")
            else:
                size_now = f"{facts['scale_percent']:.1f}"
            if any(c["kind"] == "stretch" and c["objectid"] == o["id"]
                   for c in session.pending):
                rot_now += (" Изменение ширины, глубины или высоты — "
                            "подготовлено, не сохранено.")
            oid = esc(o["id"])
            transform_html = f"""
  <p>{esc(rot_now)}</p>
  <div class="setting-row">
    <label for="f-rot__{oid}">Поворот в градусах вокруг вертикальной оси Z
    (против часовой стрелки, если смотреть сверху; 0 означает без изменения)</label>
    <input type="text" inputmode="decimal" id="f-rot__{oid}"
           name="rot__{oid}" value="0" size="10">
  </div>
  <div class="setting-row">
    <label for="f-rotx__{oid}">Наклон в градусах вокруг оси X, слева
    направо (положительное число наклоняет верх к переднему краю;
    0 означает без изменения)</label>
    <input type="text" inputmode="decimal" id="f-rotx__{oid}"
           name="rotx__{oid}" value="0" size="10">
  </div>
  <div class="setting-row">
    <label for="f-roty__{oid}">Наклон в градусах вокруг оси Y, спереди
    назад (положительное число наклоняет верх вправо; 0 означает без
    изменения)</label>
    <input type="text" inputmode="decimal" id="f-roty__{oid}"
           name="roty__{oid}" value="0" size="10">
  </div>
  <p class="hint">Наклон поворачивает объект вокруг его собственного
  центра и оставляет его лежащим на столе. Части, которые после наклона
  свешиваются, обычно нуждаются в поддержках (вкладка «Поддержки»).</p>
  <div class="setting-row">
    <label for="f-scale__{oid}">Размер в процентах от импортированной
    модели, во всех направлениях сразу (сейчас {esc(size_now)}; 100 —
    исходный размер)</label>
    <input type="text" inputmode="decimal" id="f-scale__{oid}"
           name="scale__{oid}" value="{esc(size_now)}" size="10">
    <input type="hidden" name="basescale__{oid}" value="{esc(size_now)}">
  </div>
  {_axis_size_html(session, o)}"""
        replate_html = ""
        current_pid = plate_of.get(o["id"])
        staged_new = next((c for c in session.pending
                           if c["kind"] == "replate_new"
                           and c["objectid"] == o["id"]), None)
        if plates_ok and grid_ok and current_pid is not None:
            options = "".join(
                f'<option value="{esc(p["id"])}"'
                + (" selected" if p["id"] == current_pid
                   and not staged_new else "")
                + f'>Стол {esc(p["id"])}'
                + (f' — {esc(p["name"])}' if p["name"] else "")
                + (" (текущий)" if p["id"] == current_pid else "")
                + "</option>"
                for p in plates)
            options += ('<option value="new"'
                        + (" selected" if staged_new else "")
                        + ">Новый стол (добавится при сохранении)</option>")
            replate_html = f"""
  <div class="setting-row">
    <label for="f-replate__{esc(o['id'])}">Переместить на стол (объект
    ставится в центр выбранного стола){" — перемещение на новый стол: подготовлено, не сохранено" if staged_new else ""}</label>
    <select id="f-replate__{esc(o['id'])}" name="replate__{esc(o['id'])}">
      {options}
    </select>
  </div>"""
        removed = o["id"] in session.removed_ids()
        staged_copies = next((c for c in session.pending
                              if c["kind"] == "copy"
                              and c["objectid"] == o["id"]), None)
        if removed:
            ops_html = (f'<p class="unsaved-note">Удаление {esc(o["name"])} '
                        "— подготовлено, не сохранено. Отмените его на "
                        "странице «Проверить изменения», чтобы оставить "
                        "объект.</p>")
        else:
            if staged_copies:
                cn = staged_copies["count"]
                copies_note = (
                    f" {cn} {_ru_count(cn, 'копия', 'копии', 'копий')}"
                    " — подготовлено, не сохранено.")
            else:
                copies_note = ""
            ops_html = f"""
  <div class="setting-row">
    <label for="f-copies__{esc(o['id'])}">Сделать копии {esc(o['name'])} —
    сколько ещё (они размещаются вместе с остальным на столе{", с переносом на новые столы, если не помещаются" if plates_ok else ""}){esc(copies_note)}</label>
    <input type="text" inputmode="numeric" id="f-copies__{esc(o['id'])}"
           name="copies__{esc(o['id'])}" value="1" size="4">
    <button name="copy" value="{esc(o['id'])}">Сделать копии
    {esc(o['name'])}</button>
  </div>
  <button name="remove" value="{esc(o['id'])}">Удалить {esc(o['name'])}
  из проекта (подготовлено, не сохранено; отмените на странице «Проверить изменения», чтобы вернуть)</button>"""
        return f"""
<fieldset data-objectid="{esc(o['id'])}">
  <legend>{esc(o['name'])} (объект {esc(o['id'])})</legend>
  <p>{esc(where)}</p>
  <p><button type="button" class="view-select" hidden
     data-objectid="{esc(o['id'])}" aria-pressed="false">Показать
     {esc(o['name'])} в трёхмерном виде</button>
     <span class="view-note" data-view-note="{esc(o['id'])}"></span></p>
  <div class="setting-row">
    <label for="f-x__{esc(o['id'])}">X центра, в миллиметрах</label>
    <input type="text" inputmode="decimal" id="f-x__{esc(o['id'])}"
           name="x__{esc(o['id'])}" value="{x:g}" size="10">
  </div>
  <div class="setting-row">
    <label for="f-y__{esc(o['id'])}">Y центра, в миллиметрах</label>
    <input type="text" inputmode="decimal" id="f-y__{esc(o['id'])}"
           name="y__{esc(o['id'])}" value="{y:g}" size="10">
  </div>
  {transform_html}
  {replate_html}
  {ops_html}
  {"<button name='centre' value='" + esc(o['id']) + "'>Поставить "
   + esc(o['name']) + " в центр своего стола</button>" if plate else ""}
  <button name="orient" value="{esc(o['id'])}">Автоориентация
  {esc(o['name'])} — повернуть наиболее удобную для печати сторону на стол</button>
  <div class="setting-row">
    <label for="f-lay__{esc(o['id'])}">Или выберите сами, какая сторона
    {esc(o['name'])} смотрит вниз</label>
    <select id="f-lay__{esc(o['id'])}" name="lay_side__{esc(o['id'])}">
      {"".join(f'<option value="{esc(k)}">{esc(v)}</option>'
               for k, v in session.LAY_SIDES.items())}
    </select>
    <button name="lay" value="{esc(o['id'])}">Повернуть {esc(o['name'])}
    так, чтобы выбранная сторона смотрела вниз</button>
  </div>
  <p><a href="/project/object/{esc(o['id'])}">Настройки только для
  {esc(o['name'])} — переопределить настройки проекта только для этого
  объекта{_override_count_note(session, o['id'])}</a></p>
</fieldset>"""

    def auto_buttons(pid):
        spill = (f"""
  <button name="arrange_spill" value="{esc(pid)}">Расставить на этом
  столе и перенести то, что не помещается, на новые столы</button>"""
                 if plates_ok else "")
        return f"""
  <button name="arrange" value="{esc(pid)}">Расставить на этом столе
  автоматически — дать каждому объекту своё место</button>{spill}
  <button name="orient_plate" value="{esc(pid)}">Автоориентация всех
  объектов на этом столе</button>"""

    def add_model_html(pid):
        staged = [c for c in session.pending if c["kind"] == "add_model"]
        note = ("".join(f" {esc(c['label'])} — подготовлено, не сохранено."
                        for c in staged))
        return f"""
  <div class="setting-row">
    <label for="f-addmodel__{esc(pid)}">Добавить файл модели на этот стол —
    полный путь к файлу STL, STEP, OBJ или 3MF (он размещается вместе
    с остальным на столе{", с переносом на новые столы, если не помещается" if plates_ok else ""}){note}</label>
    <input type="text" id="f-addmodel__{esc(pid)}" name="addmodel__{esc(pid)}"
           value="" size="60">
    {browse_button(f"f-addmodel__{pid}", "model", "файл модели")}
    <button name="add_model" value="{esc(pid)}">Добавить файл модели
    на этот стол</button>
  </div>"""

    objs = session.objects()
    if not multi:
        pid = (plates[0]["id"] if plates else "") or "all"
        rows = (auto_buttons(pid) + add_model_html(pid)
                + "".join(object_fieldset(o) for o in objs))
    else:
        by_plate = {}
        loose = []
        for o in objs:
            pid = plate_of.get(o["id"])
            (by_plate.setdefault(pid, []) if pid else loose).append(o)
        parts = []
        for p in plates:
            members = by_plate.get(p["id"], [])
            title = f"Стол {esc(p['id'])}"
            if p["name"]:
                title += f" — {esc(p['name'])}"
            body = ("".join(object_fieldset(o) for o in members)
                    or "<p>На этом столе ничего нет.</p>")
            buttons = ""
            if members:
                # Arranging needs the reliable plate grid; orienting
                # keeps each object's spot, so it works regardless.
                buttons = (auto_buttons(p["id"]) if grid_ok else f"""
  <button name="orient_plate" value="{esc(p['id'])}">Автоориентация всех
  объектов на этом столе</button>""")
            parts.append(f"<h3>{title}</h3>{buttons}"
                         f"{add_model_html(p['id'])}{body}")
        if loose:
            parts.append("<h3>Не привязано к столу</h3>"
                         + "".join(object_fieldset(o) for o in loose))
        rows = "".join(parts)
        coord_note = ("Координаты указаны отдельно для каждого стола: X от 0 до "
                      f"{plate[0]:g} и Y от 0 до {plate[1]:g}."
                      if plate and grid_ok else "")
        if coord_note:
            plate_note += " " + coord_note

    auto_note = (
        "Доступны две автоматические команды. «Расставить» даёт каждому "
        f"объекту на столе своё место с зазором не меньше "
        f"{geometry.ARRANGE_GAP_MM:g} мм: это помогает, когда "
        "импортированные детали лежат друг на друге. Автоориентация "
        "поворачивает объект так, чтобы наиболее удобная для печати "
        "сторона легла плоско на стол. На подробных моделях обе команды "
        "могут занять несколько секунд, и обе только подготавливают "
        "изменения: в файл ничего не записывается, пока вы не сохраните.")
    inner = f"""
<div class="with-view">
<div class="view-fields">
<p>{esc(plate_note)} <a href="#view-panel">Перейти к трёхмерному виду.</a></p>
{_empty_plates_html(session, "/project/placement")}
<p>{esc(auto_note)}</p>
<form method="post" action="/project/placement">
  {rows}
  <button class="primary" id="btn-apply-placement">Применить изменения на этой вкладке</button>
</form>
</div>
{_view_panel(session)}
</div>"""
    return _editor_page(session, "placement", inner, msg=msg, wide=True,
                        scripts=("three.min.js", "viewport.js"))


def _view_panel(session):
    """The 3D view of the plate, beside the Placement fields.

    A mirror, never the master: everything drawn here exists as a
    real control on the tab. The stage (the canvas) is hidden from
    screen readers; what they meet is this heading, the summary
    sentence, the plate chooser, the view buttons and the status
    line - all real HTML. The summary is rendered without reading
    any mesh (cheap on a 36-plate project); the script adds the
    edge-overhang facts once the shapes are loaded.
    """
    choices = viewport.plate_choices(session)
    chooser = ""
    if choices:
        options = "".join(
            f'<option value="{esc(pid)}"'
            + (" selected" if pid == viewport.default_plate(session) else "")
            + f">{esc(label)}</option>" for pid, label in choices)
        chooser = f"""
    <label for="view-plate">Показанный стол</label>
    <select id="view-plate">{options}
      <option value="all">Все столы (на больших проектах медленнее)</option>
    </select>"""
    summary = viewport.describe(_cheap_scene(session))
    return f"""
<section class="view-panel" id="view-panel" aria-labelledby="view-heading"
         data-scene-url="/api/scene" data-project="{esc(session.path.name)}">
  <h2 id="view-heading">Трёхмерный вид</h2>
  <p class="view-note" id="view-summary">{esc(summary)}</p>
  <div class="view-toolbar">{chooser}
    <button type="button" id="view-fit">Показать стол целиком</button>
    <button type="button" id="view-top">Сверху</button>
    <button type="button" id="view-front">Спереди</button>
    <button type="button" id="view-angle">Спереди слева</button>
    <button type="button" id="view-zoom-in">Приблизить</button>
    <button type="button" id="view-zoom-out">Отдалить</button>
  </div>
  <div class="view-stage" id="view-stage" aria-hidden="true"></div>
  <p class="view-status" id="view-status" role="status"></p>
  <ul class="legend-list" id="view-legend" aria-label="Цвета в трёхмерном виде"></ul>
  <p class="view-note">Мышью: перетащите по пустому месту, чтобы повернуть
  вид, крутите колёсико, чтобы приблизить, перетаскивайте правой кнопкой,
  чтобы сдвинуть, щёлкните объект, чтобы выбрать его, и перетаскивайте
  объект, чтобы переместить его. Так подготавливается то же перемещение,
  что и в полях X и Y: его можно проверить и сохранить, как любое другое
  изменение. Кнопки выше и поля рядом с видом делают всё то же, что и мышь,
  поэтому картинка вам не нужна.</p>
</section>"""


def _cheap_scene(session):
    """The scene facts that cost no mesh reading, for the summary
    sentence at page-render time."""
    plates = session.plates()
    pid = viewport.default_plate(session)
    members = set()
    for p in plates:
        if p["id"] == pid:
            members = set(p["object_ids"])
    for c in session.pending:
        if c.get("kind") == "replate":
            if c["target"] == pid:
                members.add(c["objectid"])
            else:
                members.discard(c["objectid"])
    objs = [{"name": o["name"], "off_plate": False}
            for o in session.objects()
            if o["id"] in members or not plates]
    return {"objects": objs, "all_plates": False, "shown_plate": pid}


def _override_count_note(session, objectid):
    n = len(session.effective_object_overrides(objectid))
    if not n:
        return ""
    word = _ru_count(n, "переопределение", "переопределения",
                     "переопределений")
    return f" (задано {n} {word})"


def render_object_page(session, objectid, q="", msg=None):
    """Per-object settings: the accessible version of Studio's object
    panel (which is mouse-only - the reason this page exists).

    An override applies to this one object; everything else keeps the
    project-wide value. Existing overrides are editable and removable;
    a curated shortlist plus a search over every scalar setting lets
    new overrides be added. All staged and saved like any other change.
    """
    objs = {o["id"]: o for o in session.objects()}
    o = objs[objectid]
    overrides = session.effective_object_overrides(objectid)

    def row(key, value, note=""):
        control, options = session.catalog.control_for(key, value)
        entry = session.catalog.curated_entry(key)
        help_text = entry[2] if entry else ""
        unit = entry[3] if entry else None
        bits = [help_text or "", f"Единица измерения: {unit}." if unit else "",
                note]
        hint = " ".join(b for b in bits if b)
        hint_id = f"h-obj-{key}"
        hint_html = (f'<p class="hint" id="{hint_id}">{esc(hint)}</p>'
                     if hint else "")
        input_html = _control_html(key, value, control, options,
                                   field_name=f"obj__{key}",
                                   described_by=hint_id if hint else None)
        return f"""
<div class="setting-row">
  <label for="f-obj__{esc(key)}">{esc(session.catalog.label_for(key))}
    <span class="raw-key">({esc(key)})</span></label>
  {input_html}
  <input type="hidden" name="base__obj__{esc(key)}"
         value="{esc(str(value))}">
  {hint_html}
</div>"""

    def companion_note(key):
        comps = [c for c in session.catalog.OBJECT_COMPANION_KEYS.get(key, ())
                 if c in session.settings]
        if not comps:
            return ""
        return ("При изменении также задаётся " + " и ".join(comps)
                + " для этого объекта, точно как в слайсере.")

    # Section 1: overrides already on this object.
    if overrides:
        current_rows = "".join(
            row(k, v, note=companion_note(k))
            for k, v in sorted(overrides.items()))
        current_html = f"""
<h3>Переопределения сейчас на этом объекте</h3>
<p>Эти настройки отличаются от настроек проекта только для
{esc(o['name'])}.</p>
{current_rows}"""
        remove_rows = "".join(
            "<li>" + _button_form(
                f"/project/object/{esc(objectid)}",
                f"Удалить переопределение «{session.catalog.label_for(k)}» — "
                f"вернуться к значению проекта {session.effective_setting(k)}",
                hidden={"remove": k}) + "</li>"
            for k in sorted(overrides))
        remove_html = f"""
<h3>Удалить переопределение</h3>
<ul class="plain-list">{remove_rows}</ul>"""
    else:
        current_html = ("<p>Переопределений пока нет: этот объект во всём "
                        "использует настройки проекта.</p>")
        remove_html = ""

    # Section 2: the curated shortlist, prefilled with project values.
    shortlist = "".join(
        row(key, session.effective_setting(key),
            note=companion_note(key))
        for key in session.catalog.OBJECT_CURATED_KEYS
        if key in session.settings and key not in overrides
        and not isinstance(session.settings[key], list))

    # Section 3: search results over every scalar setting.
    results_html = ""
    if q:
        terms = q.lower().split()
        matches = []
        shown = set(overrides) | set(session.catalog.OBJECT_CURATED_KEYS)
        for key, value in sorted(session.settings.items()):
            if key in shown or isinstance(value, list):
                continue
            text = (key + " " + session.catalog.label_for(key)).lower()
            if all(t in text for t in terms):
                matches.append(key)
        rows_html = "".join(
            row(key, session.effective_setting(key)) for key in
            matches[:20])
        more = (f"<p>Показаны только первые 20 из {len(matches)} "
                f"{_ru_of(len(matches), 'совпадения', 'совпадений')}. "
                "Уточните поиск.</p>"
                if len(matches) > 20 else "")
        results_html = f"""
<h3>Результаты поиска для {esc(q)}</h3>
{rows_html or "<p>Нет настроек с одним значением, подходящих под этот поиск.</p>"}
{more}"""

    body = f"""
<h1>Настройки объекта — {esc(o['name'])}</h1>
<p>Переопределения, заданные здесь, действуют только для {esc(o['name'])};
у всех остальных объектов остаются настройки проекта. Это доступный
вариант AccessSlice для панели настроек одного объекта в слайсере.
Изменения подготавливаются, как и все остальные: проверьте их и
сохраните, когда будете готовы.</p>
<h2 id="tab-heading" tabindex="-1">Переопределения</h2>
<form method="post" action="/project/object/{esc(objectid)}">
{current_html}
<h3>Задать настройку только этому объекту</h3>
<p>В полях ниже значение проекта; измените поле, чтобы задать
{esc(o['name'])} собственное значение.</p>
{shortlist}
{results_html}
<button class="primary" id="btn-apply-object">Применить настройки объекта</button>
</form>
{remove_html}
<h3>Найти другую настройку для переопределения</h3>
<form method="get" action="/project/object/{esc(objectid)}"
      class="inline-form">
  <label for="f-obj-search">Поиск по всем настройкам</label>
  <input type="text" id="f-obj-search" name="q" value="{esc(q)}">
  <button>Найти</button>
</form>
<p><a href="/project/placement">Назад на вкладку «Расположение»</a></p>
{_bottom_bar(session, return_to=f"/project/object/{objectid}")}
"""
    return page(f"Настройки объекта — {o['name']}", body, msg=msg,
                project=session.path.name)


def _off_plate_warning(x, y, plate, footprint):
    """' WARNING: ...' when the footprint centred at (x, y) - or the
    centre point itself, without a readable footprint - leaves the
    plate; '' otherwise."""
    w, d = footprint or (0.0, 0.0)
    if (x - w / 2 < -0.01 or y - d / 2 < -0.01
            or x + w / 2 > plate[0] + 0.01 or y + d / 2 > plate[1] + 0.01):
        if footprint and 0 <= x <= plate[0] and 0 <= y <= plate[1]:
            return (" Предупреждение: часть выходит за печатный стол "
                    f"(размер {w:g} на {d:g} мм).")
        return " Предупреждение: это за пределами печатного стола."
    return ""


def _describe_position(x, y, plate, footprint=None):
    """A position in words: 'centre of the plate' or offsets from
    centre. x, y is the model's real centre; footprint its (width,
    depth), so a model whose centre is on the plate but whose edge
    is not still gets the warning."""
    if not plate:
        return f"Положение: X {x:g} мм, Y {y:g} мм."
    cx, cy = plate[0] / 2, plate[1] / 2
    dx, dy = x - cx, y - cy
    outside = _off_plate_warning(x, y, plate, footprint)
    if abs(dx) < 0.5 and abs(dy) < 0.5:
        return "Сейчас в центре стола." + outside
    parts = []
    if abs(dx) >= 0.5:
        parts.append(f"{abs(dx):g} мм "
                     f"{'вправо' if dx > 0 else 'влево'} от центра")
    if abs(dy) >= 0.5:
        parts.append(f"{abs(dy):g} мм "
                     f"{'назад' if dy > 0 else 'вперёд'}")
    return "Сейчас " + " и ".join(parts) + "." + outside


def _setting_link(session, key):
    """One 'key - current value' line linking to the setting's editor."""
    value = session.effective_setting(key)
    if isinstance(value, list):
        preview = ", ".join(str(v) for v in value[:3])
        if len(value) > 3:
            preview += f", и ещё {len(value) - 3}"
        preview += " (список)"
    else:
        preview = str(value)
    if len(preview) > 70:
        preview = preview[:67] + "..."
    label = session.catalog.label_for(key)
    shown_label = (f"{label} ({key})" if label != key else key)
    staged = any(c["kind"] == "setting" and c["key"] == key
                 for c in session.pending)
    staged_note = " - изменено, ещё не сохранено" if staged else ""
    return (f'<li><a href="/project/setting/{esc(key)}">{esc(shown_label)}'
            f"</a> - Текущее значение: {esc(preview)}{esc(staged_note)}</li>")


# The overview's groups, in reading order, with plain descriptions.
_SCOPE_GROUPS = [
    ("process", "Настройки процесса печати",
     "Как модель нарезается и печатается: слои, стенки, заполнение, "
     "поддержки, скорости, адгезия."),
    ("filament", "Настройки филамента",
     "Поведение материала: температуры, охлаждение, поток. Большинство — "
     "списки со значениями для каждого филамента."),
    ("machine", "Настройки принтера",
     "Сам принтер: размер, сопла, экструдеры, машинный G-код. "
     "Вручную менять почти не нужно."),
]


def _layer_event_form(session, pid, multi, check):
    """The add form of one plate: what, after which height, to which
    filament - with a Check button that only describes the height."""
    p = pid
    sfx = f"-{pid}"
    n = session.filament_count()
    what = (check or {}).get("what", "pause")
    height = (check or {}).get("height", "")
    chosen = str((check or {}).get("filament", ""))
    can_change = n > 1 and len(session.plate_filaments(pid)) <= 1
    names = session.filament_names()
    opts = "".join(
        f'<option value="{i + 1}"'
        + (" selected" if chosen == str(i + 1) else "")
        + f">филамент {i + 1}"
        + (f" — {esc(names[i])}" if i < len(names) else "")
        + "</option>" for i in range(n))
    change_rows = ""
    if can_change:
        change_rows = f"""
  <label class="radio-row"><input type="radio" name="what" value="change"
    {"checked" if what == "change" else ""}> Сменить филамент (AMS
    меняет его сам)</label>
  <div class="setting-row">
    <label for="f-filament{sfx}">На филамент (для смены филамента)</label>
    <select id="f-filament{sfx}" name="filament">{opts}</select>
  </div>"""
    elif n > 1:
        change_rows = ("<p class='hint'>Смена филамента здесь не "
                       "предлагается: объекты на этом столе уже "
                       "печатаются более чем одним филаментом, и "
                       "слайсер отбрасывает смену на высоте на таком "
                       "столе. Пауза при этом работает.</p>")
    return f"""
<form method="post" action="/project/layers">
  <input type="hidden" name="plate" value="{esc(p)}">
  <fieldset>
  <legend>Добавить паузу или смену филамента на столе {esc(p)}</legend>
  <label class="radio-row"><input type="radio" name="what" value="pause"
    {"checked" if what != "change" else ""}> Пауза (чтобы вложить
    магнит, гайку, монету или метку)</label>
  {change_rows}
  <div class="setting-row">
    <label for="f-height{sfx}">После этой высоты (мм)</label>
    <p class="hint" id="h-height{sfx}">Сначала печатается всё до этой
       высоты. Значение округляется до ближайшего слоя. «Проверить эту
       высоту» сообщает, какой это слой и что печатается непосредственно
       перед ним и после него.</p>
    <input type="text" id="f-height{sfx}" name="height" inputmode="decimal"
      size="8" autocomplete="off" value="{esc(str(height))}"
      aria-describedby="h-height{sfx}">
  </div>
  </fieldset>
  <button name="check" value="1" id="btn-check{sfx}">Проверить эту
  высоту</button>
  <button class="primary" name="add" value="1" id="btn-add{sfx}">Добавить</button>
</form>"""


def render_layers_tab(session, check=None, openings=None, msg=None):
    """Pauses and filament changes at a height, per plate.

    check: {"plate", "what", "height", "filament", "lines"} - the
    description of a height the user asked about (nothing staged).
    openings: {"plate", "found"} - the heights where an opening gets
    covered, when the user asked for them (a few seconds of work)."""
    if not getattr(session, "supports_layer_events", False):
        inner = ("<p>Паузы и смена филамента на заданной высоте для "
                 "проектов этого слайсера пока недоступны. Они работают "
                 "в проектах Bambu Studio, OrcaSlicer, Anycubic Slicer Next "
                 "и Creality Print.</p>")
        return _editor_page(session, "layers", inner, msg=msg)
    plates = session.plates() or [{"id": "1", "name": ""}]
    multi = len(plates) > 1
    sections = []
    for plate in plates:
        pid = plate["id"]
        layers = session.plate_layers(pid)
        tops = layers["tops"]
        head = (f"<h3>Стол {esc(pid)}"
                + (f" ({esc(plate['name'])})" if plate.get("name") else "")
                + "</h3>")
        if not tops:
            sections.append(head + "<p>На этом столе нечего печатать, "
                            "поэтому слоёв нет.</p>")
            continue
        steps = sorted({o["layer_height"] for o in layers["objects"]})
        used = sorted(f for f in session.plate_filaments(pid) if f)
        nlayers = len(tops)
        facts = (f"Примерно {nlayers} "
                 f"{_ru_count(nlayers, 'слой', 'слоя', 'слоёв')}, "
                 f"до {tops[-1]:.2f} мм: "
                 f"первый слой {tops[0]:.2f} мм, затем "
                 + " или ".join(f"{s:.2f}" for s in steps)
                 + " мм на слой. ")
        if used:
            facts += ("Печать: "
                      + " и ".join(session._filament_words(f)
                                   for f in used) + ".")
        parts = [head, f"<p>{esc(facts)}</p>"]
        parts.extend(f'<p class="unsaved-note">{esc(n)}</p>'
                     for n in layers["notes"])
        events = session.layer_events(pid)
        if events:
            items = []
            for e in events:
                title = session._event_title(e, tops)
                staged = (' <span class="staged">ещё не сохранено</span>'
                          if e["staged"] else "")
                about = " ".join(session.describe_layer_event(pid, e))
                items.append(
                    f"<li><strong>{esc(title[0].upper() + title[1:])}"
                    f"</strong>{staged}. {esc(about)} "
                    + _button_form("/project/layers",
                                   "Удалить эту " + (
                                       "паузу" if e["type"] == 1
                                       else "смену"),
                                   hidden={"plate": pid,
                                           "remove": f"{e['top_z']:g}"})
                    + "</li>")
            parts.append("<p>На этом столе:</p><ol>" + "".join(items)
                         + "</ol>")
        else:
            parts.append("<p>На этом столе пока нет ни паузы, ни смены "
                         "филамента.</p>")
        mine = check if check and check.get("plate") == pid else None
        if mine and mine.get("lines"):
            parts.append(
                f'<div class="check-result" role="region" '
                f'aria-label="Что будет после {esc(mine["height"])} мм">'
                f'<h4 id="check-{esc(pid)}" tabindex="-1">Что будет после '
                f'{esc(mine["height"])} мм</h4>'
                + "".join(f"<p>{esc(line)}</p>" for line in mine["lines"])
                + "<p>Пока ничего не подготовлено: нажмите «Добавить», "
                "чтобы добавить это."
                "</p></div>")
        parts.append(_layer_event_form(session, pid, multi, mine))
        found = (openings["found"] if openings
                 and openings.get("plate") == pid else None)
        if found is None:
            parts.append(
                f'<form method="get" action="/project/layers#openings-{esc(pid)}">'
                f'<input type="hidden" name="openings" value="{esc(pid)}">'
                f'<button id="btn-openings-{esc(pid)}">Найти высоты, '
                "на которых отверстие закрывается</button>"
                '<p class="hint">Разрезает каждый слой каждого объекта и '
                "показывает, где у кармана или отверстия появляется крыша: "
                "высоты, после которых стоит сделать паузу, если что-то "
                "нужно запечатать внутри. На больших моделях занимает "
                "несколько секунд.</p></form>")
        else:
            parts.append(_openings_html(pid, found))
        sections.append("".join(parts))
    inner = f"""
<p>Пауза останавливает принтер после слоя, чтобы вы могли положить
что-нибудь внутрь печати: магнит, гайку, монету или NFC-метку. Принтер
ждёт, пока вы продолжите печать на самом принтере или в его приложении.
Смена филамента с заданной высоты переключает печать на другой филамент
проекта; с AMS это происходит само.</p>
<p class="hint">Слайсер хранит их в проекте так же, как его ползунок
слоёв. Ползунок показывает каждое событие на первом слое, который
печатается после него, поэтому пауза после 10.00 мм отображается там
как 10.20 мм при слоях 0.2 мм. После изменения нарежьте снова: пауза
попадает в G-код только начиная со следующей нарезки.</p>
{"".join(sections)}"""
    return _editor_page(session, "layers", inner, msg=msg)


def _openings_html(pid, found):
    """The list of heights where an opening gets covered, each with a
    one-press pause after it."""
    head = (f'<h4 id="openings-{esc(pid)}" tabindex="-1">Где отверстие '
            "закрывается</h4>")
    if not found:
        return head + ("<p>Нигде на этом столе отверстие не закрывается: "
                       "в этих моделях нет закрытого кармана или отверстия "
                       "с крышей.</p>")
    shown = sorted(sorted(found, key=lambda f: -f[2])[:15])
    more = len(found) - len(shown)
    items = []
    for z, name, area in shown:
        items.append(
            f"<li>После {z:.2f} мм в {esc(name)}: следующий слой закрывает "
            f"примерно {esc(layer_events.area_words(area))}. "
            + _button_form("/project/layers", f"Пауза после {z:.2f} мм",
                           hidden={"plate": pid, "what": "pause",
                                   "height": f"{z:g}", "add": "1"})
            + "</li>")
    note = (f"<p>Менее крупные не показаны: их {more}.</p>" if more > 0
            else "")
    return (head + f"<p>Найдено {len(found)}, список идёт снизу вверх. "
            "У модели с полостью внутри (каюта лодки, коробка с крышкой) "
            "в список тоже попадают крыши; скрытый карман для магнита "
            "показан одной ясной строкой.</p><ul>" + "".join(items) + "</ul>"
            + note)


def render_all_tab(session, query, msg=None):
    """All settings - the completeness guarantee.

    Without a search: EVERY key in the project, grouped by scope
    (process / filament / printer) under navigable headings.
    With a search: a flat result list; every word must match somewhere
    in the key or its friendly label, so "tree branch" finds
    tree_support_branch_diameter.
    """
    words = (query or "").strip().lower().split()
    search_form = f"""
<form method="get" action="/project/all" role="search">
  <label for="q">Поиск по имени среди всех настроек, всего {len(session.settings)}</label>
  <input type="search" id="q" name="q" value="{esc(query or '')}" size="30">
  <button>Найти</button>
</form>"""

    if words:
        hits = []
        for key in sorted(session.settings):
            haystack = key.lower() + " " + session.catalog.label_for(key).lower()
            if all(w in haystack for w in words):
                hits.append(key)
        total = len(hits)
        rows = [_setting_link(session, key) for key in hits[:150]]
        count_line = (
            f"{total} {_ru_count(total, 'настройка совпадает', 'настройки совпадают', 'настроек совпадает')} "
            f"с запросом «{query}»."
            + ("" if total <= 150 else " Показаны первые 150. Сузьте поиск, "
               "чтобы увидеть остальные."))
        inner = (search_form + f"<p>{esc(count_line)}</p>"
                 + f'<ul class="plain-list">{"".join(rows)}</ul>')
        return _editor_page(session, "all", inner, msg=msg)

    # No search: the complete grouped overview.
    by_scope = {"process": [], "filament": [], "machine": []}
    for key in sorted(session.settings):
        scope = session.scope_of(key)
        by_scope.setdefault(scope, []).append(key)

    sections = []
    for scope, heading, description in _SCOPE_GROUPS:
        keys = by_scope.get(scope, [])
        if not keys:
            continue
        rows = "".join(_setting_link(session, key) for key in keys)
        sections.append(
            f"<h3>{esc(heading)} ({len(keys)})</h3>"
            f'<p class="hint">{esc(description)}</p>'
            f'<ul class="plain-list">{rows}</ul>'
        )
    inner = (search_form
             + f"<p>Ниже все настройки этого проекта, всего "
               f"{len(session.settings)}. "
               "Каждая открывает свою страницу правки.</p>"
             + "".join(sections))
    return _editor_page(session, "all", inner, msg=msg)


def render_setting_page(session, key, msg=None):
    """One setting's own edit page - covers every key in the file."""
    value = session.effective_setting(key)
    control, options = session.catalog.control_for(key, value)
    label = session.catalog.label_for(key)
    title = f"{label} ({key})" if label != key else key

    if isinstance(value, list):
        # Give each slot the most meaningful name we can: per-filament
        # lists name the filament; filament blocks name filament and
        # nozzle variant; anything else is numbered plainly.
        n = session.filament_count()
        scope = session.scope_of(key)
        length = len(value)

        def slot_label(i):
            if scope == "filament" and n and length == n:
                return f"Филамент {i + 1} из {n}"
            if scope == "filament" and n and length % n == 0:
                k = length // n
                return (f"Филамент {i // k + 1} из {n}, "
                        f"вариант сопла {i % k + 1} из {k}")
            if length == 2 and scope == "machine":
                return ("Левое сопло" if i == 0 else "Правое сопло")
            return f"Значение {i + 1} из {length}"

        fields = "".join(f"""
<div class="setting-row">
  <label for="f-{esc(key)}__{i}">{esc(slot_label(i))}</label>
  {_control_html(key, v, "text", None, field_name=f"{key}__{i}")}
</div>""" for i, v in enumerate(value))
        list_note = ("<p class='hint'>Это настройка-список: здесь показан "
                     "и изменяется каждый элемент, а длина списка "
                     "поддерживается автоматически.</p>")
    else:
        fields = f"""
<div class="setting-row">
  <label for="f-{esc(key)}">Новое значение</label>
  {_control_html(key, value, control, options)}
</div>"""
        list_note = ""

    body = f"""
<h1>Настройка: {esc(title)}</h1>
{list_note}
<form method="post" action="/project/setting/{esc(key)}">
  {fields}
  <button class="primary" id="btn-apply-setting">Применить это изменение</button>
</form>
<p><a href="/project/all">Назад к разделу «Все настройки»</a></p>
{_bottom_bar(session, return_to=f"/project/setting/{key}")}
"""
    return page(title, body, msg=msg, project=session.path.name)


def render_review(session, msg=None):
    """The pending-changes list: old value, new value, discard controls.

    One change discards with its own button (landing back on the page
    it was staged from). With several waiting there are also per-change
    tick boxes plus "Discard the ticked changes" and "Discard all" -
    both asked for by Edis on 2026-08-31, after one-at-a-time discarding
    proved slow in real use.
    """
    if not session.pending:
        inner = "<p>Подготовленных изменений нет. Всё, что показано, уже сохранено.</p>"
    else:
        n = len(session.pending)
        multi = n > 1
        rows = []
        for i, c in enumerate(session.pending):
            old = _shown_value(c["old"])
            new = _shown_value(c["new"])
            tick = ""
            if multi:
                tick = f"""
  <label class="radio-row"><input type="checkbox" name="drop"
    value="{i}"> Отметьте, чтобы отменить: {esc(c['label'])}</label>"""
            rows.append(f"""
<li>
  <strong>{esc(c['label'])}</strong>: с {esc(old)} на {esc(new)}
  <button name="index" value="{i}">Отменить это изменение</button>{tick}
</li>""")
        multi_note = ""
        multi_buttons = ""
        if multi:
            multi_note = ("""
<p class="hint">«Отменить это изменение» убирает одно изменение и
возвращает вас на страницу, где оно было подготовлено. Чтобы убрать
несколько сразу, отметьте их и нажмите «Отменить отмеченные изменения».
Можно также отменить все подготовленные изменения одной кнопкой.</p>""")
            multi_buttons = f"""
<p>
  <button name="selected" value="1">Отменить отмеченные изменения</button>
  <button name="all" value="1">Отменить все {n} {_ru_count(n, "подготовленное изменение", "подготовленных изменения", "подготовленных изменений")}</button>
</p>"""
        inner = f"""
<p>Эти изменения подготовлены и будут записаны, когда вы нажмёте
«Сохранить все изменения»:</p>{multi_note}
<form method="post" action="/project/discard">
<ol class="review-list">{''.join(rows)}</ol>
{multi_buttons}
</form>"""
    return _editor_page(session, "review", inner, msg=msg)


def render_backups_tab(session, msg=None):
    """The restore-a-previous-version page.

    Every save first copies the outgoing version into the project's
    backups folder; this page lists those copies newest first, each
    with its own restore button. A restore backs up the current
    version too, so it can itself be undone - stated right here so the
    button is never a leap of faith.
    """
    backups = session.list_backups()
    if not backups:
        inner = ("<p>Резервных копий пока нет. Когда вы впервые сохраните "
                 "изменение, заменяемая версия автоматически окажется "
                 "здесь.</p>")
    else:
        pending_note = ""
        if session.pending:
            n = len(session.pending)
            pending_note = (
                f'<p class="unsaved-note">У вас {n} '
                f'{_ru_count(n, "подготовленное изменение", "подготовленных изменения", "подготовленных изменений")}, '
                "ещё не сохранено. Восстановление резервной копии "
                "отменяет их: они описывают правки версии, которая будет "
                "заменена.</p>")
        rows = []
        for b in backups:
            rows.append(f"""
<li>
  <strong>{esc(b['name'])}</strong> — хранит версию, в последний раз
  сохранённую {esc(b['version_saved'])}.
  {_button_form('/project/backups', 'Восстановить эту версию',
                hidden={'backup': b['name']})}
</li>""")
        inner = f"""
<p>Каждое сохранение кладёт сюда заменяемую версию, сначала более новые
(хранятся последние {session.BACKUP_KEEP}). Восстановление возвращает
файл проекта к выбранной версии, а нынешняя версия сначала копируется
в резерв, поэтому восстановление само можно отменить с этой же
страницы.</p>
{pending_note}
<ol class="review-list">{''.join(rows)}</ol>
<p>Резервные копии лежат в папке backups рядом с файлом вашего
проекта.</p>"""
    return _editor_page(session, "backups", inner, msg=msg)


def _shown_value(v):
    if isinstance(v, (list, tuple)):
        return ", ".join(f"{x:g}" if isinstance(x, float) else str(x)
                         for x in v)
    if v is None:
        return "(не задано)"
    return str(v)


def render_send(session, slicer_name, blocked_by_pending, msg=None,
                texts=None, warnings=None):
    """Screen 5 - slice and send (or refuse politely with unsaved changes).

    Since Phase II the primary path slices right here: AccessSlice runs
    the slicer's engine invisibly and reads the result back in words.
    Opening the slicer's own window remains as the second path.

    warnings: the pre-flight list (preflight.warnings), spoken ABOVE
    the Slice now button so a doomed job is heard about before the
    engine spends minutes on it. None means the backend has no
    pre-flight checks; an empty list says so in words - silence would
    leave a screen-reader user wondering whether the check ran.
    """
    if blocked_by_pending:
        n = len(session.pending)
        body = f"""
<h1>Сохраните перед нарезкой</h1>
<p>У вас {n} {_ru_count(n, "подготовленное изменение", "подготовленных изменения", "подготовленных изменений")}, их ещё нет в
файле. Сначала сохраните их, затем нарезайте.</p>
<p><a class="button primary" href="/project/review">Проверить изменения</a></p>
<p><a class="button" href="/project/quality">Назад к редактированию</a></p>
"""
        return page("Сохраните перед нарезкой", body, msg=msg,
                    project=session.path.name)
    plates = session.plates()
    plate_field = ""
    if len(plates) > 1:
        rows = ['<label class="radio-row"><input type="radio" '
                'name="plate" value="0" checked> Все столы</label>']
        for p in plates:
            n = len(p["object_ids"])
            if not n:
                rows.append(f'<p>Стол {esc(str(p["id"]))} пуст — '
                            "нарезать там нечего.</p>")
                continue
            rows.append(
                f'<label class="radio-row"><input type="radio" '
                f'name="plate" value="{esc(str(p["id"]))}"> Стол '
                f'{esc(str(p["id"]))} ({n} '
                f'{_ru_count(n, "объект", "объекта", "объектов")})</label>')
        plate_field = ("<fieldset><legend>Какой стол нарезать"
                       "</legend>" + "".join(rows)
                       + "<p>Один стол отдельно даёт файл для печати, "
                       "в котором только этот стол, поэтому отправляется "
                       "именно он.</p></fieldset>")
    body = f"""
<h1>Нарезка и отправка</h1>
<p>Проект сохранён и проверен, ваши настройки записаны в файл.</p>
{_preflight_html(warnings)}
{_empty_plates_html(session, "/project/send")}
<h2>Нарезать здесь, в AccessSlice</h2>
<p>AccessSlice незаметно запускает движок нарезки {esc(slicer_name)} и
зачитывает вам результат словами: время печати, расход филамента,
предупреждения, а также файл для печати, готовый к отправке.</p>
<form method="post" action="/project/slice">
  {plate_field}
  <button class="primary" id="btn-slice-now">Нарезать сейчас</button>
</form>
<h2>Или нарезать в самом {esc(slicer_name)}</h2>
<p>{texts.slice_and_send_html(esc(slicer_name))
    if texts is not None and hasattr(texts, 'slice_and_send_html')
    else esc(slicer_name) + ' откроется с этим проектом; нарежьте и отправьте уже там.'}</p>
{f'''<p>В этом проекте {len(plates)} {_ru_count(len(plates), "печатный стол", "печатных стола", "печатных столов")}. При таком способе
{esc(slicer_name)} нарезает выбранный там стол: выберите стол
в слайсере, прежде чем нажать {esc(_shortcut(texts, 'slice'))}.</p>'''
 if len(plates) > 1 else ''}
<form method="post" action="/project/send">
  <button id="btn-open-slicer">Открыть в {esc(slicer_name)}</button>
</form>
<p><a class="button" href="/project/quality">Назад к редактированию</a></p>
"""
    return page("Нарезка и отправка", body, msg=msg, project=session.path.name)


def _preflight_html(warnings):
    """The 'Warnings before slicing' section of the send page."""
    if warnings is None:
        return ""
    if not warnings:
        found = ("<p>Предупреждать не о чем: поддержки соответствуют "
                 "свесам, при печати объектов по одному ничего не будет "
                 "задето, и каждый объект устойчиво стоит на столе в "
                 "пределах высоты принтера.</p>")
    else:
        items = "".join(f"<li>{esc(w['text'])}</li>" for w in warnings)
        found = f'<ul class="warnings">{items}</ul>'
    return f"""<h2>Предупреждения перед нарезкой</h2>
<p>AccessSlice проверяет это по вашим настройкам и по реальным формам
объектов, ещё до того как начнётся нарезка. Предупреждение вас не
останавливает: решаете вы.</p>
{found}"""


def render_slicing(session, job):
    """The in-app slicing progress page.

    app.js polls /api/slice and updates the live region with a
    heartbeat ("Slicing... 40 seconds elapsed."), then moves to the
    report when the engine ends. Without JavaScript the "Check
    progress" link does the same by reloading - the server redirects
    to the report once the job is over.
    """
    what = ("все столы" if job.plate == 0
            else f"Стол {job.plate}")
    body = f"""
<h1>Нарезка</h1>
<p>{esc(session.path.name)} ({esc(what)}) нарезается собственным
движком слайсера, незаметно. Одна небольшая модель занимает меньше
минуты; полный стол может занять несколько минут. Эта страница сама
сообщает о ходе работы и переходит к отчёту, когда нарезка закончится.</p>
<p id="slice-line" aria-live="polite">{esc(job.describe())}</p>
<form method="post" action="/project/slice-cancel">
  <button id="btn-slice-cancel">Отменить нарезку</button>
</form>
<p><a class="button" href="/project/slicing">Проверить ход сейчас</a></p>
"""
    return page("Нарезка", body, project=session.path.name)


def render_building(job, msg=None):
    """The new-job build's progress page (built 2026-09-26).

    A detailed model keeps the engine busy for minutes - the Skyward
    Dragon, 23 million triangles, took eight - so the build runs in
    the background and this page speaks where it is. app.js polls
    /api/build, speaks the stage and time every 15 seconds and moves
    on when the build ends; without JavaScript, "Check progress now"
    reloads and the server moves on.
    """
    body = f"""
<h1>Создание проекта</h1>
<p>AccessSlice создаёт проект из {esc(job.model_name)} собственным
движком слайсера, незаметно. Небольшая модель занимает несколько
секунд; очень подробная может занять десять минут или больше. Эта
страница сама сообщает о ходе работы и открывает проект, когда он
будет создан.</p>
<p id="build-line" aria-live="polite">{esc(job.describe())}</p>
<form method="post" action="/building/cancel">
  <button id="btn-build-cancel">Отменить создание</button>
</form>
<p><a class="button" href="/building">Проверить ход сейчас</a></p>
"""
    return page("Создание проекта", body, msg=msg)
def render_slice_report(session, job, slicer_name, msg=None,
                        texts=None, lan=None, drives=None):
    """The slice report - the headline feature no other slicer has.

    Success: print time, filament use and cost, per-feature breakdown,
    warnings, and where the printable file lives - all in words.
    Failure: the engine's own message quoted, and the reassurance that
    the project file is untouched.

    The send paths, in order (rebuilt 2026-09-07 after Edis's first
    Prusa run dead-ended in PrusaSlicer's G-code viewer): straight to
    the printer over LAN when the backend can (lan: ip, and for
    PrusaLink the key too); a copy to a USB drive (drives: what
    Windows sees right now) or any folder; the slicer's own window -
    with the PROJECT, not the sliced file, when the slicer would only
    open a viewer (texts.SLICED_OPENS_VIEWER); File Explorer with the
    file selected.
    """
    back = """
<p><a class="button" href="/project/send">Назад к нарезке и отправке</a>
<a class="button" href="/project/quality">Назад к редактированию</a></p>"""

    if job.status == "cancelled":
        body = f"""
<h1>Нарезка отменена</h1>
<p>Нарезка {esc(session.path.name)} остановлена до завершения. Файл
для печати не создан, файл проекта не изменён.</p>
{back}"""
        return page("Нарезка отменена", body, msg=msg,
                    project=session.path.name)

    if job.status != "done":
        r = job.report or {}
        problem = r.get("error_string") or r.get("problem") \
            or "Движок слайсера не указал причину."
        code = r.get("return_code")
        code_line = (f"<p>Код возврата движка: {code}.</p>"
                     if code not in (None, 0) else "")
        where = r.get("out_dir") or str(job.out_dir)
        body = f"""
<h1>Нарезка не удалась</h1>
<p>Движок слайсера не смог нарезать {esc(session.path.name)}. Его
сообщение: <strong>{esc(str(problem))}</strong></p>
{code_line}
<p>Файл проекта не изменён — попытка ничего не изменила.
Исправьте то, на что указывает сообщение (вкладка «Расположение» для
объектов вне стола, вкладка «Филаменты» для проблем с филаментом) и
нарежьте снова.</p>
<p>Захваченный вывод движка хранится в {esc(str(where))}, а попытка
записана на странице <a href="/diagnostics">Диагностика</a>.</p>
{back}"""
        return page("Нарезка не удалась", body, msg=msg,
                    project=session.path.name)

    r = job.report
    fil_names = session.settings.get("filament_settings_id") or []
    fil_costs = session.settings.get("filament_cost") or []

    # Filament lines: grams per slot, named, with cost when the preset
    # carries a price per kg.
    by_slot = {}
    for plate in r["plates"]:
        for f in plate["filaments"]:
            by_slot[f["slot"]] = by_slot.get(f["slot"], 0.0) + f["grams"]
    fil_lines, total_cost, cost_known = [], 0.0, True
    for slot in sorted(by_slot):
        grams = by_slot[slot]
        name = (fil_names[slot - 1]
                if isinstance(slot, int) and 1 <= slot <= len(fil_names)
                else "")
        line = (f"Филамент {slot}"
                + (f" ({esc(name)})" if name else "")
                + f": {grams:.1f} г")
        cost = 0.0
        try:
            cost = grams / 1000.0 * float(fil_costs[slot - 1])
        except (TypeError, ValueError, IndexError):
            cost_known = False
        if cost > 0:
            line += f", стоимость около {cost:.2f}"
            total_cost += cost
        fil_lines.append(f"<li>{line}</li>")
    cost_note = ("<li>Общая стоимость филамента: около "
                 f"{total_cost:.2f} (по цене за килограмм из пресетов "
                 "филамента)</li>"
                 if cost_known and total_cost > 0 and len(fil_lines) > 1
                 else "")

    warnings_html = "".join(
        f'<p class="unsaved-note">Предупреждение слайсера: {esc(w)}</p>'
        for w in r["warnings"])

    plate_sections = []
    for plate in r["plates"]:
        objects = ", ".join(esc(o["name"]) for o in plate["objects"]) \
            or "ничего"
        features = "".join(
            f"<li>{esc(fname)}: "
            f"{engine_driver.friendly_duration(secs)}</li>"
            for fname, secs in plate["features"])
        # Some engines (Creality) report no per-feature breakdown -
        # then the section is honestly absent, never an empty list.
        if not features and len(r["plates"]) == 1:
            continue
        heading = (f"<h2>Стол {esc(str(plate['id']))}</h2>"
                   if len(r["plates"]) > 1
                   else "<h2>Куда уходит время</h2>")
        intro = (f"<p>Время печати "
                 f"{engine_driver.friendly_duration(plate['time_s'])}, "
                 f"печатается: {objects}.</p>"
                 if len(r["plates"]) > 1 else "")
        features_html = (f'\n<ul class="summary">{features}</ul>'
                         if features else "")
        plate_sections.append(f"""
{heading}{intro}{features_html}""")

    out = job.output_file()
    out_path = esc(str(out)) if out else "(отсутствует)"
    # Direct LAN send, for backends that can talk to the printer
    # itself (the K series, the Core One over PrusaLink). Deliberately
    # the FIRST offer: no slicer window at all. The plate-empty
    # confirmation mirrors the slicer's own safety dialog, in
    # accessible form.
    lan_html = ""
    if lan is not None:
        key_html = ""
        if lan.get("needs_key"):
            key_html = f"""
  <div class="setting-row">
    <label for="printer-key">{esc(lan.get('key_label', 'Пароль'))}
    <span class="hint">{esc(lan.get('key_help', ''))}</span></label>
    <input type="text" id="printer-key" name="key"
           autocomplete="off" spellcheck="false"
           value="{esc(lan.get('key', ''))}">
  </div>"""
        lan_html = f"""
<h3>Прямо на принтер — без окна слайсера</h3>
{('<p class="unsaved-note"><strong>' + esc(lan['warning']) + '</strong></p>') if lan.get('warning') else ''}
<p>AccessSlice отправляет нарезанное задание на принтер по вашей
сети и запускает печать. Сначала та же проверка, что и в диалоге
слайсера: убедитесь руками, что печатный стол пуст —
оставшаяся деталь на столе может повредить принтер.</p>
<form method="post" action="/project/send-lan">
  <div class="setting-row">
    <label for="printer-ip">Адрес или имя принтера (по возможности
    подставляется само из записей слайсера — вводите, только если
    поле пустое; и то и другое есть на экране принтера в сетевых
    настройках, имя пишется с окончанием .local, например
    prusa-core-one.local)</label>
    <input type="text" id="printer-ip" name="ip"
           value="{esc(lan.get('ip', ''))}">
  </div>{key_html}
  <label class="radio-row"><input type="checkbox" name="plate_empty"
    value="yes"> Подтверждаю: печатный стол пуст</label>
  <p><button class="primary" id="btn-send-lan">Отправить на принтер
  и начать печать</button></p>
</form>
<p><a class="button" href="/printer">Проверить состояние принтера</a></p>"""

    # The USB drive: the path every printer has. The drives Windows
    # sees right now are offered as radio buttons; a typed folder
    # covers a drive that reports as fixed, or any other place.
    drive_rows = "".join(
        f'<label class="radio-row"><input type="radio" name="drive" '
        f'value="{esc(d["path"])}"'
        + (" checked" if i == 0 else "")
        + f"> {esc(d['text'])}</label>"
        for i, d in enumerate(drives or []))
    if drive_rows:
        drives_html = (f"<fieldset><legend>Подключённые сейчас "
                       f"USB-накопители</legend>{drive_rows}</fieldset>")
    else:
        drives_html = ("<p>Сейчас USB-накопитель не подключён. "
                       "Подключите его, затем <a href=\"/project/slice-report\">"
                       "обновите эту страницу</a>, чтобы он появился в "
                       "списке, — или укажите папку ниже.</p>")
    usb_note = (texts.usb_copy_html(esc(slicer_name))
                if texts is not None and hasattr(texts, "usb_copy_html")
                else "Файл готов, его можно печатать как есть.")
    usb_html = f"""
<h3>{'Или скопировать' if lan is not None else 'Скопировать'} на USB-накопитель</h3>
<p>AccessSlice копирует файл для печати на выбранный накопитель и
проверяет копию. {usb_note}</p>
<form method="post" action="/project/copy-usb">
  {drives_html}
  <div class="setting-row">
    <label for="copy-folder">Или папка для копирования (подойдёт и
    буква диска, например E:)</label>
    <input type="text" id="copy-folder" name="folder" value="">
    {browse_button("copy-folder", "folder", "папка")}
  </div>
  <p><button class="primary" id="btn-copy-usb">Скопировать файл
  туда</button></p>
</form>"""

    # The slicer's own window. When the slicer would open the sliced
    # file in a viewer that cannot send (PrusaSlicer), the project is
    # handed over instead and the viewer is a demoted "look only".
    opens_viewer = bool(getattr(texts, "SLICED_OPENS_VIEWER", False))
    sliced_note = (texts.send_sliced_html(esc(slicer_name))
                   if texts is not None and hasattr(texts, 'send_sliced_html')
                   else esc(slicer_name) + ' откроет его со всеми уже '
                   'заданными настройками.')
    if opens_viewer:
        slicer_html = f"""
<h3>Или отправить через {esc(slicer_name)}</h3>
<p>{sliced_note}</p>
<form method="post" action="/project/send">
  <button id="btn-open-slicer">Открыть проект в {esc(slicer_name)},
  чтобы нарезать и отправить там</button>
</form>
<form method="post" action="/project/send-sliced">
  <button id="btn-send-sliced">Только посмотреть: открыть нарезанный
  файл в просмотре G-кода {esc(slicer_name)} (отправить оттуда
  нельзя)</button>
</form>"""
    else:
        slicer_html = f"""
<h3>Или отправить через {esc(slicer_name)}</h3>
<form method="post" action="/project/send-sliced">
  <button class="primary" id="btn-send-sliced">Открыть нарезанный файл
  в {esc(slicer_name)} для отправки</button>
</form>
<p>{sliced_note}</p>"""
    body = f"""
<h1>Нарезано и готово к печати</h1>
<p>Файл {esc(session.path.name)} нарезан без ошибок за
{engine_driver.friendly_duration(job.elapsed())}.</p>
{warnings_html}
<ul class="summary">
  <li>Оценка времени печати:
      {engine_driver.friendly_duration(r['total_time_s'])}</li>
  <li>Использовано филамента: {r['total_grams']:.1f} г всего</li>
  {''.join(fil_lines)}
  {cost_note}
</ul>
{''.join(plate_sections)}
<h2>Посмотреть результат нарезки</h2>
<p><a class="button" href="/project/preview">Предпросмотр нарезки —
печать слой за слоем, словами и картинкой</a></p>
<h2>Отправить на принтер</h2>
<p>Файл для печати готов:</p>
<p><strong>{out_path}</strong></p>
<form method="post" action="/project/show-sliced">
  <button id="btn-show-sliced">Показать файл в проводнике</button>
</form>
{lan_html}
{usb_html}
{slicer_html}
<p class="hint">Каждая нарезка получает свою папку внутри папки
sliced проекта; остаются последние {engine_driver.KEEP_RUNS}.</p>
{back}"""
    return page("Нарезано и готово к печати", body, msg=msg,
                project=session.path.name)


def _minutes_words(minutes):
    if minutes is None:
        return ""
    return engine_driver.friendly_duration(minutes * 60)


def layer_sentence(facts, number):
    """One layer's facts in a sentence - the same words preview.js
    speaks when the slider moves, so both audiences read one text."""
    layer = facts["layers"][number - 1]
    text = (f"Слой {number} из {facts['layer_count']}, верх на "
            f"{layer['z']:g} мм, толщина {layer['height']:g} мм.")
    if layer.get("start_min") is not None:
        if layer["start_min"] == 0:
            text += " Начинается в начале печати."
        else:
            text += (f" Начинается примерно через {_minutes_words(layer['start_min'])} "
                     "после начала печати.")
    text += (f" Перемещений: {layer['segments']}. "
             f"Выдавливание: {toolpath.friendly_mm(layer['extrusion_mm'])}")
    if layer["features"]:
        text += " — " + ", ".join(
            f"{f['name'].lower()} {toolpath.friendly_mm(f['mm'])}"
            for f in layer["features"])
    text += f". Перемещения без выдавливания: {toolpath.friendly_mm(layer['travel_mm'])}."
    return text


def render_preview(session, entry, plates, layer_query="", msg=None,
                   sliced_name=""):
    """The sliced preview page (Phase V).

    Three states of the parse: working (the page refreshes itself
    every two seconds, no JavaScript needed), failed (the reason in
    words), ready. Ready: the facts first - layers, heights, where
    the filament goes, per layer on request - then the picture, a
    mirror of those facts with real controls (slider, number field,
    one checkbox per feature, view buttons); the canvas is hidden
    from screen readers.
    """
    name = esc(session.path.name)
    back = """
<p><a class="button" href="/project/slice-report">Назад к отчёту о
нарезке</a> <a class="button" href="/project/quality">Назад к
редактированию</a></p>"""
    plate = entry["plate"]
    plate_links = ""
    if len(plates) > 1:
        items = "".join(
            f'<li><a href="/project/preview?plate={esc(p)}"'
            + (' aria-current="page"' if p == plate else "")
            + f">Стол {esc(p)}</a></li>" for p in plates)
        plate_links = (f"<p>Столов в этом нарезанном файле: {len(plates)}; "
                       f"показан стол {esc(plate)}.</p>"
                       f'<nav aria-label="Столы в нарезанном файле">'
                       f'<ul class="tabs">{items}</ul></nav>')

    if entry["status"] == "working":
        body = f"""
<h1>Подготовка предпросмотра нарезки</h1>
<p>AccessSlice читает G-код файла {esc(sliced_name)} (стол
{esc(plate)}), чтобы посчитать слои и увидеть, куда идёт каждое
перемещение. Небольшая печать занимает несколько секунд; эта страница
обновляется сама и покажет данные, как только они будут готовы.</p>
<p aria-live="polite">Чтение ещё идёт. Эта страница проверяет снова
каждые две секунды.</p>
<p><a class="button" href="/project/preview?plate={esc(plate)}">Проверить
сейчас</a></p>
{back}"""
        return page("Подготовка предпросмотра нарезки", body, msg=msg,
                    project=session.path.name,
                    head='\n<meta http-equiv="refresh" content="2">')

    if entry["status"] != "ready":
        body = f"""
<h1>Предпросмотр нарезки подготовить не удалось</h1>
<p>Нарезанный файл {esc(sliced_name)} не удалось прочитать:
<strong>{esc(entry['error'])}</strong></p>
<p>Сама печать не затронута — файл такой, каким его записал слайсер,
а отчёт о нарезке по-прежнему верен.</p>
{back}"""
        return page("Предпросмотр нарезки", body, msg=msg,
                    project=session.path.name)

    f = entry["facts"]
    n_layers = f["layer_count"]
    try:
        chosen = int(layer_query)
    except (TypeError, ValueError):
        chosen = n_layers
    chosen = max(1, min(n_layers, chosen))
    heights = ", ".join(f"{h:g}" for h in f["layer_heights"])
    time_line = ""
    if f.get("total_min"):
        time_line = (f"<li>Вся печать занимает примерно "
                     f"{_minutes_words(f['total_min'])} (собственная "
                     "оценка движка, записанная в G-код).</li>")
    totals = "".join(
        f"<li>{esc(t['name'])}: {toolpath.friendly_mm(t['mm'])}</li>"
        for t in f["totals"])
    travel_note = ("" if f.get("travel_drawn", True) else
                   " На этой большой печати перемещения без выдавливания "
                   "на картинке не показаны (здесь они всё равно посчитаны).")
    kinds_present = {t["kind"] for t in f["totals"]}
    kind_boxes = "".join(
        f'<label class="radio-row"><input type="checkbox" '
        f'class="kind-toggle" value="{esc(k["kind"])}" checked> '
        f'<span class="swatch" style="background:{esc(k["colour"])}" '
        f'aria-hidden="true"></span>{esc(k["name"])}</label>'
        for k in f["kinds"] if k["kind"] in kinds_present)
    body = f"""
<h1>Предпросмотр нарезки — {name}</h1>
<p>Что слайсер сделал из вашего проекта, прочитано из нарезанного
файла {esc(sliced_name)}: слои и из чего состоит каждый.
Картинка ниже — только зеркало этих данных, ничего больше.
{esc(travel_note)}</p>
{plate_links}
<h2>Печать в числах</h2>
<ul class="summary">
  <li>Слоёв: {n_layers}, верхний заканчивается на {f['top_z']:g} мм.</li>
  <li>Первый слой {f['first_layer_height']:g} мм; использованные высоты
      слоя: {esc(heights)} мм.</li>
  {time_line}
  <li>Пути выдавливания: {toolpath.friendly_mm(f['extrusion_mm'])};
      перемещения без выдавливания: {toolpath.friendly_mm(f['travel_mm'])}.</li>
</ul>
<h3>Куда уходит филамент</h3>
<ul class="summary">{totals}</ul>
<h2 id="layers-heading">Слой за слоем</h2>
<form method="get" action="/project/preview" class="layer-controls">
  <input type="hidden" name="plate" value="{esc(plate)}">
  <div class="row">
    <label for="layer-number">Номер слоя (от 1 до {n_layers})</label>
    <input type="number" id="layer-number" name="layer" min="1"
           max="{n_layers}" value="{chosen}">
    <button id="btn-show-layer">Показать этот слой</button>
  </div>
</form>
<p id="layer-facts" aria-live="polite">{esc(layer_sentence(f, chosen))}</p>
<section class="view-panel" id="preview-panel" aria-labelledby="preview-heading"
         data-plate="{esc(plate)}">
  <h2 id="preview-heading">Картинка</h2>
  <p class="view-note">Все слои снизу до выбранного, каждое перемещение
  окрашено по своему типу. Ползунок и номер слоя выше — это один и тот
  же элемент управления; флажки скрывают или показывают виды
  перемещений.</p>
  <div class="layer-controls">
    <label for="layer-slider">Показаны слои снизу до слоя</label>
    <input type="range" id="layer-slider" min="1" max="{n_layers}"
           value="{chosen}" step="1">
    <label class="radio-row"><input type="checkbox" id="show-travel">
    Показывать перемещения без выдавливания (сопло движется и не
    выдавливает)</label>
    <fieldset>
      <legend>Какие перемещения показаны</legend>
      {kind_boxes}
    </fieldset>
  </div>
  <div class="view-toolbar">
    <button type="button" id="preview-fit">Показать всю печать</button>
    <button type="button" id="preview-top">Сверху</button>
    <button type="button" id="preview-front">Спереди</button>
    <button type="button" id="preview-angle">Спереди слева</button>
    <button type="button" id="preview-zoom-in">Приблизить</button>
    <button type="button" id="preview-zoom-out">Отдалить</button>
  </div>
  <div class="view-stage" id="preview-stage" aria-hidden="true"></div>
  <p class="view-status" id="preview-status" role="status"></p>
  <p class="view-note">Мышью: перетаскивание поворачивает вид, колесо
  приближает, перетаскивание правой кнопкой сдвигает.</p>
</section>
{back}"""
    return page(f"Предпросмотр нарезки — {session.path.name}", body, msg=msg,
                project=session.path.name, wide=True,
                scripts=("three.min.js", "preview.js"))


def render_printer_status(lines, ip, msg=None, live=False, control=False):
    """What the printer itself reports, read over the network.

    live: a job is running (or paused, or the printer is busy), so
    the page keeps watching: app.js asks /api/printer every half
    minute, refreshes the list, reads a short progress line into the
    polite live region, and when the job ends puts "The print has
    finished." (or stopped) into an alert region and stops. Without
    JavaScript the "Check again" link does the same by hand.
    """
    items = "".join(f"<li>{esc(line)}</li>" for line in lines)
    control_html = ""
    if control:
        control_html = ('<p><a class="button" href="/printer/control">'
                        "Управление принтером — преднагрев, филамент, "
                        "перемещения, калибровка</a> <a class=\"button\" "
                        'href="/printer/files">Файлы на принтере</a>'
                        "</p>\n")
    watch = ""
    if live:
        watch = """
<p id="printer-line" aria-live="polite" data-printer-poll="30">Эта
страница снова спрашивает принтер каждые 30 секунд, пока задание
выполняется, и читает ход вслух. Когда печать закончится, она об этом
скажет.</p>
<p id="printer-alert" role="alert"></p>"""
    body = f"""
<h1>Состояние принтера</h1>
<p>Прочитано прямо с принтера по адресу {esc(ip)} в вашей сети —
из дома ничего не уходит.</p>
<ul class="summary" id="printer-lines">{items}</ul>
{watch}
<p><a class="button primary" href="/printer">Проверить снова</a></p>
{control_html}<p><a class="button" href="/project/slice-report">Назад к отчёту о
нарезке</a></p>
<p><a class="button" href="/">Главная</a></p>
"""
    return page("Состояние принтера", body, msg=msg)


def render_handoff(session, slicer_name, when, second_window=False,
                   sliced_name=None, texts=None, device=None):
    """After launching the slicer: the quiet iteration-loop screen.

    second_window: the slicer was already open when this send happened.
    Observed with real Studio (check 6, 2026-08-31): the send opens a
    SECOND window with the fresh file while the old window keeps
    showing the previous version - so warn before anything is sliced.

    sliced_name: an already-sliced .gcode.3mf was handed over instead
    of the editable project - only the send keystroke remains.

    device: what the send did about the slicer's Device-page printer,
    or None when nothing was needed - a dict with "state" ("switched":
    the slicer was closed and its saved selection was moved to the
    project's printer; "kept": it could not be moved, so the send
    window will name the wrong printer), "printer" (the project's,
    "Bambu Lab H2C") and "other" (the one the page is on, or "").
    """
    name = esc(slicer_name)

    def text_or(fn_name, fallback="", *args):
        fn = getattr(texts, fn_name, None) if texts is not None else None
        return fn(name, *args) if fn else fallback

    device_note = ""
    if device:
        printer = esc(device.get("printer", ""))
        other = esc(device.get("other", ""))
        if device.get("state") == "switched":
            device_note = ("<p>" + text_or(
                "device_switched_html",
                f"Перед открытием {name} AccessSlice переключил в нём "
                f"принтер на {printer}.", printer) + "</p>")
        else:
            device_note = ('<p class="unsaved-note">' + text_or(
                "device_kept_html",
                f"В {name} по-прежнему "
                + (f"выбран {other}" if other else "выбран другой принтер")
                + f", а не {printer}, для которого этот проект, — "
                f"перед отправкой выберите там {printer}.",
                printer, other) + "</p>")

    second_note = ""
    if second_window:
        second_note = ('<p class="unsaved-note">'
                       + text_or("second_window_html",
                                 f"{name} уже был открыт, поэтому появилось "
                                 "второе окно со свежим файлом; закройте "
                                 "старое.")
                       + "</p>")
    waiting_line = ("Слайсер может появиться не сразу — переключайтесь "
                    "через <kbd>Alt+Tab</kbd>, пока его окно не окажется "
                    "на экране.")
    if sliced_name:
        opened = (f"<p>Открыт нарезанный файл {esc(sliced_name)} в "
                  f"{name} в {esc(when)}. {waiting_line} "
                  + text_or("handoff_sliced_html") + "</p>")
    else:
        opened = (f"<p>Открыт {esc(session.path.name)} в {name} в "
                  f"{esc(when)}. {waiting_line} "
                  + text_or("handoff_project_html") + "</p>")
    body = f"""
<h1>Проект передан в {esc(slicer_name)}</h1>{second_note}{device_note}{opened}
<p>Если печать потом нужно ещё подправить, сразу возвращайтесь:</p>
<p><a class="button primary" href="/project/quality">Снова править этот
проект</a></p>
<p><a class="button" href="/">Главная</a></p>
"""
    return page("Передано слайсеру", body, project=session.path.name)


def render_send_device_question(session, slicer_name, printer, other,
                                sliced=False, msg=None, texts=None):
    """A send that needs the slicer's Device page switched while the
    slicer is running: the switch only takes while it is closed, so
    ask - close it and switch, or open anyway and pick the printer by
    hand in the send window. Same shape as the other question pages:
    the recommended action first and focused, so Enter takes it.

    printer / other: model names ("Bambu Lab H2C"); other may be "".
    sliced: the sliced file is what is being sent (the forms post to
    send-sliced and the way back is the slice report).
    """
    name = esc(slicer_name)
    action = "/project/send-sliced" if sliced else "/project/send"
    back = ("/project/slice-report" if sliced else "/project/send")
    back_words = "отчёту о нарезке" if sliced else "нарезке и отправке"
    fn = getattr(texts, "device_question_html", None) if texts else None
    if fn:
        explain = fn(name, esc(printer), esc(other))
    else:
        on_now = (f"выбран {esc(other)}" if other
                  else "выбран другой принтер")
        explain = (f"<p>Этот проект рассчитан на {esc(printer)}, но "
                   f"{name} уже открыт, и там {on_now}. "
                   f"AccessSlice может сменить принтер, только пока {name} "
                   f"закрыт. Сначала закройте {name} (<kbd>Alt+Tab</kbd> к "
                   "его окну, затем <kbd>Alt+F4</kbd>), потом нажмите "
                   "первую кнопку.</p>")
    body = f"""
<h1>На каком принтере сейчас {name}?</h1>
{explain}
<form method="post" action="{action}">
  <input type="hidden" name="device" value="switch">
  <p><button class="primary" autofocus>{name} сейчас закрыт —
  переключить на {esc(printer)} и открыть файл</button></p>
</form>
<form method="post" action="{action}">
  <input type="hidden" name="device" value="keep">
  <p><button>Всё равно открыть файл — принтер {esc(printer)} я выберу
  в окне отправки</button></p>
</form>
<p><a class="button" href="{back}">Назад к {back_words}</a></p>
"""
    return page("Какой принтер — " + session.path.name, body, msg=msg,
                project=session.path.name)


# ------------------------------------------------- printer control
#
# The Prusa Accessible Control program's window as AccessSlice pages
# (2026-09-12): every action is a form button, every number a
# labelled field, the running command's events a list the page
# polls (app.js, /api/control) and reads into a live region.


def _num_field(field_id, name, label, value="", hint=None,
               required=False, decimal=True):
    """One labelled field, a number unless decimal=False. Free text
    on purpose (no type=number): screen readers read a text field's
    value in full, and a typed comma is read as a decimal point by
    the server."""
    hint_html = f' <span class="hint">{esc(hint)}</span>' if hint else ""
    mode = ' inputmode="decimal"' if decimal else ""
    return (f'<div class="setting-row"><label for="{field_id}">'
            f'{esc(label)}{hint_html}</label>'
            f'<input type="text" id="{field_id}" name="{esc(name)}" '
            f'value="{esc(str(value))}"{mode} size="8" '
            f'autocomplete="off"{" required" if required else ""}></div>')


def _action_form(action, label, fields_html="", cls="", note=None,
                 button_id=None):
    """One command as a form: its fields, then the button."""
    note_html = f'<p class="hint">{esc(note)}</p>' if note else ""
    ident = f' id="{esc(button_id)}"' if button_id else ""
    cls_form = ("inline-form block" if 'class="setting-row"' in fields_html
                else "inline-form")
    return (f'<form method="post" action="/printer/control/{esc(action)}" '
            f'class="{cls_form}">{fields_html}{note_html}'
            f'<button class="{cls}"{ident}>{esc(label)}</button></form>')


def _events_html(snapshot):
    if not snapshot or not snapshot.get("events"):
        return ""
    items = "".join(
        f'<li>{esc(e["when"])} {esc(e["message"])}</li>'
        for e in snapshot["events"])
    return f'<ol class="review-list" id="control-events">{items}</ol>'


def render_printer_control(ip, key_known, needs_key, status_lines,
                           status_error, snapshot, presets, snippets,
                           limits, msg=None, key_label="Пароль",
                           key_help="", features=None, mode="job",
                           cfs=None, printer_name="принтера"):
    """The control page: connection, the printer's state, the running
    command, then the command sections - print job, preheat,
    filament, move, temperature, calibration, settings, free G-code.

    status_lines / status_error: one read of the printer at page
    time (the error in words when it did not answer). snapshot: the
    running or last command's snapshot(), or None. presets: the
    preheat preset names; snippets: the ready-made command names;
    limits: the printer's limits for the hints. features: the set of
    actions this printer offers (printer_control.JOB_FEATURES or
    DIRECT_FEATURES) - a form is only shown for an action in it, and
    a section with nothing left is skipped. mode: "job" (the Core
    One: each command is a tiny job file) or "direct" (the K series:
    commands go straight over the WebSocket). cfs: the K series'
    CFS boxes as creality_lan.cfs_info gives them, or None.
    """
    features = set(features if features is not None else
                   printer_control_job_features())

    def has(*actions):
        return any(a in features for a in actions)

    def only(action, html):
        return html if action in features else ""

    def lim(name):
        lo, hi = limits.get(name, (0, 0))
        return f"от {lo:g} до {hi:g}"

    direct = mode == "direct"

    # -- connection
    key_html = ""
    if needs_key:
        key_html = f"""
  <div class="setting-row">
    <label for="control-key">{esc(key_label)}
    <span class="hint">{esc(key_help)}{' Пароль уже запомнен; оставьте поле пустым, чтобы сохранить его.' if key_known else ''}</span></label>
    <input type="text" id="control-key" name="key" autocomplete="off"
           spellcheck="false" value="">
  </div>"""
    connection_html = f"""
<h2>Подключение</h2>
<form method="post" action="/printer/connection">
  <div class="setting-row">
    <label for="control-ip">Адрес или имя принтера <span
    class="hint">И то и другое есть на экране принтера в сетевых
    настройках; имя вводится с окончанием .local, например
    prusa-core-one.local. После успешного подключения запоминается
    здесь — по имени принтера, если оно есть, чтобы найти его снова,
    когда маршрутизатор выдаст новый адрес.</span></label>
    <input type="text" id="control-ip" name="ip" value="{esc(ip)}"
           autocomplete="off" spellcheck="false">
  </div>{key_html}
  <p><button class="primary">Сохранить и проверить подключение</button></p>
</form>"""

    # -- the printer now
    if status_error:
        now_html = (f'<p class="unsaved-note"><strong>{esc(status_error)}'
                    "</strong></p>")
    else:
        items = "".join(f"<li>{esc(line)}</li>" for line in status_lines)
        now_html = f'<ul class="summary" id="printer-lines">{items}</ul>'

    # -- the running or last command
    running = bool(snapshot and snapshot.get("running"))
    if snapshot:
        head = ("Сейчас выполняется: " if running else "Последняя команда: ") \
            + snapshot["name"] + f" (начало: {snapshot['started_at']})"
        watch = ""
        if running:
            knob = ("" if direct else " Если на экране принтера вопрос, "
                    "нажмите ручку на принтере.")
            watch = f"""
<p id="control-line" aria-live="polite" data-control-poll="2">Эта
страница следит за командой каждые две секунды и читает каждый шаг
вслух.{knob}</p>
<p id="control-alert" role="alert"></p>"""
        job_html = f"<h3>{esc(head)}</h3>{watch}{_events_html(snapshot)}"
    else:
        job_html = ('<p class="hint">С запуска AccessSlice ни одной '
                    "команды не отправлено.</p>")

    preset_options = "".join(
        f'<option value="{esc(p)}">{esc(p)}</option>' for p in presets)
    snippet_options = "".join(
        f'<option value="{esc(s)}">{esc(s)}</option>' for s in snippets)

    # -- the print job now
    job_controls = ""
    if has("pause", "resume", "stop"):
        reach = ("Эти команды сразу доходят до идущей печати. "
                 "Температуры, вентиляторы, свет и скорость тоже "
                 "работают во время печати; перемещения и возврат в "
                 "начало координат требуют свободного принтера."
                 if direct else
                 "Эти команды сразу доходят до идущей печати — и только "
                 "они. Всё, что ниже, требует свободного принтера.")
        job_controls = f"""
<h2>Текущее задание печати</h2>
<p>{reach}</p>
<div class="actions">
{_action_form('pause', 'Поставить печать на паузу', button_id='btn-pause')}
{_action_form('resume', 'Продолжить печать')}
<form method="post" action="/printer/control/stop" class="inline-form">
  <label class="radio-row"><input type="checkbox" name="confirm"
    value="yes"> Подтверждаю: остановить текущую печать</label>
  <button>Остановить печать</button></form>
</div>
{only('files', '<p><a href="/printer/files">Файлы на принтере — запуск, удаление, отправка</a></p>')}"""

    # -- preheat
    preheat_html = ""
    if has("preheat", "preheat-custom", "cooldown"):
        preheat_html = f"""
<h2>Преднагрев</h2>
<div class="actions">
{only('preheat', f'''<form method="post" action="/printer/control/preheat" class="inline-form">
  <div class="setting-row"><label for="preheat-preset">Пресет</label>
  <select id="preheat-preset" name="preset">{preset_options}</select></div>
  <label class="radio-row"><input type="checkbox" name="nozzle_only"
    value="yes"> Только сопло, стол оставить холодным</label>
  <button class="primary" id="btn-preheat">Преднагрев по этому пресету</button>
</form>''')}
{only('preheat-custom', _action_form('preheat-custom', 'Преднагреть до этих значений',
              _num_field('preheat-nozzle', 'nozzle', 'Сопло, °C', hint=lim('nozzle'), required=True)
              + _num_field('preheat-bed', 'bed', 'Стол, °C (пусто — не менять)', hint=lim('bed'))
              + _num_field('preheat-chamber', 'chamber', 'Камера, °C (пусто — не менять)', hint=lim('chamber'))))}
{only('cooldown', _action_form('cooldown', 'Остывание — выключить все нагреватели и вентилятор', button_id='btn-cooldown'))}
</div>"""

    # -- filament
    filament_html = ""
    if has("load", "unload", "change", "purge", "autoload",
           "load-no-prompts", "cfs", "extrude", "retract"):
        if direct:
            note = ("<p>Загрузка и втягивание выполняют собственные "
                    "процедуры принтера из CFS или с внешней катушки; "
                    "принтер нагревается сам, насколько нужно. «Выдавить» "
                    "и «Втянуть» крутят экструдер на заданную длину при "
                    "горячем сопле.</p>")
        else:
            note = ("<p>Загрузка и выгрузка выполняют собственные "
                    "процедуры принтера и сначала нагревают его, чтобы "
                    "никто не спрашивал про преднагрев. Загрузка дважды "
                    "останавливается ради ручки на принтере («филамент "
                    "обнаружен» и после продувки); выгрузка заканчивается "
                    "сама. После любой команды с филаментом нагреватель "
                    "сопла выключается.</p>")
        cfs_html = ""
        if "cfs" in features:
            boxes = cfs or []
            slot_rows = []
            holder_rows = []
            # The K2 Plus lists two kinds of box (seen live
            # 2026-09-15): type 1 is the external spool holder with
            # the one material the printer remembers for it, type 0
            # a CFS with four slots. Shown as one row each, never as
            # a slot of the CFS - the holder's entry had read as a
            # second "Slot A".
            for box in boxes:
                holder = box.get("type") == 1
                for m in box.get("materials") or []:
                    try:
                        slot = int(m.get("id"))
                    except (TypeError, ValueError):
                        continue
                    vendor, name = m.get("vendor") or "", m.get("name") or ""
                    words = name if name.startswith(vendor) else \
                        " ".join(w for w in (vendor, name) if w)
                    kind = m.get("type") or ""
                    detail = kind + (f", {words}" if words else "")
                    if kind and m.get("color"):
                        detail += f", цвет {m['color']}"
                    if kind and m.get("percent") is not None:
                        detail += f", осталось {m['percent']} процентов"
                    if m.get("selected"):
                        detail += " (сейчас загружен)"
                    if not detail:
                        detail = "пусто"
                    hidden = (f'<input type="hidden" name="box" value="{esc(str(box.get("id", 1)))}">'
                              f'<input type="hidden" name="slot" value="{slot}">')
                    if holder:
                        holder_rows.append(
                            f"<li><strong>Держатель внешней катушки</strong>: "
                            f"{esc(detail)} — то, что принтер помнит о "
                            "катушке на держателе; если это неверно, "
                            "измените на экране принтера."
                            '<div class="actions">'
                            + _action_form('cfs-feed', 'Загрузить с внешней катушки', hidden)
                            + _action_form('cfs-retract', 'Втянуть внешнюю катушку', hidden)
                            + "</div></li>")
                        continue
                    letter = "ABCD"[slot] if 0 <= slot < 4 else str(slot)
                    slot_rows.append(
                        f"<li><strong>Слот {letter}</strong>: {esc(detail)}"
                        '<div class="actions">'
                        + _action_form('cfs-feed', f'Загрузить из слота {letter}', hidden)
                        + _action_form('cfs-retract', f'Втянуть слот {letter}', hidden)
                        + "</div></li>")
            if slot_rows or holder_rows:
                cfs_list = (f'<ul class="plain-list">'
                            f'{"".join(slot_rows + holder_rows)}</ul>')
            elif cfs is None:
                cfs_list = ('<p class="hint">Принтер не ответил на вопрос '
                            "о CFS. Нажмите «Прочитать снова», когда он "
                            "будет включён, или используйте кнопки внешней "
                            "катушки.</p>")
            else:
                cfs_list = ('<p class="hint">Принтер не сообщил о CFS.</p>')
            external = ('<input type="hidden" name="box" value="0">'
                        '<input type="hidden" name="slot" value="0">')
            external_html = "" if holder_rows else f"""
<div class="actions">
{_action_form('cfs-feed', 'Загрузить с внешней катушки', external)}
{_action_form('cfs-retract', 'Втянуть внешнюю катушку', external)}
</div>"""
            cfs_html = f"""
<h3>CFS и катушка</h3>
{cfs_list}{external_html}"""
        filament_html = f"""
<h2>Филамент</h2>
{note}{cfs_html}
<div class="actions">
{only('load', _action_form('load', 'Загрузить филамент',
              _num_field('load-filament', 'filament', 'Тип филамента (PLA, PETG…) — задаёт температуру и то, что запишет принтер', value='PLA', decimal=False)
              + _num_field('load-temp', 'temp', 'Сопло, °C (пусто — температура этого типа)', hint=lim('nozzle'))))}
{only('unload', _action_form('unload', 'Выгрузить филамент',
              _num_field('unload-temp', 'temp', 'Сопло, °C', value='215', hint=lim('nozzle'))))}
{only('change', _action_form('change', 'Сменить филамент — выгрузить, затем загрузить',
              _num_field('change-filament', 'filament', 'Тип нового филамента', value='PLA', decimal=False)
              + _num_field('change-temp', 'temp', 'Сопло, °C (пусто — температура этого типа)', hint=lim('nozzle'))))}
{only('purge', _action_form('purge', 'Продувка — протолкнуть филамент через горячее сопло',
              _num_field('purge-temp', 'temp', 'Сопло, °C', value='215', hint=lim('nozzle'))
              + _num_field('purge-length', 'length', 'Длина, мм', value='50', hint=lim('length'))))}
{only('autoload', _action_form('autoload', 'Автозагрузка — вставьте филамент, принтер втянет его'))}
{only('load-no-prompts', _action_form('load-no-prompts', 'Загрузка без вопросов — двигается только экструдер, на экране ничего не спрашивают',
              _num_field('noprompt-temp', 'temp', 'Сопло, °C', value='215', hint=lim('nozzle')),
              note='Сначала протолкните филамент до упора в шестерни. Так принтер не записывает тип филамента.'))}
{only('stuck-on', _action_form('stuck-on', 'Обнаружение застрявшего филамента: включить'))}
{only('stuck-off', _action_form('stuck-off', 'Обнаружение застрявшего филамента: выключить'))}
{only('extrude', _action_form('extrude', 'Выдавить', _num_field('extrude-length', 'length', 'Длина, мм', value='5', hint='только при горячем сопле')))}
{only('retract', _action_form('retract', 'Втянуть', _num_field('retract-length', 'length', 'Длина, мм', value='5')))}
</div>"""

    # -- move
    move_html = ""
    if has("move", "home", "park", "motors-off", "motors-on",
           "quick-stop", "goto", "zoffset"):
        move_buttons = "".join(
            f'<button name="go" value="{axis}{sign}">{axis} {word}</button>'
            for axis, minus, plus in (
                ("X", "влево", "вправо"), ("Y", "вперёд", "назад"),
                ("Z", "вниз — сопло к столу",
                 "вверх — сопло от стола, стол опускается"))
            for sign, word in (("-", minus), ("+", plus)))
        move_form = "" if "move" not in features else f"""
<form method="post" action="/printer/control/move">
<div class="setting-row"><label for="move-step">Шаг, мм
<span class="hint">{esc(lim('step'))}; обычно 0,1, 1, 10, 50 или 100</span></label>
<input type="text" id="move-step" name="step" value="10"
       inputmode="decimal" size="8"></div>
<div class="actions">{move_buttons}</div>
</form>"""
        zoffset_form = "" if "zoffset" not in features else f"""
<h3>Живой Z (подстройка первого слоя)</h3>
<p>Чуть приближает сопло к столу или отдаляет его во время печати.
Ближе — первый слой сильнее расплющивается.</p>
<form method="post" action="/printer/control/zoffset">
<div class="setting-row"><label for="zoffset-step">Шаг, мм
<span class="hint">{esc(lim('zoffset'))}; обычно 0,01</span></label>
<input type="text" id="zoffset-step" name="step" value="0.01"
       inputmode="decimal" size="8"></div>
<div class="actions"><button name="direction" value="closer">Сопло
ближе к столу</button><button name="direction"
value="farther">Сопло дальше от стола</button></div>
</form>"""
        home_form = "" if "home" not in features else """
<form method="post" action="/printer/control/home" class="inline-form block">
<p class="hint">Перед парковкой AccessSlice поднимает сопло до 5 мм,
если оно ниже: принтер паркует X и Y раньше Z, и сопло, лежащее на
столе, протянуло бы по нему. Галочка нужна только когда высоту головки
нельзя прочитать (после включения): она заменяет вашу проверку рукой.</p>
<label class="radio-row"><input type="checkbox" name="clear"
value="yes"> Сопло не касается стола (я проверил зазор рукой)</label>
<div class="actions"><button name="axes" value="" id="btn-home">В начало
координат, все оси</button><button name="axes" value="XY">В начало по X и Y</button>
<button name="axes" value="Z">В начало по Z</button></div>
</form>"""
        move_html = f"""
<h2>Перемещение</h2>
<p>Относительные шаги на величину ниже. Z — это зазор между соплом и
столом: «Z вниз» уменьшает его (на принтере с подвижным столом стол
поднимается К соплу), «Z вверх» увеличивает. Перед каждым шагом
AccessSlice читает положение головки и словами отказывается от шага,
который закончился бы ниже стола (Z 0) или пошёл бы вбок при сопле
ниже 1 мм — сам принтер разрешил бы и хуже. Чтобы дотянуться до сопла
рукой, поднимите Z на большой шаг, 100 или больше: стол опустится.</p>
{move_form}{home_form}
<div class="actions">
{only('park', _action_form('park', 'Припарковать головку'))}
{only('motors-off', _action_form('motors-off', 'Выключить моторы'))}
{only('motors-on', _action_form('motors-on', 'Включить моторы'))}
{only('quick-stop', _action_form('quick-stop', 'Быстрая остановка — прервать запланированное движение'))}
</div>
<div class="actions">
{only('goto', _action_form('goto', 'Перейти в эту точку',
              _num_field('goto-x', 'x', 'X, мм', hint=lim('x'))
              + _num_field('goto-y', 'y', 'Y, мм', hint=lim('y'))
              + _num_field('goto-z', 'z', 'Z, мм', hint=lim('z')),
              note='Оставьте ось пустой, чтобы не двигать её.'))}
</div>{zoffset_form}"""

    # -- temperature
    temperature_html = ""
    if has("nozzle", "bed", "chamber", "fan", "fan-aux", "fan-case"):
        temperature_html = f"""
<h2>Температура и вентиляторы</h2>
<div class="actions">
{only('nozzle', _action_form('nozzle', 'Задать температуру сопла', _num_field('temp-nozzle', 'temp', 'Сопло, °C', hint=lim('nozzle'), required=True)))}
{only('bed', _action_form('bed', 'Задать температуру стола', _num_field('temp-bed', 'temp', 'Стол, °C', hint=lim('bed'), required=True)))}
{only('chamber', _action_form('chamber', 'Задать температуру камеры', _num_field('temp-chamber', 'temp', 'Камера, °C', hint=lim('chamber'), required=True)))}
{only('fan', _action_form('fan', 'Задать вентилятор обдува модели' if not direct else 'Задать вентилятор модели', _num_field('fan-percent', 'percent', 'Вентилятор, проценты (0 — выключен)', hint=lim('fan'), required=True)))}
{only('fan-aux', _action_form('fan-aux', 'Задать боковой (вспомогательный) вентилятор', _num_field('fan-aux-percent', 'percent', 'Вентилятор, проценты (0 — выключен)', hint=lim('fan'), required=True)))}
{only('fan-case', _action_form('fan-case', 'Задать вентилятор корпуса', _num_field('fan-case-percent', 'percent', 'Вентилятор, проценты (0 — выключен)', hint=lim('fan'), required=True)))}
</div>"""

    # -- calibration
    calibration_html = ""
    if has("mesh-level", "z-align", "z-height", "z-probe", "shaper"):
        calibration_html = f"""
<h2>Калибровка</h2>
<div class="actions">
{only('mesh-level', _action_form('mesh-level', 'Сетка стола (сначала парковка)'))}
{only('z-align', _action_form('z-align', 'Выравнивание оси Z'))}
{only('z-height', _action_form('z-height', 'Измерить высоту Z'))}
{only('z-probe', _action_form('z-probe', 'Одиночный пробник Z'))}
{only('shaper', _action_form('shaper', 'Задать шейпер',
              '<div class="setting-row"><label for="shaper-axis">Ось</label>'
              '<select id="shaper-axis" name="axis"><option value="X">X</option>'
              '<option value="Y">Y</option></select></div>'
              + _num_field('shaper-frequency', 'frequency', 'Частота, Гц', hint=lim('frequency'), required=True)
              + _num_field('shaper-damping', 'damping', 'Демпфирование (пусто — не менять)', hint=lim('damping'))
              + _num_field('shaper-type', 'type', 'Тип фильтра от 0 до 6 (пусто — не менять)'),
              note='Затем сохраните настройки принтера, чтобы значение осталось.'))}
</div>"""

    # -- settings and lights
    settings_html = ""
    if has("beep", "lights-on", "lights-off", "save-settings",
           "reload-settings", "factory-settings", "speed", "flow"):
        factory = "" if "factory-settings" not in features else """
<form method="post" action="/printer/control/factory-settings" class="inline-form">
  <label class="radio-row"><input type="checkbox" name="confirm"
    value="yes"> Я подтверждаю: вернуть заводские настройки (подобранные значения пропадут, калибровки останутся)</label>
  <button>Вернуть заводские настройки (M502)</button></form>"""
        settings_html = f"""
<h2>Настройки принтера и свет</h2>
<div class="actions">
{only('beep', _action_form('beep', 'Сигнал — принтер звуком скажет «я здесь»', button_id='btn-beep'))}
{only('lights-on', _action_form('lights-on', 'Свет камеры включить' if not direct else 'Свет включить'))}
{only('lights-off', _action_form('lights-off', 'Свет камеры выключить' if not direct else 'Свет выключить'))}
{only('speed', _action_form('speed', 'Задать скорость печати', _num_field('speed-percent', 'percent', 'Скорость, проценты (100 — обычно)', value='100', hint=lim('percent'), required=True)))}
{only('flow', _action_form('flow', 'Задать поток', _num_field('flow-percent', 'percent', 'Поток, проценты (100 — обычно)', value='100', hint=lim('percent'), required=True)))}
{only('save-settings', _action_form('save-settings', 'Сохранить настройки принтера (M500)'))}
{only('reload-settings', _action_form('reload-settings', 'Загрузить сохранённые настройки (M501)'))}
{factory}
</div>"""

    # -- any G-code
    gcode_html = ""
    if has("gcode", "snippet"):
        how = ("Каждая строка уходит на принтер отдельной командой."
               if direct else
               "Строки выполняются одной командой, с тем же заголовком и "
               "завершением.")
        gcode_html = f"""
<h2>Произвольный G-код</h2>
<p>Для всего, чего нет среди кнопок. {how}</p>
<div class="actions">
{only('gcode', '''<form method="post" action="/printer/control/gcode" class="inline-form">
  <div class="setting-row"><label for="free-gcode">Строки G-кода, по
  одной в строке</label>
  <textarea id="free-gcode" name="gcode" rows="4" cols="40"
            spellcheck="false"></textarea></div>
  <button id="btn-gcode">Отправить эти строки</button>
</form>''')}
{only('snippet', f'''<form method="post" action="/printer/control/snippet" class="inline-form">
  <div class="setting-row"><label for="snippet">Готовые
  команды</label>
  <select id="snippet" name="snippet">{snippet_options}</select></div>
  <button>Отправить выбранную команду</button>
</form>''')}
</div>"""

    if direct:
        how_it_works = (
            "Команды идут прямо на принтер по вашей сети и "
            "срабатывают сразу; страница следит за каждой и зачитывает "
            "ответ принтера. Это первая версия для серии K: каждая "
            "кнопка описана сообществом и сверяется с ответом принтера, "
            "поэтому кнопка, которую принтер не понял, так и скажет в "
            "событиях, а не сделает вид, что всё получилось.")
    else:
        how_it_works = (
            "Каждая команда отправляется маленьким файлом задания, "
            "поэтому занимает несколько секунд и требует простаивающий "
            "принтер; страница следит за ней и говорит, когда она "
            "закончена. Если принтер задаёт вопрос на своём экране, "
            "нажмите ручку на принтере — AccessSlice не может ответить "
            "за вас.")
    body = f"""
<h1>Управление принтером</h1>
<p>Преднагрев, филамент, перемещения, температуры и другое для
{esc(printer_name)} по адресу {esc(ip) if ip else '(адреса ещё нет)'},
с этой страницы — без сенсорного экрана принтера. {how_it_works}</p>
{connection_html}
<h2>Принтер сейчас</h2>
{now_html}
<p><a class="button" href="/printer/control">Прочитать снова</a>
<a class="button" href="/printer">Страница состояния принтера</a></p>
<h2>Команда</h2>
{job_html}
{job_controls}
{preheat_html}
{filament_html}
{move_html}
{temperature_html}
{calibration_html}
{settings_html}
{gcode_html}
<p><a class="button" href="/">Главная</a></p>
"""
    return page("Управление принтером", body, msg=msg)


def printer_control_job_features():
    """The Core One's action set, for direct render calls without a
    features argument (tests)."""
    import printer_control
    return printer_control.JOB_FEATURES


def render_printer_files(ip, path, entries, msg=None):
    """The USB drive's files: start, delete, and an upload from a
    path on this PC. path: the folder shown ("" for the top)."""
    crumbs = '<a href="/printer/files">USB-накопитель</a>'
    parts = [p for p in path.split("/") if p]
    for i, part in enumerate(parts):
        sub = "/".join(parts[:i + 1])
        crumbs += (' / <a href="/printer/files?path='
                   f'{esc(urlquote(sub))}">{esc(part)}</a>')
    rows = []
    for entry in entries:
        name = entry.get("display_name") or entry.get("name") or ""
        full = entry.get("path") or f"{path}/{name}".strip("/")
        if entry.get("type") == "FOLDER":
            rows.append(f'<li><a href="/printer/files?path='
                        f'{esc(urlquote(full))}">Папка: {esc(name)}</a></li>')
            continue
        size = entry.get("size")
        size_words = (f", {int(size) // 1024} КБ" if isinstance(size, (int, float))
                      and size >= 1024 else f", {size} байт"
                      if isinstance(size, (int, float)) else "")
        rows.append(f"""<li><strong>{esc(name)}</strong>{esc(size_words)}
<form method="post" action="/printer/files/start" class="inline-form">
  <input type="hidden" name="path" value="{esc(full)}">
  <label class="radio-row"><input type="checkbox" name="plate_empty"
    value="yes"> Я проверил: печатный стол пуст</label>
  <button class="primary">Печатать {esc(name)}</button></form>
<form method="post" action="/printer/files/delete" class="inline-form">
  <input type="hidden" name="path" value="{esc(full)}">
  <label class="radio-row"><input type="checkbox" name="confirm"
    value="yes"> Я подтверждаю: удалить {esc(name)}</label>
  <button>Удалить {esc(name)}</button></form></li>""")
    listing = (f'<ul class="plain-list">{"".join(rows)}</ul>' if rows
               else "<p>Эта папка пуста.</p>")
    body = f"""
<h1>Файлы на принтере</h1>
<p>Файлы на принтере {esc(ip)}: {crumbs}</p>
{listing}
<h2>Отправить файл с этого компьютера</h2>
<form method="post" action="/printer/files/upload">
  <div class="setting-row"><label for="upload-path">Полный путь к файлу
  .gcode или .bgcode на этом компьютере</label>
  <input type="text" id="upload-path" name="file" size="60"
         autocomplete="off">
  {browse_button("upload-path", "gcode", "файл для печати")}</div>
  <input type="hidden" name="folder" value="{esc(path)}">
  <label class="radio-row"><input type="checkbox" name="start"
    value="yes"> Сразу начать печать</label>
  <label class="radio-row"><input type="checkbox" name="plate_empty"
    value="yes"> Я проверил: печатный стол пуст (нужно, чтобы начать
    сразу)</label>
  <p><button class="primary">Отправить</button></p>
</form>
<p><a class="button" href="/printer/files{('?path=' + esc(urlquote(path))) if path else ''}">Прочитать снова</a>
<a class="button" href="/printer/control">Управление принтером</a>
<a class="button" href="/">Главная</a></p>
"""
    return page("Файлы на принтере", body, msg=msg)
