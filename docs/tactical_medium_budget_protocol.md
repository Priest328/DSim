# Tactical Medium V2: протокол порівнюваного бюджету

## Рішення

**Технічний протокол природних епізодних checkpoint працює.** Він не додає адміністративної terminal-винагороди й не змінює активний епізод. Однак цілі 60/120 означають *мінімальну* кількість committed Q updates: фактично v1 має 79/164, v2 — 73/203. Тому ці чотири моделі **не є моделями з рівними бюджетами досвіду**. Результати можна показувати проти фактичного числа оновлень, але не використовувати для твердження, що v1 чи v2 краща при однакових 60 або 120 переходах.

Fixed-step paced повторюється побітово для перевірених seed і обох state-версій. Paced/uncapped v1 лишається семантично еквівалентною у цій парі, а v2 після 245 переходів розходиться в дискретному стані й наступній дії. Через це **розширену v1/v2 серію не розпочато**. Для наступного контрольованого ordinary/paced Medium дослідження слід заздалегідь задати процедуру аналізу за фактичною кількістю оновлень або окремо реалізувати й перевірити точний shadow snapshot; не називати поточні checkpoint «60» і «120» без фактичних чисел.

## Чому попередні бюджети 60/120 відрізнялися

`RecordSynchronizedTransition()` додає завершений перехід до collector. Коли `ExecutedActions` досягає `DSimSharedQActionBudgets`, `IsSynchronizedPolicyBlocked()` припиняє нові рішення і brain ставиться на паузу. Активний епізод при цьому не закінчується. При природному завершенні `FinishEpisodeForPair()` викликає `Agent->FinishEpisode`, записує terminal reward у pending transition, завершує епізод, виконує episode-boundary `SharedQ.Synchronize()`, публікує нову policy version і атомарно зберігає Q. У Runs 8520/8524 остання прийнята дія чекала до природного timeout 65 simulated seconds, тому її reward відрізнився на `-0.2` від 60-го переходу безперервних Runs 8523/8525. Це не втрачений і не дубльований update, але адміністративна межа змінила семантику credit assignment. Старі raw Runs залишені незмінними.

## `episode_boundary_v1`

- Guarded one-arena `TacticalMediumV2_LateralHornbeam`, fixed 60 Hz, paced/uncapped, fresh Q, episode barrier `K=1`, детерміновані BT/timer/navigation controls, фізичний дрон і AttackDive V2. П'ять **повних природних епізодів** із `--exact-episode-limit`; action quota немає. Звичайний RL та історичні режими не змінено.
- UE вже писав `shared_q_policy_vNNNN.json` атомарно після кожного опублікованого бар’єра. Новий `shared_q_budget_checkpoints.py` лише **після завершення Run** читає ці файли та атомарно створює `checkpoint_targets.json`. Нового checkpoint-запису під час епізоду чи посеред бар’єра немає; live learner, pending action, RNG і policy publication не зачіпаються.
- Для кожної цілі 60/120 індекс вибирає перший checkpoint з `AppliedTransitions >= target`. Він вимагає `Complete=true`, `ErrorCount=0`, одну арену, `ExecutedActions=CommittedUpdates=AppliedTransitions`, завершений епізод і окремі зростаючі бар’єри. Записує requested/actual updates, policy version, episode ID, ознаку publication, SHA-256 файлу та Q SHA-1. Сам Q-файл лишається у старому форматі й завантажується existing frozen evaluator без навчання. Snapshot ініціалізації й кожен бар’єр продовжують зберігатися незалежно від індексу.
- Це **альтернатива exact-60 snapshot**, дозволена епізодним контрактом. При `K=1` точний проміжний знімок після 60 committed updates неможливий, якщо 60-й перехід усередині епізоду: жоден commit і publication до природного бар’єра ще не відбувся. Ми не вводили новий mid-episode barrier і не називаємо buffered finalized transitions committed updates.
- Порівняння «з/без додаткової серіалізації» тут не є двома runtime-режимами: обидва пишуть той самий обов'язковий checkpoint після кожного епізоду; індекс створюється post-run. Підтвердження невпливу: модульний тест перевіряє вибір та відмову від перезапису; same-seed повні step/transition traces і Q hashes у 8542/8543 та 8545/8546 збігаються. Вимірювати runtime overhead індексу як overhead навчання було б хибно.

## Версії та сирі дані

