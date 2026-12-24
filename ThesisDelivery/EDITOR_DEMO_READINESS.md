# DSim: готовність демонстрації в Unreal Editor

Стан: 24.12.2026. Локальна гілка `demo/editor-thesis-2026`; базова заморожена ревізія `57dfd5876f2b70bedadd1bc12e7a841b723e6079` (`thesis-2026-final`). Карту `Content/Maps/L_TestMap.umap` не змінено; SHA-256 `7842558569847F16E67B879580BB9CCB48E78F676201FDEDDA934A9D21FC3772`.

## Що реально реалізовано

`ADSimSimulationManager` тепер має опційні поля `DSim|Defense Demo` в Details. `EditorDemoMode=Disabled` залишає історичний шлях без змін. У PIE/Standalone `BeginPlay` застосовує пресет до ігрової копії актора. Кнопка `ApplyEditorDemoPreset` у Details лише перевіряє конфігурацію і не змінює заморожену карту. Для демонстрації потрібно задати новий `RunId`, тому що ручний запуск відхиляє існуючий каталог Run.

Режими: `SingleIndependent`, `FourIndependent`, `SharedQ`, `FrozenSharedQ`. Перші два використовують **наявні legacy 2D-компоненти** карти. На чотирьох парах порядок такий: Episodic return, TD Q-Learning, SARSA, Double Q-Learning. Це незалежні моделі, а не чотири Pair-0 tactical adapters з однаковим state encoding. Останні залишаються однопарними експериментальними режимами. `SharedQ` має одну таблицю і episode-boundary barrier для 1/2/4 пар; `FrozenSharedQ` оцінює завантажену таблицю без оновлень на Pair 0. PPO запускається через зовнішній Python/Gym backend.

Годинник має `Ordinary` з `EditorDemoTimeScale`, `PacedFixedStep` і `UncappedFixedStep` при 30–120 Hz. Фіксовані режими відхиляють TimeScale ≠ 1. Uncapped відхиляється у PIE, використовується лише в Standalone для діагностики; попередня фізична валідація не дозволяє назвати його еквівалентним paced Medium. Менеджер зберігає і відновлює попередні `GEngine` fixed-frame, `FApp` fixed-step/delta та world time dilation після завершення експерименту або `EndPlay`. Перед запуском відхиляються змішані legacy Shared-Q/benchmark/tactical CLI прапорці.

## Фактичні короткі UE-прогони

Усі Run нижче є локальними діагностиками, збереженими в `Saved/Experiments/Run_<id>/`; логи `Saved/Logs/DSim_Cpp_<id>.log`. Вони виконані з робочого дерева розробки після збірки; manifest Git SHA називає базовий коміт, тому **не слід** використовувати їх як чисті наукові результати фінальної ревізії.

| RunId | Режим | Арени | Природні епізоди | Дії / Q-оновлення | Перевірка |
|---|---|---:|---:|---:|---|
| 12300 | baseline без demo flag | 3 | 3 | 63 / — | очікування 4 пар не виконано; діагностичний failure |
| 12301 | SingleIndependent | 1 | 1 | 18 / окрема legacy модель | smoke PASS |
| 12303 | FourIndependent, save enabled | 4 | 4 | 243 / окремі legacy моделі | 4 окремі `training_ep_001.json`, PASS |
| 12304 | SharedQ, ordinary | 4 | 4 | 71 / 71 | 1 barrier, policy v1, independent contract PASS |
| 12305 | SharedQ, paced 60 Hz | 1 | 1 | 21 / 21 | fixed-step mismatch 0, contract PASS |
| 12306 | SharedQ, paced 60 Hz | 2 | 2 | 32 / 32 | fixed-step mismatch 0, contract PASS |
| 12307 | FrozenSharedQ, paced 60 Hz | 1 | 1 | 43 / 0 | до/після той самий Q hash, contract PASS |
| 12308 | SharedQ, uncapped Standalone | 1 | 1 | 83 / 83 | mismatch 0, contract PASS; діагностично |
| 12309 | SharedQ, paced 60 Hz, чистий `e046dd6` | 4 | 4 | 76 / 76 | mismatch 0, reward 0 unattributed, contract PASS |
| 12310 | SharedQ, interval 2, diagnostic | — | — | — | runner не передав 2 епізоди у preset; відхилено, сирий failure збережено |
| 12311 | SharedQ, paced 60 Hz, interval 2 | 2 | 4 | 125 / 125 | 1 barrier, mismatch 0, reward 0 unattributed, contract PASS |
| 12312 | SharedQ, paced 60 Hz, чистий `7ad5a01` | 4 | 4 | 58 / 58 | 1 barrier, mismatch 0, reward 0 unattributed, contract PASS |

