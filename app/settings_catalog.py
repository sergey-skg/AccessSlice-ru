"""settings_catalog.py - plain-language knowledge about slicer settings.

Two jobs:

1. The CURATED TABS: for the most-used settings, we know a friendly name,
   a one-line explanation, a unit, and the right control type (checkbox,
   number field, dropdown with its options). These fill the Quality,
   Strength, Support and Adhesion tabs.

2. TYPE INFERENCE for the "All settings" view: every key in the project
   must be editable, including the ~500 we have no curated entry for.
   Values in a Bambu project are all strings ("0"/"1" for booleans,
   "15%" for percentages) or lists of strings (one value per filament
   slot). We render a checkbox only for keys we positively know are
   booleans; everything else gets a text field showing the exact current
   value - safe for any format the slicer uses.

A curated entry is skipped at render time if its key does not exist in
the open project, so the catalog can never break on a different printer
profile or slicer version.
"""

# ------------------------------------------------------------ curated tabs

# Each entry: (key, label, help, unit, control, options)
#   control: "number" | "text" | "checkbox" | "select"
#   options: list of (value, shown_text) for "select", else None.

QUALITY = [
    ("layer_height", "Высота слоя",
     "Толщина каждого напечатанного слоя. Меньше — точнее и медленнее.",
     "мм", "number", None),
    ("initial_layer_print_height", "Высота первого слоя",
     "Толщина самого первого слоя. Чуть толще — лучше сцепление со "
     "столом.", "мм", "number", None),
    ("seam_position", "Положение шва",
     "Где ставится начальная точка каждого слоя (видимый шов).",
     None, "select",
     [("nearest", "Ближайшее — быстрее всего"),
      ("aligned", "Выровненное — одна прямая линия шва"),
      ("back", "Сзади модели"),
      ("random", "Случайное — рассеянное, линия почти не видна")]),
    ("ironing_type", "Разглаживание",
     "Разглаживает верхние поверхности повторным проходом горячего сопла.",
     None, "select",
     [("no ironing", "без разглаживания"),
      ("top", "Все верхние поверхности"),
      ("topmost", "Только самая верхняя поверхность"),
      ("solid", "Все сплошные поверхности")]),
    ("line_width", "Ширина линии по умолчанию",
     "Ширина одной напечатанной линии. Обычно близка к размеру сопла.",
     "мм", "number", None),
    ("outer_wall_line_width", "Ширина линии внешней стенки",
     "Ширина линии видимых внешних стенок.", "мм", "number", None),
    ("inner_wall_line_width", "Ширина линии внутренней стенки",
     "Ширина линии скрытых внутренних стенок.", "мм", "number", None),
    ("top_surface_line_width", "Ширина линии верхней поверхности",
     "Ширина линии видимых верхних слоёв.", "мм", "number", None),
    ("initial_layer_line_width", "Ширина линии первого слоя",
     "Более широкая линия первого слоя лучше сцепляется со столом.",
     "мм", "number", None),
    ("elefant_foot_compensation", "Компенсация «слоновьей ноги»",
     "Сжимает первый слой внутрь, чтобы убрать расплющенный выступ.",
     "мм", "number", None),
    ("precise_outer_wall", "Точная стенка",
     "Отдаёт приоритет точным размерам внешней стенки, а не прочности "
     "между стенками.", None, "checkbox", None),
    ("wall_generator", "Генератор стенок",
     "Arachne меняет ширину линий у тонких деталей; классический режим "
     "держит её постоянной.", None, "select",
     [("classic", "Классический — постоянная ширина линий"),
      ("arachne", "Arachne — адаптивный, лучше для тонких стенок")]),
    ("only_one_wall_top", "Одна стенка на верхних поверхностях",
     "На верхних слоях печатает одну стенку, чтобы больше площади "
     "заняло гладкое заполнение.", None, "checkbox", None),
    ("detect_thin_wall", "Обнаруживать тонкие стенки",
     "Печатает стенки тоньше обычной линии там, где это нужно модели.",
     None, "checkbox", None),
    # The next five sit together on Bambu Studio's own Quality tab, in
    # this order (screenshot-verified 2026-08-26) - keep them together.
    ("only_one_wall_first_layer", "Только одна стенка на первом слое",
     "Использует только одну стенку на первом слое модели.",
     None, "checkbox", None),
    ("smooth_speed_discontinuity_area", "Сглаживание зоны скачка скорости",
     "Сглаживает резкие смены скорости между участками, которые "
     "печатаются с разной скоростью.", None, "checkbox", None),
    ("smooth_coefficient", "Коэффициент сглаживания",
     "Насколько сильно сглаживаются скачки скорости. Больше — сильнее "
     "сглаживание.", None, "number", None),
    ("reduce_crossing_wall", "Не пересекать стенки",
     "Ведёт перемещения в обход стенок, а не поперёк, чтобы меньше "
     "царапать поверхность.", None, "checkbox", None),
    ("max_travel_detour_distance", "Не пересекать стенки — максимальная длина "
     "обхода",
     "Самый длинный обход, на который может уйти перемещение, чтобы не "
     "пересечь стенку. 0 означает без ограничения. Обычное число — "
     "миллиметры; добавьте % для процента от прямого пути.", "мм или %", "text", None),
    ("xy_hole_compensation", "Компенсация размера отверстий",
     "Увеличивает (положительное значение) или уменьшает (отрицательное) "
     "отверстия в плоскости X-Y.",
     "мм", "number", None),
    ("xy_contour_compensation", "Компенсация размера контура",
     "Увеличивает или уменьшает внешний контур в плоскости X-Y.",
     "мм", "number", None),
    ("resolution", "Разрешение модели",
     "Размер деталей, ниже которого слайсер упрощает модель.",
     "мм", "number", None),
]

