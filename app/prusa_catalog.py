"""prusa_catalog.py - plain-language names for PrusaSlicer's settings.

The same shape as settings_catalog.py (the Bambu catalog), so the
editor pages render either through session.catalog: curated tabs of
(key, label, help, unit, control, options) entries, FILAMENTS of
(key, label, help, unit), the helpers curated_entry / control_for /
label_for / tab_for, and the key sets the pages consult. Keys are
PrusaSlicer's own (its --help-fff names); every curated key is
checked against a real Core One project by the test suite, so a typo
can never hide a setting.

Placements follow PrusaSlicer's own tabs (Print Settings: Layers and
perimeters, Infill, Skirt and brim, Support material, Speed, ...;
Filament Settings; Printer Settings) as far as this app's six topic
tabs allow. Unverified against the GUI's exact page layout - the FULL
TAB AUDIT todo item owns that for every slicer.
"""

QUALITY = [
    ("layer_height", "Высота слоя",
     "Толщина каждого напечатанного слоя. Меньше — точнее и медленнее.",
     "мм", "number", None),
    ("first_layer_height", "Высота первого слоя",
     "Толщина самого первого слоя. Чуть толще — лучше сцепление со "
     "столом.", "мм", "number", None),
    ("perimeters", "Периметры (стенки)",
     "Сколько контурных линий у каждого слоя. Больше стенок — прочнее и "
     "тяжелее.", "стенок", "number", None),
    ("top_solid_layers", "Верхние сплошные слои",
     "Сплошные слои, закрывающие верх. Больше слоёв — лучше скрывают "
     "заполнение.",
     "слоёв", "number", None),
    ("bottom_solid_layers", "Нижние сплошные слои",
     "Сплошные слои снизу.", "слоёв", "number", None),
    ("seam_position", "Положение шва",
     "Где ставится начальная точка каждого слоя (видимый шов).",
     None, "select",
     [("nearest", "Ближайшее — быстрее всего"),
      ("aligned", "Выровненное — одна прямая линия шва"),
      ("rear", "Сзади — у задней стороны объекта"),
      ("random", "Случайное — рассеянное, без видимой линии")]),
    ("external_perimeters_first", "Сначала внешняя стенка",
     "Печатать внешнюю стенку раньше внутренних. Свесы лучше, стенки "
     "чуть слабее.", None, "checkbox", None),
    ("extra_perimeters_on_overhangs", "Дополнительные периметры на свесах",
     "Добавляет стенки там, где модель нависает, чтобы ничего не "
     "печаталось в воздухе.", None, "checkbox", None),
    ("thin_walls", "Обнаруживать тонкие стенки",
     "Печатает очень тонкие детали одной линией вместо того, чтобы "
     "пропускать их.", None, "checkbox", None),
    ("gap_fill_enabled", "Заполнять мелкие зазоры",
     "Заполняет узкие зазоры между стенками короткими экструзиями.",
     None, "checkbox", None),
    ("ironing", "Разглаживание",
     "Разглаживает верхнюю поверхность горячим, почти пустым проходом.",
     None, "checkbox", None),
    ("ironing_type", "Разглаживание применяется к",
     "Какие поверхности разглаживаются.", None, "select",
     [("top", "Все верхние поверхности"),
      ("topmost", "Только самая верхняя поверхность"),
      ("solid", "Все сплошные поверхности")]),
    ("avoid_crossing_perimeters", "Не пересекать стенки",
     "Ведёт перемещения вокруг стенок снаружи, чтобы меньше тянуть нити.",
     None, "checkbox", None),
    ("avoid_crossing_perimeters_max_detour", "Не пересекать стенки — максимальный обход",
     "Насколько далеко головка может идти в обход вместо того, чтобы "
     "пересекать стенку, в миллиметрах или в процентах от прямого хода.",
     "мм или %", "text", None),
    ("slice_closing_radius", "Радиус закрытия щелей при нарезке",
     "Щели модели уже этого размера закрываются при нарезке.",
     "мм", "number", None),
    ("resolution", "Разрешение нарезки",
     "Детали меньше этого размера упрощаются. 0 сохраняет всё.",
     "мм", "number", None),
    ("xy_size_compensation", "Компенсация горизонтального размера",
     "Увеличивает (положительное значение) или уменьшает (отрицательное) "
     "контур каждого слоя.",
     "мм", "number", None),
    ("arc_fitting", "Подгонка дуг",
     "Превращает короткие прямые отрезки в дуги для более гладких кривых.",
     None, "select",
     [("disabled", "Выключено"),
      ("emit_center", "Включено — дуги G2/G3")]),
]

