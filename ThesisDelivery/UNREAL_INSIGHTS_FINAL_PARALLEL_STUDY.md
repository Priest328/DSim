# Підсумкове профілювання паралельного навчання DSim

**Рішення:** `PROFILER_EVIDENCE_PARTIAL`; `SATURATION_NOT_REACHED_WITHIN_VALIDATED_ARENA_RANGE`; `BEST_OBSERVED_N = 4` **лише в межах N=1,2,4**. Глобальний оптимум і скорочення часу до заданої якості політики не встановлено.

## Відтворюваність і межі

- Дата: 24.12.2026. Гілка `experiment/reliability-validation`. Вихідний commit інструментації: `1a2d955`; корекція лише Python-валідатора: `e6a0667`, `c375efa`; чотири арени допущені CLI-корекцією `a8ee72a`. Точний SHA кожного запуску — у `UNREAL_INSIGHTS_FINAL_RUNS.csv` та оригінальному `manifest.json`.
- UE DLL після Development build: SHA-256 `907B64462FA0E9BCB8E18A4380E7DC50162ED4B9690C8A4F0E683795F72A1B6B`. Map SHA-256 `7842558569847f16e67b879580bb9ccb48e78f676201fdedda934a9d21fc3772`; TacticalMediumHybridV1 JSON SHA-256 `6a2c8efc70444c7e8ed0147dfb9f92ee557546cd60c7c52e9063bbbbd68ffce3`. Протокол v2 SHA-256 `F97BFD1E3911E22C5D8EC077ACC13162F0B6EA4A02BBFE477A9B676C5D3B681A`.
- Первинні дані: `Saved/Experiments/Run_<id>/profile.utrace`, `run_summary.json`, `manifest.json`, `step_trace.csv`, `performance_samples.csv`, артефакти Q у тих самих директоріях. Вивантажені великі події Insights містяться у `Saved/ThesisInsightsFinal/InsightsExports/`; оригінальні `.utrace` збережено. Компактні перевірювані таблиці: `UNREAL_INSIGHTS_FINAL_{RUNS,TIMERS,FRAMES,RESOURCE_EFFICIENCY,OVERHEAD}.csv`.
- Профілі знято з `cpu,frame,bookmark,log`, `-nullrhi`. Unreal Insights CSV-експорт через `TimingInsights.ExportTimers`, `ExportThreads`, `ExportTimingEvents`. Скрипти: `final_insights_parallel_study.py`, `final_insights_extract.py`, `final_insights_analysis.py`, `final_insights_figures.py`. У Benchmark A після 100 кроків прогріву аналізується рівно 800 `DSim_Tick` кроків. У B аналізується проміжок повних природних епізодів. Одиниця повторення — окремий Run, не кадр.
- `Run_12222` — збережений **CLI-rejected diagnostic** без UE-експерименту: первинний guard не допускав checkpoint `(2,)` для 4 арен. Виправлений протокол v2 використовує `Run_12229`. Цей діагностичний запис не включений у статистику. Зміни Python-контролера між першими запусками не змінювали UE DLL або фізичну конфігурацію; Git SHA кожного Run наведено окремо.

## Наявність CPU-таймерів

Попередньо перевірено наявні `.utrace` Runs 12120–12123 (6.2–9.9 MB); 12121–12123 експортовано для аудиту таймерів у `Saved/ThesisInsightsFinal/ExploratoryExports/`. Вони містять канали `cpu,frame,bookmark,log` та вже існуючі загальні DSim scopes, але не деталізацію синхронізації Q, бар'єра й checkpoint, додану в цьому дослідженні. Run_12120 був раннім діагностичним джерелом на іншій source revision, тому його не змішано з новою парною матрицею. Історичні траси не перезаписані. У старому 12123 `FEngineLoop_UpdateTimeAndHandleMaxTickRate` займав близько 24.79 с inclusive на 1624 викликах при paced виконанні; це пояснює, чому лише загальний frame duration не дозволяв оцінити активну роботу.