STRENGTH = [
    ("wall_loops", "Количество стенок",
     "Число контурных стенок вокруг каждого слоя. Больше стенок — выше "
     "прочность.", "стенок", "number", None),
    ("top_shell_layers", "Верхние сплошные слои",
     "Сплошные слои, закрывающие верх модели.", "слоёв", "number", None),
    ("bottom_shell_layers", "Нижние сплошные слои",
     "Сплошные слои под моделью.", "слоёв", "number", None),
    ("sparse_infill_density", "Плотность заполнения",
     "Какая доля внутреннего объёма заполнена. 15% подходит большинству "
     "печатей; больше — выше прочность и вес.",
     "проценты, например 15%", "text", None),
    ("sparse_infill_pattern", "Шаблон заполнения",
     "Форма, которой печатается внутреннее заполнение. При плотности "
     "90–100% используйте зигзаг или концентрический шаблон — остальные "
     "переэкструдируют сплошное заполнение.", None, "select",
     [("grid", "Сетка — быстро, прочно, по умолчанию"),
      ("gyroid", "Гироид — прочный во всех направлениях"),
      ("cubic", "Кубический"),
      ("triangles", "Треугольники"),
      ("tri-hexagon", "Три-шестиугольник"),
      ("honeycomb", "Соты — прочно, медленно"),
      ("adaptivecubic", "Адаптивный кубический — экономит материал"),
      ("supportcubic", "Опорный кубический — быстрее всего, слабый"),
      ("crosshatch", "Перекрёстная штриховка — тихая, хорошо для LIDAR"),
      ("lightning", "Молния — минимум, только держит верх"),
      ("line", "Линии"),
      ("zig-zag", "Зигзаг — правильный выбор для плотности 100%"),
      ("alignedrectilinear", "Выровненный прямолинейный"),
      ("concentric", "Концентрический — тоже подходит для плотности 100%")]),
    ("infill_direction", "Направление заполнения",
     "Угол, под которым печатаются линии заполнения.",
     "градусы", "number", None),
    ("infill_wall_overlap", "Перекрытие заполнения и стенок",
     "Насколько заполнение заходит на стенки, чтобы они сцепились.",
     "проценты, например 15%", "text", None),
    ("top_surface_pattern", "Шаблон верхней поверхности",
     "Узор линий видимых верхних слоёв.", None, "select",
     [("monotonic", "Монотонный — самый гладкий, по умолчанию"),
      ("monotonicline", "Монотонные линии"),
      ("rectilinear", "Прямолинейный"),
      ("concentric", "Концентрический")]),
    ("bottom_surface_pattern", "Шаблон нижней поверхности",
     "Узор линий нижних слоёв.", None, "select",
     [("monotonic", "Монотонный — самый гладкий, по умолчанию"),
      ("monotonicline", "Монотонные линии"),
      ("rectilinear", "Прямолинейный"),
      ("concentric", "Концентрический")]),
    ("thick_bridges", "Толстые мосты",
     "Печатает мосты более толстыми линиями: лучше держат провисание, "
     "вид грубее.", None, "checkbox", None),
    ("bridge_flow", "Поток на мостах",
     "Сколько пластика выдавливается на мостах. Меньше — меньше провисание.",
     "коэффициент, 1 — норма", "number", None),
    ("minimum_sparse_infill_area", "Минимальная площадь заполнения",
     "Участки меньше этого размера становятся сплошными вместо "
     "разреженного заполнения.",
     "квадратные мм", "number", None),
]

