# Фінальні експерименти: стан і команди

## Факти на момент підготовки інструментів

- Таблична серія: **587/3600 committed episodes**. Run_1300 — 300/300 (Episodic Q, seed 6100); Run_1301 — checkpoint 287 (seed 16100).
- Після завершення розробки інструментів виконано дозволену checkpoint-зупинку batch для переходу до PPO. Run_1301 не оголошено завершеним: raw `failure_status.json` фіксує ранній вихід UE з кодом 15. Пояснення контрольованої зупинки — `Saved/ThesisFinalResults/checkpoint_handoff.json`; це не OOM. Пізніша часткова спроба епізоду не враховується.
- **PPO Stage B запущено:** Run_2100, нова модель seed 6100, 2048 valid executed transitions. Далі wrapper запускає окремий deterministic evaluation Run_2101, 50 епізодів, seed base 9900. Поки немає validated summary, результат не позначається завершеним.
- PPO A/B/C/D — незалежні завершені запуски на 512/2048/4096/10240 переходах. Не concatenated resume. Основний план лишається 2×10240; Stage B не підміняє цей бюджет.
- Нові helper tests: **3/3 PASS**, `Saved/Logs/FinalRunnerTestsRetry.log`. Перший тест виявив необхідність не читати вже locked byte Windows-файлу; виправлено, невдалий log збережено. Це тести інструментів, не нові UE runtime gates.
- Git HEAD збережено: `21f95853e0e336aca339336e8bf26a6c316b094d`. Карта SHA-256 `7842558569847f16e67b879580bb9ccb48e78f676201fdedda934a9d21fc3772`. Source, карта, frozen training config, cpp_smoke, ppo_smoke і resumable_training не змінені.
- Нові інструменти поки **untracked**: коміт змінив би frozen SHA активної/відновлюваної табличної серії. Для аудиту launcher зберігає hash; точний launch-time dispatcher у `Saved/ThesisFinalResults/tooling_snapshots/`. Merge/push не виконувалися.

## Команди PowerShell

Усі команди виконувати з:

```powershell
Set-Location E:\projects\ds\DSim_ue58_integrated
```

Поточний PPO та табличний committed прогрес:

Поле `ppo_status` старого `resumable_training.py status` належить попередньому exact-resume gate і не відображає нові незалежні stages. Для PPO джерелом актуального стану є `ppo_thesis_stages.py status`.

```powershell
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/ppo_thesis_stages.py status --stage B --seed 6100
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/resumable_training.py status
```

Перегляд без UE:

```powershell
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/ppo_thesis_stages.py execute --stage B --seed 6100 --eval-episodes 50 --dry-run
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/parallel_benchmark.py execute --repeats 1 --dry-run
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/arena_layout_audit.py --dry-run
```

Після припинення всіх активних UE/experiment процесів (скрипти перевіряють shared lock):

```powershell
# Завершений Stage B буде пропущено; interrupted training не видається за resume.
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/ppo_thesis_stages.py execute --stage B --seed 6100 --eval-episodes 50

# Тільки якщо training attempt перерваний: нова незалежна модель, нові RunId.
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/ppo_thesis_stages.py execute --stage B --seed 6100 --new-attempt --eval-episodes 50

# Якщо training завершився, але evaluation перервано: зберегти ту саму модель,
# вибравши вільний новий evaluation RunId, без повторного learn().
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/ppo_thesis_stages.py execute --stage B --seed 6100 --eval-run-id 6100 --eval-episodes 50

# Нові незалежні stages, не продовження Stage B:
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/ppo_thesis_stages.py execute --stage C --seed 6100 --eval-episodes 50
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/ppo_thesis_stages.py execute --stage D --seed 16100 --eval-episodes 50
```

Поточний background wrapper — `Saved/ThesisFinalResults/run_ppo_stage_b.ps1`. Він запускає train, потім evaluation, report і timestamped ZIP; **табличний batch автоматично не відновлює**. Logs: `PPOStage_2100.log`, `PPOStageEval_2101.log`, `PPOStageB_dispatch.*.log` у Saved/Logs. Завершення wrapper — `ppo_stage_b_process_result.json`.

## Benchmark 1/2/4: блокер до запуску

Збережений Blueprint audit має пари 0–2 enabled, пару 3 disabled. Наявність четвертого algorithm config **не доводить** наявності четвертої фізичної арени. `DSimAllPairsRL` також створює default-конфігурації 100×5, lane half width 1500, тоді як основна quality-training серія використовує 100×25/8000. Це не приховано в plan JSON.

`parallel_benchmark.py` готує 1×100 / 2×50 / 4×25, seeds 6100/16100/26100; не передає `--only-pair`, scope difficulty/reward/cover містить усі активні пари. Використовується справжнє навчання, отже навіть за однакових 100 епізодів workload може відрізнятися; CSV окремо містить simulated seconds і executed actions. Наявний runtime ще не підтвердив валідний 4-arena режим.

Після PPO потрібно виконати read-only UE layout probe, потім перевірити фізичні actor references/ізоляцію/geometry та одночасне виконання. Probe нічого не зберігає в Content; сам editor probe не є runtime NavMesh/LoS доказом:

```powershell
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/arena_layout_audit.py
```

Benchmark execute поки **навмисно заблокований** відсутністю перевіреного `parallel_runtime_gate.json`. Не створювати вручну фіктивний `passed=true`. Формування цього gate і мінімальна opt-in адаптація четвертої пари залишаються невиконаною частиною роботи. Карту не змінювали. Готові команди після реального проходження gate:

```powershell
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/parallel_benchmark.py execute --repeats 1
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/parallel_benchmark.py execute --repeats 3
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/parallel_benchmark.py report --repeats 3
```

Неповний benchmark Run не перезаписується й не прирівнюється до 100 завершених епізодів. Для повтору потрібен новий versioned plan з вільними RunId. Порівняння Speedup дозволене лише для збіжних SHA/map/config/seed; відсутній режим не малюється як нуль.

## Оцінювання п’яти алгоритмів

Повністю навчена нова модель зараз є для Episodic Q (Run_1300). Нові підсумкові TD/SARSA/Double Q ще не отримані; їх не підмінено historical Run_016 або короткими пілотами. Нижче готовий запуск Episodic evaluation після звільнення lock:

```powershell
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/five_algorithms_evaluate.py execute --algorithm episodic_q --model Saved/Experiments/Run_1300/Arena_00_RL/training_ep_300.json --run-id 4000 --training-budget 300 --model-role final_training --seed-base 9900 --episodes 50
```

Для інших методів замінити `--algorithm` на td_q/sarsa/double_q/ppo, надати фактично навчений файл і його бюджет та вільний RunId. Для другої holdout-половини — seed base 19900 та новий RunId. Tabular evaluation використовує чинний evaluation-only backend (epsilon=0, без updates/decay); PPO — deterministic prediction без learn(). Хеш моделі перевіряється до/після.

## Пакет результатів

```powershell
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/thesis_final_results.py report --zip
```

Вивід — `Saved/ThesisFinalResults/`. CSV містить NOT_EVALUATED для відсутніх алгоритмів; графіки створюються лише з валідних completed evaluations. PPO curves окремі для кожного незалежного Run. ZIP timestamped, без перезапису попередніх архівів. Первинні дані historical Run_016 не pooled із новою серією.

**Критерій повного завершення ще не виконаний:** PPO Stage B/evaluation тривають; benchmark 1/2/4 не проведено; порівняння всіх п’яти фінальних моделей не отримано. Порожні CSV/відсутні графіки не видаються за експериментальні результати.