STRENGTH = [
    ("fill_density", "Плотность заполнения",
     "Какая доля внутреннего объёма заполнена. 15% — типично; 100% — "
     "сплошное.",
     "проценты", "text", None),
    ("fill_pattern", "Шаблон заполнения",
     "Форма внутренней структуры.", None, "select",
     [("rectilinear", "Прямолинейный — быстро"),
      ("alignedrectilinear", "Выровненный прямолинейный"),
      ("grid", "Сетка — прочно, быстро"),
      ("triangles", "Треугольники"),
      ("stars", "Звёзды"),
      ("cubic", "Кубический — прочный во всех направлениях"),
      ("line", "Линия"),
      ("concentric", "Концентрический"),
      ("honeycomb", "Соты"),
      ("3dhoneycomb", "3D-соты"),
      ("gyroid", "Гироид — прочный, хорош для гибких деталей"),
      ("hilbertcurve", "Кривая Гильберта"),
      ("archimedeanchords", "Архимедовы хорды"),
      ("octagramspiral", "Спираль-октаграмма"),
      ("adaptivecubic", "Адаптивный кубический — плотнее у поверхности"),
      ("supportcubic", "Опорный кубический — лёгкий"),
      ("lightning", "Молния — быстрее всего, только держит верх")]),
    ("top_fill_pattern", "Шаблон верхней поверхности",
     "Узор линий на самом верху.", None, "select",
     [("monotonic", "Монотонный — самый гладкий"),
      ("monotoniclines", "Монотонные линии"),
      ("rectilinear", "Прямолинейный"),
      ("alignedrectilinear", "Выровненный прямолинейный"),
      ("concentric", "Концентрический"),
      ("hilbertcurve", "Кривая Гильберта"),
      ("archimedeanchords", "Архимедовы хорды"),
      ("octagramspiral", "Спираль-октаграмма")]),
    ("bottom_fill_pattern", "Шаблон нижней поверхности",
     "Узор линий на самом низу.", None, "select",
     [("monotonic", "Монотонный — самый гладкий"),
      ("monotoniclines", "Монотонные линии"),
      ("rectilinear", "Прямолинейный"),
      ("alignedrectilinear", "Выровненный прямолинейный"),
      ("concentric", "Концентрический"),
      ("hilbertcurve", "Кривая Гильберта"),
      ("archimedeanchords", "Архимедовы хорды"),
      ("octagramspiral", "Спираль-октаграмма")]),
    ("fill_angle", "Угол заполнения",
     "Направление линий заполнения.", "градусы", "number", None),
    ("infill_every_layers", "Объединять заполнение каждые",
     "Печатает заполнение не каждый слой, а через заданное число слоёв, "
     "более толстым. 1 означает каждый слой.",
     "слоёв", "number", None),
    ("infill_overlap", "Перекрытие заполнения и стенок",
     "Насколько линии заполнения заходят в стенки, в миллиметрах или "
     "процентах.",
     "мм или %", "text", None),
    ("solid_infill_below_area", "Сплошное заполнение ниже площади",
     "Малые участки меньше этого размера заполняются сплошь.",
     "квадратные мм", "number", None),
    ("bridge_flow_ratio", "Коэффициент потока на мостах",
     "Множитель экструзии для мостов. Ниже — мосты плотнее.",
     None, "number", None),
    ("thick_bridges", "Толстые мосты",
     "Печатает мосты круглыми толстыми экструзиями (классический способ).",
     None, "checkbox", None),
]