SUPPORT = [
    ("enable_support", "Включить поддержки",
     "Печатать опорные конструкции под свесами.", None, "checkbox", None),
    ("support_type", "Тип поддержек",
     "Древовидные поддержки меньше касаются модели и легче снимаются.",
     None, "select",
     [("normal(auto)", "Обычные, автоматически"),
      ("tree(auto)", "Древовидные, автоматически"),
      ("normal(manual)", "Обычные, только по ручной покраске"),
      ("tree(manual)", "Древовидные, только по ручной покраске")]),
    ("support_threshold_angle", "Порог угла свеса",
     "Свесы круче этого угла получают поддержки.",
     "градусы", "number", None),
    ("support_on_build_plate_only", "Поддержки только с печатного стола",
     "Никогда не выращивать поддержки поверх самой модели.",
     None, "checkbox", None),
    ("support_top_z_distance", "Верхний зазор поддержки",
     "Зазор между поддержками и моделью над ними. Больше — легче снимать, "
     "меньше — лучше поддерживает.", "мм", "number", None),
    ("tree_support_branch_diameter", "Толщина ветвей древовидных поддержек",
     "Диаметр ветвей древовидных поддержек. Толще — прочнее.",
     "мм", "number", None),
    ("tree_support_branch_angle", "Угол ветвей древовидных поддержек",
     "Насколько ветви могут наклоняться при росте.",
     "градусы", "number", None),
    ("tree_support_wall_count", "Количество стенок древовидных поддержек",
     "Число стенок каждой ветви. Больше стенок — прочнее деревья.",
     "стенок", "number", None),
    ("support_interface_top_layers", "Слои контакта поддержек",
     "Плотные слои между поддержками и моделью для более чистой "
     "нижней стороны.", "слоёв", "number", None),
    ("support_interface_bottom_layers", "Нижние слои контакта поддержек",
     "Плотные слои там, где поддержки стоят на модели.",
     "слоёв", "number", None),
    ("support_filament", "Филамент поддержек",
     "Какой филамент проекта печатает тело поддержек. 0 означает "
     "значение по умолчанию.", "номер филамента", "number", None),
    ("support_interface_filament", "Филамент контакта поддержек",
     "Какой филамент печатает плотные контактные слои. 0 означает "
     "значение по умолчанию.", "номер филамента", "number", None),
    ("support_base_pattern", "Шаблон поддержек",
     "Узор линий обычных тел поддержек.", None, "select",
     [("default", "По умолчанию"),
      ("rectilinear", "Прямолинейный"),
      ("rectilinear-grid", "Прямолинейная сетка"),
      ("honeycomb", "Соты"),
      ("lightning", "Молния — быстрее всего, меньше всего материала"),
      ("hollow", "Полый")]),
    ("support_expansion", "Расширение поддержек",
     "Расширяет каждую область поддержки наружу, чтобы опоры были прочнее.",
     "мм", "number", None),
    ("support_object_xy_distance", "Горизонтальный зазор поддержки до модели",
     "Боковой зазор между поддержками и моделью.",
     "мм", "number", None),
    ("tree_support_branch_distance", "Шаг ветвей древовидных поддержек",
     "Расстояние между кончиками ветвей там, где они встречаются с моделью.",
     "мм", "number", None),
    ("tree_support_tip_diameter", "Толщина кончиков древовидных поддержек",
     "Диаметр тонких кончиков ветвей, касающихся модели.",
     "мм", "number", None),
    ("max_bridge_length", "Максимальная длина моста",
     "Свесы, которые перекрывают большее расстояние, всё равно получают "
     "поддержки.",
     "мм", "number", None),
]

