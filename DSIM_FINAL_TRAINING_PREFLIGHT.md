# Заключний preflight DSim — 13.12.2026

**READY для запуску погоджених навчальних конфігурацій.** Основні серії не запущено; їх бюджет і конфігурація потребують наступного погодження. Це технічна готовність до навчання, а не підтвердження виконання всіх академічних NFR: вимога 80% coverage не виконана.

## Зафіксована реалізація та карта

Робочий каталог: `E:\projects\ds\DSim_ue58_integrated`, гілка `ue58-asset-integration`. Оригінальний DSim та recovery не змінювалися. UE 5.8, DSimEditor Win64 Development. Виконуваний C++ у Runs 921/922: `ed3a2917b868fa0fb2136704e7e7a9ef00d9c23b`; наступний коміт `9edd536` додає перевірки runner та його unit tests, без зміни runtime C++. Повний SHA базової реалізації записано у `Python/DSimBridge/configs/thesis_final_v1.json`. Коміт документації/конфігурації є його нащадком, тому самопосилання SHA не використовується.

Фінальна `/Game/Maps/L_TestMap`: **7842558569847f16e67b879580bb9ccb48e78f676201fdedda934a9d21fc3772** (SHA-256). Поточна карта відрізнялася від старої Git-версії; обрано перевірений інтегрований варіант із відновленими асетами. Він зафіксований комітом `ee5cb3b` разом із BuiltData. Попередні варіанти збережено в історії Git та `IntegrationVariants/FinalPreflight_20261212`; геометрію для покращення результатів не редагували. Runner перевіряє hash перед запуском. Під час серій карту не змінювати.

## Остаточні параметри

| Параметр | Значення |
|---|---|
| EpisodeTimeoutSeconds | **65.0 simulated seconds** для всіх чотирьох config objects |
| Time scale | 1 |
| α / γ | 0.3 / 0.95 |
| ε start / minimum / decay | 0.2 / 0.05 / 0.99 |
| State representation | TwoD, 100 sections × 25 lanes, half-width 8000 cm |
| Reward | schema v2; terminal Goal +1, death −1, crash +0.4, timeout −0.2 |
| Observation | табличні: дискретний TwoD (bridge diagnostic v1); PPO: v2, 13 ознак |
| Cover | stable selector на явно вибраній парі, PPO pair 0 |
| RNG | незалежний FRandomStream кожного алгоритму; legacy default не змінено |
| Training seeds | 6100, 16100 |
| Evaluation seed bases | 9900, 19900 |

Фактичний read-only Blueprint audit: `Python/DSimBridge/configs/thesis_blueprint_parameters_v1.json`; сирий лог `Saved/Logs/FinalPreflightBlueprintDimensions.log`. Значення float мають звичайну похибку представлення (наприклад 0.3000000119). Reflection для TD/SARSA/DoubleQ має назви `horizontal_sections` / `vertical_lanes`; `num_sections` / `num_lanes` належать Episodic. У C++ ці поля застосовуються як NumSections/NumLanes. Помилка читання іншого імені не була помилкою алгоритму.

Пари 0/1/2 налаштовані для Episodic/TD/SARSA. DoubleQ config існує у вимкненій парі 3. Для DoubleQ використовується перевірена пара 0: runtime override тепер копіює наявний DoubleQ config карти замість створення config із native defaults. Його JSON у Run_921 підтверджує 100×25/8000. Це не зміна формули навчання. Максимум паралельних арен, підтверджений цим preflight: **2**; запуск SARSA використовує лише пару 2, а не три паралельні арени.

Scenario seed: `base + ((episode_id - 1) * active_pair_count + active_pair_ordinal) * 7919`, `DSimParallelSeedInterleave` увімкнено. Training RNG seed: `base XOR (0x4D595DF4 + pair_index * 131)`. Детермінованість RNG не означає побітову повторюваність фізики UE.

## Перевірки

| Gate | Результат / доказ |
|---|---|
| UE 5.8 build | PASS, `Saved/Logs/FinalPreflightBuild.log`, Result: Succeeded |
| UE Automation | **11/11 PASS**, `Saved/Logs/FinalPreflightClosureAutomation.log` |
| Python suite | **20/20 PASS**, `Saved/Logs/FinalPreflightPythonTests.log` |
| Окремі Q updates | PASS: QUpdate.Episodic, TD, SARSA, DoubleQ; реальне оновлення 0 → 0.3, окремий другий об’єкт незмінний |
| Cover reward once | PASS: перше досягнення +0.1, повторне 0; reset скидає стан |
| Seeded RNG | PASS: усі 4 алгоритми, однакові seeds відтворюють послідовність незалежно від додаткових викликів іншого об’єкта |
| Lifecycle / Observation / ParallelIsolation / StaleReply / NavigationGeometry | PASS, збережено попередні перевірки |
| 1 арена × 3 | PASS, Run_921 |
| 2 арени × 3 | PASS, Run_922, 3+3 |
| CSV/JSON integrity | PASS, `Saved/Logs/FinalPreflightIntegrity.json` |
| Повторний RunId / невірний timeout | PASS: runner regression tests, відмова до запуску UE |
| PPO inference | Попередній Run_912 збережено; нового навчання/inference не запускали |

UE log містить дві startup `LogAutomationTest: Error: Condition failed` перед Initialize Engine у вбудованій UE self-test ініціалізації. Вони не приховані: всі 11 вибраних DSim тестів мають Result=Success, exit code 0. Окремо виправлено подвійну кваліфікацію імені `DrawLocations` у AddDynamic, що спричиняла runtime ensure прив’язки debug delegate.

