# Аудит ізоляції моделей у чотирьох незалежних аренах

**Джерела:** `Source/DSim/AI/Training/DSimSimulationManager.cpp/.h`, `Source/DSim/AI/ML/DSim*AlgorithmComponent.cpp`, протокол `Python/DSimBridge/configs/independent_parallel_learning_v1.json`, Runs 13300/13301 та 13310–13324. Git SHA вимірювань `f42c92e85c9e2cb72655e9ee91fa65c944a0bfc3`.

| Pair | Фізична арена | Клас із `EffectiveTrainingConfig` | Збереження у паралельному Run_13314 |
|---:|---|---|---|
| 0 | Pair 0 | `UDSimReinforcementLearningComp` — Episodic return, legacy 2D | `Arena_00_RL/training_ep_001..005.json` |
| 1 | Pair 1 | `UDSimTDQLearningAlgorithmComponent` — TD | `Arena_01_TD_Q_Learning/training_ep_001..005.json` |
| 2 | Pair 2 | `UDSimSarsaAlgorithmComponent` — SARSA | `Arena_02_SARSA/training_ep_001..005.json` |
| 3 | Pair 3 | `UDSimDoubleQLearningAlgorithmComponent` — Double Q | `Arena_03_Double Q-Learning/training_ep_001..005.json` |

**Факти з runtime:** `run_summary.json` кожного паралельного Run_13314/13319/13324 має чотири активні арени та перелік чотирьох класів. Епізоди різних пар перекриваються за world time в одному UE-процесі; це не серія чотирьох прихованих процесів. Вивід кожної пари має свій `PairIndex`, `EpisodeId`, `EpisodeSeed` і каталог моделі. `OutputTrainingFile` з `episode_summary.csv` посилається на відповідний існуючий файл; 120/120 епізодних моделей наявні, 24 фінальні моделі мають ненульові Q-значення. Їхні SHA-256, розмір таблиць і кількість ненульових Q значень наведено в `INDEPENDENT_PARALLEL_CHECKPOINTS.csv`. У Double Q присутні **дві незалежні** таблиці `qTableA`/`qTableB`; у Run_13313 після п’ятого епізоду вони різняться, мають 61 і 66 ненульових Q значень відповідно.

**Seed-контракт:** новий опційний `DSimIndependentReferenceArenaCount=4` не змінює історичні режими. Для кожної фізичної пари й номера епізоду він застосовує той самий seed у послідовному й одночасному запуску: `base + (4·(episode−1)+pair)·7919`. Контролер перевірив кожен із 120 записів. Навчальний RNG окремо ініціалізується для кожної пари з base seed і PairIndex у `EnsureAlgorithmForPair`. Початкове поле `initial_table=` у `EffectiveTrainingConfig` порожнє; `-DSimFreshTraining` увімкнено. Різні природні траєкторії за того самого seed не є автоматично змішуванням моделей: оновлення AI і фізики в одному світі мають інший порядок і навантаження.

**Винагороди й термінали:** `episode_summary.csv` містить по п’ять унікальних природних `EpisodeId` для кожної пари. У 119/120 випадків окремий `[BotAgent] Episode` рядок журналу підтверджує `unassignedReward=0`; дубльованих ідентичностей немає. Run_13322/Pair2/Episode5 має збережені summary, telemetry, checkpoint і `Complete=true`, але фінальний рядок журналу відсутній через обірваний log flush. Точну кратність callback для цього епізоду з логу встановити неможливо; агрегатор відзначає `TerminalLogMissingCount=1`, не перейменовує це на PASS логу. Системного доказу міжаренного перенесення винагороди не знайдено.

**Навчальні оновлення:** Episodic виконує зворотний прохід `OnEpisodeEnd`, TD/SARSA/Double Q оновлюють pending transition за своєю формулою. Збережені legacy артефакти не містять окремого числового лічильника фактично застосованих Q-оновлень. Тому в дослідженні наведено виконані дії, виклики `DSim_CompleteTransition` та зміну Q-таблиць, а **точна кількість математичних оновлень позначена як недоступна**. Немає підстав підміняти її загальною кількістю дій.

## Кілька незалежних Shared-Q груп

Актуальний `ADSimSimulationManager` містить один член `FDSimSynchronizedQCore SharedQ` (`DSimSimulationManager.h`), одну конфігурацію `SharedQ.Configure(ActivePairs, …)` та одне коло barrier/policy publication. У PairConfigs можна вибрати або незалежні алгоритми, або один спільний backend; `FourIndependent` і `SharedQ` взаємовиключні. **Дві незалежні Shared-Q групи 2+2 одночасно не підтримуються**. Runtime-тест 2+2 не запускався, бо створив би нову архітектуру, не наявний режим. Це обмеження не заперечує перевірених 1/2/4 арен з **однією** Shared-Q таблицею у попередніх дослідженнях.

Кілька незалежних екземплярів **одного** legacy-алгоритму не перевірялися: заморожена карта задає чотири різні класи, а наявний CLI override `DSimPair0AlgorithmSource` стосується лише Pair 0. Для цього додаткового контролю довелося б вводити новий окремий profile/override; до цього завершального дослідження його не додавали.
