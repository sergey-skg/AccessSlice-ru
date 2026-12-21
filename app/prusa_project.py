"""prusa_project.py - a live editing session on a PrusaSlicer project.

PrusaProjectSession is ProjectSession with the FORMAT swapped out:
the settings entry is INI-style text (prusa_format), per-object data
lives in Slic3r_PE_model.config, there is exactly one build plate
and no filament-to-nozzle map. Everything else - staging, the review
tab, the save pipeline with backup and restore, the stale-file guard,
transforms, auto-orient, auto-arrange, per-object overrides, presets
- is the proven base class, unchanged. What this file overrides is
exactly what the base class reads or writes in Bambu's own shape.

Per-extruder settings are lists here too (prusa_format splits them),
so the Filaments tab and the per-slot editors work unchanged; a Core
One project simply has one slot everywhere.
"""

import shutil
from pathlib import Path
import xml.etree.ElementTree as ET
import zipfile

import edit_bambu_3mf as engine
import prusa_catalog
import prusa_compat
import prusa_format
import prusa_profiles
from errors import ProjectError
from slicer_project import ProjectSession


def _ru_word(n, one, few, many):
    """1 объект, 2 объекта, 5 объектов; дробные — как «2»."""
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


class PrusaProjectSession(ProjectSession):

    # The keys the 100%-infill question works on (base: Bambu's).
    PATTERN_KEY = "fill_pattern"
    DENSITY_KEY = "fill_density"
    SOLID_PATTERN = "rectilinear"
    # Infill patterns PrusaSlicer prints correctly at 100% density; its
    # GUI pops the same "switch to rectilinear?" question for the rest.
    SOLID_OK_PATTERNS = {"rectilinear", "alignedrectilinear", "concentric",
                         "monotonic", "monotoniclines", "line"}

    _OBJECT_META_NOT_SETTINGS = {"name", "extruder"}
    supports_plates = False   # one bed
    # PrusaSlicer keeps pauses in its own file and shape
    # (Prusa_Slicer_custom_gcode_per_print_z.xml); not offered yet.
    supports_layer_events = False

    def __init__(self, path, slicer_exe=None):
        super().__init__(path, slicer_exe=slicer_exe,
                         profiles_mod=prusa_profiles,
                         compat_mod=prusa_compat,
                         catalog_mod=prusa_catalog)

    # ---------------------------------------------------------- loading

    def _load(self):
        try:
            self.entries = engine.load_entries(self.path)
        except Exception as e:
            raise ProjectError(
                f"Не удалось прочитать файл как архив 3MF: {e}")
        self._shape_cache = {}
        self._preflight_cache = {}
        for entry in (engine.MODEL_ENTRY, prusa_format.CONFIG_ENTRY,
                      prusa_format.MODEL_CONFIG_ENTRY):
            if entry not in self.entries:
                raise ProjectError(
                    f"В этом файле нет {entry}, поэтому это не сохранённый "
                    "проект PrusaSlicer (в обычной модели 3MF нет "
                    "настроек внутри). Откройте модель в PrusaSlicer, "
                    "один раз сохраните проект (Ctrl+S) и попробуйте "
                    "снова — или начните с файла модели на главной.")
        try:
            self.model_xml = self.entries[engine.MODEL_ENTRY].decode("utf-8")
            self.ms_xml = self.entries[
                prusa_format.MODEL_CONFIG_ENTRY].decode("utf-8")
            config_text = self.entries[
                prusa_format.CONFIG_ENTRY].decode("utf-8")
        except UnicodeDecodeError as e:
            raise ProjectError(
                "Текстовая запись внутри этого проекта повреждена "
                f"(недействительный UTF-8: {e}). Откройте модель в "
                "PrusaSlicer и сохраните проект снова, чтобы получить "
                "чистый файл.")
        self.config_header, self.settings = prusa_format.parse_config(
            config_text)
        if not self.settings:
            raise ProjectError(
                "В записи настроек этого проекта нет настроек, "
                "поэтому это не обычный проект PrusaSlicer. Сохраните "
                "проект из PrusaSlicer один раз и попробуйте снова.")
        try:
            st = self.path.stat()
            self._loaded_stat = (st.st_mtime_ns, st.st_size)
        except OSError:
            self._loaded_stat = None
        self._structure_check()

    def _structure_check(self):
        notes = []
        self.application = (prusa_format.generator_line(self.config_header)
                            or "(неизвестная программа)")
        caution = self._compat.unverified_note(self.application,
                                               "Этот проект")
        if caution:
            notes.append("Примечание к проекту: " + caution)
        if (self.slicer_exe
                and self._profiles.library_root(self.slicer_exe) is None):
            notes.append(
                "Примечание к проекту: библиотека пресетов PrusaSlicer "
                "не найдена, поэтому смена пресетов недоступна. Один раз "
                "запустите мастер настройки PrusaSlicer (Configuration "
                "Wizard) или проверьте путь к слайсеру в «Настройках».")
        items = list(engine.find_items(self.model_xml))
        malformed = sum(1 for _id, nums in items if len(nums) < 12)
        if malformed:
            notes.append(
                f"Примечание к проекту: не удалось прочитать положение "
                f"{malformed} "
                f"{_ru_word(malformed, 'объекта', 'объектов', 'объектов')}. "
                "Они не появятся на вкладке «Расположение».")
        if not items:
            notes.append(
                "Примечание к проекту: в этом проекте не найдено "
                "печатаемых объектов — вкладка «Расположение» и "
                "настройки отдельных объектов будут пустыми.")
        multi = [e["name"] for e in prusa_format.object_entries(
            self.ms_xml).values() if e["instances"] > 1]
        if multi:
            notes.append(
                "Примечание к проекту: " + ", ".join(multi)
                + (" печатается" if len(multi) == 1 else " печатаются")
                + " в нескольких копиях (экземплярах); AccessSlice "
                "читает и перемещает только первую копию.")
        if not self.settings.get("printer_settings_id"):
            notes.append(
                "Примечание к проекту: проект не называет свой принтер, "
                "поэтому списки пресетов нельзя отфильтровать по вашей "
                "машине.")
        self.structure_notes = notes

    # ---------------------------------------------------------- objects

    def objects(self):
        """All printable objects: id, name, centre, extruder. With
        several instances of one object, the first item counts."""
        meta = prusa_format.object_entries(self.ms_xml)
        result, seen = [], set()
        for objectid, nums in engine.find_items(self.model_xml):
            if len(nums) < 12 or objectid in seen:
                continue
            seen.add(objectid)
            entry = meta.get(objectid, {})
            result.append({
                "id": objectid,
                "name": entry.get("name") or f"объект {objectid}",
                "x": nums[9], "y": nums[10], "z": nums[11],
                "extruder": entry.get("overrides", {}).get("extruder"),
            })
        return result

    def object_overrides(self, objectid):
        entry = prusa_format.object_entries(self.ms_xml).get(objectid)
        if not entry:
            return {}
        return {k: v for k, v in entry["overrides"].items()
                if k not in self._OBJECT_META_NOT_SETTINGS}

    # ----------------------------------------------------------- plates

    def plates(self):
        """PrusaSlicer has one bed; every object lives on it."""
        return [{
            "id": "1", "name": "Bed", "locked": False,
            "object_ids": [o["id"] for o in self.objects()],
            "print_sequence": None, "spiral_mode": None,
        }]

    def plate_grid(self):
        return {"stride": 0.0, "cols": 1, "reliable": True}

    def plate_origin(self, plate_id):
        return (0.0, 0.0)

    def stage_replate(self, objectid, target_plate_id):
        raise ProjectError(
            "В проекте PrusaSlicer один стол, поэтому переносить некуда.")

    def planned_layout(self):
        return {"1": (0.0, 0.0)}

    def _build_import_source(self, model_path, exe):
        import prusa_newjob
        target = self._staging_dir() / (
            f"import-{Path(model_path).stem}-{len(self.pending)}.3mf")
        prusa_newjob.create_project(exe, self.path, [model_path], target)
        return target

    def _apply_new_plates(self, ms_xml):
        return ms_xml, {}

    def _apply_plate_shifts(self, model_xml):
        return model_xml

    def _apply_object_ops(self, entries, model_xml, ms_xml, slot_to_id):
        """Copies, removals and imports for the inline-mesh format."""
        import object_ops
        t = {"entries": entries, "model": model_xml, "ms": ms_xml}
        names = {o["id"]: o["name"] for o in self.objects()}
        for c in self.pending:
            if c["kind"] == "copy":
                copy_names = c.get("names") or [
                    f"{names.get(c['objectid'], 'object')} (copy {k})"
                    for k in range(1, c["count"] + 1)]
                t, new_ids = object_ops.copy_prusa(
                    t, t, c["objectid"], c["count"],
                    lambda k, ns=copy_names: ns[k - 1])
                ox, oy = c["offset"]
                for oid, (_key, cx, cy) in zip(new_ids, c["placements"]):
                    t["model"] = object_ops.set_item_translation(
                        t["model"], oid, cx - ox, cy - oy)
            elif c["kind"] == "remove":
                t = object_ops.remove_prusa(t, c["objectid"])
            elif c["kind"] == "add_model":
                src_session = self._open_source(Path(c["source"]))
                src = {"entries": src_session.entries,
                       "model": src_session.model_xml,
                       "ms": src_session.ms_xml}
                for sid, name, off, (_key, cx, cy) in zip(
                        c["source_ids"], c["names"], c["offsets"],
                        c["placements"]):
                    t, new_ids = object_ops.copy_prusa(
                        t, src, sid, 1, lambda k, n=name: n)
                    t["model"] = object_ops.set_item_translation(
                        t["model"], new_ids[0], cx - off[0], cy - off[1])
        return t["entries"], t["model"], t["ms"]

    def filament_map(self, plate_id=None):
        return None, []

    def stage_filament_map(self, new_map, plate_id=None):
        raise ProjectError(
            "В проектах PrusaSlicer нет сопоставления филамента с соплом.")

    def plate_size(self):
        return prusa_format.bed_size(self.settings)

    def _front_left_keepout(self):
        return None

    def filament_count(self):
        for key in ("filament_settings_id", "filament_type",
                    "nozzle_diameter", "temperature"):
            value = self.settings.get(key)
            if isinstance(value, list) and value:
                return len(value)
        return 1

    def filament_names(self):
        ids = self.effective_setting("filament_settings_id") or []
        types = self.effective_setting("filament_type") or []
        count = max(len(ids), len(types), 1)
        names = []
        for i in range(count):
            label = ids[i] if i < len(ids) else ""
            ftype = types[i] if i < len(types) else ""
            names.append(label or ftype or f"Филамент {i + 1}")
        return names

    def summary(self):
        lines = []
        objs = self.objects()
        n_obj = len(objs)
        lines.append(
            f"{n_obj} {_ru_word(n_obj, 'объект', 'объекта', 'объектов')}: "
            + ", ".join(o["name"] for o in objs))
        printer = self.settings.get("printer_settings_id")
        staged = self.staged_preset("machine")
        if staged and staged != printer:
            lines.append(f"Принтер: {staged} (подготовлено, не сохранено)")
        elif printer:
            lines.append(f"Принтер: {printer}")
        profile = self.settings.get("print_settings_id")
        staged = self.staged_preset("process")
        if staged and staged != profile:
            lines.append(
                f"Профиль печати: {staged} (подготовлено, не сохранено)")
        elif profile:
            lines.append(f"Профиль печати: {profile}")
        size = self.plate_size()
        if size:
            lines.append(f"Стол: {size[0]:g} на {size[1]:g} мм")
        return lines

    # ------------------------------------------------------- questions

    def infill_conflict(self):
        density = str(self.effective_setting(self.DENSITY_KEY) or "")
        pattern = str(self.effective_setting(self.PATTERN_KEY) or "")
        try:
            dense = float(density.rstrip("% "))
        except ValueError:
            return None
        if dense >= 100 and pattern and pattern not in self.SOLID_OK_PATTERNS:
            return {"pattern": pattern, "density": density}
        return None

    def default_infill_density(self):
        name = (self.staged_preset("process")
                or self.settings.get("print_settings_id"))
        if name and self.slicer_exe:
            try:
                resolved = self._profiles.resolve_preset(
                    self.slicer_exe, "process", name)
                value = resolved.get(self.DENSITY_KEY)
                if value:
                    return str(value)
            except self._profiles.ProfileError:
                pass
        return "15%"

    # ---------------------------------------------------------- saving

    def _apply_object_setting(self, ms_xml, change):
        try:
            return prusa_format.set_object_metadata(
                ms_xml, change["objectid"], change["key"], change["new"])
        except KeyError:
            raise ProjectError(
                f"У объекта {change['objectid']} нет блока настроек в "
                "этом проекте — сохраните его из PrusaSlicer один раз "
                "и попробуйте снова.")

    def save(self):
        """The base class's safe save, writing PrusaSlicer's entries:
        the INI-style settings text and the model config XML. No
        changed-settings bookkeeping exists in this format - the
        values in the file are the truth."""
        if not self.pending:
            return ["Нет изменений для сохранения."]
        self._ensure_fresh("saving")

        model_xml = self.model_xml
        ms_xml = self.ms_xml
        settings = {k: (list(v) if isinstance(v, list) else v)
                    for k, v in self.settings.items()}
        n = self.filament_count()
        diff = [set() for _ in range(n + 2)]   # unused bookkeeping shape

        for change in self.pending:
            if change["kind"] == "setting":
                settings[change["key"]] = change["new"]
            elif change["kind"] == "preset":
                self._apply_preset(settings, diff, n, change)
            elif change["kind"] in ("move", "rotate", "scale", "tilt",
                                    "stretch", "orient"):
                model_xml = self._apply_transform_change(model_xml, change)
            elif change["kind"] == "extruder":
                ms_xml = self._apply_extruder(ms_xml, change)
            elif change["kind"] == "object_setting":
                ms_xml = self._apply_object_setting(ms_xml, change)
            elif change["kind"] in ("copy", "remove", "add_model"):
                continue  # applied together below
            else:
                raise ProjectError(
                    f"Подготовленное изменение вида {change['kind']} "
                    "нельзя записать в проект PrusaSlicer.")

        entries, model_xml, ms_xml = self._apply_object_ops(
            dict(self.entries), model_xml, ms_xml, {})
        entries[engine.MODEL_ENTRY] = model_xml.encode("utf-8")
        entries[prusa_format.MODEL_CONFIG_ENTRY] = ms_xml.encode("utf-8")
        entries[prusa_format.CONFIG_ENTRY] = prusa_format.serialise_config(
            self.config_header, settings).encode("utf-8")

        backup = self._write_backup("save")
        try:
            engine.save_entries(self.path, entries)
        except OSError as e:
            try:
                shutil.copy2(backup, self.path)
                restored = ("Исходный файл восстановлен из резервной "
                            "копии, ничего не потеряно.")
            except OSError:
                restored = (f"Восстановить резервную копию тоже не "
                            f"удалось — последняя хорошая версия всё ещё "
                            f"лежит в папке резервных копий как "
                            f"{backup.name}.")
            raise ProjectError(
                f"Не удалось записать файл проекта ({e}). Если он открыт "
                "в PrusaSlicer, закройте его там и сохраните снова. "
                + restored)
        problems = self._verify(list(entries.keys()), len(settings))
        if problems:
            shutil.copy2(backup, self.path)
            raise ProjectError(
                "Проверка не пройдена, поэтому исходный файл восстановлен "
                "без изменений. Проблемы: " + "; ".join(problems))

        count = len(self.pending)
        for change in self.pending:
            self._drop_import_source(change)
        self.pending = []
        self._load()
        return [
            f"Сохранено и проверено: {count} "
            f"{_ru_word(count, 'изменение', 'изменения', 'изменений')} "
            f"записано в {self.path.name}.",
            f"Предыдущая версия хранится в папке резервных копий как "
            f"{backup.name} — см. вкладку «Резервные копии».",
        ]

    def _verify(self, expected_names, expected_keys):
        """Structural check of the written file: entries unchanged,
        both XML entries well-formed, the settings text readable with
        every key still present."""
        problems = engine.verify(self.path, expected_names)
        try:
            with zipfile.ZipFile(self.path) as z:
                try:
                    ET.fromstring(z.read(prusa_format.MODEL_CONFIG_ENTRY))
                except ET.ParseError as e:
                    problems.append(
                        f"{prusa_format.MODEL_CONFIG_ENTRY} — "
                        f"некорректный XML: {e}")
                _header, settings = prusa_format.parse_config(
                    z.read(prusa_format.CONFIG_ENTRY).decode("utf-8"))
                if len(settings) != expected_keys:
                    problems.append(
                        f"{prusa_format.CONFIG_ENTRY} при повторном "
                        f"чтении содержит {len(settings)} "
                        f"{_ru_word(len(settings), 'настройку', 'настройки', 'настроек')} "
                        f"вместо {expected_keys}")
        except Exception as e:
            problems.append(f"не удалось перечитать проект: {e}")
        return problems