PPO використовує той самий pair 0 config карти з timeout 65; runner не перевизначає simulated timeout. `DSimGymEnv(timeout=120)` — wall-clock очікування мережевої події, а `DSimPolicyResponseTimeout=300` — очікування відповіді політики, не тривалість епізоду. Під час очікування дії час симуляції призупиняється. Додаткова перевірка PPO inference була необов’язкова; C++ timeout і карта збігаються з перевіреним конфігом, тому її не повторювали.

## Короткі запуски та цілісність

| Run | Алгоритми | Епізоди | Дії | Wall seconds | Actions/s | Death / Timeout | CPU avg/peak % | RAM avg/peak MB |
|---|---|---:|---:|---:|---:|---|---|---|
| 921 | DoubleQ, pair 0 | 3/3 | 36 | 20.4812 | 1.7577 | 3 / 0 | 8.79 / 19.72 | 1833 / 1858 |
| 922 | Episodic pair 0 + TD pair 1 | 3+3 | 299 | 134.8745 | 2.2169 | 4 / 2 | 6.50 / 17.12 | 1885 / 1937 |

Обидва `run_summary.json`: Complete=true, ErrorCount=0; кожний рядок SaveSucceeded=1. GoalReached=0 та DroneCrashed=0 в обох Runs — це перевірка працездатності, не якості політик. Це також не speedup benchmark: різні алгоритми та бюджети.

Run_921 seeds: 6100,14019,21938. Run_922 pair0: 6100,21938,37776; pair1: 14019,29857,45695. Перевірено унікальність ключів, суму лічильників дій, відповідність Run summary та читання Q-JSON. Два Timeout Run_922: EpisodeDuration 65.0008/65.0003; EpisodeWallSeconds 65.004918/65.008418. Run wall time є спільним інтервалом, не сумою паралельних episode durations.

Первинні дані: `Saved/Experiments/Run_921/`, `Run_922/` (manifest, summaries, samples, telemetry, training JSON); UE logs `Saved/Logs/DSim_Cpp_921.log`, `DSim_Cpp_922.log`. Manifest чесно містить стан робочого дерева на момент запуску; тоді конфігурація/документація ще готувалися, runtime C++ був закомічений. `config_sha256=null` цих прямих cpp_smoke запусків не замінювали заднім числом; наступні запуски через thesis runner зберігатимуть hash frozen config.

**Run_920 неуспішний:** спроба вибрати вимкнену native pair3 не створила епізодів. Процес зупинено, сирі дані збережено. Після встановлення причини використано новий RunId 921 і config override на pair0. Run_920 не включено до успішних результатів.

## Coverage та traceability

Останнє вимірювання (`Saved/validation_coverage_new.json`): весь Python — 757/1990 statements, **38.04%**, branches 187/624 (**29.97%**); production без test_*.py — 463/1681 (**27.54%**), branches 154/582 (**26.46%**). Після нових runner tests coverage повторно не вимірювали, отже ці значення є попереднім вимірюванням, не актуальним відсотком зміненого дерева. C++ coverage не виміряно; 11 automation tests не є coverage metric. **80% не підтверджено.**

`THESIS_REQUIREMENTS_TRACEABILITY.csv` використовує точні Definition/VerificationCriterion із переданого v12 CSV; оновлено докази FR-01, FR-05, NFR-02 та NFR-07. Інші PARTIAL/NOT_MEASURED не підмінено PASS. Зокрема coverage, повний failure injection, on/off overhead і незмінність evaluation-policy hash цим коротким preflight не закриваються.

## Команди після окремого погодження

Запускати з кореня інтегрованого проєкту. RunId нижче є прикладами майбутніх серій: runner відхилить вже наявний каталог. Конфігурація frozen; її не редагувати між серіями. Для другої незалежної серії застосувати seed 16100 і нові RunId. Бюджети залишаються планом, не запущеною роботою.

```powershell
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/thesis_experiments.py train --algorithm episodic_q --run-id 1001 --seed 6100
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/thesis_experiments.py train --algorithm td_q --run-id 1002 --seed 6100
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/thesis_experiments.py train --algorithm sarsa --run-id 1003 --seed 6100
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/thesis_experiments.py train --algorithm double_q --run-id 1004 --seed 6100
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/thesis_experiments.py train --algorithm ppo --run-id 1005 --seed 6100
```

За config: tabular 300 епізодів, PPO 20480 valid transitions, checkpoints кожні 2048. PPO train не викликає evaluation автоматично. Приклад окремого evaluation (підставити фактичний файл завершеного навчання):

```powershell
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/thesis_experiments.py evaluate --algorithm double_q --run-id 1104 --seed 9900 --q-table '<actual training JSON>'
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/thesis_experiments.py evaluate --algorithm ppo --run-id 1105 --seed 9900 --checkpoint '<actual checkpoint.zip>'
```

Для Episodic/TD/SARSA evaluation замінити algorithm та відповідний власний Q-JSON. Evaluation budget 50; повний resume не заявлено. Довгі прогони, merge та push не виконувалися.

Коміти етапу: `ee5cb3b` map freeze; `339d218` learning tests/runner alignment; `ed3a291` DoubleQ config/debug binding; `9edd536` runner regression. Повний список доступний у Git; заключний коміт додає цей звіт, frozen config, Blueprint audit і traceability.
