# Відновлення навчання після переривання процесу

14.12.2026. **Табличне відновлення перевірено. PPO exact resume не підтверджено.** Апаратні причини вимкнення ноутбука не досліджувалися та не змінювалися.

## Run_946: фактичне завершення аудиту

Збережено 200/200 епізодів, 22254 executed actions, 200 Q-JSON. Усі EpisodeId унікальні, EpisodeSeed = 6100 + (EpisodeId−1)×7919, SaveSucceeded=1 та ErrorCount=0 у кожному епізодному рядку. Outcomes: 51 BotKilledByDrone, 149 Timeout. Run тривав 11376.32 s (~3.16 h).

Run-level summary залишено **INCOMPLETE, Complete=false, ErrorCount=28** через `NonFiniteProcessSample`; його не переписували. Ці 28 помилок походять із двох груп невалідних sampler observations. Старий timestamp при помилці не оновлювався, тому та сама помилка повторювалася щокадру. Новий Windows CPU sampler використовує GetProcessTimes: CPU% = 100 × приріст kernel+user CPU seconds / monotonic wall seconds / кількість логічних ядер. Помилки API не перетворюються на успішні samples. У коротких нових Runs помилок немає.

Private commit: початок 1736.566 MiB, кінець 1950.750 MiB, peak 1953.254 MiB. У блоці 150–200: 1936.098–1953.254 MiB; тренд останніх приблизно 50 епізодів +0.086 MiB/min. Actors=273 на початку та наприкінці. Нового неконтрольованого росту commit не виявлено; висновок обмежений цим виміряним горизонтом. Повторний 200-епізодний stress не запускався.

![Private commit та Working Set](Saved/OomInvestigation/Run_946_memory.png)

Повний аудит: `Saved/OomInvestigation/recovery_audit.json`, `Run_946_analysis.json`. Run_1000 та Run_946 залишаються історичними неповними Runs і не входять у нові learning curves.

## Що зберігає табличний checkpoint

Опціональний `DSimCheckpointIdentity` активує `checkpoint_ep_NNN.json` після природно завершеного епізоду та успішного збереження його результатів. Підтримано всі чотири алгоритми:

- Q-таблиця; обидві таблиці Double Q.
- Поточний epsilon, EpsilonMin, EpsilonDecay; один decay уже застосований на межі завершеного епізоду.
- ReplayBuffer Episodic Q у правильному порядку. Поточний завершений episode buffer окремо не відновлюється: StartEpisode його очищує, а досвід уже є в replay.
- Початковий та поточний стан незалежного training RNG, початковий scenario/training seed.
- LastCompletedEpisode та клас алгоритму.
- Ідентифікатор `config_sha256:algorithm:training_seed`, що одночасно визначає конфігурацію й конкретну модель.
- Snapshot CSV **вже committed** епізодів поточного сегмента, щоб не зараховувати рядок, записаний перед аварією без повного checkpoint.

Запис: legacy Q serializer у `.pending`, доповнення повним станом, flush(true), same-directory Windows MoveFileEx(REPLACE_EXISTING | WRITE_THROUGH). `.pending` ніколи не використовується як committed checkpoint. Це захист на рівні ОС; гарантію проти несправної апаратної реалізації flush не заявляємо.

При відновленні створюється **нова Run-папка**, старі CSV/JSON не переписуються. EpisodeId продовжується з останнього committed ID; scenario seed обчислюється з логічного EpisodeId. Фізичний стан нового епізоду створюється штатним reset. Побітову відтворюваність траєкторій UE не заявляємо. Незавершений епізод повторюється з попереднього checkpoint; його часткові Q updates, RNG draws та actions не включаються у committed learning budget. Сирі дані спроб залишаються для обліку фактичних обчислювальних витрат.

Підтримка свідомо обмежена **однією явно вибраною фізичною парою**, як у погодженому основному порівнянні. Legacy режим без checkpoint flags не змінюється. Формули RL, reward, геометрія, drone difficulty та timeout 65 s не змінені.

## Перевірки відновлення

| Перевірка | Результат | Доказ |
|---|---|---|
| UE 5.8 build | PASS | `Saved/Logs/CheckpointSeedMetadataBuild.log` |
| Q-update + checkpoint roundtrip для Episodic/TD/SARSA/Double Q | 4/4 PASS (один із попередженнями логування) | `Saved/CheckpointAutomationReport/index.json` |
| Q після update, epsilon=0.123, replay, обидві Double Q tables, metadata | PASS, серіалізовані стани збігаються | `Saved/CheckpointAutomation/` |
| RNG після restore | 32 наступні вибірки збігаються для кожного алгоритму | UE Automation |
| Неправильний identity | Restore rejected | UE Automation |
| Python suite | 28/28 PASS | `Saved/Logs/RecoveryPythonSuite.log` |
| Ledger: partial temp, duplicate, gap, неправильний seed | 4/4 PASS | `Saved/Logs/RecoveryLedgerFinalTests.log` |
| Run_950 | 10/10, 618 actions, 321.17 wall s, Complete=true, ErrorCount=0 | `Saved/Experiments/Run_950/` |
| Завершення першого UE та окремий процес Run_951 | Епізоди 11 і 12; 21 action, 12.53 wall s; Complete=true, ErrorCount=0 | `Saved/Experiments/Run_951/` |
| Фактичний restored state UE | Q, epsilon, RNG, replay ідентичні checkpoint епізоду 10 | `restored_checkpoint.json`, `resume_pilot_validation.json` |
| Суцільні ID та seed | 1–12 без дублів; seed 11=85290, 12=93209 | CSV Runs 950/951 |
| Epsilon після 12 епізодів | 0.17727698385715485 ≈ 0.2×0.99¹² | checkpoint_ep_012.json |

