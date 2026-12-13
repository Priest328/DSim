# Фінальне навчання DSim: фактичний стан

Статус: **0/14 фінальних Runs перевірено**. Незавершені й незапущені серії не є результатами.
Погоджено 12 табличних Runs × 300 епізодів = 3600; PPO 2 × 10240 = 20480 valid executed transitions.
Training seeds табличних: 6100,16100,26100; PPO: 6100,16100. Checkpoint interval 2048.

Конфігурація: `Python\DSimBridge\configs\thesis_final_v2.json`; SHA-256 `c7333081a7cce5f0dfcf0bf64293946eb1badc4d9f01f809644a620a552f0267`.
Попередній frozen v1 не змінено; byte-identical копія `configs/archive/thesis_final_v1_pre_execution.json`.
SHA-256 v1: `72eeea74c4c97c3bcc6775baf3244eb3cf3ed9d3cf841f7e582a0f0bc08afde8`. Зміна v2 стосується погодженої матриці й запуску всіх алгоритмів на pair 0.
Map SHA-256: `7842558569847f16e67b879580bb9ccb48e78f676201fdedda934a9d21fc3772`. UE 5.8, slomo 1, timeout 65 simulated seconds,
Medium, Reward v2, stable-cover, TwoD 100×25/8000 cm; α=.3, γ=.95, ε=.2 → .05, decay=.99.
PPO: ExecutedActionPPO/MlpPolicy/Observation v2, n_steps=256, batch_size=64, CPU.
Повні SHA кожного Run наведено в `THESIS_TRAINING_RUNS.csv` та незмінних manifests.

## Пілоти (виключені з фінальних learning curves)

| Run | Completed episodes | Executed actions | Wall seconds | Complete | Errors |
|---|---:|---:|---:|---|---:|
| 930 | 5 | 115 | 62.25 | True | 0 |
| 931 | 5 | 173 | 91.89 | True | 0 |
| 932 | 5 | 148 | 79.32 | True | 0 |
| 933 | 5 | 125 | 67.62 | True | 0 |
| 934 | 21 | 512 | 528.45 | True | 0 |

Tabular pilot budget 5 епізодів на алгоритм, PPO 512 transitions. CSV та runtime-log перевіряються;
сам факт Complete не замінює перевірку параметрів, seed, Q update та checkpoint load.
Порівняння `Saved/ThesisTrainingExecution/pilot_comparison.json` підтверджує ідентичні фізичні
стартові позиції, цілі, drone mode та seeds для чотирьох табличних пілотів. Усі 20 табличних
епізодів завершилися BotKilledByDrone; це не причина змінювати умови після початку дослідження.
Run_934: 512 valid transitions, 21 завершений епізод (18 deaths, 2 timeout, 1 DroneCrashed),
36 дій останнього незавершеного епізоду включено в бюджет. GoalReached=0.
DroneCrashed стався після 3.138 simulated seconds / 7 дій, не миттєво при spawn.
Checkpoint load перевірено окремим процесом без learn; фінальні ваги та observation/reward finite.
У цьому пілоті невиконаних дій було 0: він не додає нового runtime-доказу для цієї гілки;
діє попередній regression test і fail-closed collector на межі rollout.
Повні PPO-параметри: `Run_934/ppo_effective_parameters.json`: learning_rate=.0003, gamma=.99,
gae_lambda=.95, n_epochs=10, clip_range=.2, ent_coef=0, vf_coef=.5, max_grad_norm=.5, MLP 64×64.
Gamma=.95 у таблиці вище стосується табличних алгоритмів; PPO зберігає попередні SB3 defaults.

За пілотними wall-time: табличні 301.08 s / 20 епізодів дають приблизно 15.1 год на 3600,
PPO 528.45 s / 512 переходів — приблизно 5.9 год на 20480. Разом орієнтир **21 година**,
не гарантія: навчені політики можуть мати іншу тривалість епізодів. Лише табличний бюджет
за суцільних timeout може зайняти близько 65 simulated hours. Чотири UE pilot logs займають
приблизно 141 MB; екстраполяція на 3600 епізодів — близько 25 GB логів плюс інші артефакти.

## Дані й інтерпретація

Первинні дані: `Saved/Experiments/Run_930–934` (pilots), `Run_1000–1013` (final, лише якщо створено).
UE logs: `Saved/Logs/DSim_Cpp_<id>.log`, `DSim_PPO_<id>.log`; Python logs: `ThesisTraining_<id>.log`.
Окремі derived audits: `training_validation.json`, `batch_validation.json`. Вихідні CSV/JSON не переписуються.
Результати різних seed залишаються окремими. Графіки агрегують тільки VALIDATED фінальні Runs по 50 епізодів;
останній неповний блок явно має фактичну кількість епізодів. Основний показник якості — GoalReachedRate.

Frozen evaluation готується окремо: 50 епізодів base9900 + 50 base19900 для кожної політики;
epsilon=0/no Q-update або deterministic PPO/no learn, hash моделі до/після.
`THESIS_HOLDOUT_EVALUATION.csv` містить **план**, доки немає фактичних evaluation Runs.
`THESIS_PARALLEL_BENCHMARK.csv` — окремий план 1×20 проти 2×10 епізодів, 5 повторів.
Результати quality training не використовуються як speedup benchmark.
Поточний `--all-pairs-rl` застосовує однакові native defaults (100×5, half-width1500) в обох
performance-конфігураціях. Це інше представлення стану, ніж quality runs 100×25/8000;
performance-план потребує окремої перевірки effective config перед запуском. У цьому етапі його не запускають.

## Обмеження та відтворення

Сценарії й алгоритми мають окремі seeded RNG; UE physics не є побітово детермінованою.
Runtime override переносить лише AlgorithmClass/AlgorithmConfig з відповідної Blueprint-пари на pair0;
актори, геометрія, timeout і StateTree не змінюються. Effective config пишеться в UE log і derived audit.
У TD/SARSA/DoubleQ TwoD задається RuntimeContext пари, а не полем algorithm config; це перевірено CSV.
Нових формул RL не додано. Низький GoalReachedRate не змінює погоджених параметрів.

Відсутнє автоматичне resume. Batch зупиняється на першій технічній помилці, існуючому RunId,
зміні HEAD/config або вільному місці менш ніж 25 GiB перед наступним Run.
Learning/episode budgets не скорочуються автоматично. Під час batch не комітити зміни HEAD.

```powershell
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/thesis_training_batch.py execute
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/thesis_training_analysis.py
```

Перша команда запускає погоджену матрицю тільки після перевірки всіх пілотів; не запускати другий екземпляр.
Друга лише читає дані та оновлює derived tables/plots. Старі Run_012/170 та preflight не включено.
Coverage цього етапу не вимірювали; 80% не заявляється. Merge/push не виконуються.
