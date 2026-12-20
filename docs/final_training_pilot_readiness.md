# DSim: фінальний gate перед великими навчальними серіями

## Протокол і походження

Матриця 30-епізодного пілота зафіксована до запусків у `Python/DSimBridge/configs/tactical_30_episode_pilot_v1.json` (SHA-256 `38F9F94DD1940877848E9645FE17D47DCBFDEE05AAB963C43F8C93B1763BB687`). Основні Runs 8900–8905 і frozen Runs 8910–8979 записали чистий Git `db0994559dba5042b87c38fe874745c1b5db4f7b`. Діагностичний same-seed повтор Run_8980 був окремо оголошений до виконання в `tactical_30_reproduction_v1.json` (SHA-256 `A383AB20E4CBEB5A32B0A60C2B30FCD80E115A9C562BE6C0142DADD7EC1CF462`), Git `67ae6e1`; відмінність цього SHA — лише контрольна конфігурація, UE DLL збігається. Карта `L_TestMap`: SHA-256 `7842558569847F16E67B879580BB9CCB48E78F676201FDEDDA934A9D21FC3772`; `TacticalMediumV2_LateralHornbeam`: `2C1E348B8E4C9A29E170298443029F050C404E7E219DEA1D72F7138ACF519A5A`. Карту, spawn/goal/cover геометрію, AttackDive V2, Reward v2, Q-формули, обидва представлення стану і семантику дій не змінено. Новий код лише дозволяє **вузький opt-in** профіль 30 природних епізодів із checkpoints 10/30; `episode_boundary_v1` не змінено.

Три незалежні training seeds 12020, 12021, 12022 застосовані попарно до shared-Q v1 та threat-aware v2. Одна фізична арена, fixed 60 Hz paced, alpha 0.3, gamma 0.95, epsilon 0.2, порожня початкова Q, природний episode-boundary barrier. `shared_q_policy_v0000.json` — checkpoint 0; `checkpoint_episodes.json` вибирає опубліковані природні snapshots після епізодів 10 і 30. Жоден епізод не обірвано для досягнення transition quota. Frozen evaluation: epsilon 0, без Q-update, п'ять development EpisodeSeed 9720, 9721, 9722, 9730, 9820 для кожного checkpoint 10/30 і порожніх Q v1/v2. Holdout 19900/29900 не використано.

## Чому дев'ять різних seed ID не дали дев'ять різних задач

`ADSimSimulationManager` формує `EpisodeScenarioSeed = base + (episode−1)×7919` для однієї арени; ініціалізує per-episode `ScenarioStream`, окремий shared-Q training RNG та seeded drone RNG. Seed впливає на зміщення spawn лише якщо `ScenarioJitter>0`; у замороженому tactical сценарії jitter = 0, а `AutonomousHornbeamProbe` виставляє фіксовані bot/drone/goal трансформи. `ScenarioRandomForBot()` викликається RandomMove BT task; drone `SampleRandomAttackOffset()` викликається StateTree `RandomizedAttack`, тоді як AttackDive V2 має детерміноване коригування на fixed ticks. Frozen greedy policy із TowardGoal може не спожити жодного випадкового числа. Також StateTree вибирає стани за поточними умовами, а не обов'язково за seed. Різні `EpisodeSeed` **не гарантують** різних початкових станів або траєкторій.

Реальні дані це підтверджують: у попередньому дев'яти-seed evaluation 4/12 learned checkpoints мали побайтово однакові `transition_trace.csv` на семи нових seeds. У цьому п'яти-seed пілоті **3/12** learned checkpoints та обидві порожні Q мали лише **один** унікальний transition trace серед п'яти Run; решта checkpoints мали п'ять. Відмінності в інших checkpoints узгоджуються зі споживанням RNG при RandomMove або атакувальних гілках, але окреме причинне інструментування кожного RNG draw не проводилося. Порядок/історія reset не доведені нейтральними для всіх seed: попередній seed17739 був другим епізодом після reset. Поточний sampled повний same-seed повтор підтверджує стабільність одного 30-епізодного послідовного запуску, не загальну незалежність усіх evaluation seeds.

## Фактичні навчальні бюджети

| Run | Seed | State | Natural episodes | Q updates 10 / 30 | Goal / BotKilled / DroneCrashed / Timeout | Sim s | Active wall s | Q states at 30 |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 8900 | 12020 | v1 | 30 | 271 / 938 | 25 / 4 / 1 / 0 | 475.9 | 505.2 | 266 |
| 8901 | 12020 | v2 | 30 | 305 / 906 | 27 / 3 / 0 / 0 | 460.8 | 490.3 | 68 |
| 8902 | 12021 | v1 | 30 | 306 / 1078 | 25 / 3 / 2 / 0 | 547.5 | 576.8 | 272 |
| 8903 | 12021 | v2 | 30 | 219 / 781 | 29 / 0 / 0 / 1 | 397.5 | 426.8 | 75 |
| 8904 | 12022 | v1 | 30 | 271 / 1133 | 22 / 4 / 4 / 0 | 573.3 | 602.6 | 288 |
| 8905 | 12022 | v2 | 30 | 231 / 1121 | 25 / 0 / 3 / 2 | 567.2 | 596.5 | 69 |

Усі 180 епізодів природно завершені, `Complete=true`, `ErrorCount=0`, `GlobalQUpdates=ExecutedActions`, snapshots 0/10/30 читаються та мають зафіксовані SHA. End-to-end wall із UE startup, повні SHA checkpoint і state-action visitation наведено в `docs/experiment_data/tactical_30_pilot/training_models.csv`; per-episode дані — `training_episodes.csv`. Кількість відвіданих Q states v1 (266–288) і v2 (68–75) істотно різниться; це **опис станопростору**, не доведена причина різниці якості. Однакові 30 епізодів не є рівними Q-update budgets (781–1133).

