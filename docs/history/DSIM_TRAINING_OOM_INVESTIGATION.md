# Розслідування OOM і контроль пам’яті DSim

Оновлення 14.12.2026 після завершення: Run_946 зберіг **200/200 епізодів, 22254 дії та 200 Q-JSON**. Перевірено унікальність EpisodeId, seed і SaveSucceeded усіх рядків. Private commit 1736.566 → 1950.750 MiB, максимум 1953.254 MiB; у блоці 150–200 діапазон 1936.098–1953.254 MiB, тренд останніх приблизно 50 епізодів +0.086 MiB/min. Нового неконтрольованого зростання commit цим прогоном не виявлено; це не доказ математично нульового витоку на необмеженому горизонті.

Сирий підсумок має **Complete=false, ErrorCount=28** через `NonFiniteProcessSample` двома групами; це не OOM і не втрата 200 епізодів. Історичний статус INCOMPLETE збережено. Замість припущень про апаратну причину перевірено програмний sampler: невалідний CPU sample повторно записувався щокадру, бо timestamp не оновлювався. Новий Windows sampler обчислює CPU% через GetProcessTimes / monotonic wall interval / logical core count; помилка API надалі лишається явною помилкою. Додатковий 200-епізодний stress не запускався.

Повний аудит і PPO checkpoint inventory: `Saved/OomInvestigation/recovery_audit.json`; оновлені графіки `Run_946_memory.png` та `Run_946_analysis.json`. Відновлення навчання і нові gates описані у `DSIM_TRAINING_RECOVERY.md`. Нижче збережено контекст первинного розслідування; таблиця уточнена фактичним завершенням.

## 1. Підтверджена аварія Run_1000

Run_1000 збережено як аварійно перерваний: **149/300** природно завершених епізодів, **15789** виконаних дій у цих епізодах; GoalReached=1, BotKilledByDrone=44, Timeout=104. Наявні 149 Q-JSON; `run_summary.json` відсутній. Відсутній підсумок не підмінено синтетичним `Complete=true`.

Останній episode CSV записаний 13.12.2026 о 17:19:47, performance — 17:20:12; fatal OOM — 17:20:13, вихід UE з кодом 3 — приблизно 17:20:34 (локальний UTC+2). `Ran out of memory. The paging file is too small.`

Докази:

- `Saved/Experiments/Run_1000/` — сирі результати, незмінні.
- `Saved/Logs/DSim_Cpp_1000.log` — 4 129 732 572 байти, значна частина — повторні AttackDiveTask ENTER/EXIT/TICK.
- `Saved/Crashes/UECC-Windows-CAC845474ECEBC99A4B62E9FB1C44B4F_0000/`.
- `Saved/OomInvestigation/Run_1000_readonly_inventory.csv` — поточний SHA-256, розмір і дата файлів Run; це контрольна інвентаризація після аварії, а не доаварійний snapshot.

У crash context UE process private commit (`UsedVirtual`) = **19 766 300 672 байти**, доступний virtual/commit = **2 260 992 байти**. При цьому процес використовував близько 4.26 GiB фізичної пам’яті, у системі залишалося близько 5.11 GiB доступної фізичної RAM. Отже, безпосередня причина — вичерпання commit; лише Working Set не показує наближення до цієї аварії.

### Наявна історія пам’яті

8096 записів старого `performance_samples.csv`: Working Set 1816.1992 → 4355.6055 MiB, максимум 6129.6641 MiB. За першими вимірюваннями після завершення чергового епізоду було 21 зменшення, тобто Working Set не зростав монотонно після кожного епізоду. Найбільша зміна між сусідніми samples: +12.0196 / −1164.1718 MiB.

Історія private bytes, reserved virtual address space, системного commit та кількості UObject для Run_1000 **не записувалася**. Є лише значення commit на момент аварії. Не можна ретроспективно побудувати ці криві з Working Set.

![Виміряна пам’ять Run_1000](Saved/OomInvestigation/Run_1000_memory.png)

Дані графіка: `Saved/OomInvestigation/Run_1000_analysis.json`, `Run_1000_episode_memory.csv`. Показано виміряний Working Set, а не вигаданий private-commit ряд.

## 2. Аудит життєвого циклу

