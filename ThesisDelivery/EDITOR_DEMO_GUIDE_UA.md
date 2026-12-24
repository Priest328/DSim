# Демонстрація DSim в Unreal Editor

## Підготовка

1. Відкрийте `DSim.uproject` в Unreal Engine 5.8, карту `/Game/Maps/L_TestMap`.
2. У World Outliner знайдіть актор `DSimSimulationManager` (Simulation Manager) і відкрийте Details → `DSim|Defense Demo`.
3. Встановіть **новий** `RunId` у `DSim|Experiment`: попередні `Saved/Experiments/Run_<id>` не можна перезаписувати. Поставте `bDrawDebugInfo=true`.
4. Не зберігайте зміни до `L_TestMap` після виступу. Кнопка `ApplyEditorDemoPreset` перевіряє налаштування, а сама конфігурація застосовується до ігрової копії актора при старті.

## П'ять коротких показів

| Показ | EditorDemoMode | EditorDemoSharedArenaCount | EditorDemoClock | Що показати |
|---|---|---:|---|---|
| Одна арена | SingleIndependent | 1 | Ordinary | Бот, дрон, епізод, завершення і запис моделі |
| Чотири різні алгоритми | FourIndependent | 4 | Ordinary | У HUD чотири пари; окремі `training_ep_001.json` у кожній арені |
| Спільна Q-таблиця | SharedQ | 4 | PacedFixedStep | Сумарні переходи, Q-оновлення, версія політики та barrier |
| Прискорення | SharedQ | 1 | UncappedFixedStep | Запускати **Standalone Game**, не PIE; демонстрація швидкості, а не фізичної еквівалентності |
| Заморожена політика | FrozenSharedQ | 1 | PacedFixedStep | Задати `EditorDemoFrozenSharedQCheckpoint` до наявного JSON; показати `GlobalQUpdates=0` |

Для кожного показу залиште `EditorDemoEpisodesPerArena=1`, `EditorDemoSyncEpisodes=1`, `EditorDemoFixedFPS=60`, `EditorDemoTimeScale=1`. Для окремого показу TimeScale виберіть `Ordinary` і, наприклад, `EditorDemoTimeScale=1.5`; не поєднуйте TimeScale з fixed-step. Для чотирьох незалежних моделей карта вже містить порядок Episodic/TD/SARSA/Double Q на Pair 0–3. Це legacy 2D-компоненти, **не** зіставний чотириалгоритмовий Tactical Medium експеримент.

Натисніть Play (PIE) для звичайного та paced показів. Після завершення одного природного епізоду на пару менеджер зупиняється та повертає глобальні параметри часу. Під час демонстрації виведіть статистику менеджера (`bDrawDebugInfo`): кількість арен, алгоритм, епізод, дії, Q-оновлення, версія політики, симуляційний/реальний час, дії за секунду. Файли результатів з'являться у `Saved/Experiments/Run_<id>/`; журнал — у `Saved/Logs/`.

Для FrozenSharedQ можна взяти власний перевірений `shared_q_policy_v*.json` з завершеного прогону. Використаний у smoke приклад: `Saved/Experiments/Run_12304/shared_q_policy_v0001.json` (локальний діагностичний файл, не відтворюваний на іншому комп'ютері без копіювання).

**Ручна перевірка перед захистом:** у PIE окремо пройти SingleIndependent, FourIndependent, SharedQ і FrozenSharedQ; переконатися, що Details видно, немає error в Output Log, та після Stop Play повертаються fixed-frame/time dilation. Автоматизовані smoke перевірили game-world через `UnrealEditor-Cmd`, а не графічне натискання PIE. Зафіксуйте скріншот Details та 1–2 скріншоти гри після цієї ручної перевірки.

PPO: демонструйте через наявний зовнішній `Python/DSimBridge` Gym/PPO runner і його збережені checkpoints/звіти. Запуск PPO безпосередньо з Details не реалізований.