SPEED = [
    ("outer_wall_speed", "Скорость внешней стенки",
     "Скорость печати видимых внешних стенок. Медленнее — аккуратнее.",
     "мм в секунду", "number", None),
    ("inner_wall_speed", "Скорость внутренней стенки",
     "Скорость скрытых внутренних стенок.", "мм в секунду", "number", None),
    ("sparse_infill_speed", "Скорость заполнения",
     "Скорость внутреннего заполнения.", "мм в секунду", "number", None),
    ("internal_solid_infill_speed", "Скорость сплошного заполнения",
     "Скорость сплошных заполненных слоёв.",
     "мм в секунду", "number", None),
    ("top_surface_speed", "Скорость верхней поверхности",
     "Скорость видимых верхних слоёв. Медленнее — глаже.",
     "мм в секунду", "number", None),
    ("initial_layer_speed", "Скорость первого слоя",
     "Скорость первого слоя. Медленно — хорошее сцепление со столом.",
     "мм в секунду", "number", None),
    ("bridge_speed", "Скорость мостов",
     "Скорость печати через воздух.", "мм в секунду", "number", None),
    ("gap_infill_speed", "Скорость заполнения зазоров",
     "Скорость заполнения тонких зазоров.", "мм в секунду", "number", None),
    ("travel_speed", "Скорость перемещений",
     "Скорость движения без печати.", "мм в секунду", "number", None),
    ("default_acceleration", "Ускорение",
     "Как быстро принтер меняет скорость. Ниже — меньше следов "
     "звона.", "мм в секунду в квадрате", "number", None),
    ("outer_wall_acceleration", "Ускорение внешней стенки",
     "Ускорение видимых стенок. Ниже — чище поверхности.",
     "мм в секунду в квадрате", "number", None),
    ("initial_layer_acceleration", "Ускорение первого слоя",
     "Мягкое ускорение, чтобы первый слой хорошо прилип.",
     "мм в секунду в квадрате", "number", None),
    ("travel_acceleration", "Ускорение перемещений",
     "Ускорение движений без печати.",
     "мм в секунду в квадрате", "number", None),
    ("enable_overhang_speed", "Замедлять свесы",
     "Автоматически замедляет печать нависающих стенок.",
     None, "checkbox", None),
    ("small_perimeter_speed", "Скорость мелких элементов",
     "Скорость очень маленьких контуров, например отверстий. Часто это "
     "процент от скорости внешней стенки.",
     "мм в секунду или проценты", "text", None),
]