| Область | Фактичний результат аудиту |
|---|---|
| Start/FinishEpisodeForPair | Перевикористовуються bot/drone/goal snapshots; немає SpawnActor на кожний reset. У коротких вимірюваннях game-world actors залишаються 273. |
| RL backend | Алгоритм пари перевикористовується; backend епізоду замінюється. Підписка OnFailure перед додаванням очищується через RemoveAll. Доказу утримання всіх старих backend немає. |
| Таймери | Timeout handle очищується; next-episode handle перевикористовується. |
| Q / replay | ReplayBuffer обмежений 100; CurrentEpisode очищується; TwoD 100×25; останній Q-JSON Run_1000 близько 69 KB. Це не пояснює 18.4 GiB commit. |
| Telemetry / cover / transitions | Frames.Reset, скидання capture time, cover state та CompletedTransitions. Немає підтвердження збереження всіх епізодних масивів у RAM. |
| Debug Locations | Є зростаючі масиви позицій із періодом приблизно 0.5 s; їхній очікуваний обсяг за цей час малий порівняно з OOM. Не оголошено основною причиною. |
| StateTree | Дуже часте створення тимчасових DSimSTTask_AttackDiveTarget та AITask_MoveTo; кількість падає після GC. Це allocation churn, але саме по собі не доказ leak. |
| Навігація | Не знайдено підтвердженого накопичення навігаційних об’єктів, що пояснює аварію. Її алгоритм не змінено. |

У Run_943 кількість AttackDiveTarget перед GC сягала 225145, після GC — 35974; AITask_MoveTo також зникає з найбільших класів після GC. Actors=273. Trace allocator/cache залишався приблизно 33.0/0.3 MiB. Global FName storage майже незмінний; GWarn warning history=0, GLog backlog=0. OutputLog module у headless game не завантажений. Гіпотези накопичення OutputLog history, warning history або Trace cache цими короткими вимірюваннями **не підтверджені**.

Конкретний native allocator/власник залишкового приросту private commit поки не встановлений. Називати проблему доведеним memory leak або заявляти, що вся вона спричинена логуванням, передчасно.

## 3. Мінімальні зміни

1. Три високочастотні повідомлення AttackDiveTask переведено з Warning у окрему категорію `LogDSimAttackTrace`, рівень Verbose. Для повторення детального журналу: `-LogCmds="LogDSimAttackTrace Verbose"`. Умови атаки, StateTree transitions, формули RL, reward, timeout та карта не змінені.
2. Opt-in `-DSimMemoryAudit`: окремий `memory_samples.csv`, приблизно раз на секунду wall-clock; UObject/actor counters, Trace statistics, кожні 10 samples — найбільші класи і FName counters. Моніторинг не є безкоштовним; sampler wall time записується в run summary.
3. Opt-in `-DSimMemoryHeadroomGB` та `-DSimProcessCommitLimitGB` (фактичні одиниці **GiB**, 2³⁰ байт). Попередження на 1.5× запасу або 80% process cap; зупинка на порозі. Механізм best effort: стрибок алокації між samples або зависання game thread може випередити перевірку.
4. Зупинка записує `Complete=false`, `Status=STOPPED_MEMORY_LIMIT`. Активний епізод завершується існуючим шляхом `StoppedManually`, збереженням Q і CSV; його не можна включати до природно завершених навчальних епізодів.
5. Python runner записує `failure_status.json` для раннього завершення; fatal OOM у хвості журналу класифікується `FAILED_OOM`. Цей новий механізм не переписує Run_1000. Повторний реальний OOM навмисно не провокували.
6. Runner чекає `run_summary.json` і перевіряє `Complete`; не вважає наявність останнього CSV достатньою. Перевірка difficulty читає лог потоково, щоб не завантажувати багатогігабайтний файл у Python після Run.
7. Додана опціональна suspension OutputLog history з першої діагностичної гіпотези. В усіх наведених Runs вимкнена; для headless OutputLogLoaded=0 вона не є виправленням або поясненням результату.

### Визначення нових вимірювань

`WorkingSetMB` = UE UsedPhysical / 2²⁰; `PrivateCommitMB` = Windows PROCESS_MEMORY_COUNTERS.PagefileUsage / 2²⁰ через UE UsedVirtual. Це **не** повний reserved virtual address space та не окремий UE heap allocation counter. `SystemCommitUsedMB` = UE TotalVirtual − AvailableVirtual; Windows реалізація бере GlobalMemoryStatusEx pagefile limit/availability (AvailableVirtual обмежено доступним address space). На цьому x64 стенді це оцінка системного committed memory. `SystemPhysicalUsedMB` = TotalPhysical − AvailablePhysical. UObject count — глобальний iterator; actors — тільки поточний game world. Окремий allocator heap counter недоступний у цій інструментації; TraceMemoryMB описує лише tracing.