## Заморожені результати та контрольні політики

Кожна клітинка — GoalReached із 5 спільних development епізодів. Перша одиниця невизначеності — незалежна training seed (n=3), не п'ять епізодів однієї моделі.

| Training seed | v1 після 10 / 30 | v2 після 10 / 30 |
|---:|---:|---:|
| 12020 | 5/5 → 3/5 | 5/5 → 5/5 |
| 12021 | 5/5 → 3/5 | 4/5 → 3/5 |
| 12022 | 3/5 → 3/5 | 5/5 → 3/5 |

Середня seed-level частка GoalReached ± вибіркове SD: v1 checkpoint10 **0.867 ± 0.231**, checkpoint30 **0.600 ± 0.000**; v2 checkpoint10 **0.933 ± 0.115**, checkpoint30 **0.733 ± 0.231**. Парні v2−v1 різниці після 10 епізодів: 0, −0.2, +0.4; після 30: +0.4, 0, 0. Це три реплікації, тож статистичної переваги v2 не встановлено. За 30 епізодів у кожній версії є checkpoints з гіршим GoalReached, ніж після 10; збільшення бюджету саме по собі не дало стійкого поліпшення. Графіки наведено за **двома різними осями**: природні епізоди і фактичні committed updates; між sparse checkpoints не інтерпольовано уявний exact-budget результат.

Поточні empty-Q v1/v2 (checkpoint 0) обидві дали **5/5 GoalReached**, mean return **1.0591**, mean time to goal **6.667 simulated s**, sampled фізично заблокований LoS **0 s**. Попередні scripted TowardGoal і CoverThenGoal на тих самих п'яти seeds дали відповідно **5/5**, return **1.0591**, 6.667 s та **5/5**, return **1.1588**, 11.65 s, sampled protected **4.817 s**. Це source-linked тактичний reference зі старого UE DLL (між версіями змінено лише pilot guard); його не змішано з поточними checkpoint 0 Runs. CoverThenGoal демонструє фізичне укриття й вищу винагороду, але не кращу виживаність на цих seeds: усі контролі вже досягли цілі. Learned v2 seed12020 checkpoint10/30 має return близько 1.159/1.159, проте інші seed-моделі цього не повторили; серед learned checkpoint30 успіх 3/5 у п'яти з шести моделей. Дані return, BotKilled, DroneCrashed, Timeout, survival duration, goal progress, action distribution і sampled cover time для **кожного** Run наведено в `evaluation_models.csv` та `evaluation_episodes.csv`.

## Повторюваність, перевірки, обмеження

Run_8980 — повний повтор Run_8900 із seed12020, v1, 30 епізодами; він **не** є четвертою незалежною training seed. `transition_trace.csv` та `step_trace.csv` мають однакові SHA-256 в обох Runs; QHashSHA1 після 0, 10 і 30 епізодів однакові, 938 committed updates однакові. Повні SHA і стан перевірки у `reproduction.json`. Це підтверджує sampled deterministic paced 60 Hz contract; paced/uncapped Medium equivalence тут не тестували.

UE 5.8 build PASS (`Saved/Logs/Tactical30_Build.log`); DSim Automation 17/17 PASS, ще один engine test PASS, exit 0 (`Saved/Logs/Tactical30_Automation.log`); Python regressions 81/81 PASS (`Saved/Logs/Tactical30_PythonTests_Post.log`). Незалежні shared-Q contracts **77/77 PASS** для шести training, 70 frozen і repeat Runs (`Saved/Logs/Tactical30_Contract_*.log`). У цих Runs не знайдено `LogStateTree: Error` або `LogClass: Error`. Зустрічаються engine `UnifiedErrorTest` diagnostic log lines; їх не видаємо за StateTree failures. `git diff --check` PASS. Генератор таблиць і графіків: `Python/DSimBridge/tactical_30_analysis.py`; сирі Runs у `Saved/Experiments/Run_8900`–`Run_8905`, `Run_8910`–`Run_8979`, `Run_8980` з manifests, traces, Q JSON, summaries і performance samples. Жоден історичний Run не змінено.

## Рішення перед серіями по 300 епізодів

**Технічний 30-епізодний Q-пілот: PASS. Науковий gate для висновку про адаптивне покращення GoalReached: NOT READY.** Причина — empty-Q та TowardGoal уже мають стелю 5/5 на development seeds, деякі seeds дають однакові trajectories, а learned моделі не показують стабільної переваги GoalReached або return між трьома незалежними training seeds. Метрики часу, return і фізичного прикриття розрізняють тактичні маршрути, але cover reward і довший шлях треба аналізувати окремо від виживаності. Наявний opt-in guard навмисно обмежений 30 епізодами; 300-епізодна матриця також потребує окремого схваленого протоколу довготривалої пам'яті та checkpoint/resume. Збільшувати навчальний бюджет без нової передоголошеної гіпотези щодо якості політики не обґрунтовано.

**PPO pilot — окремий gate:** підтвердити training/inference Observation v2 та action mapping, valid executed transitions, frozen deterministic evaluation із 0 updates, optimizer/RNG/rollout resume або короткі незалежні завершені Runs, а також development набір без success ceiling. У цій роботі PPO не запускали.

**Multi-arena Hybrid Medium pilot — окремий gate:** довести paced/uncapped Medium equivalence на реальних shared-Q переходах та AttackDive/колізіях; для 2/4 арен перевірити policy versions, terminal reward exact-once, фізичну ізоляцію, seed streams, NavMesh/StateTree startup і barrier waiting. GoalOnly hybrid технічні результати не поширюються автоматично на Medium. У цій роботі Hybrid не запускали.