ADHESION = [
    ("brim_type", "Кайма",
     "Плоское кольцо вокруг первого слоя модели для сцепления.",
     None, "select",
     [("auto_brim", "Автоматически"),
      ("outer_only", "Только внешний край"),
      ("inner_only", "Только внутри отверстий"),
      ("outer_and_inner", "Снаружи и внутри"),
      ("brim_ears", "Только уши по углам"),
      ("no_brim", "Без каймы")]),
    ("brim_width", "Ширина каймы",
     "Насколько широко кольцо каймы.", "мм", "number", None),
    ("brim_object_gap", "Зазор каймы",
     "Небольшой зазор между каймой и моделью, чтобы она чисто "
     "отламывалась.",
     "мм", "number", None),
    ("skirt_loops", "Витки юбки",
     "Свободные витки вокруг модели, чтобы прокачать сопло.",
     "витков", "number", None),
    ("raft_layers", "Слои подложки",
     "Толстое одноразовое основание под всей моделью. 0 означает, что "
     "подложки нет.",
     "слоёв", "number", None),
    ("skirt_distance", "Расстояние юбки",
     "Зазор между витками юбки и моделью.", "мм", "number", None),
    ("skirt_height", "Высота юбки",
     "Сколько слоёв в высоту у юбки.", "слоёв", "number", None),
    ("raft_contact_distance", "Зазор подложки",
     "Зазор между подложкой и моделью, чтобы они отделялись.",
     "мм", "number", None),
    ("raft_expansion", "Расширение подложки",
     "Насколько подложка выходит за модель.", "мм", "number", None),
]

# Bambu Studio's "Others" process tab. spiral_mode's placement here is
# screenshot-verified via the 2026-08-27 tab-audit note; the remaining
# placements follow Studio's grouping by name (Special mode / Fuzzy skin
# / G-code output) and are DOCUMENTED GUESSES until the tab audit
# confirms them with Edis or screenshots.
OTHERS = [
    ("print_sequence", "Порядок печати",
     "«По слоям» печатает всё вместе; «по объектам» полностью заканчивает "
     "один объект, прежде чем начать следующий (объектам нужен зазор).",
     None, "select",
     [("by layer", "По слоям — обычный"),
      ("by object", "По объектам — по одному объекту")]),
    ("spiral_mode", "Режим спиральной вазы",
     "Печатает модель одной непрерывной спиралью из одной стенки. Только "
     "для моделей вроде ваз.", None, "checkbox", None),
    ("slicing_mode", "Режим нарезки",
     "Обычный режим подходит почти для всего. Чёт-нечёт чередует сплошное и "
     "полое для особых эффектов прозрачности; закрытие отверстий "
     "заполняет внутренние полости.", None, "select",
     [("regular", "Обычный — нормальный"),
      ("even_odd", "Чёт-нечёт"),
      ("close_holes", "Закрывать отверстия")]),
    ("timelapse_type", "Таймлапс",
     "Как принтер снимает кадры таймлапса. Плавный режим останавливается "
     "у башни очистки для каждого кадра, поэтому она нужна.",
     None, "select",
     [("0", "Традиционный"),
      ("1", "Плавный — нужна башня очистки")]),
    ("fuzzy_skin", "Нечёткая оболочка",
     "Специально делает стенки шероховатыми: текстура скрывает отпечатки "
     "пальцев.", None, "select",
     [("none", "Выключено"),
      ("external", "Только внешние стенки"),
      ("all", "Все стенки")]),
    ("fuzzy_skin_point_distance", "Расстояние между точками нечёткой оболочки",
     "Расстояние между случайными бугорками. Меньше — плотнее текстура.",
     "мм", "number", None),
    ("fuzzy_skin_thickness", "Толщина нечёткой оболочки",
     "Насколько бугорки выступают из стенки.", "мм", "number", None),
    ("exclude_object", "Разрешить пропуск объектов",
     "Записывает метки объектов в G-код, чтобы отдельные объекты можно "
     "было пропустить на экране принтера во время печати.",
     None, "checkbox", None),
    ("gcode_add_line_number", "Добавлять номера строк в G-код",
     "Нумерует каждую строку G-кода. Нужно только для отладки.",
     None, "checkbox", None),
]

