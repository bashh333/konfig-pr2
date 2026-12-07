# Визуализатор графа зависимостей пакетов Rust (Cargo) — Вариант 22

## 1. Общее описание

CLI-инструмент визуализации графа зависимостей для пакетного менеджера
**Rust (Cargo)**. Практическая работа №2 по дисциплине
«Конфигурационное управление», вариант №22.

- Язык: Python 3.9+, только стандартная библиотека.
- Параметры задаются в конфигурационном файле формата **TOML**.
- Данные о зависимостях берутся напрямую из HTTP Sparse Index
  crates.io (`https://index.crates.io`) — без `cargo` и сторонних
  библиотек.
- Граф строится **рекурсивным BFS** с ограничением глубины и
  обнаружением циклов.
- Результат выводится на языке диаграмм **D2**, в виде ASCII-дерева и
  картинки **SVG**.

## 2. Описание функций и настроек

### Параметры конфигурационного файла (`config.toml`)

| Параметр | Тип | Описание |
| :--- | :--- | :--- |
| `package_name` | string | имя анализируемого пакета (`serde`) |
| `repo_url` | string | URL индекса (`https://index.crates.io`) или путь к тестовому файлу |
| `test_mode` | bool | режим тестового репозитория |
| `package_version` | string | версия пакета в формате `X.Y.Z` |
| `max_depth` | int | максимальная глубина анализа (`>= 0`) |

Параметры можно разбить на секции (`[project]`, `[repository]`).

Проверки (каждая ошибка выводится как `Error: ...`, код завершения 1):
файл не существует или не читается, синтаксис TOML, отсутствующий
параметр, неверный тип, пустая строка, имя пакета недопустимого формата,
версия не вида `X.Y.Z`, `repo_url` не `http(s)://` в обычном режиме,
отрицательная глубина, несуществующий файл тестового репозитория,
пакет или версия, отсутствующие в репозитории, сетевые ошибки.

### Параметры командной строки

| Опция | Описание |
| :--- | :--- |
| `-c`, `--config` | путь к TOML-файлу (по умолчанию `config.toml`) |
| `-s`, `--stage` | этап 1–5 (по умолчанию 5) |
| `-o`, `--output` | этап 5: путь без расширения для `.d2`/`.svg` |
| `--no-open` | этап 5: не открывать картинку SVG после сохранения |

По умолчанию `--output` равен `output/<package_name>`.

### Модули и функции

* `src/config.py`
  * `parse_toml` — разбор TOML (`tomllib` или собственный парсер);
  * `validate_config` — проверка параметров;
  * `load_config` — загрузка файла.
* `src/collector.py`
  * `get_crates_io_prefix`, `build_package_url` — путь в Sparse Index;
  * `fetch_package_lines` — HTTP-запрос с повторами при сбоях сети;
  * `extract_dependencies` — обычные (`normal`, не `optional`)
    зависимости и их требования к версии;
  * `resolve_version` — выбор версии по требованию;
  * `CratesIoProvider` — источник зависимостей с выбором версии для
    каждого пакета.
* `src/semver.py`
  * `parse_requirement` — разбор требований Cargo (`^`, `~`, `=`,
    `>=`, `<`, `*`, списки через запятую);
  * `select_best` — максимальная подходящая версия.
* `src/graph.py`
  * `DependencyGraph` — граф;
  * `bfs_recursive` — рекурсивный BFS по уровням;
  * `find_cycles` — поиск циклов обходом DFS;
  * `load_test_repository` — тестовый репозиторий.
* `src/order.py`
  * `compute_loading_order` — порядок загрузки (алгоритм Кана).
* `src/visualizer.py`
  * `render_d2` — описание на языке D2;
  * `render_ascii_tree` — ASCII-дерево;
  * `render_with_d2_cli` — рендер утилитой `d2`, если она установлена.
* `src/svg_render.py`
  * `render_svg` — собственный рендер графа в SVG без внешних программ.
* `src/main.py`
  * CLI, выбор этапа, коды завершения (0 — успех, 1 — ошибка).

