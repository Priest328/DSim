# Phase 7A: адаптивне навчання та представлення стану

## Рішення

**Phase 7B: NOT READY.** Версійований стан загрози й контрольований проміжний сценарій реалізовані та проходять короткі технічні перевірки. Пілот на 80 переходах не показав покращення жодної навченої політики відносно непідготовленої. Корисність укриття в цій локальній конфігурації не доведена; природний `DroneCrashed` на поточному коді не відтворено. Medium hybrid та прискорене PPO залишаються заблокованими.

Це дослідження не змінює дані Phase 6C.2. Кодова основа пілота: початковий HEAD `1c09053164ca2637ad59708df1db48f6dc13cba2` із зафіксованим у кожному manifest dirty diff, SHA вихідних файлів і DLL. Перевірені зміни коду локально закомічено як `ddf871c41b935b3027f18060c17028c3c53f23e3`. Runs 8204–8208 використовували **ту саму DLL** SHA-256 `13c1c914665de5b9eb0d21aeb4402d3754d2dca6b872700dc3fbba3f43c825ef`; їх не слід переіменовувати на запуски з чистого нового SHA. Карта `Content/Maps/L_TestMap.umap`: SHA-256 `7842558569847f16e67b879580bb9ccb48e78f676201fdedda934a9d21fc3772`.

## Observation і стан Q

Observation v2 має 13 чисел: нормовані напрямки до цілі та дрона, швидкість, ознаку дрона, напрямок і відстань до укриття, доступність укриття, відстань до дрона і `cover_between`. Остання ознака є геометричним наближенням, **не** фізичним `ECC_Visibility` trace. Старий shared-Q state v1 використовує лише `goal_dx`, `goal_dy` із кроком 100 см та біт доступності укриття. Тому різні положення дрона можуть мати один Q-стан.

Новий opt-in `-DSimSharedQStateVersion=2` використовує 8 інтервалів відстані до цілі (по 2000 см), 8 секторів напрямку цілі, 8 кодів відстані до дрона (0 — відсутній; пороги 500, 1000, 2000, 3000, 5000, 8000 см), 8 секторів напрямку дрона відносно цілі, біт доступності укриття та біт `cover_between`. Теоретична межа: **16 384 стани × 3 дії**. Вибір версії записується в manifest, summary, episode CSV і checkpoint. Завантаження checkpoint іншої версії відхиляється; старі checkpoint без поля версії трактуються як v1. Формула Bellman, reward і звичайний режим не змінені.

За 80 тренувальних дій v1 створила 75 записів Q, v2 — 19. Це виміряні записи таблиці, а не повне покриття простору станів. v2 значно стискає відвідані позиції; поки невідомо, чи це корисна узагальненість, чи шкідливе накладання станів. Видимість дрона та дієвість укриття залишаються неявними.

## Проміжний сценарій і перевірка досяжності

`--intermediate-threat` вмикає одну фізичну Medium арену, Reward/Observation v2, незмінну фізику й дрона. Відносно початкової позиції бота ціль розміщується на `+3800 см` для парного `EpisodeSeed` або `+7000 см` для непарного; дрон отримує X-зміщення `−1500 см` від свого збереженого spawn. Змінюються лише початкові позиції. Кожний епізод вимагає повного NavMesh шляху до цілі та доступного укриття в межах 3000 см. Немає зміни карти, reward чи алгоритму.

Пошук придатного **діагностичного** сценарію задокументовано без приховування невдалих контролів:

| Run | Контроль | Фактичний результат |
| --- | --- | --- |
| 8200 | Medium, зміщення дрона +2500 см, навчальний пробник v1 | 3/3 загибелі приблизно за 3 симуляційні секунди |
| 8201 | Medium, зміщення −1500 см, frozen untrained | 4/4 загибелі приблизно за 15 с; вихідна ціль надто далека |
| 8202 | Ціль 3800/5200 см, frozen untrained | 4/4 GoalReached — стеля успіху |
| 8203 | Ціль 3800/7000 см, frozen untrained, training seed base 6100 | 2/4 GoalReached, 2/4 BotKilledByDrone |
| 8209 | Остаточна перевірка досяжності цілі й укриття після додавання NavMesh guard | 1/1 завершений епізод, `Complete=true`, `ErrorCount=0` |

Варіант 3800/7000 обрано після діагностичних результатів, тому ці проби **не** є незалежною оцінкою якості політики. Він демонструє досяжну ціль і ризик перехоплення, але ще не доводить, що укриття захищає.

## Малий навчальний пілот і спільний holdout

Усі Runs 8204–8208: одна арена, `slomo 1`, Medium з opt-in intermediate threat, Reward v2, Observation v2, stable-cover, епізодний бар'єр 1, α=0.3, γ=0.95. Навчальні seed починаються з 6100; holdout seed: **9900, 17819, 25738, 33657**. Обидві таблиці починалися порожніми, мали ε=0.2 і **рівно 80 прийнятих переходів**; frozen evaluation мала ε=0 та нуль Q-оновлень. Реальні епізоди, дії й terminal events не підмінено.

