# Tactical Medium V2: відтворюваність навчання

## Рішення

**Fixed-step paced відтворює коротке навчання з тим самим seed побітово на рівні переходів і Q-таблиці (v1, Runs 8520/8521).** Paced/uncapped дають однакові дискретні стани, дії, термінали й порядок оновлень у перевіреній парі v1; різниця Q не перевищує `1.17e-9` і не змінює greedy-дію на жодному з 52 записаних станів. Це вузький позитивний результат, а не доказ загальної детермінованості Medium.

**Повний префікс із 60 переходів при бюджетах 60 і 120 не збігається.** Перші 59 переходів обох state-версій збігаються точно за всіма семантичними полями, окрім `WorldSeconds`; на 60-му короткий Run перестає запитувати дії, але чекає природного timeout і додає `-0.2` до останнього переходу. Довший Run продовжує дії та не має terminal на цій межі. Тому результати різних action-budget Run не можна трактувати як вкладені траєкторії. Більший навчальний експеримент за такою схемою наразі **не обґрунтований**. Це ефект правила зупинки, а не підтвердження нестабільності Bellman-формули.

Сценарій, карта, Reward v2, AttackDive V2, StateTree, RL-формули та звичайний режим навчання не змінені. Додано лише вузький opt-in дозвіл на one-arena Medium shared-Q fixed 60 Hz для діагностики. Валідаційні Runs зберігаються окремо від історичних.

## Джерела й умови

- Вхідний чистий HEAD `ae1e2912dad5c4bc976b8b054a1b07c427292213`. Діагностичний guard закомічено перед новими Runs: `7311fd9050718a18e762c0ad9c7df2ed7845d455`.
- UE 5.8 Development Editor; одна фізична арена; Medium `TacticalMediumV2_LateralHornbeam`; fixed 60 Hz; `slomo 1`; episode-boundary shared-Q barrier `K=1`; fresh Q; training seed 10720; reward/observation v2; stable cover; seeded RNG; 65 simulated-second timeout; deterministic BT, fixed timers and navigation boundaries; physical drone, AttackDive V2. Alpha 0.3, gamma 0.95, epsilon 0.2.
- Map SHA-256 `7842558569847F16E67B879580BB9CCB48E78F676201FDEDDA934A9D21FC3772`; scenario JSON SHA-256 `2C1E348B8E4C9A29E170298443029F050C404E7E219DEA1D72F7138ACF519A5A`. Обидва незмінні.
- Сирі дані: `Saved/Experiments/Run_8520`–`Run_8525` (manifest, step/event/transition traces, action lifecycle, Q snapshots, episode/performance CSV, run summary) і `Saved/Logs/DSim_Cpp_8520.log`–`DSim_Cpp_8525.log`. Кожен Run має `Complete=true`, `ErrorCount=0`, точне accepted/finalized/committed accounting і `UnattributedRewardTotal=0`; незалежний `shared_q_contract.py` PASS для всіх шести.

| Run | State | Clock | Action budget | Episodes | Outcomes | Q updates | Wall s |
| ---: | --- | --- | ---: | ---: | --- | ---: | ---: |
| 8520 | v1 | paced | 60 | 3 | Goal, Goal, Timeout | 60 | 90.888 |
| 8521 | v1 | paced повтор | 60 | 3 | Goal, Goal, Timeout | 60 | 90.888 |
| 8522 | v1 | uncapped | 60 | 3 | Goal, Goal, Timeout | 60 | 5.411 |
| 8523 | v1 | paced | 120 | 5 | Goal, Goal, DroneCrashed, Goal, Goal | 120 | 70.388 |
| 8524 | v2 | paced | 60 | 2 | Goal, Timeout | 60 | 82.132 |
| 8525 | v2 | paced | 120 | 3 | Goal, Goal, Goal | 120 | 67.390 |

Wall s тут є `run_summary.json` wall time; цей малий набір не є оцінкою масштабування чи якості навчання. Paced/uncapped мають однакове симуляційне навантаження лише в парі 8520/8522, але це один seed і не доводить статистичної переваги. Run 8523/8525 завершилися швидше за короткі, бо траєкторії і кількість timeout відрізняються.

## Аудит звичайного clock

У попередніх same-seed парах 60/120 action budgets (`8440/8482`, `8441/8483`, `8442/8484`, `8443/8485`, `8480/8486`, `8481/8487`) спільний `(State,Action,NextState)` префікс мав відповідно 3, 6, 1, 2, 3 і 5 переходів. Для 8440/8482 стартові координати однакові: drone `(-731.168,6233.596,249.577)`, bot `(-431.168,6233.596,71.650)`; обидва перші рішення `TowardGoal` зі стану `1076002817` і нульової Q. Але перший запит відбувся при world time `0.470761` проти `0.573144` с. Інші ordinary-clock пари також мають різний час першого запиту. Отже, розходження виникає до Q-оновлень і до межі бюджету. Причина на рівні конкретного Game Thread/StateTree/MoveTo tick **не встановлена**, бо старі ordinary Runs не мають покрокового DeltaTime/BT/StateTree trace. Variable DeltaTime та порядок scheduling — правдоподібні пояснення, не доведений root cause. Немає підстав приписувати ранню розбіжність самому бюджету або RNG.

## Fixed-step same-seed і paced/uncapped

