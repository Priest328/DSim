# 3.3. Тестування працездатності програмного комплексу DSim

**Стан: частково перевірено, до фінальних експериментів не допущено.** Дата: 12.12.2026. Стенд: Windows, Unreal Engine 5.8, `DSimEditor Win64 Development`, Python 3.12. Робоча гілка `ue58-asset-integration`, вихідний HEAD `158477936a7a55726216b60be4c517305094de22`. Оригінальний та recovery каталоги не змінювалися. Під час редакторських запусків інтегрована `L_TestMap.umap` була автоматично змінена Unreal: поточний SHA-256 `7842558569847f16e67b879580bb9ccb48e78f676201fdedda934a9d21fc3772`; усі Run_901/902 використовували початкову Git-карту `39da20c57af04fb4ce983ec632b3366ba01a3b5865f5edd8b1c34fc6b063a6f7`. Поточний dirty map не використано для нових експериментів.

## Результати

| ID | Компонент / умова | Фактичний результат | Статус |
| --- | --- | --- | --- |
| T01 | UE build | `DSimEditor` зібрано за 67.08 с на інтегрованому проєкті 11.12.2026 | PASS |
| T02 | Agent lifecycle | `DSim.Agent.Lifecycle` | PASS |
| T03 | Паралельна ізоляція | `DSim.Agent.ParallelIsolation` | PASS |
| T04 | Bridge stale reply | `DSim.Bridge.StaleReply` | PASS |
| T05 | Drone navigation geometry на `/Engine/Maps/Entry` | Перевірено блокування, initial penetration, відновлення маршруту та reset | PASS |
| T06 | Той самий тест на `L_TestMap` | Відновлення маршруту не підтверджено через інші перешкоди у фіксованих координатах | FAIL |
| T07 | Python regression | 13/13 `unittest` | PASS |
| T08 | Завантаження інтегрованої карти | 243 актори, зокрема 184 `BP_Cover`, 4 `BP_DronePawn`, 4 цілі й 4 `NavMeshBoundsVolume` | PASS |
| T09 | Компоненти укриттів | 184/184 використовують відновлений `SM_EuropeanHornbeam_Field_03`, `QueryAndPhysics`, `Visibility=Block` | PASS |
| T10 | Фізичний LoS trace між контрольними точками | `SystemLibrary.line_trace_single` в editor commandlet повернув `None`; удар геометрії не виміряно | SKIP |
| T11 | NavMesh і досяжний шлях до укриття для всіх арен | Не виконано повного path query | SKIP |
| T12 | 1 арена × 5 епізодів | Run_901: 5/5, 251 executed actions, 5 telemetry та 5 Q JSON | PASS |
| T13 | 2 арени × 5 епізодів | Run_902: 5/5 + 4/5, timeout runner 240 с, 389 actions; `run_summary.json` відсутній | FAIL |
| T14 | PPO Bridge inference на інтегрованій геометрії | Не запускалося до завершення геометричних gate | SKIP |
| T15 | C++ виміряне coverage | Сумісної UE/MSVC інструментації для цього build не налаштовано | SKIP |

Логи UE: `Saved/Logs/ThesisAutomationEntry.log`, `IntegrationAutomation.log`, `ThesisSceneAudit2.log`, `ThesisGeometryProbe.log`, `DSim_Cpp_901.log`, `DSim_Cpp_902.log`. Сирі епізоди: `Saved/Experiments/Run_901`, `Run_902`; аудит структури: `Saved/thesis_run_integrity.json`. Run_902 не можна трактувати як завершений двоаренний тест. Нові RunId не запускалися, оскільки фізичний LoS та NavMesh ще не пройшли перевірку.

Python coverage виміряно `coverage.py --branch`: 734/1974 statements (37.18%), 183/624 branches (29.33%), комбіновано 35.30% для **всього** `Python/DSimBridge`, включно зі скриптами і самими тестами. Це нижче методичної вимоги 80%; показник не є покриттям C++ або всього DSim. Деталі в `THESIS_COVERAGE_SUMMARY.md` і `Saved/validation_coverage.json`.

## Виявлені дефекти та межі висновку

1. `NavigationGeometry` залежить від карти запуску. На порожній карті PASS, на інтегрованій FAIL. Потрібен ізольований тестовий світ або явно контрольована ділянка, без ослаблення перевірок колізій.
2. Editor commandlet повернув `None` для visibility trace. Налаштування `Visibility=Block` саме по собі не доводить фізичного перекриття LoS; потрібен PIE/game runtime trace з hit actor/component.
3. Run_902 не виконав повного бюджету й не має підсумкового JSON. Для повтору потрібен новий RunId, достатній wall timeout і перевірка обох арен.
4. Після відкриття карти Unreal змінив два tracked binary assets у тестовій копії. Їх не скинуто й не включено в коміт; подальші порівняння повинні посилатися на map hash кожного manifest.
5. Окремі модульні тести SimulationManager, reward v1/v2, усіх чотирьох Q backend, observation v1/v2 та негативних параметрів не завершено. Існуючий ParallelIsolation доводить ізоляцію компонентів/RNG, але не повне виміряне покриття цих модулів.