# ----------------------------------------- flushing and prime tower page
#
# These keys are edited on the dedicated "Flushing and prime tower"
# page (linked from the Filaments tab), not on a curated tab. The
# matrix key holds one N x N grid of flush volumes PER EXTRUDER,
# flattened: length = extruders x filaments x filaments, diagonal 0.

FLUSH_MATRIX_KEY = "flush_volumes_matrix"
FLUSH_MULTIPLIER_KEY = "flush_multiplier"

FLUSH_TOGGLES = [
    ("flush_into_infill", "Прочистка в заполнение",
     "Использует отходы смены цвета, чтобы печатать скрытое разреженное "
     "заполнение, а не сбрасывать всю прочистку в башню очистки."),
    ("flush_into_objects", "Прочистка в объекты",
     "Использует отходы внутри целых объектов, внешний вид которых не важен."),
    ("flush_into_support", "Прочистка в поддержки",
     "Использует отходы для печати тел поддержек — их цвет не важен."),
]

PRIME_TOWER = [
    ("enable_prime_tower", "Башня очистки",
     "Жертвенная башня, на которой сопло прокачивается после каждой смены "
     "филамента. Нужна для чистых цветов и плавного таймлапса.",
     None, "checkbox", None),
    ("prime_tower_width", "Ширина башни очистки",
     "Ширина башни очистки.", "мм", "number", None),
    ("prime_tower_brim_width", "Ширина каймы башни очистки",
     "Кайма вокруг башни очистки. -1 означает автоматически.",
     "мм, -1 — автоматически", "number", None),
]

FLUSHING_PAGE_KEYS = ({FLUSH_MATRIX_KEY, FLUSH_MULTIPLIER_KEY}
                      | {k for k, _l, _h in FLUSH_TOGGLES}
                      | {e[0] for e in PRIME_TOWER})

# Per-filament list settings shown on the Filaments tab, one labelled
# field per filament slot.
FILAMENTS = [
    ("nozzle_temperature", "Температура сопла",
     "Температура печати этого филамента.", "°C"),
    ("nozzle_temperature_initial_layer", "Температура сопла первого слоя",
     "Часто чуть горячее для лучшего сцепления.", "°C"),
    ("textured_plate_temp", "Температура стола на текстурированном PEI-столе",
     "Температура печатного стола при использовании текстурированного стола.",
     "°C"),
    ("hot_plate_temp", "Температура стола на гладком горячем столе",
     "Температура печатного стола при использовании гладкого "
     "высокотемпературного стола.", "°C"),
    ("fan_max_speed", "Максимальная скорость вентилятора обдува",
     "Верхний предел вентилятора обдува.", "проценты"),
    ("fan_min_speed", "Минимальная скорость вентилятора обдува",
     "Нижний предел вентилятора обдува.", "проценты"),
    ("filament_flow_ratio", "Коэффициент потока",
     "Точно подстраивает, сколько пластика выдавливается. 1 — нейтрально.",
     "коэффициент, например 0.98"),
    ("filament_max_volumetric_speed", "Максимальная объёмная скорость",
     "Жёсткий потолок того, как быстро можно плавить этот филамент. "
     "Главный ограничитель скорости.", "кубические мм в секунду"),
    ("slow_down_layer_time", "Минимальное время слоя",
     "Слои быстрее этого времени замедляются, чтобы пластик успел остыть.",
     "секунды"),
    ("close_fan_the_first_x_layers", "Вентилятор выключен на первых слоях",
     "Держит вентилятор обдува выключенным на это число первых слоёв, "
     "чтобы лучше сцепиться со столом.",
     "слоёв"),
    ("overhang_fan_speed", "Скорость вентилятора на свесах",
     "Скорость вентилятора на свесах и мостах.", "проценты"),
    ("pressure_advance", "Опережение давления",
     "Компенсирует давление в сопле, чтобы углы были острее.",
     "коэффициент, например 0.02"),
]

