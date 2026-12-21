# PPO natural terminal і межа rollout

Latest targeted runtime gate: [ppo_final_runtime_gate.md](ppo_final_runtime_gate.md). Run_9003 verified that a real 256-sample threshold can be crossed inside an active natural episode and PPO waits until the 270th accepted action and terminal before updating. Run_9004 completed two mixed natural outcomes with 40/40 reconciled executed actions. Clean-tree Run_9005 and frozen same-seed Runs_9006/9007 passed artifact and checkpoint-integrity checks. A source-attributed PassiveBotOverlap and a bot-free EnvironmentCollision DroneCrashed remain unobserved through the current UE→Gym→PPO path. The revised pilot matrix is `ppo_tactical_30_natural_v2.json` (seeds 13023/13021/13022), still **NOT READY**.

The final clean-tree Run_9008 additionally completed exactly two natural GoalReached episodes with 109/109 executed transitions, UE `Complete=true`, `ErrorCount=0`, checkpoints 0/1/2 and independent contract PASS. It is the clean-source final smoke; it does not resolve the two missing physical terminal categories.

## Active-clock та exact-episode доповнення

Run_8997 виправив opt-in PPO duration: природний Timeout має 65.0000 с за 135 виконаних дій, тоді як старий world-minus-pause показував 67.2168 с. Run_8998 завершився з UE `Complete=true`, зберіг повний `run_summary.json` і traces без додаткового reset. Причину й межі доказу наведено в [ppo_timing_terminal_resolution.md](ppo_timing_terminal_resolution.md). PassiveBotOverlap, DroneCrashed та реальна UE межа 256 дій ще не закриті, тому пілот заблоковано.

## Додатковий фізичний terminal gate

Нові Run_8994 і Run_8995 підтвердили через UE→Gym path відповідно source-attributed `AttackDiveV2` BotKilledByDrone та natural Timeout із одноразовою −0.2 reward у фінальному executed transition. Проте Timeout CSV показав 67.2168 simulated seconds за налаштування 65; PassiveBotOverlap, DroneCrashed і UE 256-action boundary лишаються неперевіреними. Підсумок і точні докази: [ppo_medium_30_episode_results.md](ppo_medium_30_episode_results.md). Рішення щодо 30-епізодного пілоту: **NOT READY**.

## Контракт та причина дефекту

`UDSimBotAgentComponent::PublishTransition` публікує перехід після виконаної дії. Якщо природна подія настає, коли дія ще pending, `FinishEpisode` включає terminal reward у цей перехід. Якщо подія настає після `CompleteTransition`, UE надсилає окремий `episode_end` з `unassigned_reward`. Це винагорода за подію між рішеннями; відповідно до наявної семантики PPO вона належить останній виконаній дії поточного епізоду. Нової дії для неї немає.

`DSimGymEnv.step` звіряє `action_request`, виконаний action, start/next observation, episode identity та суму винагород. При окремому `episode_end` він повертає `action_executed=False`. `DummyVecEnv` після terminal автоматично відкриває наступний episode. Старий `ExecutedActionPPO.collect_rollouts` закривав buffer рівно на `n_steps`; якщо окремий terminal приходив наступним повідомленням, GAE/optimizer уже могли використати неповну винагороду. Тест `test_unexecuted_terminal_at_rollout_boundary_fails_explicitly` відтворює цю межу.

## Opt-in виправлення `natural_episode_rollout_v1`

`ExecutedActionPPO.enable_natural_episode_rollouts()` дозволяє збирати accepted transitions до **повністю підтвердженої природної межі епізоду**. Після `n_steps=256` collector дочікується завершення поточного episode; при checkpoint 10/30 він може закрити математично коректний частковий rollout раніше. Лише потім він фіксує фактичну кількість samples, обчислює GAE та виконує PPO update. Окремий terminal reward коригує останній accepted sample **до GAE**. При нульовій кількості accepted actions виникає явна помилка, без синтетичного переходу. Звичайний collector без opt-in не змінено.