SUPPORT = [
    ("support_material", "Включить поддержки",
     "Печатать опорные конструкции под свесами.", None, "checkbox", None),
    ("support_material_auto", "Автоматические поддержки",
     "Создавать поддержки везде, где они нужны, а не только там, где "
     "покрашено.", None, "checkbox", None),
    ("support_material_threshold", "Порог угла свеса",
     "Свесы более пологие, чем этот угол от горизонтали, получают "
     "поддержки. 0 означает автоматически.", "градусы", "number", None),
    ("support_material_style", "Стиль поддержек",
     "Органические (древовидные) поддержки меньше касаются модели и "
     "легче снимаются.", None, "select",
     [("grid", "Сетка — классическая"),
      ("snug", "Облегающий — повторяет модель"),
      ("organic", "Органический — древовидный")]),
    ("support_material_buildplate_only", "Поддержки только с печатного стола",
     "Никогда не выращивать поддержки поверх самой модели.",
     None, "checkbox", None),
    ("support_material_contact_distance", "Верхний зазор поддержки",
     "Зазор между поддержками и моделью над ними. Больше — легче снимать, "
     "меньше — лучше поддерживает.", "мм", "number", None),
    ("support_material_bottom_contact_distance", "Нижний зазор поддержки",
     "Зазор между моделью и поддержками, стоящими на ней. 0 использует "
     "верхний зазор.", "мм", "number", None),
    ("support_material_pattern", "Шаблон поддержек",
     "Форма опорных колонн.", None, "select",
     [("rectilinear", "Прямолинейный"),
      ("rectilinear-grid", "Прямолинейная сетка"),
      ("honeycomb", "Соты")]),
    ("support_material_spacing", "Шаг линий поддержек",
     "Расстояние между линиями поддержек. Шире — реже и легче снимать.",
     "мм", "number", None),
    ("support_material_interface_layers", "Слои контакта поддержек",
     "Плотные слои между поддержками и моделью. Больше — более гладкая "
     "нижняя сторона.", "слоёв", "number", None),
    ("support_material_xy_spacing", "Боковой зазор поддержки до модели",
     "Боковое расстояние между поддержками и моделью, в миллиметрах или "
     "в процентах от ширины экструзии.", "мм или %", "text", None),
    ("support_material_angle", "Угол шаблона поддержек",
     "Направление линий поддержек.", "градусы", "number", None),
    ("dont_support_bridges", "Не поддерживать мосты",
     "Пусть мосты держатся сами, без поддержек.",
     None, "checkbox", None),
    ("support_tree_angle", "Угол органических ветвей",
     "Насколько ветви органических поддержек могут наклоняться при росте.",
     "градусы", "number", None),
    ("support_tree_branch_diameter", "Толщина органических ветвей",
     "Диаметр ветвей органических поддержек. Толще — прочнее.",
     "мм", "number", None),
    ("support_tree_top_rate", "Плотность органических ветвей",
     "Насколько плотно органические ветви покрывают поддерживаемую область.",
     "проценты", "text", None),
]