| Політика | Training Run | Holdout Run | Успіх | Wilson 95% CI | Mean reward | Mean duration, sim s | Дії goal/cover/random |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Непідготовлена, порожня Q | — | 8208 | 3/4 | [0.301, 0.954] | 0.5939 | 15.075 | 118/0/0 |
| Shared-Q v1 | 8204 | 8206 | 0/4 | [0, 0.490] | −0.9279 | 10.766 | 67/14/2 |
| Threat-aware v2 | 8205 | 8207 | 1/4 | [0.046, 0.699] | −0.4294 | 12.708 | 96/3/0 |

Runs 8204/8205 кожен завершив 4 епізоди, 80/80 accepted/finalized/committed Q-оновлень, 0 GoalReached, 4 BotKilledByDrone, 0 неврахованої terminal reward; таблиці мають окремі хеші. Контрактні перевірки 8204–8209 пройшли. У frozen Runs 8206–8208 початкові та кінцеві Q-хеші збігаються, оновлень немає. Різниця 1–3 епізоди при `n=4` не встановлює переваги. Незалежних повторів training seed немає; після погіршення в пілоті бюджет не збільшено. Криві навчання та seed-level інтервали тут статистично недоцільні.

## Винагороди, дії, дрон і укриття

`bCoverReached` видає +0.1 лише один раз за епізод після фактичного входу в радіус 250 см від вибраного укриття; журнал Run 8206 містить по одному такому запису в епізодах 2 і 4. Прогрес до цілі в Reward v2 обмежено ±0.02 на перехід, природні terminal rewards: GoalReached +1, BotKilled −1, DroneCrashed +0.4, Timeout −0.2. Кожен terminal reward атрибутується тільки останньому відповідному завершеному переходу за чинним shared-Q контрактом. Потенційного повторного нарахування cover reward в цих логах немає.

Попри 14 виборів `TowardCover` і два фактичні досягнення укриття у frozen v1, Run 8206 завершився 4/4 смертями. Drone telemetry має **0/177** samples без прямої LoS у Run 8206; training Runs 8204/8205 теж 0/178 і 0/172. Порожня політика Run 8208 мала 22/263 samples без LoS, хоча укриття не вибирала. Отже, фактичний захист саме вибраного cover у цьому сценарії не підтверджено. `TowardCover` залишається в просторі трьох дій навіть коли доступність/прохідність не гарантує користі; маски валідних дій немає. Змінювати reward для поліпшення цифр не обґрунтовано.

Поточний шлях природного `DroneCrashed`: `ADSimDronePawn::OnDroneHit` на акторі з тегом `Environment` → `DroneExplode` → `NotifyDroneCrashed`, якщо в радіусі вибуху немає цільового бота. У Runs 8200–8209 такого terminal event не спостерігалося. Unit-контракт покриває значення винагороди, але **поточний runtime exact-once шлях залишається неперевіреним**. Створювати синтетичний crash reward заборонено; окремий фізичний collision probe потрібний до Medium hybrid.

## Перевірки, відтворення та межі

- UE 5.8 `DSimEditor Win64 Development`: PASS, `Saved/Logs/Phase7A_build_verified.log`.
- UE Automation: 14/14 DSim PASS, `Saved/Logs/Phase7A_automation_final.log`.
- Python regression: 73/73 PASS, `Saved/Logs/Phase7A_python_verified.log`.
- Independent shared-Q artifact contract: PASS для Runs 8204–8209, `Saved/Logs/Phase7A_contract_*.json`.
- Runtime NavMesh guard для цілі й укриття: PASS у Run 8209; фізичне блокування LoS укриттям не підтверджено.
- Raw CSV, JSON, telemetry, source snapshots: `Saved/Experiments/Run_8200`–`Run_8209`; UE logs: `Saved/Logs/DSim_Cpp_8200.log`–`DSim_Cpp_8209.log`. Історичні Runs та Phase 6C.2 не змінені.

Повторення короткого пілота на **новому** RunId із чистого коду (PowerShell із кореня проєкту):

```powershell
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/cpp_smoke.py --run-id 8210 --pair-limit 1 --benchmark-arenas 1 --all-pairs-rl --difficulty Medium --difficulty-pairs 0 --intermediate-threat --scenario-seed 6100 --episodes 1 --shared-q-total-actions 80 --timeout 360 --time-scale 1 --reward-version 2 --observation-version 2 --stable-cover --seeded-training-rng --shared-q --shared-q-state-version 2 --sync-episodes 1 --shared-q-epsilon 0.2
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/shared_q_contract.py Saved/Experiments/Run_8210
```

Наступні гейти перед Phase 7B: фізично перевірити cover LoS і дієвість маршруту в проміжній сцені; відтворити природний `DroneCrashed` на поточному коді; зробити незалежні training seeds і набагато ширший frozen holdout після фіксації сценарію. Не змішувати покращення представлення стану з більшим бюджетом навчання. Прискорений Medium і PPO залишаються поза сферою цього пілота.
# Phase 7A.3 environment update

The opt-in physical collision path now produced a current-source natural `DroneCrashed` against the real lower Hornbeam trunk (Run_8250); the earlier statement that no current-source event was observed describes the older pilot only. This is collision/terminal evidence, not learning improvement. Autonomous Medium flight and policy quality remain unverified; Phase 7B remains gated. [Collision root cause](hornbeam_collision_root_cause.md).
