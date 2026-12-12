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