TABS = [
    ("quality", "Качество", QUALITY),
    ("strength", "Прочность", STRENGTH),
    ("support", "Поддержки", SUPPORT),
    ("speed", "Скорость", SPEED),
    ("adhesion", "Адгезия", ADHESION),
    ("others", "Прочее", OTHERS),
]

# ----------------------------------------------------- all-settings typing

# Keys we positively know hold "0"/"1" booleans. Only these get a real
# checkbox in the All settings view; unknown keys stay as text fields so
# a wrong guess can never hide a value.
_CURATED_BY_KEY = {
    e[0]: e for tab in (QUALITY, STRENGTH, SUPPORT, SPEED, ADHESION,
                        OTHERS, PRIME_TOWER)
    for e in tab
}

# Every key that already has a curated home (tabs, Filaments, or the
# flushing page), so the per-tab "more settings" lists can exclude them.
CURATED_KEYS = (set(_CURATED_BY_KEY) | {e[0] for e in FILAMENTS}
                | FLUSHING_PAGE_KEYS)

KNOWN_BOOL_KEYS = {
    key for key, *_rest in _CURATED_BY_KEY.values()
    if _CURATED_BY_KEY[key][4] == "checkbox"
} | {
    "enable_prime_tower", "enable_arc_fitting", "enable_overhang_speed",
    "detect_overhang_wall", "detect_thin_wall", "detect_narrow_internal_solid_infill",
    "reduce_infill_retraction", "only_one_wall_top", "only_one_wall_first_layer",
    "enable_support", "interface_shells", "infill_combination",
    "print_sequence_one_by_one", "scan_first_layer", "slow_down_for_layer_cooling",
    "reduce_fan_stop_start_freq", "activate_air_filtration", "support_critical_regions_only",
    "exclude_object", "gcode_add_line_number", "independent_support_layer_height",
    "flush_into_infill", "flush_into_objects", "flush_into_support",
    "spiral_mode",
}


def curated_entry(key):
    """The curated (key,label,help,unit,control,options) or None."""
    return _CURATED_BY_KEY.get(key)


def control_for(key, value):
    """Best accessible control for an arbitrary key in All settings.

    Returns (control, options): "checkbox" only for known booleans,
    otherwise "text" - which safely round-trips every Bambu value format
    (numbers, percentages, expressions, names).
    """
    entry = curated_entry(key)
    if entry:
        control, options = entry[4], entry[5]
        if control == "checkbox" and str(value) not in ("0", "1"):
            return "text", None    # never misrender an odd value
        return control, options
    if key in KNOWN_BOOL_KEYS and str(value) in ("0", "1"):
        return "checkbox", None
    return "text", None


# Russian names for the words used in slicer setting identifiers.  The
# original key is deliberately kept as a secondary technical reference
# in the UI and is never changed in the project file.
_SETTING_LABEL_OVERRIDES_RU = {
    "sparse_infill_speed": "Скорость разреженного заполнения",
    "internal_solid_infill_speed": "Скорость внутреннего сплошного заполнения",
    "top_surface_speed": "Скорость верхней поверхности",
    "bottom_surface_speed": "Скорость нижней поверхности",
    "travel_speed": "Скорость перемещений без печати",
    "max_travel_speed": "Максимальная скорость перемещений",
    "default_acceleration": "Ускорение по умолчанию",
    "brim_width": "Ширина каймы",
    "skirt_loops": "Количество линий юбки",
    "support_angle": "Угол поддержек",
    "support_interface_spacing": "Расстояние между линиями контакта поддержек",
    "nozzle_diameter": "Диаметр сопла",
    "filament_diameter": "Диаметр филамента",
    "bed_temperature": "Температура стола",
    "nozzle_temperature": "Температура сопла",
}