## 3. Сборка и тесты

Сборка не требуется, сторонние зависимости не нужны.

```bash
make test
```

```bash
./run.sh
```

`./run.sh` без аргументов — полная демонстрация всех этапов (тесты,
ошибки параметров, все тестовые графы, три реальных пакета). С
аргументами передаёт их программе: `./run.sh -c config.toml -s 4`.

## 4. Примеры использования

### Этап 1. Конфигурация

```bash
python3 -m src.main -c config.toml -s 1
```

```
package_name: serde
repo_url: https://index.crates.io
test_mode: False
package_version: 1.0.195
max_depth: 3
```

Ошибки (все случаи показывает `./run.sh`):

```
Error: Parameter 'package_name' cannot be empty
Error: Parameter 'repo_url' must be an http(s) URL when test_mode is false
Error: Parameter 'test_mode' must be a boolean
Error: Parameter 'package_version' must look like X.Y.Z, got 'latest'
Error: Parameter 'max_depth' must be >= 0, got -1
Error: Configuration file does not exist: missing.toml
```

### Этап 2. Прямые зависимости

Файл пакета в индексе находится по пути, зависящему от длины имени
(`1/a`, `2/cc`, `3/f/foo`, `se/rd/serde`). Каждая строка файла — JSON
одной версии. Для заданной версии берутся зависимости с
`kind = normal` и `optional = false` (dev- и build-зависимости и
необязательные зависимости, включаемые фичами, отбрасываются). Для
переименованных зависимостей берётся настоящее имя пакета (`package`).

```bash
python3 -m src.main -c config.toml -s 2
```

```
Direct dependencies for serde 1.0.195:
  - serde_derive =1.0.195
```

Несуществующая версия или пакет — ошибка:

```
Error: Version '9.9.9' of 'serde' not found in metadata
Error: Package not found in index (HTTP 404): https://index.crates.io/no/-s/no-such-crate-xyz
```

### Этап 3. Граф зависимостей

Граф строится рекурсивным BFS: один вызов `bfs_recursive` обрабатывает
один уровень и рекурсивно вызывается для следующего, пока не достигнута
`max_depth`. Каждый пакет раскрывается один раз, поэтому циклы не
приводят к бесконечному обходу.

**Версии транзитивных пакетов.** Корневой пакет берётся в версии из
конфигурации. Для каждой зависимости из индекса читается требование
(`req`, например `^1.0.63`) и выбирается максимальная опубликованная
(не отозванная, не pre-release) версия, удовлетворяющая требованию, как
Cargo делает при создании нового `Cargo.lock`.

**Циклы** ищутся отдельным обходом DFS: ребро в вершину, находящуюся на
текущем пути, замыкает цикл. Общая зависимость двух пакетов (ромб) —
не цикл.

**Ошибки.** Если не удалось получить зависимости корневого пакета, это
ошибка (код 1). Ошибка на транзитивном пакете выводится как
предупреждение, обход продолжается.

#### Тестовый режим

При `test_mode = true` параметр `repo_url` — путь к файлу, где пакеты
названы большими латинскими буквами (`#` — комментарий):

```
A -> B, C
B: D
```

Пакет, упомянутый только как зависимость, считается листом. Файлы в
`test_data/`:

| Файл | Случай |
| :--- | :--- |
| `linear.txt` | цепочка A→B→C→D (демонстрация `max_depth`) |
| `branching.txt` | ромб: B и C зависят от D (не цикл) |
| `cyclic.txt` | цикл A→B→C→A и общий лист D |
| `self_loop.txt` | самозависимость A→A и цикл B↔C |
| `missing.txt` | пакет B без описания (лист) |

```bash
./run.sh -c docs/examples/test_cyclic.toml -s 3
```

```
Graph nodes (4): ['A', 'B', 'C', 'D']
  A -> ['B', 'D']
  B -> ['C']
  C -> ['A', 'D']
  D -> []
Cycle detected: A -> B -> C -> A
```

Для `linear.txt` с `max_depth = 2`:

```
Graph nodes (3): ['A', 'B', 'C']
  A -> ['B']
  B -> ['C']
  C -> []
Cycles detected: none
```

### Этап 4. Порядок загрузки

Порядок, в котором пакеты должны загружаться (собираться): каждый пакет
идёт после всех своих зависимостей. Алгоритм Кана: сначала пакеты без
зависимостей, затем те, чьи зависимости уже загружены; среди
равноправных — по алфавиту. Рёбра, замыкающие цикл, пропускаются, о
чём выводится предупреждение.

Ромб (`branching.txt`):

```
Loading order (dependencies first):
  1. E
  2. D
  3. B
  4. C
  5. A
```

Самозависимость и цикл (`self_loop.txt`):

```
Loading order (dependencies first):
  1. C
  2. B
  3. A
Warning: cycles detected, cycle-closing edges ignored:
  ignored edge A -> A
  ignored edge C -> B
```

Реальный пакет (`serde 1.0.195`):

```bash
python3 -m src.main -c config.toml -s 4
```

```
Loading order (dependencies first):
  1. unicode-ident
  2. proc-macro2
  3. quote
  4. syn
  5. serde_derive
  6. serde
```

#### Сравнение с Cargo

В Cargo порядок загрузки — это порядок компиляции пакетов. Его можно
увидеть, собрав пакет в один поток:

```bash
docker run --rm rust:1.75 sh -c 'cargo new -q demo && cd demo \
  && cargo add -q serde@=1.0.195 --features derive \
  && cargo build -j1 2>&1 | grep Compiling'
```

Cargo печатает строки `Compiling <пакет> v<версия>` в порядке сборки.
Пакеты из графа инструмента (`unicode-ident`, `proc-macro2`, `quote`,
`syn`, `serde_derive`, `serde`) идут в нём в том же отношении
«зависимость раньше зависимого», что и в выводе этапа 4.

Расхождения и их причины:

- **Фичи.** Без `--features derive` Cargo собирает только `serde`:
  `serde_derive` подключён в индексе через
  `[target.'cfg(any())'.dependencies]` — условие, которое никогда не
  выполняется (приём для согласования версий). Инструмент не вычисляет
  `cfg`-выражения и показывает такую зависимость.
- **Параллельность.** Cargo собирает независимые пакеты параллельно,
  их порядок не определён однозначно; инструмент упорядочивает их по
  алфавиту. Обязательное условие «зависимость раньше зависимого»
  выполняется в обоих случаях.
- **Build-скрипты.** Cargo дополнительно компилирует и запускает
  `build.rs` (у `proc-macro2`, `serde`), инструмент build-зависимости
  не учитывает.
- **Версии.** Cargo выбирает одну совместимую версию пакета на весь
  граф и фиксирует её в `Cargo.lock`; инструмент берёт максимальную
  версию по требованию первого (в порядке BFS) зависимого пакета.
- **Циклы.** В реальном Cargo циклы между обычными зависимостями
  запрещены; в тестовых графах инструмент разрывает цикл и
  предупреждает об этом.

### Этап 5. Визуализация

Этап 5 выводит на экран описание графа на языке D2 и ASCII-дерево и
сохраняет файлы:

1. `<output>.d2` — описание графа на языке D2 (у узлов подписаны
   выбранные версии, корень выделен цветом, рёбра циклов — красным
   пунктиром);
2. `<output>.svg` — изображение графа, которое строит сам инструмент
   (`src/svg_render.py`): столбцы по расстоянию от корня, рёбра через
   несколько столбцов — дугой сверху, циклы — красной дугой снизу;