- Гілка `experiment/reliability-validation`, чистий source HEAD нових успішних Runs `a1fce79ff4f06e7999af539652948939362f6284`; UE 5.8 Development Editor.
- Map `Content/Maps/L_TestMap.umap` SHA-256 `7842558569847F16E67B879580BB9CCB48E78F676201FDEDDA934A9D21FC3772`; scenario JSON SHA-256 `2C1E348B8E4C9A29E170298443029F050C404E7E219DEA1D72F7138ACF519A5A`. Обидва незмінні. Alpha 0.3, gamma 0.95, epsilon 0.2, Reward/Observation v2, stable cover, 65 simulated-second timeout, seed10720. Holdout 19900/29900 не використано.
- Raw: `Saved/Experiments/Run_8542`–`Run_8547` із `manifest.json`, `run_summary.json`, `episode_summary.csv`, `performance_samples.csv`, `shared_q_transitions.csv`, `shared_q_rewards.csv`, `shared_q_barriers.csv`, `step_trace.csv`, `event_trace.csv`, policy JSON та `checkpoint_targets.json`; логи `Saved/Logs/DSim_Cpp_8542.log`–`DSim_Cpp_8547.log`.
- Неуспішні Run_8530/8536 та diagnostic log 8537 збережені окремо: спершу діяв нижчий Blueprint episode limit без `--exact-episode-limit`, потім UE `FParse::Value` обрізав `60,120` до `60`. Виправлення CLI/парсингу закомічені до успішних Runs. У цих діагностичних запусках навчальних епізодів немає.

| Run | State | Clock | Completed episodes | Accepted = committed | 60-target actual / episode / version | 120-target actual / episode / version | Wall s |
| ---: | --- | --- | ---: | ---: | --- | --- | ---: |
| 8542 | v1 | paced | 5 | 164 | 79 / 3 / 3 | 164 / 5 / 5 | 87.475 |
| 8543 | v1 | paced repeat | 5 | 164 | 79 / 3 / 3 | 164 / 5 / 5 | 87.484 |
| 8544 | v1 | uncapped | 5 | 164 | 79 / 3 / 3 | 164 / 5 / 5 | 5.156 |
| 8545 | v2 | paced | 5 | 313 | 73 / 2 / 2 | 203 / 3 / 3 | 162.024 |
| 8546 | v2 | paced repeat | 5 | 313 | 73 / 2 / 2 | 203 / 3 / 3 | 162.050 |
| 8547 | v2 | uncapped | 5 | 313 | 73 / 2 / 2 | 203 / 3 / 3 | 9.197 |

Усі шість `Complete=true`, `ErrorCount=0`, `UnattributedRewardTotal=0`, policy versions 0→5, і `shared_q_contract.py` PASS. Timeout у v2 episode3 є природним 65-секундним terminal, не наслідком checkpoint target. Ці wall times не є контрольованим speedup-експериментом.

## Відтворюваність і перша розбіжність

**Same seed, paced.** 8542/8543 та 8545/8546 мають побітово однакові `shared_q_transitions.csv`, `transition_trace.csv`, `step_trace.csv`, `event_trace.csv`, однакові Q SHA-1 на обох цільових бар'єрах і однаковий фінальний Q hash. Це доводить відтворюваність у цих двох повторах, не для всіх seed чи фізичних подій.

**v1 paced/uncapped, 8542/8544.** 164/164 записи мають однакові episode/step/policy/state/action/next-state/terminal; event traces однакові. Максимальна різниця reward `4e-9`, goal-coordinate `3e-8`, Q-value `1.164e-9`; Q key sets однакові (93) і greedy mismatch 0. Exact Q hashes різні, тому побітової тотожності немає.

**v2 paced/uncapped, 8545/8547.** Accepted/finalized/committed counts =313, п'ять однакових terminal categories, policy versions і бар'єри валідні, але семантичний trace не еквівалентний. Перший помітний фізичний розрив — world step 7529, episode4: в `AttackRun` paced drone перемістився приблизно на 11 см, а uncapped залишився на попередній позиції до наступного tick; на step7530 позиції знову майже збіглися. Root cause цього one-tick scheduling з raw trace **не доведений**. Перший відмінний Q-state з'явився у transition index245: `NextState=1150` paced проти `1122` uncapped, хоча goal coordinates і reward були близькі. Реальне drone-relative Y в observation змінило знак (`-0.000355` проти `+0.000622`), тому relative-drone sector став 7 проти 0. На наступному рішенні index246 paced вибрав TowardGoal, uncapped TowardCover. Фінальні Q мають 57 проти 56 ключів; для 56 спільних ключів max Q difference `0.00167946` (greedy mismatch 0 на спільних ключах), але додатковий state1150 та різна фактична дія не дозволяють заявити policy equivalence. Collision/event traces однакові у цій парі; збіг terminal outcomes не виправляє розходження дій.

