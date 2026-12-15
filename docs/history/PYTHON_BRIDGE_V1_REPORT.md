# DSim Python Bridge v1 — технічний звіт

Дата перевірки: 01.12.2026. UE 5.8, Windows, `ml-drone-automation`.

## Реалізація

- `UDSimWebSocketClient` тримає WebSocket-з'єднання і передає callbacks на Game Thread. `UDSimPythonPolicyBackend` працює без блокувального очікування: один `action_request` на крок, перевірка `run_id`, `pair_index`, `episode_id`, `step_index`, версій і допустимої дії перед застосуванням.
- `UDSimBotAgentComponent` приймає асинхронну відповідь через наявний Agent API. BT service ставить `CurrentBotAction=None` на час очікування, щоб не виконати попередню дію повторно. Для C++ backend поведінка вибору дії лишилася синхронною.
- `ADSimSimulationManager` зберігає екземпляр backend між епізодами, має окремі `PolicyBackendClass`, `PolicyServerUrl` (типово `ws://127.0.0.1:8765`) і `PolicyResponseTimeoutSeconds` (типово 5 с) у кожному `PairConfigs`. Summary для зовнішньої політики записується в старий CSV-формат; кількість дій — сума трьох колонок `TowardGoalCount`, `TowardCoverCount`, `RandomMoveCount`.
- `ExternalPolicyError` завершує пару без наступного епізоду. Рядок summary має саме цю причину; навчальний Q-JSON для зовнішньої політики не створюється. При обриві мережі `episode_end` фізично не можна доставити на розірваному сокеті; локальний abort усе одно записується.
- Python server використовує версії протоколу і схеми `1`, перевіряє типи, ідентифікатори, спостереження, винагороди й дозволені дії. Детермінована test policy циклічно вибирає `TowardGoal`, `TowardCover`, `RandomMove`. `transition` і `episode_end` логуються.

Змінені C++ файли: `Source/DSim/AI/Services/BTService_SelectPPOAction.cpp`; `Source/DSim/AI/Training/DSimAgentTypes.h`, `DSimBotAgentComponent.{h,cpp}`, `DSimPolicyBackend.h`, `DSimSimulationManager.{h,cpp}`, `DSimTrainingTypes.h`, `DSimWebSocketClient.{h,cpp}`, `Tests/DSimBotAgentTests.cpp`, `Tests/DSimTestPolicyBackend.h`. Створені: `DSimPythonPolicyBackend.{h,cpp}`, `Tests/DSimPythonPolicyTests.cpp`.

Змінені Python файли: `Python/DSimBridge/protocol.py`, `server.py`, `policies/random_policy.py`, `test_protocol.py`. Створено `test_server.py`. Початкові transport і test policy файли вже були в комітах `807d7c5` і `1a19766` до цього етапу.

## Запуск

1. Із кореня репозиторію запустити `uv run --with websockets==17.3 Python/DSimBridge/server.py --deterministic`. Без `--deterministic` використовується випадковий вибір допустимої дії.
2. У `BP_SimManager` на `L_TestMap` вибрати потрібну пару в `PairConfigs`, задати `PolicyBackendClass = DSimPythonPolicyBackend`, `PolicyServerUrl = ws://127.0.0.1:8765`, `PolicyResponseTimeoutSeconds = 5.0`, новий вільний `RunId`, кількість епізодів і `bStartOnBeginPlay = true`. Для інших пар клас policy задається незалежно. Пара з зовнішньою policy не потребує C++ RL-компонента.
3. Запустити карту. Файли шукати в `Saved/Experiments/Run_###/Arena_##_<OutputName>/`. Перед кожним новим запуском вибирати новий `RunId`.

Для автоматичного smoke у поточному робочому дереві використано **раніше наявні локальні, незакомічені** CLI overrides `-DSimPythonPolicy -DSimPairLimit=1 -DSimEpisodeLimit=5 -DSimRunId=103`. Вони не включені в bridge-коміти, тому відтворюваний спосіб налаштування з цих комітів — `PairConfigs` у Blueprint.

Приклад фактичного обміну з логу Run_103: `episode_start (103,0,1)`; на `action_request` для кроку 0 із сімома ознаками `[1.2488, -0.0802, -0.1487, 0.0114, 0, 0, 1]` сервер повернув `TowardGoal` (дискретне значення 1); потім отримав `transition (103,0,1,0) reward=0 action=1`. Крок 1 вибрав `TowardCover` і дав reward ≈0.02. Наприкінці епізоду 5 сервер отримав `episode_end (103,0,5)`, причина `BotKilledByDrone`, total reward ≈2.37. Це фактичний тестовий прогін, не результат навчання PPO.

## Перевірки

- `Build.bat DSimEditor Win64 Development`: **Succeeded** після останніх C++ змін.
- `uv run --with websockets==17.3 python -m unittest discover -s Python/DSimBridge -p 'test_*.py' -v`: **5 tests, OK**. Сюди входить socket-тест двох епізодів на одному з'єднанні й повторного запиту.
- UE automation `DSim.Agent.Lifecycle` і `DSim.Bridge.StaleReply`: **2 Success**. Другий тест відхиляє відповідь старого епізоду й повторну відповідь.
- Headless `L_TestMap`, Run_103: **5 завершених епізодів, 223 виконані дії**, п'ять рядків `episode_summary.csv`, п'ять окремих `telemetry_ep_###.csv`, один WebSocket-сеанс між епізодами. Причини: 2 Timeout, 2 BotKilledByDrone, 1 GoalReached. Run_103 виконано до останньої правки дефолтної timeout-винагороди Python backend; метрики цього smoke не слід переносити на нові експерименти.
- Без Python-сервера, Run_104: `ExternalPolicyError` за 0.0828 с, 0 дій; summary та telemetry створено, Q-JSON відсутній.
- Обрив сервера посеред епізоду, Run_106: `ExternalPolicyError` після 39 дій і 39.6268 с; наступний епізод не почався, Q-JSON відсутній.
- Регресія C++ backend, Run_105: 1 епізод, 29 дій, `BotKilledByDrone`; summary, telemetry та `training_ep_001.json` записано.
- `git diff --check` і `git diff --cached --check`: чисто.

Тестові файли Run_103–106 лежать лише локально в `Saved/Experiments` і не редагувалися вручну. У логах UE лишаються сторонній handled ensure `ADSimCharacterAIController::DrawLocations` і помилки початкового StateTree для неактивних на smoke дронів; їх не усував цей етап.

## Обмеження та висновок

Перевірено одну зовнішню пару; 8 одночасних зовнішніх з'єднань і довга серія не тестувалися. Протокол поки не має механізму підтвердження доставки `transition` / `episode_end` та resume після обриву. Для завершеної дії після втрати сокета локальний summary фіксує abort; Python може не отримати останнє повідомлення. Також транспорт не створює Gymnasium-сумісний `reset/step` інтерфейс.

**Python Bridge v1 придатний як основа для підключення Stable-Baselines3 PPO**, оскільки policy вже керує ботом і отримує transitions у декількох епізодах. Пряме навчання PPO поки не готове: потрібні Gymnasium adapter, керування синхронізацією rollout та окремі integration/training тести. PPO, DQN і SAC у цьому етапі не реалізовано.

Коміти цього етапу: `608d323`, `4371a15`, `201d369`, `5fba224`. `git push` не виконувався. Сторонні локальні зміни карти, `.uproject`, Target.cs, руху дрона та попередніх документів залишені в робочому дереві.