Q records та час завершення кожного епізоду отримуються з його Q-JSON/CSV у derived `Run_N_episode_memory.csv`. Перший sample після завершення не тотожний синхронному вимірюванню на точній межі епізоду.

## 4. Нові перевірки

Усі Runs нижче діагностичні, не частина фінальних learning curves. Одна арена, Medium, seed 6100, slomo 1, 65 simulated seconds, Reward v2, stable cover, fresh Q, seeded RNG, parallel seed interleave.

| Run | Епізоди | Wall s UE | Private commit MiB, початок → кінець | Результат |
|---|---:|---:|---:|---|
| 940 | 5/5 | 130.02 | 1749.535 → 2102.066 | Первинна діагностика, Warning logs |
| 943 | 5/5 | 142.33 | 1751.898 → 2122.855 | Trace/Class counters, Warning logs |
| 944 | 3/3 | 21.05 | 1744.934 → 1770.863 | Names/WarningHistory counters |
| 945 | 5/5 | 79.71 | 1735.152 → 1830.773 | Verbose AttackDive logs, ErrorCount=0 |
| 942 | 0 природних; 1 StoppedManually | 1.01 | Поріг 1 GiB навмисно нижчий за baseline | PASS перевірки guard; Complete=false, STOPPED_MEMORY_LIMIT |
| 946 | 200/200 | 11376.32 | 1736.566 → 1950.750 | Бюджет завершено; INCOMPLETE через 28 sampler errors |

Run_945 має менший приріст commit, але різну тривалість і фізичні траєкторії. Це попереднє спостереження, не контрольований доказ причинності або довготривалої стабілізації.

- UE build: PASS, `Saved/Logs/OomGuardBuild.log`, попередній logging build `OomLogReductionBuild.log`.
- Python: **24/24 PASS**, `Saved/Logs/OomPythonRegression.log`, зокрема 2 нові тести некоректних memory limits та вимкненого sampler.
- Guard runtime: PASS, `Saved/Experiments/Run_942/{run_summary.json,failure_status.json}`; Python очікувано повертає nonzero, UE завершується штатно з кодом 0.
- Під час розробки інструментації були compile failures на доступі до private screen-message containers та недоступному GetNumNumberedNames. Виправлено; відповідні старі build logs збережено, фінальний build PASS. У Run_943 `ScreenMessages=-1` — недоступне вимірювання, не фактична кількість. Нові Runs мають WarningHistoryCount.

## 5. Stress Run_946

Конфігурація: `Python/DSimBridge/configs/thesis_oom_stress_v1.json`, SHA-256 `02184c30c8719101142a783ef68c8e609d73d9f2ea094a1662fe6cfe8e62eb9d`.

Run Git SHA: `20b13385c9bae8babc20fe531fa395be771ebf7b`. Код збірки відповідає `a3d6a29`; наступний commit додає лише stress config. Manifest також містить фактичний dirty status: існували сторонні звіти/архіви та раніше змінена THESIS_TRAINING_RUNS.csv; вони не включені в нові коміти. Чистоту всього worktree не заявляємо.

Карта SHA-256: `7842558569847f16e67b879580bb9ccb48e78f676201fdedda934a9d21fc3772`. Frozen `thesis_final_v2.json` залишено незмінним, SHA-256 `c7333081a7cce5f0dfcf0bf64293946eb1badc4d9f01f809644a620a552f0267`.

Один процес UE на всі 200 епізодів; без перезапуску між епізодами. Process cap 10 GiB, system headroom 4 GiB, runner wall timeout 21600 s. EpisodeSeed = 6100 + (EpisodeId−1)×7919. Зберігається Q після кожного епізоду. Процес запущено приховано через `Saved/OomInvestigation/run_stress_946.ps1`; launch metadata у `Run_946_launch.json`. Це не запуск основної матриці.

Артефакти:

- `Saved/Experiments/Run_946/manifest.json`, `memory_samples.csv`, `performance_samples.csv`, `Arena_00_RL/episode_summary.csv`, `training_ep_*.json`.
- `Saved/Logs/DSim_Cpp_946.log`, `OomStress_946_stdout.log`, `OomStress_946_stderr.log`.
- `Saved/OomInvestigation/Run_946_process_result.json` і derived plot/JSON формуються wrapper після повернення runner; якщо wrapper аварійно завершиться, перевіряти сирі дані та failure_status, а не припускати завершення.

