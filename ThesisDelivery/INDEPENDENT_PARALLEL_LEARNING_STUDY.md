# Незалежне паралельне навчання: послідовно проти чотирьох арен

**Дата:** 24.12.2026. **Дослідницький режим:** legacy 2D-компоненти на незміненій `/Game/Maps/L_TestMap`, **не** TacticalMediumV2_LateralHornbeam. Вихідний Git SHA `f42c92e85c9e2cb72655e9ee91fa65c944a0bfc3`; DLL SHA-256 `7BC73FB1A98E8C9007181096B038F95280FE04D1201F6DA649FE74FBD796D123`; карта SHA-256 `7842558569847F16E67B879580BB9CCB48E78F676201FDEDDA934A9D21FC3772`. Протокол `Python/DSimBridge/configs/independent_parallel_learning_v1.json`, SHA-256 `988A0E8883DBD2AF5F5C626E652EF5674EC6150584D5144C7B2F2691B9ADDCD4`; його зафіксовано до основної матриці. Жоден старий Run або checkpoint не перезаписано.

## Методика

Три paired training seeds: **17040, 17041, 17042**. Для кожного: (A) чотири послідовні UE-процеси, що активують фізичні Pair 0/1/2/3 по одній; (Б) один UE-процес з усіма чотирма парами. На Pair 0/1/2/3 відповідно працювали Episodic return, TD Q-Learning, SARSA та Double Q-Learning. Кожен алгоритм завершив **5 природних епізодів** у кожній конфігурації; по 20 епізодів на A і Б та 120 основних епізодів загалом. Початкові моделі порожні; параметри кожної фізичної пари та її алгоритму не змінювалися між A і Б. Режим `UnrealEditor-Cmd -game -nullrhi`, paced fixed-step **60 Гц**, TimeScale 1; ніякого uncapped Medium.

Новий вузький прапорець `-DSimIndependentReferenceArenaCount=4` діє лише з `FourIndependent`. Він фіксує формулу `EpisodeSeed = base + (4·(episode−1)+pair)·7919` для послідовного і одночасного запусків. `EpisodeSeed`, ефективні конфігурації, `SaveSucceeded`, кількість епізодів, 60 Гц та source/map SHA перевірено з сирих файлів. Ідентичність seed і початкових параметрів **не гарантує однакову фізичну траєкторію** при іншому порядку tick/AI: у контрольних Runs 13300/13301 Pair 0 з EpisodeSeed 17039 завершилася відповідно GoalReached і BotKilledByDrone. Ці два Runs — окремий короткий smoke, поза основною статистикою.

Для кожного Run записано `manifest.json`, `run_summary.json`, окремий `episode_summary.csv` та `training_ep_001..005.json` на активну пару, `performance_samples.csv`, `profile.utrace` і `Saved/Logs/DSim_Cpp_<RunId>.log`. Контролер зберіг `Saved/IndependentParallelStudy/status.json`, час запуску і вибірковий CPU/RAM процесу. Усі 15 запланованих Runs мають PASS у контролері. Аналіз: `Python/DSimBridge/independent_parallel_learning_analysis.py`; CSV і фігури в цій папці `ThesisDelivery/`.

## Парні результати

| Seed | Послідовні RunIds → одночасний | Епізоди A/Б | Повний час A/Б, с | A/Б | Активний час A/Б, с | Дії A/Б | Арена-кроки A/Б | CPU-секунди UE A/Б* |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 17040 | 13310–13313 → 13314 | 20/20 | 668,83 / 191,86 | **3,49×** | 631,82 / 182,43 | 1198 / 1185 | 36863 / 36340 | 233,91 / 70,77 |
| 17041 | 13315–13318 → 13319 | 20/20 | 588,53 / 180,06 | **3,27×** | 551,57 / 170,56 | 1043 / 1166 | 32058 / 35785 | 218,62 / 65,55 |
| 17042 | 13320–13323 → 13324 | 20/20 | 666,80 / 163,84 | **4,07×** | 630,80 / 155,01 | 1197 / 1055 | 36806 / 32518 | 232,62 / 59,81 |

Середнє paired відношення повного часу **3,61×**; діапазон **3,27–4,07×** (n=3, без заяви про статистичну значущість). Корисна пропускна здатність за активний час: у середньому **1,90 проти 6,71 дії/с**. Сумарні world steps послідовно 37 848/33 039/37 792 проти 10 908/10 219/9 281 одночасно. Один крок світу обслуговує до чотирьох активних арен, що є головною механікою економії часу. Кількість дій та арена-кроків між A і Б не тотожна: поведінка й фізичні завершення природно різнилися. Тому коефіцієнт 3,61× характеризує **цей парний фізичний workload**, а не чистий speedup побітово ідентичних симуляцій.

\* CPU-секунди — останнє доступне вибіркове значення `psutil` для UE-процесу; хвіст завершення може бути пропущений. Середні `AverageProcessCpuPercent` з UE summary: приблизно 0,92% послідовно і 0,97% одночасно, нормовані на всю машину; вони не є Game Thread CPU utilization. Пікова RAM UE у трьох повторах: послідовний максимум 1840,8–1844,7 МБ, одночасний 1831,3–1845,1 МБ. У послідовній конфігурації RAM — максимум чотирьох **неодночасних** процесів, не їх сума. Ознак насичення RAM у виміряному режимі немає.