8520/8521: `shared_q_transitions.csv`, `transition_trace.csv`, `step_trace.csv`, `event_trace.csv` мають однакові SHA-256; фінальний Q SHA-1 обох `34A6CD33045B8B5AA62EFFB2E16A36EA5BBDDB98`. Три однакові terminal outcomes і policy versions 0→3. Запис wall/barrier telemetry природно різниться, але семантичні траси тотожні.

8520/8522: 60/60 записів мають однакові `PairIndex`, `EpisodeId`, `StepIndex`, `PolicyVersion`, `State`, `Action`, `NextState`, `Terminal`. Перший ненульовий розрив — `WorldSeconds` уже в переході 0 (~`1.14e-7` с), а reward вперше відрізняється в переході 3 (`2e-9`). Максимум reward `4e-9`, goal-coordinate `3e-8`, Q `1.164e-9`; Q key sets однакові (52 записи), greedy mismatch 0. Step traces мають по 5318 рядків; однакові world-step, episode, BT node, drone state, movement mode й active action у кожному рядку. Максимум округленої координатної різниці бота/дрона `0.001` см. Event traces побітово однакові (start/Goal/Goal/Timeout); у цій парі немає collision callback, тому висновок не поширюється на collision-heavy траєкторії. Exact Q hashes різні: paced `34A6...`, uncapped `696F39377C9831B18F8E9DD258392E9D81B155E9`.

## Межа 60/120 та credit assignment

У 8520/8523 (v1) і 8524/8525 (v2) перші **59** переходів однакові за State, Action, NextState, Reward, Terminal, policy version та goal coordinates. У v1 короткий перехід 60 має reward `-0.197189391`, terminal=1, world=90.6833; довгий — `0.002810620`, terminal=0, world=33.1833. У v2 відповідно `-0.197200447`, terminal=1, world=81.9167 проти `0.002799559`, terminal=0, world=31.9167. Різниця рівно `-0.2` — timeout reward. На короткій межі pending action чекає завершення епізоду через 65 simulated seconds, тоді як довгий Run робить нові policy decisions. Це не втрачений reward чи дубльований update: контракти PASS; це різні terminal semantics кінцевого переходу через action-budget stop. Потрібен окремий versioned протокол порівняння, який завершує збір на спільній природній межі епізоду або трактує адміністративну межу як truncation без природного terminal reward. Поточні історичні Runs не переписувати.

## Стан і репрезентація

Код `FDSimSynchronizedQCore::StateFromObservation` для v1 квантує відносні Goal X/Y у 100-см bins і додає один bit `cover_available`; drone-relative information і `cover_between` у ключі відсутні. v2 використовує goal-distance bins по 2000 см, 8 goal sectors, 8 drone-distance bins, 8 relative-drone sectors, `cover_available` і `cover_between`. Отже, v2 вводить threat-awareness, але втрачає точне X/Y положення цілі v1; різні точки одного 2000-см кільця й сектора можуть мати один key. Жодна версія не кодує «вже біля cover destination», поточний MoveTo status або історію дій. Це джерела можливого state aliasing, а не доведена причина кожної невдалої політики.

Нові training traces: v1 60/120 має 52/84 distinct state keys; v2 60/120 має 22/35. Максимальна кількість відвідувань одного ключа 3/5 для v1 і 8/14 для v2. Action counts Goal/Cover/Random: v1 60=`51/4/5`, v1 120=`95/15/10`; v2 60=`49/6/5`, v2 120=`85/21/14`. Це підтверджує грубіше групування позицій у v2 і різну state visitation; самі частоти не доводять, що v2 гірша. Попередні frozen evaluation та Q-значення докладно наведені в `docs/tactical_q_learning_stability.md`; тут нового holdout evaluation не було. Reserved holdout bases 19900/29900 не використані.

## Перевірки, відтворення й обмеження

- UE 5.8 build PASS: `Saved/Logs/TacticalFixed_Build2.log`.
- UE Automation 17/17 PASS: `Saved/Logs/TacticalFixed_Automation.log`.
- Python regression 77/77 PASS: `Saved/Logs/TacticalFixed_PythonTests.log`.
- Independent shared-Q contract PASS для Runs 8520–8525: `uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/shared_q_contract.py Saved/Experiments/Run_8520` (замінити RunId для інших).
- `git diff --check` PASS до коміту guard; map/config SHA unchanged. Код guard не вмикає Medium Hybrid глобально: лише one-arena, fixed60, episode barrier1, fresh Q, exact tactical profile, deterministic settings і budget ≤120.
- Повну команду кожного запуску зберігає `manifest.json` та `Saved/Logs/DSim_Cpp_<RunId>.log`; інструмент запуску — `Python/DSimBridge/cpp_smoke.py`, flag `--hybrid-tactical-medium-pilot`.

**Readiness:** fixed-step paced придатний для подальшої контрольованої діагностики v1 на одному seed. Paced/uncapped чисельно еквівалентні лише для перевіреної v1 пари. Відтворюваність v2 при однаковому seed не перевірена повтором. Cross-budget префікс на останньому переході невалідний через stop semantics; тому більша v1/v2 learning-quality серія за поточним action-budget дизайном відкладена. Залишкова міжseedова нестабільність із попереднього звіту не може бути пояснена лише ordinary-clock jitter або лише state representation. Без окремого коректного budget-boundary протоколу і frozen development evaluation після нього висновок про перевагу v2 не обґрунтований.