Природний 65-секундний Timeout у новому finite-horizon режимі Gym повертається як `terminated=True`, щоб PPO не робив bootstrap після фінального episode. Звичайний Gym режим з `truncated=True` збережено. Адміністративна зупинка не перетворюється на Timeout.

`ppo_natural_episodes.py` зберігає seeded модель на епізоді 0; після цілей 10/30 зберігає модель **після** optimizer update. Проміжні samples не губляться: частковий rollout оновлюється лише на справжній natural boundary. Checkpoint містить ваги, optimizer state та PPO counters; окремий JSON фіксує Python/NumPy/Torch RNG. Стан UE та вже активний episode не відновлюються, отже це checkpoint для frozen evaluation, **не exact process resume**. Для довшого дослідження після вимкнення потрібні завершені незалежні одиниці або повний UE resume.

## Перевірки та фактичні Runs

Вихідний Git HEAD `9974691a58a7d62575375b297e221ae06641d4e4`; smoke має dirty source snapshot (точний ZIP SHA-256 Run_8990: `42C0FB98518A2E2B21D7BAEDBA26179F705AC98AE956D266A00A0945A171498F`). Map SHA-256 `7842558569847F16E67B879580BB9CCB48E78F676201FDEDDA934A9D21FC3772`; scenario JSON SHA-256 `2C1E348B8E4C9A29E170298443029F050C404E7E219DEA1D72F7138ACF519A5A`. Кожен manifest містить фактичну CLI команду.

| Перевірка | Факт | Доказ |
| --- | --- | --- |
| Python regression | 86/86 PASS | `Saved/Logs/PPO_Natural_PythonTests_Final2.log` |
| UE build | PASS | `Saved/Logs/PPO_Natural_Build.log` |
| DSim Automation | 17/17 PASS | `Saved/Logs/PPO_Natural_Automation.log` |
| Focused PPO/Gym | boundary reward, zero-action rejection, partial rollout continuation, timeout mapping PASS | `test_valid_ppo.py`, `test_gym_env.py` |
| Run_8990 train smoke | 2 природні GoalReached, 81 accepted transitions, checkpoints 0/1/2, 20 PPO epochs; raw CSV має 54+27 executed actions | `Saved/Experiments/Run_8990/` |
| Незалежна перевірка | trace/CSV/episode identity/reward/checkpoint PASS | `ppo_natural_contract.py`, `Run_8990/training_summary.json` |
| Run_8991/8992 frozen | обидва природні BotKilledByDrone, 3 executed actions, однакові episode-local JSON traces без RunId | `Saved/Experiments/Run_8991/`, `Run_8992/` |
| Frozen незмінність | checkpoint SHA-256 до/після `86103798B80D42B292C211D41310EE2B8855376AE4BB8B8FDB8BBE0BF553D11A`; optimizer steps 20/20 | обидва `evaluation.json` |

Run_8990 створено до додавання окремого поля `optimizer_steps` у runner: поле `optimizer_updates=20` у його summary фактично означає PPO epochs. Справжній Adam step counter = 20, підтверджено завантаженим checkpoint у Run_8991/8992. Наступні Runs мають окремі `ppo_epochs` та `optimizer_steps`.

## Неперевірене

- У поточному PPO Tactical Medium runtime ще немає природних DroneCrashed і Timeout, а також source-attributed AttackDiveV2/PassiveBotOverlap death. BotKilledByDrone підтверджено, але джерело Run_8991/8992 за цим trace не класифіковане.
- Немає реального UE випадку з окремим `episode_end` точно на межі 256 accepted transitions; граничний collector contract перевірено детермінованим mock середовищем. Немає підстав стверджувати, що всі фізичні terminal шляхи вже перевірені.
- 30-епізодна матриця на seeds 13020/13021/13022 **не запускалася**. Рішення: **NOT READY для пілоту** до закриття природних terminal categories і поточного source-attributed runtime accounting. 300-епізодне навчання не дозволене цим доказом.