3. `<output>.d2.svg` — изображение, построенное официальной утилитой
   [D2](https://d2lang.com), если `d2` установлена
   (`brew install d2`); иначе шаг пропускается.

После сохранения картинка `<output>.svg` сразу открывается в программе
по умолчанию (обычно в браузере), а в консоли печатаются полные пути к
файлам. Чтобы картинка не открывалась, добавьте `--no-open`.

Файлы в `output/` в репозиторий не добавляются (`.gitignore`), примеры
лежат в `docs/examples/`.

Тестовый граф с циклом (`docs/examples/test_cyclic.toml`):

```
=== D2 Diagram Output ===
direction: right
"A": "A"
"B": "B"
"C": "C"
"D": "D"
"A".style.fill: "#87ceeb"
"A".style.stroke: "#1e90ff"
"A" -> "B"
"A" -> "D"
"B" -> "C"
"C" -> "A": (cycle) {style.stroke: red; style.stroke-dash: 3; style.bold: true}
"C" -> "D"
=== ASCII tree ===
A
├── B
│   └── C
│       ├── A (cycle)
│       └── D
└── D
```

![test_cyclic](docs/examples/test_cyclic.svg)

#### Примеры для трёх пакетов

```bash
python3 -m src.main -c docs/examples/serde.toml -s 5 -o docs/examples/serde
python3 -m src.main -c docs/examples/serde_json.toml -s 5 -o docs/examples/serde_json
python3 -m src.main -c docs/examples/clap.toml -s 5 -o docs/examples/clap
```

**serde 1.0.195**

```
"serde" -> "serde_derive"
"serde_derive" -> "proc-macro2"
"serde_derive" -> "quote"
"serde_derive" -> "syn"
"proc-macro2" -> "unicode-ident"
"quote" -> "proc-macro2"
"syn" -> "proc-macro2"
"syn" -> "unicode-ident"
```

```
serde
└── serde_derive
    ├── proc-macro2
    │   └── unicode-ident
    ├── quote
    │   └── proc-macro2 (see above)
    └── syn
        ├── proc-macro2 (see above)
        └── unicode-ident
```

![serde](docs/examples/serde.svg)

**serde_json 1.0.108**

```
serde_json
├── itoa
├── ryu
└── serde
    └── serde_core
        └── serde_derive
            ├── proc-macro2
            │   └── unicode-ident
            ├── quote
            │   └── proc-macro2 (see above)
            └── syn
                ├── proc-macro2 (see above)
                └── unicode-ident
```

![serde_json](docs/examples/serde_json.svg)

**clap 4.4.18**

```
clap
└── clap_builder
    ├── anstyle
    └── clap_lex
```

![clap](docs/examples/clap.svg)

Полные `.d2`-файлы — в `docs/examples/`. Версии транзитивных пакетов
выбираются по текущему состоянию индекса, поэтому со временем могут
меняться.

#### Сравнение со штатным инструментом `cargo tree`

```bash
docker run --rm rust:1.75 sh -c 'cargo new -q demo && cd demo \
  && cargo add -q serde_json@=1.0.108 && cargo tree -e normal'
```

`cargo tree` печатает дерево `serde_json → itoa, ryu, serde, ...` с
версиями из `Cargo.lock`; пакеты, уже показанные выше, помечаются
`(*)`.

Расхождения и их причины:

- **`cfg`-зависимости.** `cargo tree` показывает зависимости только для
  текущей платформы и отбрасывает `cfg(any())`, поэтому у `serde` нет
  ветки `serde_derive`. Инструмент строит обобщённый граф для всех
  платформ.
- **Фичи по умолчанию.** `cargo tree` включает необязательные
  зависимости, активированные фичами по умолчанию; инструмент берёт
  только обязательные (`optional = false`).
- **Повторы.** `cargo tree` повторно встреченный пакет помечает `(*)`,
  инструмент — `(see above)`; в D2/SVG каждый пакет — один узел.
- **Версии.** `cargo tree` показывает версии из `Cargo.lock` с учётом
  объединения версий, инструмент — максимальные версии по требованиям.
- **Глубина.** Инструмент ограничен `max_depth`, `cargo tree` по
  умолчанию показывает граф целиком (аналог — `--depth N`).

## 5. Структура репозитория

```
src/          исходный код
tests/        модульные тесты (make test)
test_data/    тестовые репозитории
docs/examples конфигурации и результаты этапа 5 для трёх пакетов
config.toml   конфигурация по умолчанию
run.sh        демонстрация / запуск, Makefile — тесты
```