SPEED = [
    ("perimeter_speed", "Скорость стенок",
     "Скорость стенок.", "мм в секунду", "number", None),
    ("external_perimeter_speed", "Скорость внешней стенки",
     "Скорость внешней стенки, в миллиметрах в секунду или в процентах "
     "от скорости стенок. Медленнее — глаже.",
     "мм в секунду или %", "text", None),
    ("small_perimeter_speed", "Скорость мелких элементов",
     "Скорость крошечных контуров, в миллиметрах в секунду или в "
     "процентах от скорости стенок.",
     "мм в секунду или %", "text", None),
    ("infill_speed", "Скорость заполнения",
     "Скорость разреженного заполнения.", "мм в секунду", "number", None),
    ("solid_infill_speed", "Скорость сплошного заполнения",
     "Скорость сплошных слоёв, в миллиметрах в секунду или в процентах "
     "от скорости заполнения.",
     "мм в секунду или %", "text", None),
    ("top_solid_infill_speed", "Скорость верхней поверхности",
     "Скорость самого верхнего слоя, в миллиметрах в секунду или в "
     "процентах от скорости сплошного заполнения. Медленнее выглядит "
     "лучше.", "мм в секунду или %", "text", None),
    ("support_material_speed", "Скорость поддержек",
     "Скорость опорных конструкций.", "мм в секунду", "number", None),
    ("bridge_speed", "Скорость мостов",
     "Скорость мостов в воздухе. Медленнее — меньше провисание.",
     "мм в секунду", "number", None),
    ("gap_fill_speed", "Скорость заполнения зазоров",
     "Скорость заполнения мелких зазоров.", "мм в секунду", "number", None),
    ("travel_speed", "Скорость перемещений",
     "Скорость перемещений без выдавливания.",
     "мм в секунду", "number", None),
    ("first_layer_speed", "Скорость первого слоя",
     "Скорость всего первого слоя, в миллиметрах в секунду или в "
     "процентах. Медленнее — лучше прилипает.",
     "мм в секунду или %", "text", None),
    ("first_layer_infill_speed", "Скорость заполнения первого слоя",
     "Скорость заполнения первого слоя.", "мм в секунду или %", "text", None),
    ("max_print_speed", "Максимальная скорость печати",
     "Потолок автоматической скорости, когда скорости заданы как 0.",
     "мм в секунду", "number", None),
    ("max_volumetric_speed", "Максимальная объёмная скорость",
     "Ограничивает, сколько пластика может выдавливаться за секунду; "
     "0 означает без ограничения.",
     "кубические мм в секунду", "number", None),
    ("default_acceleration", "Ускорение по умолчанию",
     "Как быстро головка разгоняется и тормозит для всего, что не задано "
     "отдельно. 0 использует значение самого принтера.",
     "мм в секунду в квадрате", "number", None),
    ("first_layer_acceleration", "Ускорение первого слоя",
     "Ускорение первого слоя. 0 использует значение по умолчанию.",
     "мм в секунду в квадрате", "number", None),
    ("perimeter_acceleration", "Ускорение стенок",
     "Ускорение стенок. 0 использует значение по умолчанию.",
     "мм в секунду в квадрате", "number", None),
    ("infill_acceleration", "Ускорение заполнения",
     "Ускорение заполнения. 0 использует значение по умолчанию.",
     "мм в секунду в квадрате", "number", None),
    ("travel_acceleration", "Ускорение перемещений",
     "Ускорение перемещений без выдавливания. 0 использует значение "
     "по умолчанию.",
     "мм в секунду в квадрате", "number", None),
]

ADHESION = [
    ("brim_type", "Кайма",
     "Плоское кольцо вокруг первого слоя, которое удерживает углы.",
     None, "select",
     [("no_brim", "Без каймы"),
      ("outer_only", "Только внешняя кайма"),
      ("inner_only", "Только внутренняя кайма (внутри отверстий)"),
      ("outer_and_inner", "Внешняя и внутренняя кайма")]),
    ("brim_width", "Ширина каймы",
     "Насколько широко кольцо каймы.", "мм", "number", None),
    ("brim_separation", "Зазор каймы",
     "Небольшой зазор между каймой и объектом облегчает отрыв каймы.",
     "мм", "number", None),
    ("skirts", "Витки юбки",
     "Витки вокруг печати перед стартом, чтобы прокачать сопло. "
     "0 — без юбки.", "витков", "number", None),
    ("skirt_distance", "Расстояние юбки",
     "Зазор между юбкой и объектами.", "мм", "number", None),
    ("skirt_height", "Высота юбки",
     "Сколько слоёв в высоту у юбки.", "слоёв", "number", None),
    ("draft_shield", "Экран от сквозняка",
     "Превращает юбку в стену, которая закрывает печать от сквозняка.",
     None, "select",
     [("disabled", "Выключено"),
      ("limited", "До высоты юбки"),
      ("enabled", "На всю высоту")]),
    ("raft_layers", "Слои подложки",
     "Слои подложки под объектом. 0 — печать сразу на столе.",
     "слоёв", "number", None),
    ("raft_contact_distance", "Зазор подложки",
     "Зазор между подложкой и объектом.", "мм", "number", None),
    ("elefant_foot_compensation", "Компенсация «слоновьей ноги»",
     "Уменьшает контур первого слоя, чтобы компенсировать расплющенный "
     "первый слой.", "мм", "number", None),
]

