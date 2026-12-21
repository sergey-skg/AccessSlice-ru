"""usbcopy.py - the printable file onto a USB drive, without a file
manager.

Built 2026-09-07 after Edis's first real Prusa run: the report named
the file's path, but finding that path in File Explorer and getting
the file onto a drive was the hard part - and the slicer's own window
was no help (PrusaSlicer opens the sliced file in a viewer that
cannot send). This module lists the removable drives Windows sees
right now, copies the file to the chosen one (or to any folder the
user types), and verifies the copy by size. Nothing here runs except
from the user's own button press.

Windows facts, via ctypes on kernel32 (no third-party modules):
GetLogicalDrives is a bitmask of drive letters; GetDriveTypeW answers
2 (DRIVE_REMOVABLE) for USB sticks and SD cards; GetVolumeInformationW
fails for a card reader with no card in it, which is how empty
readers are skipped; GetDiskFreeSpaceExW gives the free space. Some
large USB disks report as fixed (3) - the "type a folder" field
covers them.
"""

import ctypes
import shutil
import subprocess
import sys
from pathlib import Path

from errors import ProjectError

DRIVE_REMOVABLE = 2


def _ru_word(n, one, few, many):
    """Russian agreement: 1 байт, 2 байта, 5 байт; fractions use few."""
    try:
        number = abs(float(n))
    except (TypeError, ValueError):
        return many
    if number != number or number == float("inf"):
        return many
    if abs(number - round(number)) > 1e-6:
        return few
    n_abs = int(round(number))
    n10, n100 = n_abs % 10, n_abs % 100
    if n10 == 1 and n100 != 11:
        return one
    if 2 <= n10 <= 4 and not 12 <= n100 <= 14:
        return few
    return many


def _friendly_size(n):
    for unit in ("байт", "КБ", "МБ", "ГБ", "ТБ"):
        if n < 1024 or unit == "ТБ":
            return (f"{n:.0f} {unit}" if unit == "байт"
                    else f"{n:.1f} {unit}")
        n /= 1024.0
    return f"{n:.1f} ТБ"


def removable_drives():
    """[{"path": "E:\\\\", "label": "PRUSA", "free": bytes,
    "text": "E: (PRUSA, 14.2 GB free)"}, ...] for every removable
    drive with a volume in it; [] off Windows or when none is in."""
    if sys.platform != "win32":
        return []
    try:
        k = ctypes.windll.kernel32
        mask = k.GetLogicalDrives()
    except (AttributeError, OSError):
        return []
    found = []
    for i in range(26):
        if not mask & (1 << i):
            continue
        root = f"{chr(65 + i)}:\\"
        try:
            if k.GetDriveTypeW(root) != DRIVE_REMOVABLE:
                continue
            label = ctypes.create_unicode_buffer(261)
            fs = ctypes.create_unicode_buffer(261)
            if not k.GetVolumeInformationW(root, label, 261, None, None,
                                           None, fs, 261):
                continue  # a reader with nothing in it
            free = ctypes.c_ulonglong(0)
            total = ctypes.c_ulonglong(0)
            k.GetDiskFreeSpaceExW(root, ctypes.byref(free),
                                  ctypes.byref(total), None)
        except OSError:
            continue
        name = label.value.strip()
        text = f"{root[:2]} ({name + ', ' if name else ''}" \
               f"{_friendly_size(free.value)} свободно)"
        found.append({"path": root, "label": name, "free": free.value,
                      "text": text})
    return found


def copy_to(out, target, extract=None):
    """Copy the printable file to the folder `target`; the copied
    Path. extract: an optional (path) -> (entry name, bytes) that
    unpacks the plain G-code from a container file, for printers
    that want that from a drive (the K series)."""
    out = Path(out)
    folder = Path(target)
    if not folder.is_dir():
        raise ProjectError(
            f"{target} сейчас не является существующей папкой. Если это "
            "USB-накопитель, проверьте, что он подключён, затем обновите "
            "эту страницу, чтобы список был свежим. Ничего не скопировано.")
    if extract is not None:
        _entry, data = extract(out)
        name = out.name
        for suffix in (".gcode.3mf", ".3mf"):
            if name.endswith(suffix):
                name = name[:-len(suffix)] + ".gcode"
                break
        dest = folder / name
        try:
            dest.write_bytes(data)
        except OSError as e:
            raise ProjectError(f"Не удалось записать {dest}: {e}")
        expected = len(data)
    else:
        dest = folder / out.name
        try:
            shutil.copy2(out, dest)
        except OSError as e:
            raise ProjectError(f"Не удалось скопировать в {dest}: {e}")
        expected = out.stat().st_size
    try:
        actual = dest.stat().st_size
    except OSError as e:
        raise ProjectError(f"Копию в {dest} не удалось проверить: {e}")
    if actual != expected:
        raise ProjectError(
            f"Копия в {dest} занимает {actual} {_ru_word(actual, 'байт', 'байта', 'байт')}, "
            f"а файл — {expected} {_ru_word(expected, 'байт', 'байта', 'байт')}. "
            "Возможно, накопитель заполнен. Удалите "
            "неполную копию и попробуйте другой накопитель.")
    return dest


def after_copy_note(target):
    """What to say after a copy: the eject reminder for drives."""
    t = str(target).strip()
    if len(t) <= 3 and t[1:2] == ":":
        return ("Извлеките накопитель, прежде чем вытаскивать его, чтобы "
                "копия на нём была полной: в проводнике выберите "
                "накопитель и команду «Извлечь» в его контекстном "
                "меню (клавиша приложения) или значок «Безопасное "
                "извлечение устройства» (Safely Remove Hardware) в области "
                "уведомлений (клавиша Windows + B открывает её). Затем "
                "подключите накопитель к принтеру.")
    return "Файл полный и готов к печати как есть."


def reveal(path):
    """Open File Explorer with the file selected."""
    path = Path(path)
    if sys.platform != "win32":
        raise ProjectError("Показ файла в диспетчере файлов работает "
                           "только в Windows; путь указан выше.")
    try:
        subprocess.Popen(["explorer.exe", f"/select,{path}"])
    except OSError as e:
        raise ProjectError(f"Не удалось открыть проводник ({e}). "
                           f"Файл находится здесь: {path}.")