## Unreal Insights

Профілі `cpu,frame,bookmark,log` збережено в кожному Run, CSV-експорт — `Saved/ThesisInsightsFinal/InsightsExports/Run_13310`–`Run_13324`. Аналізоване вікно: після 100 `DSim_Tick` кроків прогріву і до зафіксованої менеджером кількості `FixedWorldSteps`; післяекспериментні кадри відкинуті. Сирі таймери та кадри: `INDEPENDENT_PARALLEL_INSIGHTS_TIMERS.csv` і `INDEPENDENT_PARALLEL_INSIGHTS_FRAMES.csv`.

Агрегована inclusive тривалість одного `UWorld_Tick`: **1,053 мс** послідовно проти **1,291 мс** одночасно; `DSim_Tick`: **0,0133 → 0,0297 мс**. Середній профільований `Frame` залишається близьким до pacing-ліміту: **16,662 → 16,677 мс**. Різниця `Frame − FEngineLoop_UpdateTimeAndHandleMaxTickRate` дає лише верхню межу непов’язаного з лімітером часу **1,249 → 1,486 мс/крок**; це **не** вимір чистого Game Thread CPU. Частковий `Chaos.PF`: **0,00634 → 0,00657 мс/виклик**, він не охоплює всю фізику. `BehaviorTreeComponent` і `FStateTreeExecutionContext::Tick` присутні, але їхні inclusive scopes і різна кількість викликів не можна механічно додавати до інших таймерів. `DSim_SharedQ_*` закономірно відсутні: це незалежні legacy-алгоритми.

## Навчання та якість

Фінальні 24 моделі мають ненульові Q-значення; всі 120 епізодних checkpoint-файлів збережено з SHA-256 у `INDEPENDENT_PARALLEL_CHECKPOINTS.csv`. Double Q реально містить `qTableA` і `qTableB`, які відрізняються. Арени мають окремі `EpisodeSeed`, файли, класи й моделі. `DSim_CompleteTransition` у Insights відображає роботу переходів, але legacy Run summary **не має прямого лічильника математичних Q-оновлень**; дії та виклики profiler scope не підмінено ним.

GoalReached у послідовних/одночасних Runs відповідно 33/37 із 60 епізодів; це опис фактичних природних наслідків, **не** оцінка frozen policy чи доказ вищої якості навчання. Немає спільної замороженої evaluation-панелі для цих моделей. Один Run_13322 має всі п’ять episode CSV, фінальний checkpoint і `Complete=true`, але журнал UE обірвався до останнього рядка `[BotAgent] Episode`; інші 119/120 термінальних повідомлень присутні з `unassignedReward=0`. Для цього одного епізоду логове підтвердження exact-once callback недоступне, хоча збережені підсумки не містять дубліката чи втрати винагороди. Це обмеження позначено в `INDEPENDENT_PARALLEL_RUNS.csv`.

**Висновок:** чотири незалежні legacy 2D-алгоритми в одному UE World суттєво зменшили час завершення цієї обмеженої парної серії. Вимір не доводить алгоритмічної переваги, загального оптимального числа арен, еквівалентності фізичних траєкторій або скорочення часу до заданої якості політики. Результати не слід об’єднувати з Tactical Medium V2 чи Shared-Q навчанням.

## Перевірки та відтворення

- UE 5.8 Development build PASS: `Saved/Logs/IndependentParallelBuild.log`; DSim Automation 39/39 PASS: `Saved/Logs/IndependentParallelAutomation.log`.
- Python regression після адресного виправлення EOL: **142/142 PASS**, додатково 26 subtests; `Saved/Logs/IndependentParallelPythonTests.log`. Три раніше невдалі перевірки не були дефектом сценарію: очікуваний SHA `6A2C8EFC…D68FFCE3` збігався з Git blob `tactical_medium_hybrid_v1.json`, але checkout Windows записав CRLF і дав робочий SHA `65F2EECB…A69282B039`. Додано лише `text eol=lf` у `.gitattributes`; байти JSON приведено до наявного Git blob, історичні значення й протоколи не змінено.
- Контролер `Python/DSimBridge/independent_parallel_learning_study.py` запускає UE строго послідовно й зупиняється на відсутніх RunIds, checkpoint, неправильному seed/clock/map/source або нестачі ресурсів. `Saved/IndependentParallelStudy/status.json`: 15/15 PASS. Контрольні Run_13300/13301 не входять у парні середні.
- Таблиці: `SEQUENTIAL_VS_PARALLEL_RESULTS.csv`, `INDEPENDENT_PARALLEL_RUNS.csv`, `INDEPENDENT_PARALLEL_EPISODES.csv`, `INDEPENDENT_PARALLEL_CHECKPOINTS.csv`, `INDEPENDENT_PARALLEL_INSIGHTS_TIMERS.csv`, `INDEPENDENT_PARALLEL_INSIGHTS_FRAMES.csv`, `INDEPENDENT_PARALLEL_TIMER_COMPARISON.csv`. Опис графіків — `Figures/independent_parallel_learning/FIGURES_INDEX.md`.
- Візуальний PIE через панель Details не автоматизувався; готова ручна процедура в `ThesisDelivery/EDITOR_DEMO_GUIDE_UA.md`. Новий benchmark не змінює ці демонстраційні пресети та не є доказом графічного PIE.