OTHERS = [
    ("complete_objects", "Печатать по одному объекту",
     "Полностью заканчивает каждый объект, прежде чем начать следующий, "
     "вместо печати слой за слоем по всем объектам. Учитывайте просветы "
     "печатающей головки.", None, "checkbox", None),
    ("extruder_clearance_height", "Высота просвета печатающей головки",
     "Какой высоты может быть готовый объект, прежде чем балка "
     "печатающей головки заденет его при печати по одному объекту.",
     "мм", "number", None),
    ("extruder_clearance_radius", "Радиус просвета печатающей головки",
     "Сколько места вокруг сопла нужно печатающей головке, когда она "
     "проходит мимо готового объекта.", "мм", "number", None),
    ("spiral_vase", "Режим спиральной вазы",
     "Печатает одну непрерывную спираль внешней стенки: один объект, "
     "без заполнения и без верха.", None, "checkbox", None),
    ("wipe_tower", "Башня очистки",
     "Жертвенная башня для очистки сопла при смене филамента.",
     None, "checkbox", None),
    ("wipe_tower_width", "Ширина башни очистки",
     "Насколько широка башня очистки.", "мм", "number", None),
    ("fuzzy_skin", "Нечёткая оболочка",
     "Случайно смещает внешнюю стенку, чтобы поверхность была шероховатой и "
     "текстурной.",
     None, "select",
     [("none", "Выключено"),
      ("external", "Только внешние стенки"),
      ("all", "Все стенки")]),
    ("fuzzy_skin_thickness", "Толщина нечёткой оболочки",
     "Насколько далеко достаёт смещение.", "мм", "number", None),
    ("fuzzy_skin_point_dist", "Расстояние между точками нечёткой оболочки",
     "Расстояние между точками смещения. Меньше — грубее.",
     "мм", "number", None),
    ("gcode_label_objects", "Помечать объекты в G-коде",
     "Помечает каждый объект в G-коде, чтобы принтер мог пропустить или "
     "отменить один из них.", None, "select",
     [("disabled", "Выключено"),
      ("octoprint", "Комментарии OctoPrint"),
      ("firmware", "Для прошивки — то, что использует Core One")]),
    ("output_filename_format", "Шаблон имени выходного файла",
     "Как называется экспортируемый файл G-кода; используются заполнители "
     "в фигурных скобках.", None, "text", None),
]

# The flushing page is Bambu-specific (per-nozzle purge matrix with
# Studio's own layout); PrusaSlicer's wipe-tower purge volumes stay
# reachable through All settings. These names exist so the pages
# render, and never match a PrusaSlicer key.
FLUSH_MATRIX_KEY = "__accessslice_no_flush_matrix__"
FLUSH_MULTIPLIER_KEY = "__accessslice_no_flush_multiplier__"
FLUSH_TOGGLES = []
PRIME_TOWER = []
FLUSHING_PAGE_KEYS = set()