Результат придатний для чесної таблиці PASS/FAIL/SKIP у підрозділі 3.3; твердження про 80% coverage, фізичний захист укриттям чи завершену двоаренну валідацію наразі необґрунтовані.

## Додаткові перевірки 12.12.2026 (нові дані)

Цей розділ **оновлює статус** наведених вище T06, T10–T14; вихідні Run_901/902 і попередні логи залишено без змін. Коміт виправлення `0aa05319ab92a31796a6d38dca615ece1441e7bb`. Для нових запусків карта має SHA-256 `7842558569847f16e67b879580bb9ccb48e78f676201fdedda934a9d21fc3772`; це відрізняється від Run_901/902, тому їхні результати не об'єднуються в один експериментальний набір.

| Попередній gate | Новий результат | Доказ |
| --- | --- | --- |
| T06 — NavigationGeometry на заповненій карті | **Усунуто / PASS**. Тест створює ізольований `UWorld`, перевіряє вільний маршрут, блокування стіною, initial penetration, відновлення після усунення стіни й reset. | `Saved/Logs/ThesisAutomationIsolatedFix2.log` |
| `LogClass` неініціалізовані debug-поля | **Усунуто** ініціалізацією трьох score до 0 і дії до `None`; новий UE build і automation 5/5 PASS, помилок `LogClass: Error` у логу немає. | `Saved/Logs/ThesisAutomationFinal20261212.log` |
| T10 — фізичний LoS | **Усунуто / PASS для властивості укриття**. Game runtime `LineTraceSingleByChannel(ECC_Visibility)` дав blocking hit по `BP_Cover`/`Mesh`, із записаними start/end. Це доводить перешкоду на контрольній прямій через меш, не доводить захист бота в кожному епізоді. | `Saved/Logs/ThesisRuntimeCoverGeometry2.log`, записи `[RuntimeCoverTrace]` |
| T11 — NavMesh до укриття | **Усунуто / PASS** для 8 bot-акторів поточної карти: `ProjectPointToNavigation` і повний непарціальний шлях до принаймні одного укриття в радіусі 5000 см. | той самий лог, 8 записів `[RuntimeCoverPath]`, `projected=1 reachable_cover=1` |
| T12 — 1×5 | **Новий Run_910 PASS**: 5/5, 115 executed actions, `run_summary.json`, 5 telemetry, 5 Q JSON. | `Saved/Experiments/Run_910`, `Saved/Logs/DSim_Cpp_910.log` |
| T13 — 2×5 | **Новий Run_911 PASS**: 5/5 + 5/5, 767 executed actions, 0 errors, `run_summary.json` `Complete=true`, 10 telemetry й 10 Q JSON. | `Saved/Experiments/Run_911`, `Saved/Logs/DSim_Cpp_911.log`, `Saved/thesis_run_integrity.json` |
| T14 — PPO inference | **PASS, вузький smoke**: Run_912 завантажив checkpoint з recovery Run_744, `trained_ppo` deterministic, Observation v2/Reward v2, 1 епізод, 5 виконаних дій, `BotKilledByDrone`; `learn()` не викликався. Це не оцінка якості політики. | `Saved/Experiments/Run_912/manifest.json`, `benchmark_result.json`, `python_trace.jsonl`, `unreal.log` |

Новий automation `DSim.Agent.ObservationSchemas` перевірив 7/13 ознак, версії v1/v2, finite значення без owner world і вибір Reward v1/v2; разом з Lifecycle, ParallelIsolation, StaleReply і NavigationGeometry — **5/5 PASS**. Game runtime геометрія — окремий **1/1 PASS**. Python suite після додавання негативних тестів цілісності — **16/16 PASS**. Coverage: увесь Python-каталог 757/1990 statements (38.04%) та 187/624 branches (29.97%); продукційні `.py` без `test_*.py` 463/1681 (27.54%) і 154/582 (26.46%). C++ coverage досі не виміряне. Повна вимога 80% не виконана.

Залишаються непокритими вузькими automation-тестами: фактична одноразовість `bCoverReached` під час реального руху, Q-value update усіх чотирьох backend і некоректні C++ параметри. Їх не позначено PASS. У Run_911 початковий seed Arena_01 — 12919; реалізація використовує `base + ((episode_id - 1) * stride + pair_ordinal) * 7919`, тому це очікувано, але відрізняється від спрощеного тексту seed formula у frozen config. Визначення FR-01–FR-09 і NFR-01–NFR-07 у доступних файлах відсутні; точне прив'язування тестів до цих ID не підтверджено.

Додаткова перевірка цілісності Run_910–912: ключі `(RunId, PairIndex, EpisodeId)` не дублюються; 10/10 Q JSON Run_911 парсяться, а фінальні Q-файли двох арен мають різні SHA-256. `run_summary.json` Run_911 узгоджений із 10 завершеними епізодами, 767 діями, `Complete=true` і `ErrorCount=0`. У Run_912 п'ять записів виконаних дій та один terminal `BotKilledByDrone`; `run_summary.json` вказує `CompletedEpisodes=1`, `ExecutedActions=5`. Логи Run_910/911 містять відповідно 1 і 5 `[CoverReward]`; повторів у межах однієї пари й епізоду не виявлено, але це не замінює окремий automation-тест edge cases.