| Категорія | Статус | Що вимірюється і обмеження |
|---|---|---|
| `Frame`, `UWorld_Tick`, `Tick_Engine`, `DSim_Tick` | `PRESENT_AND_USABLE` | Inclusive wall-duration подій Game Thread; не тотожна процесорному CPU time. |
| `FEngineLoop_UpdateTimeAndHandleMaxTickRate` | `PRESENT_AND_USABLE` | Engine time update разом з обмеженням частоти; **не** чистий idle timer. |
| DSim Observe, RequestAction, Complete/PublishTransition, Shared-Q Select/Record/Synchronize/Apply/Publish, Manager barrier, checkpoint | `PRESENT_AND_USABLE` у відповідних шляхах | Вкладені inclusive scopes **не підсумовувати**. `DSim_SubmitAction` не викликається у цьому Shared-Q маршруті. |
| DSim cover selection і path query | `PRESENT_AND_USABLE` | Лише власні DSim виклики, не сукупні витрати NavMesh. |
| StateTree component, BehaviorTree component | `PRESENT_AND_USABLE` | Inclusive час компонентів; StateTree execution context вкладений і не додається до нього. |
| `Chaos.PF`, `RecastNavMesh-Default` | `PRESENT_BUT_UNRELIABLE` для загальної вартості | Видимі часткові події; немає повного, взаємовиключного covering timer для всієї фізики чи навігації. |
| Game Thread **CPU** time, worker CPU utilization/scheduling, GPU rendering | `MISSING` | Вивантажені CPU scopes дають elapsed duration; окреме профілювання CPU scheduling не проводилось. `-nullrhi` не дає корисної GPU-оцінки рендерингу. |

## A. Фіксоване вікно обчислювальної роботи, uncapped

Скриптований TowardGoal, 120 прийнятих дій загалом, seed 12901–12903, fixed 60 Hz. RunIds: N=1 `12200,12203,12206`; N=2 `12201,12204,12207`; N=4 `12202,12205,12208`. Кожен Run має рівно 800 виміряних world steps у трасі. Всі 9 пройшли fixed-workload contract. **Це обчислювальний бенчмарк; він не доводить paced/uncapped фізичну еквівалентність для навчання.**

| N | Дій/активну с, середнє [мін–макс], 3 Runs | Frame inclusive, мс/крок | WorldTick inclusive, мс/крок | StateTree inclusive, мс/крок | Peak RAM, MB |
|---:|---:|---:|---:|---:|---:|
| 1 | 29.09 [27.09–30.71] | 0.961 | 0.830 | 0.086 | 1827 |
| 2 | 52.06 [47.25–55.72] | 0.964 | 0.837 | 0.139 | 1812 |
| 4 | 85.89 [72.92–93.98] | 1.129 | 0.997 | 0.259 | 1812 |

N=4 дає **2.95× корисних дій/активну секунду** відносно N=1, а середня тривалість профільованого кадру зростає приблизно на 17.5%. Це одночасно свідчить про більший обсяг корисної роботи на один world step і про зростання навантаження Game Thread. При однакових 120 діях загальна кількість world steps різна: 4260/2110/1070 для N=1/2/4. Тому відношення 2.95× **не** є чистим CPU speedup для ідентичного фізичного workload. Середні `AverageCpuPercent` з UE summary 6.83/6.25/5.80% нормовані на машину й не замінюють процесорний час Game Thread; вони не демонструють насичення CPU.

Частковий таймер `Chaos.PF` у цих трасах близько 0.004 мс на крок, але **це не повна вартість Chaos**. Відповідно, порівняння повної фізики за N неможливе. StateTree збільшується з 0.086 до 0.259 мс/крок; BT — з 0.018 до 0.021 мс/крок, але це inclusive компонентні таймери та не всі AI витрати.

## B. Справжнє Shared-Q навчання, paced

TacticalMediumHybridV1, Shared-Q v1, α=0.3, γ=0.95, ε=0.2, 8 природних епізодів **загалом** на Run; розподіл 8 / 4+4 / 2+2+2+2. Seed 12911–12913. RunIds N=1 `12220,12223,12226`; N=2 `12221,12224,12227`; N=4 `12229,12225,12228`. Усі 9 пройшли незалежний `shared_q_contract`: прийняті/фіналізовані/зафіксовані переходи збігаються, немає неприписаної термінальної винагороди, checkpoint і barrier коректні. Фактичні оновлення за Runs: N=1 `160,263,179`; N=2 `252,201,337`; N=4 `152,170,208`. Отже, однакова кількість природних епізодів **не** дорівнює однаковому досвіду.

