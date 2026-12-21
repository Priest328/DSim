# PPO на Tactical Medium V2: перевірка перед пілотом

## Фінальний terminal gate

Run_8994 підтвердив природний AttackDiveV2 BotKilledByDrone через PPO/Gym; Run_8995 підтвердив natural Timeout reward, але виявив 67.2168 simulated seconds за погодженого ліміту 65. PassiveBotOverlap, DroneCrashed та точна UE межа 256 actions ще не перевірені. Тому трисідовий 30-епізодний пілот не стартував. Див. [ppo_medium_30_episode_results.md](ppo_medium_30_episode_results.md).

## Оновлення: `natural_episode_rollout_v1`

Після початкового аудиту додано opt-in episode-aligned collector і runner; деталі та raw докази в [ppo_terminal_collector_contract.md](ppo_terminal_collector_contract.md). Старий boundary defect відтворено тестом, а новий режим пройшов mock boundary test та двоепізодний реальний UE smoke Run_8990 (81 accepted transitions, checkpoints 0/1/2). Frozen replay Run_8991/8992 має однакові дії й результати; checkpoint не змінився. **30-епізодний пілот ще NOT READY:** природні DroneCrashed/Timeout і source-attributed BotKilledByDrone у новому PPO runtime не перевірені. Нижче збережено первинний pre-repair аудит для простежуваності.

## Рішення

**30-епізодний пілот не запущено: контракт PPO collector не проходить.** Це технічний blocker, а не результат навчання. Історичні Runs та зарезервовані holdout seeds 19900/29900 не змінено. Вихідний HEAD аудиту: `77b63dfc7a14ea895b24fd44997f3a6ca3894c63`.

## Аудит реалізації

- `DSimBotAgentComponent.cpp::Observe()` формує 13 ознак V2 у порядку `goal_dx, goal_dy, drone_dx, drone_dy, velocity_x, velocity_y, drone_valid, cover_dx, cover_dy, cover_distance, cover_available, drone_distance, cover_between`. `gym_env.py` перевіряє той самий порядок і масштаби; координати поділено на 10000 см, швидкість на 1000 см/с, прапорці мають значення 0/1. Ці ознаки не стандартизуються статистично (`VecNormalize` не застосовано).
- Gym actions `0,1,2` перетворюються на Unreal actions `1=TowardGoal, 2=TowardCover, 3=RandomMove`. `DSimGymEnv.step()` перевіряє action ID, start/next observation, episode ID, reward reconciliation та terminal reason.
- `ExecutedActionPPO` зберігає старі policy log-probabilities і value predictions у SB3 rollout buffer, а SB3 виконує GAE, clipped PPO objective і optimizer updates. Перевірені effective defaults поточного SB3: MlpPolicy Tanh `pi=[64,64], vf=[64,64]`, `n_steps=256`, `batch_size=64`, `n_epochs=10`, `gamma=.99`, `gae_lambda=.95`, `learning_rate=.0003`, `clip_range=.2`, `ent_coef=0`, `vf_coef=.5`, CPU. `test_valid_ppo.py` підтверджує зміну ваг, optimizer counter, точне відновлення ваг і deterministic action після save/load.
- Natural GoalReached, BotKilledByDrone, DroneCrashed і Timeout розбираються в Gym adapter; terminal reward після невиконаної відповіді приписується попередньому виконаному кроку лише якщо він ще в поточному rollout. Ранній terminal без виконаної дії викликає явну помилку. Тести адаптера покривають частину цих випадків; повного UE runtime PPO contract на поточному Tactical Medium немає.
- Наявний `ppo_smoke.py` задає `-DSimDifficulty=Medium`, але **не задає** прапорці замороженого TacticalMediumV2_LateralHornbeam, AttackDive V2, фізичної колізії, fixed-step 60 Hz та deterministic AI. Тому його історичні PPO Runs не є пілотом у запитаному сценарії.

## Підтверджений blocker

`test_unexecuted_terminal_at_rollout_boundary_fails_explicitly`: коли rollout із 256 accepted transitions закінчився, а natural terminal повідомлення приходить до наступної прийнятої дії, collector не може додати terminal reward до вже закритого rollout і кидає `RuntimeError`. Тобто 30 природних епізодів не можна надійно виконати через поточний `learn(total_timesteps=...)`. Окрім того, ліміт transitions не гарантує рівно 30 природних епізодів або checkpoint на 10-й/30-й природній межі. Запуск із нинішнім runner ризикував би неповним або неправильно атрибутованим результатом.

## Попередньо визначена матриця після виправлення blocker

Три нові training seeds: `13020,13021,13022`; один фізичний PairIndex 0; незмінний TacticalMediumV2_LateralHornbeam; fixed-step 60 Hz paced; 30 *природно* завершених епізодів на seed; checkpoints після епізодів 0/10/30; frozen evaluation seeds `9720,9721,9722,9730,9820`; epsilon не застосовується до PPO; checkpoint 0 має містити fresh seeded model. Метрики: GoalReached, BotKilledByDrone, DroneCrashed, Timeout, return, simulated duration, goal progress, TowardGoal/TowardCover/RandomMove, cover, action probabilities, фактичні accepted transitions/rollout samples/optimizer steps. Порівняння: empty shared-Q, Q v1/v2 checkpoints, fixed TowardGoal, CoverThenGoal з точним урахуванням їх source revision. Три seeds не дають підстав заявляти перевагу PPO.

## Перевірки

- UE 5.8 build: PASS, `Saved/Logs/PPO_Medium_Build.log` (up to date).
- Python regression: 82/82 PASS, `Saved/Logs/PPO_Medium_PythonTests.log`. Додано focused checkpoint/optimizer test.
- PPO/Gym focused tests: 6/6 PASS, включно з тестом, який відтворює blocker.
- UE Automation та runtime terminal checks на Tactical Medium PPO: **не запускалися**, оскільки collector contract не проходить. Це не PASS.

## Наступний мінімальний крок

Завершувати PPO rollout лише після повної фіналізації останнього переходу, включно з можливим окремим natural `episode_end`; коректно обробляти boundary при `n_steps=256` і частковий rollout на 10/30 природних епізодах без синтетичного terminal. Потім додати UE runtime contract для всіх природних terminal categories і frozen evaluation з нульовими optimizer updates. Лише після цих перевірок запускати матрицю вище. Науковий 300-епізодний PPO експеримент наразі **NOT READY**.