# Per-extruder settings shown on the Filaments tab, one field per slot:
# (key, label, help, unit). Only keys the project stores as lists.
FILAMENTS = [
    ("temperature", "Температура сопла",
     "Температура печати этого филамента.", "°C"),
    ("first_layer_temperature", "Температура сопла первого слоя",
     "Часто чуть горячее для лучшего сцепления.", "°C"),
    ("bed_temperature", "Температура стола",
     "Температура печатного стола после первого слоя.", "°C"),
    ("first_layer_bed_temperature", "Температура стола первого слоя",
     "Температура печатного стола для первого слоя.", "°C"),
    ("filament_type", "Тип филамента",
     "Название материала (PLA, PETG, ASA…).", None),
    ("filament_colour", "Цвет филамента",
     "Цвет в виде шестнадцатеричного кода, только для предпросмотра.",
     None),
    ("extrusion_multiplier", "Коэффициент потока",
     "Масштабирует, сколько пластика выдавливается. 1 — норма.", None),
    ("filament_diameter", "Диаметр филамента",
     "Номинальная толщина филамента, обычно 1.75.", "мм"),
    ("filament_max_volumetric_speed", "Максимальная объёмная скорость",
     "Сколько пластика в секунду максимум может течь этот филамент.",
     "кубические мм в секунду"),
    ("min_fan_speed", "Минимальная скорость вентилятора",
     "Вентилятор обдува на самой низкой скорости.", "проценты"),
    ("max_fan_speed", "Максимальная скорость вентилятора",
     "Вентилятор обдува на самой высокой скорости.", "проценты"),
    ("bridge_fan_speed", "Скорость вентилятора на мостах",
     "Скорость вентилятора при печати мостов.", "проценты"),
    ("disable_fan_first_layers", "Вентилятор выключен на первых слоях",
     "Сколько первых слоёв печатается с выключенным вентилятором.",
     "слоёв"),
    ("slowdown_below_layer_time", "Замедлять, если слой быстрее",
     "Слои быстрее этого времени замедляются для охлаждения.", "секунды"),
    ("min_print_speed", "Минимальная скорость печати",
     "Никогда не замедлять из-за охлаждения ниже этой скорости.",
     "мм в секунду"),
    ("filament_cost", "Стоимость филамента",
     "Цена за килограмм, для отчёта.", "за кг"),
    ("filament_density", "Плотность филамента",
     "Нужна, чтобы перевести длину в граммы.", "г на кубический см"),
    ("filament_spool_weight", "Вес катушки",
     "Вес пустой катушки.", "г"),
    ("chamber_temperature", "Температура камеры",
     "Целевая температура закрытой камеры; 0 — не задавать.",
     "°C"),
    ("idle_temperature", "Температура сопла в простое",
     "Температура сопла, пока печатает другой экструдер.", "°C"),
]

TABS = [
    ("quality", "Качество", QUALITY),
    ("strength", "Прочность", STRENGTH),
    ("support", "Поддержки", SUPPORT),
    ("speed", "Скорость", SPEED),
    ("adhesion", "Адгезия", ADHESION),
    ("others", "Прочее", OTHERS),
]

_CURATED_BY_KEY = {
    e[0]: e for tab in (QUALITY, STRENGTH, SUPPORT, SPEED, ADHESION,
                        OTHERS, PRIME_TOWER)
    for e in tab
}

CURATED_KEYS = (set(_CURATED_BY_KEY) | {e[0] for e in FILAMENTS}
                | FLUSHING_PAGE_KEYS)

KNOWN_BOOL_KEYS = {
    key for key, *_rest in _CURATED_BY_KEY.values()
    if _CURATED_BY_KEY[key][4] == "checkbox"
} | {
    "gcode_comments", "use_relative_e_distances", "use_firmware_retraction",
    "use_volumetric_e", "variable_layer_height", "thin_walls", "overhangs",
    "infill_first", "only_retract_when_crossing_perimeters",
    "interface_shells", "ooze_prevention", "wipe_tower_no_sparse_layers",
    "staggered_inner_seams", "prefer_clockwise_movements",
    "remaining_times", "silent_mode", "autoemit_temperature_commands",
    "binary_gcode", "thick_bridges", "support_material_with_sheath",
    "support_material_synchronize_layers", "dont_support_bridges",
    "external_perimeters_first", "extra_perimeters",
    "extra_perimeters_on_overhangs", "avoid_crossing_curled_overhangs",
    "avoid_crossing_perimeters", "ironing", "gap_fill_enabled",
    "complete_objects", "spiral_vase", "wipe_tower",
    "single_extruder_multi_material", "single_extruder_multi_material_priming",
    "automatic_extrusion_widths", "automatic_infill_combination",
    "enable_dynamic_overhang_speeds", "interlocking_beam",
    "wipe_tower_extensions", "support_material", "support_material_auto",
    "support_material_buildplate_only", "support_material_interface_contact_loops",
    "high_current_on_filament_swap",
}