Run_950 використовував `be6e574`; Run_951 — `6efda64`, який додає лише явне поле training_seed_base. Порівняння враховує цю додану metadata і різний CSV сегментів; навчальні стани порівняно повністю. Скрипт: `Saved/OomInvestigation/validate_resume_pilot.py`. Пілоти не включаються до фінальної серії. Під час розробки було виправлено compile failure через відсутній UE QuietNaN API; фінальні build logs PASS.

## PPO: фактичні можливості та обмеження

`Run_934/ppo_model.zip` прочитано та завантажено: policy, **policy.optimizer.pth**, 12 optimizer state entries, num_timesteps=512. ZIP не містить збережених Python/NumPy/Torch RNG snapshots, live UE episode state та частково зібраного rollout. Поточний runner не має resume CLI. CheckpointCallback під час collection також не означає завершеного optimizer update.

Тому **не заявляємо точного PPO resume**, не запускаємо PPO автоматично в recovery batch і не виконуємо learn() під час цього аудиту. Запланований бюджет залишається 2×10240 = 20480 valid executed transitions, seeds 6100/16100. Табличні експерименти можуть виконуватися незалежно; після них batch зупиниться зі статусом `TABULAR_COMPLETE_PPO_RESUME_GATE`. Для PPO потрібен окремо перевірений режим збереження на узгодженій межі rollout/update та явно описаний reset середовища; старий ZIP сам по собі не виконує ці умови.

## Нова серія та повторний запуск користувачем

`Python/DSimBridge/configs/thesis_recovery_v1.json`: нова конфігурація, старий frozen v2 незмінний. Runtime code baseline `6efda6471ce55872a8fe80d2320a8abb7e13a3aa`; карта SHA-256 `7842558569847f16e67b879580bb9ccb48e78f676201fdedda934a9d21fc3772`. Остаточний SHA batch записується в його execution manifest та кожен Run manifest.

Матриця не скорочена: Episodic Q, TD Q, SARSA, Double Q — кожен seeds 6100/16100/26100 ×300, **3600 committed episodes**, одна фізична арена 0. TwoD 100×25, α=.3, γ=.95, ε=.2 → min .05, decay .99; Reward v2, stable-cover, Medium, slomo 1, timeout 65 simulated seconds. Нові RunId починаються з 1300, автоматично пропускаючи вже зайняті номери. Новий модельний seed починає з порожньої таблиці; тільки продовження тієї самої моделі завантажує її full checkpoint.

В інтегрованому проєкті:

```powershell
# Перевірка поточного committed прогресу; UE не запускається
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/resumable_training.py status

# Початок / продовження після наступного ввімкнення ноутбука
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/resumable_training.py execute
```

`execute` використовує OS byte-range lock; він автоматично звільняється при завершенні процесу/вимкненні. Додатково перевіряються живий UE цього проєкту та старий batch. Другий batch не запускається. Помилки збереження, порушення цілісності та memory-limit/OOM зупинки вимагають перевірки, а не сліпого автоматичного повтору. Batch не запускається автоматично при старті Windows — його повторно запускає користувач наведеною командою.

Після аварійного вимкнення наступний `execute` знаходить останній committed checkpoint, перевіряє config/code/map і пропускає вже завершені моделі. До нової Run-папки записуються тільки решта епізодів. Часткові raw рядки без checkpoint не стають завершеним прогресом. Бюджет 300 стосується логічної моделі, а не кожного її сегмента.

Артефакти batch: `Saved/ThesisTrainingRecovery/{execution_manifest.json,status.json,progress.json,batch.lock}`; `status.json` — останній запуск, тому для актуальної кількості епізодів використовувати команду `status`. Журнали `Saved/Logs/RecoveryBatch_<RunId>.log`; усі raw Runs зберігаються у `Saved/Experiments/`.

Після початку серії не змінювати frozen recovery config, Source, карту або Git HEAD: runner відхилить зміну. Графіки нової серії слід будувати за committed CSV snapshots і logical model identity; окремо враховувати витрачений wall time та незавершені спроби. Старі 149 епізодів Run_1000 і діагностичні Runs не домішуються.

## Межі готовності

**READY для табличної серії з episode-boundary recovery. NOT READY для автоматичного PPO resume.** Контрольована зупинка перевірена після 10 збережених епізодів, а не фізичним вимкненням живлення під час запису. Повторені математичні/RNG стани не означають побітово однакової фізики UE. Апаратну проблему не діагностували. Merge/push, видалення історії або зміни оригінального DSim не виконувалися.