## Frozen завантаження checkpoint (один development seed, не оцінка якості)

На seed9720, в однаковому ordinary-clock Medium evaluation, кожен файл окремо завантажено; `GlobalQUpdates=0`, `Complete=true`, `ErrorCount=0`, SHA-256 джерельного Q-файлу після inference дорівнює SHA у manifest. Усі чотири незалежні `shared_q_contract.py` PASS.

| Evaluation Run | State | Training actual updates | Finish | Return | Sim episode s | Actions | TowardCover |
| ---: | --- | ---: | --- | ---: | ---: | ---: | ---: |
| 8550 | v1 | 79 | GoalReached | 1.0591 | 8.4575 | 16 | 0 |
| 8551 | v1 | 164 | BotKilledByDrone | -0.9741 | 4.5169 | 8 | 0 |
| 8552 | v2 | 73 | GoalReached | 1.1572 | 24.8378 | 50 | 11 |
| 8553 | v2 | 203 | Timeout | -0.0763 | 65.0013 | 129 | 33 |

Це лише smoke завантаження та frozen обліку. Один development-епізод на модель не дає довірчого інтервалу чи висновку про покращення; більший checkpoint навіть може погіршити результат. Незалежний multi-seed learning-quality study не запущено, бо фактичні досвідні бюджети не рівні, а v2 paced/uncapped має відмінні дії. Reserved final holdout не торкалися.

## Верифікація та команди

- UE 5.8 build PASS: `Saved/Logs/TacticalBudget_Build3.log`.
- UE Automation 17 PASS, 0 FAIL: `Saved/Logs/TacticalBudget_Automation.log`.
- Python regression 80/80 PASS: `Saved/Logs/TacticalBudget_FinalPythonTests.log`.
- Independent shared-Q contracts PASS для 8542–8547 і 8550–8553. Приклад: `uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/shared_q_contract.py Saved/Experiments/Run_8542`.
- `git diff --check` PASS; source tree був clean на момент успішних Runs. Full UE command, seed, source snapshot SHA, dirty status, map hash і параметри — у відповідному `manifest.json`.
- Відтворення базового bounded training: `uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/cpp_smoke.py --run-id <new-id> --scenario-seed 10720 --pair-limit 1 --benchmark-arenas 1 --all-pairs-rl --difficulty Medium --difficulty-pairs 0 --time-scale 1 --episodes 5 --exact-episode-limit --timeout 900 --seeded-training-rng --reward-version 2 --observation-version 2 --stable-cover --drone-physical-collision --autonomous-hornbeam-probe --drone-local-avoidance-probe --autonomous-cover-attack-probe --autonomous-exposed-route-probe --trace-navigation --tactical-goal-v2 --tactical-goal-distance-cm 3000 --tactical-lateral-offset-cm 600 --tactical-bot-speed -1 --attack-dive-version 2 --attack-v2-horizon 1.5 --attack-v2-correction 0.1 --attack-v2-turn-rate 180 --attack-v2-duration 3 --attack-v2-aim-offset-z -32 --shared-q --sync-episodes 1 --shared-q-alpha 0.3 --shared-q-gamma 0.95 --shared-q-epsilon 0.2 --shared-q-action-audit --shared-q-state-version 1 --fixed-simulation-fps 60 --fixed-clock-mode paced --hybrid-tactical-medium-pilot --deterministic-bt-service --quantize-fixed-timers --quantize-nav-block-detection --trace-fixed-steps --shared-q-episode-checkpoint-targets 60,120`. Змінювати лише новий RunId, state-version і clock-mode для зазначених пар. Не перезаписувати історичні Runs.

**Подальша готовність:** ordinary/paced Medium придатний для bounded повторів із natural episode-boundary checkpoint і аналізом за фактичним update count. Рівнобюджетне порівняння v1/v2 на точних 60/120 updates — **не готове**. Accelerated Medium v2 paced/uncapped equivalence — **FAIL у перевіреній парі**; multi-arena Hybrid і PPO цим протоколом не дозволені. Наступний змістовний крок — окремо вирішити точну фіксацію Q після заданої кількості finalized transitions без publication або наперед визначити статистичний аналіз для нерівних епізодних меж; фізичні й reward-контракти не змінювати.