| N | Переходів/активну с, середнє [мін–макс] | Frame, мс/крок | Engine time update + limiter, мс/крок | Barrier inclusive, мс/Run | Q synchronize inclusive, мс/Run | Checkpoint inclusive, мс/Run |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 1.82 [1.80–1.86] | 16.662 | 15.382 | 8.809 | 0.103 | 8.283 |
| 2 | 2.81 [2.67–2.95] | 16.662 | 15.361 | 4.390 | 0.103 | 4.019 |
| 4 | 4.32 [3.93–4.76] | 16.661 | 15.367 | 2.599 | 0.064 | 2.371 |

N=4 дає **2.37×** сумарних переходів/активну секунду проти N=1. При paced 60 Hz середній кадр заданий годинником; близько 15.36 з 16.66 мс припадає на **time update + limiter**, тому відсутність росту повного кадру не доводить відсутність CPU навантаження. Профільована не-limiter частина кадру близько 1.28–1.30 мс/крок. Час бар'єра включає вкладені synchronize і checkpoint; ці числа не можна додавати. Загальний час бар'єрів падає при N=4 переважно тому, що протокол має 2, а не 8 бар'єрів/Run; це не доказ, що один бар'єр дешевший. Синхронізація Q й оновлення таблиці — малі порівняно з тривалістю paced епізодів, а запис checkpoint домінує **всередині короткого бар'єра**, не в загальному часі виконання.

## Вплив профілювання

Trace-on/off пари: `12200/12240`, `12201/12241`, `12202/12242`. Кожна пара має однаковий SHA-256 `step_trace.csv`, число дій і world steps: у цих контрольних умовах трасування не змінило записану фізичну траєкторію. Різниця активного wall time: −5.0%, +18.3%, +28.4% для N=1/2/4. Це **одна пара на N**, а `12201` перетинався за часом із локальним експортом уже завершеної траси. Тому числову вартість інструментації класифіковано як **невизначену/шумну**, а не 0% чи певний позитивний відсоток. Можна стверджувати лише збереження семантичного step trace у трьох перевірених парах.

## Рішення для дисертації

- **Доведено:** більша корисна агрегована пропускна здатність при N=4 серед кваліфікованих 1/2/4 арен; незалежне узгодження переходів Shared-Q; виміряне збільшення inclusive роботи кадру/StateTree в uncapped 800-кроковому вікні; мала Q-обробка відносно wall часу paced запусків.
- **Не доведено:** чисте CPU прискорення на однаковій фізичній роботі, повна вартість Chaos/NavMesh, насичення ресурсів, глобальне оптимальне N, час до заданої якості політики, прискорення самого навчання або еквівалентність uncapped фізики paced тренуванню. Для останнього попередня валідація зафіксувала тактичну дивергенцію.
- **Стан насичення:** за 800-кроковим uncapped вікном кадр N=4 не демонструє різкого зламу, а пропускна здатність продовжує зростати; `SATURATION_NOT_REACHED_WITHIN_VALIDATED_ARENA_RANGE`. Поточна мапа фізично валідована лише для чотирьох пар, тому N>4 не досліджувалося.
- **Обмеження якості:** 8 природних епізодів у B є перевіркою інтеграції та ресурсів, не новим висновком про якість політики. Наявні історичні frozen оцінки мають стелю успішності для окремих контролів; `TIME_TO_TARGET_QUALITY_NOT_IDENTIFIABLE`.

Перевірки: UE 5.8 Development build PASS (`InsightsFinal/ue_build_final.log`), DSim Automation 39/39 PASS (`Saved/Logs/DSim_FinalInsights_Automation.log`), Python regression 142/142 PASS (`InsightsFinal/python_tests_final.log`), додаткові тести профільного протоколу 3/3 PASS. Окремі негативні умови в успішних Automation тестах не є помилкою ініціалізації. Жоден історичний Run не переписано.