Після завершення необхідно перевірити 200 природних епізодів, точні seed, унікальність ID, Q-JSON, Complete/ErrorCount; порівняти private commit та нижні точки після GC у перших/останніх блоках по 50 епізодів. Саме відсутність crash недостатня. Якщо пам’ять продовжує суттєво зростати, статус лишається NOT READY навіть за 200/200.

Побудова графіків із уже записаних даних (без запуску UE):

```powershell
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/oom_analysis.py 1000 940 943 944 945 946
```

## 6. Pagefile та SSD

Поточний, а не історичний snapshot: RAM приблизно 31.18 GiB; Windows automatic pagefile=true, C:\pagefile.sys allocated 14944 MiB. У нових samples commit limit приблизно 45.77 GiB. Під час snapshot `disk_snapshot.json` вільно на C: 10 648 678 400 байт (~9.92 GiB), на E: 72 078 307 328 байт (~67.13 GiB). Ці величини змінюються; доступний системний commit залежить також від інших процесів.

Не змінювали pagefile, не видаляли файли і не завершували сторонні процеси. До повтору слід звільнити достатньо місця на системному SSD для росту керованого pagefile та crash dumps або погодити його розміщення/розмір на SSD з достатнім запасом. Не рекомендуємо довільну константу: потрібний ліміт визначається виміряним peak commit усієї системи плюс резерв. Збільшення pagefile не є виправленням підтвердженого або потенційного накопичення пам’яті. [Microsoft: introduction to page files](https://learn.microsoft.com/windows/client-management/introduction-page-file), [визначення розміру за peak commit](https://learn.microsoft.com/en-us/troubleshoot/windows-client/performance/how-to-determine-the-appropriate-page-file-size-for-64-bit-versions-of-windows).

## 7. Відновлення навчання — тільки після аналізу stress та погодження

`training_ep_149.json` не містить повного RNG state/epsilon/backend state: **не використовувати як повний resume**. Run_1000 залишається incomplete historical evidence. Пропонується fresh Run_1300 (лише якщо ID вільний), 300 епізодів, seed 6100, ті самі RL параметри. Наведена команда **не виконана** і не означає READY:

```powershell
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/cpp_smoke.py --run-id 1300 --pair-limit 1 --only-pair 0 --algorithm-source 0 --episodes 300 --time-scale 1 --timeout 28800 --reward-version 2 --stable-cover --difficulty Medium --difficulty-pairs 0 --scenario-seed 6100 --save-training --exact-episode-limit --seeded-training-rng --parallel-seed-interleave --memory-audit --memory-headroom-gb 4 --process-commit-limit-gb 10 --config-sha256 <SHA256_approved_recovery_config>
```

Перед запуском потрібні затверджена нова версія final config з актуальним implementation SHA та її hash, перевірка map hash і доступного commit. Placeholder навмисний: stress config не можна видавати за затверджену final config. Runner відмовляє при існуючому RunId.

Формули навчання не змінено, але logging/monitoring змінюють wall-clock навантаження й можуть вплинути на фізичний runtime. Для однорідного дослідження вся нова фінальна матриця має використовувати один затверджений SHA/config; 149 епізодів Run_1000 не домішуються до повних кривих. Зараз фактичний фінальний прогрес залишається 149/3600 та PPO 0/20480, а не результатами діагностичних Runs.

## 8. Коміти та межі готовності

| Commit | Зміст |
|---|---|
| d2fbe9f | Memory audit і opt-in guard / OutputLog hypothesis |
| 541138a | Trace та transient UObject class counters |
| 97d6535 | Names та warning history counters |
| 0b23ced | Тільки verbosity трьох AttackDive logs |
| a3d6a29 | Warning guard, fail-closed runner, regression tests |
| 20b1338 | Окрема заморожена конфігурація stress |

Залишкові блокери: завершення й аналіз 200-епізодного stress; довготривала поведінка private commit; точний власник незвільнених/зарезервованих алокацій, якщо зростання продовжиться. Не проведено нового UE automation suite після інструментації; є успішна UE build та короткі реальні runtime перевірки. Карту, історичні Runs, оригінальний DSim та recovery worktree не змінювали; merge/push не виконували.