def curated_entry(key):
    """The curated (key,label,help,unit,control,options) or None."""
    return _CURATED_BY_KEY.get(key)


def control_for(key, value):
    """Best accessible control for an arbitrary key in All settings:
    "checkbox" only for known booleans, otherwise "text"."""
    entry = curated_entry(key)
    if entry:
        control, options = entry[4], entry[5]
        if control == "checkbox" and str(value) not in ("0", "1"):
            return "text", None
        return control, options
    if key in KNOWN_BOOL_KEYS and str(value) in ("0", "1"):
        return "checkbox", None
    return "text", None


def label_for(key):
    """Plain-language label if curated, else the raw key itself."""
    entry = curated_entry(key)
    return entry[1] if entry else key


# Topic classifier for the per-tab "all other settings" lists. Order
# matters: Others and Speed words are matched before the broad
# Strength and Quality needles claim them.
_TOPIC_RULES = [
    ("others", ("wipe_tower", "fuzzy", "complete_objects",
                "extruder_clearance", "spiral", "label_objects",
                "output_filename", "post_process", "notes",
                "interlocking", "mmu_segmented", "ooze_prevention",
                "standby_temperature", "colorprint", "gcode_substitutions",
                "thumbnails")),
    ("speed", ("_speed", "speed_", "acceleration", "max_volumetric",
               "_jerk", "max_print", "slowdown", "min_print")),
    ("support", ("support", "raft_", "dont_support")),
    ("adhesion", ("brim", "skirt", "draft_shield", "elefant")),
    ("strength", ("infill", "fill_", "solid_", "bridge", "perimeters",
                  "shell", "anchor", "interface")),
    ("quality", ("layer_height", "extrusion_width", "seam", "ironing",
                 "thin_walls", "gap_fill", "resolution", "xy_size",
                 "slice_", "perimeter", "overhang", "arc_fitting",
                 "closing", "wall", "precise", "avoid_crossing",
                 "only_retract", "min_bead", "top_", "bottom_",
                 "first_layer", "compensation", "smoothing",
                 "layer_", "z_")),
]

_TOPIC_OVERRIDES = {}

OBJECT_COMPANION_KEYS = {}

# The shortlist on the per-object settings page: what PrusaSlicer's
# own right-click "Add settings" menu surfaces most prominently.
OBJECT_CURATED_KEYS = (
    "layer_height", "perimeters", "top_solid_layers",
    "bottom_solid_layers", "fill_density", "fill_pattern",
    "support_material", "support_material_threshold",
    "support_material_style", "seam_position", "ironing", "brim_type",
    "extruder",
)

# mm-or-% fields: a large bare number typed here gets the "is it N%
# or N mm?" question (PrusaSlicer's own dialog exists for these; the
# exact threshold is not public, 100 is this app's rule).
MM_OR_PERCENT_KEYS = {"avoid_crossing_perimeters_max_detour",
                      "infill_overlap", "support_material_xy_spacing"}


def tab_for(key):
    """Which curated tab a process-scope key belongs on, or None."""
    if key in _TOPIC_OVERRIDES:
        return _TOPIC_OVERRIDES[key]
    for tab_id, needles in _TOPIC_RULES:
        for needle in needles:
            if needle in key:
                return tab_id
    return None