def label_for(key):
    """Use a verified Russian label, else the source catalog's raw key."""
    entry = curated_entry(key)
    return entry[1] if entry else _SETTING_LABEL_OVERRIDES_RU.get(key, key)


# --------------------------------------------------- tab topic classifier

# Every curated tab also lists ALL remaining settings of its topic (as
# links to their edit pages), so nothing is hidden behind the curated
# selection. This classifier assigns a process-scope key to a tab by
# name. Order matters: speed words are checked before strength words so
# sparse_infill_speed lands on Speed, not Strength.

_TOPIC_RULES = [
    # Others is checked first: its topics (fuzzy skin, spiral vase,
    # timelapse, flushing, prime tower, G-code output) use words the
    # broader quality/strength needles would otherwise claim.
    ("others", ("fuzzy", "spiral", "timelapse", "exclude_object",
                "gcode_add_line_number", "print_sequence", "print_order",
                "slicing_mode", "flush_", "prime_tower", "prime_volume",
                "wipe_tower")),
    ("speed", ("_speed", "speed_", "_acceleration", "acceleration_",
               "_jerk", "jerk_", "slowdown", "slow_down")),
    ("support", ("support", "tree_", "raft_", "bridge_no_",
                 "max_bridge_length")),
    ("adhesion", ("brim", "skirt", "elefant_foot", "draft_shield")),
    ("strength", ("infill", "shell", "wall_loops", "top_surface",
                  "bottom_surface", "bridge", "anchor", "solid_")),
    ("quality", ("layer_height", "line_width", "seam", "ironing", "wall",
                 "precise", "resolution", "xy_", "gap_",
                 "detect_", "slice_", "precision", "overhang",
                 "hole_", "contour_", "corner_", "smooth", "polish",
                 "arc_fitting", "circle_", "top_", "bottom_", "only_one",
                 "initial_layer", "first_layer",
                 "z_direction", "compensation")),
]


# Keys the needle rules would misfile, pinned to the tab Bambu Studio's
# own GUI shows them on (verified against the real GUI, 2026-08-26).
# E.g. smooth_speed_discontinuity_area contains "_speed" but lives on
# Studio's Quality tab, not Speed.
_TOPIC_OVERRIDES = {
    "smooth_speed_discontinuity_area": "quality",
    "smooth_coefficient": "quality",
    "reduce_crossing_wall": "quality",
    "max_travel_detour_distance": "quality",
    "avoid_crossing_wall_includes_support": "quality",
}

# Keys Bambu Studio's GUI writes TOGETHER when a per-object infill
# density is set (verified in the 2026-08-27 specimen project): the
# skin and skeleton variants silently receive the same value.
OBJECT_COMPANION_KEYS = {
    "sparse_infill_density": ("skeleton_infill_density",
                              "skin_infill_density"),
}

# The shortlist offered up front on the per-object settings page -
# the settings Studio's own object panel surfaces most prominently.
# Only keys present in the open project with scalar values are shown;
# every other scalar key is reachable through the page's search.
OBJECT_CURATED_KEYS = (
    "sparse_infill_density", "sparse_infill_pattern", "wall_loops",
    "top_shell_layers", "bottom_shell_layers", "enable_support",
    "support_type", "support_threshold_angle", "seam_position",
    "ironing_type", "brim_type",
)

# Fields whose value is millimetres or a percentage ("mm or %" in the
# slicer GUI). A large bare number typed here triggers the same
# "Is it N% or N mm?" validation question Bambu Studio pops.
MM_OR_PERCENT_KEYS = {"max_travel_detour_distance"}


def tab_for(key):
    """Which curated tab a process-scope key belongs on, or None."""
    if key in _TOPIC_OVERRIDES:
        return _TOPIC_OVERRIDES[key]
    for tab_id, needles in _TOPIC_RULES:
        for needle in needles:
            if needle in key:
                return tab_id
    return None