Run_12302 також завершив чотири епізоди, але без увімкненого збереження моделей; Run_12303 підтверджує його. Для Run_12303 у `run_summary.json` чотири алгоритми, 2 GoalReached і 2 BotKilledByDrone. Для Run_12304 у `run_summary.json` 71 прийнятий/виконаний/закомічений перехід і `UnattributedRewardTotal=0`. Контракти перевірено через `Python/DSimBridge/shared_q_contract.py` на Runs 12304–12309, 12311 і 12312. `Run_12307` має `GlobalQUpdates=0` і однаковий `InitialQHashSHA1`/`FinalQHashSHA1`. Run_12311 підтверджує нове поле інтервалу синхронізації: `SynchronizationIntervalPerArena=2`, один barrier після двох природних епізодів кожної пари. Run_12312 перевірено вже з чистого поточного C++ коміту.

## Обмеження та ручна перевірка

- Ці smoke запущено в `UnrealEditor-Cmd` як Standalone game-world. **Візуальний PIE через панель Details ще слід перевірити вручну** за інструкцією `EDITOR_DEMO_GUIDE_UA.md`; знімки екрана не створені.
- Ручне збереження пресетів безпосередньо у `L_TestMap` не потрібне і небажане. Поля Details задають перед запуском; карту не зберігати після демонстрації, якщо вона позначена dirty через зміну властивостей актора.
- Тривалість епізодів, активація `AttackDive V2`, фізична тактична обстановка та Reward/Observation v2 для **чотирьох незалежних legacy** алгоритмів не є тотожними затвердженому Pair-0 TacticalMediumV2 протоколу. Не представляти цей демо-запуск як порівняльний науковий експеримент.
- Пресет Shared-Q використовує синхронізацію по завершених епізодах з інтервалом `EditorDemoSyncEpisodes` (1..5, не більше кількості епізодів на арену). Синхронізація за кількістю переходів залишається CLI/runner-only. Frozen legacy алгоритми через один загальний менеджерський пресет не реалізовано.
- Прискорений uncapped Medium не кваліфікований для тверджень про еквівалентність фізики або якості навчання.

Деталі полів наведено у `EDITOR_DEMO_PARAMETERS.csv`. Історичні Runs та `Exports/` не змінювалися.

## Збірка й регресії

- UE 5.8 Development build: PASS (`Saved/Logs/EditorDemoFinalBuild2.log`).
- UE Automation після останнього C++ редагування: 39 Success, 0 Failure; `Saved/Logs/EditorDemoSyncFinalAutomation.log`.
- Релевантні Python Shared-Q/Hybrid тести: 10 PASS.
- Повний Python suite: 139 PASS, 3 FAIL, 26 subtests PASS. Усі три збої — перевірки `thesis_overnight_controller.protocol()`: історичний `thesis_overnight_training_v1.json` очікує SHA `6a2c8e…` для `tactical_medium_hybrid_v1.json`, а поточний **відстежуваний, не змінений цим завданням** файл має SHA `65f2ee…`. Це невідповідність замороженого історичного протоколу, не збій editor-demo runtime; не виправляли її зміною старих даних.
- `git diff --check`: PASS. Візуальний PIE і реальне відновлення clock після закриття саме PIE лишаються ручною перевіркою. В автоматизованих Standalone-прогонах журнал містить `[EditorDemo] Restored engine and world clock`.
