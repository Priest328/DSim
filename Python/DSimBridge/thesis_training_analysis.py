"""Derived reports only. Planned evaluation rows never contain invented metrics."""
import csv
import hashlib
import json
from pathlib import Path
from statistics import mean

from thesis_training_batch import CONFIG, ROOT, matrix, report, write_rows


def main():
    rows = report()
    pilots = []
    for run in range(930, 935):
        path = ROOT/'Saved/Experiments'/f'Run_{run}'
        if (path/'run_summary.json').exists():
            s = json.loads((path/'run_summary.json').read_text())
            pilots.append(f"| {run} | {s['CompletedEpisodes']} | {s['ExecutedActions']} | {s['WallSeconds']:.2f} | {s['Complete']} | {s['ErrorCount']} |")
    completed = [r for r in rows if r['status']=='VALIDATED']
    config = json.loads(CONFIG.read_text())
    body = f'''# Фінальне навчання DSim: фактичний стан

Статус: **{len(completed)}/14 фінальних Runs перевірено**. Незавершені й незапущені серії не є результатами.
Погоджено 12 табличних Runs × 300 епізодів = 3600; PPO 2 × 10240 = 20480 valid executed transitions.
Training seeds табличних: 6100,16100,26100; PPO: 6100,16100. Checkpoint interval 2048.

Конфігурація: `{CONFIG.relative_to(ROOT)}`; SHA-256 `{hashlib.sha256(CONFIG.read_bytes()).hexdigest()}`.
Попередній frozen v1 не змінено; byte-identical копія `configs/archive/thesis_final_v1_pre_execution.json`.
SHA-256 v1: `{config['previous_config_sha256']}`. Зміна v2 стосується погодженої матриці й запуску всіх алгоритмів на pair 0.
Map SHA-256: `{config['map_sha256']}`. UE 5.8, slomo 1, timeout 65 simulated seconds,
Medium, Reward v2, stable-cover, TwoD 100×25/8000 cm; α=.3, γ=.95, ε=.2 → .05, decay=.99.
PPO: ExecutedActionPPO/MlpPolicy/Observation v2, n_steps=256, batch_size=64, CPU.
Повні SHA кожного Run наведено в `THESIS_TRAINING_RUNS.csv` та незмінних manifests.

## Пілоти (виключені з фінальних learning curves)

| Run | Completed episodes | Executed actions | Wall seconds | Complete | Errors |
|---|---:|---:|---:|---|---:|
{chr(10).join(pilots)}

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
'''
    (ROOT/'THESIS_FINAL_TRAINING_REPORT.md').write_text(body, encoding='utf-8')
    validation = ['# Перевірка фінальних навчальних даних', '',
        'Валідатор перевіряє Complete/ErrorCount, точний бюджет, унікальні episode keys, фактичні seeds,',
        'TwoD і розміри Q, непорожнє оновлення Q, ефективні α/γ/ε, finite metrics, telemetry movement.',
        'Для PPO: valid steps, finite policy/observations/rewards, checkpoint load окремим процесом без learn().',
        '', '| Run | Algorithm | Status |', '|---|---|---|']
    validation += [f"| {r['run_id']} | {r['algorithm']} | {r['status']} |" for r in rows]
    (ROOT/'THESIS_TRAINING_VALIDATION.md').write_text('\n'.join(validation)+'\n',encoding='utf-8')
    holdout = []
    for i, item in enumerate(matrix()):
        for j, seed in enumerate((9900,19900)):
            holdout.append(dict(training_run=item['run_id'],algorithm=item['algorithm'],
                evaluation_run=1100+i*2+j,seed_base=seed,episodes=50,status='PLANNED_NOT_EXECUTED',
                goal_reached_rate='',mean_reward='',mean_duration='',executed_actions='',
                model_hash_before='',model_hash_after=''))
    if not (ROOT/'THESIS_HOLDOUT_EVALUATION.csv').exists():
        write_rows(ROOT/'THESIS_HOLDOUT_EVALUATION.csv',holdout,list(holdout[0]))
    bench=[]
    for i in range(5):
        for pairs in (1,2):
            bench.append(dict(run_id=1200+i*2+pairs-1,repeat=i+1,pairs=pairs,
                episodes_per_pair=20//pairs,total_episodes=20,seed_base=6100+i*100000,
                algorithm='episodic_q_all_pairs_override',time_scale=1,status='PLANNED_NOT_EXECUTED',
                wall_seconds='',actions_per_second='',episodes_per_second='',cpu_average='',ram_peak=''))
    if not (ROOT/'THESIS_PARALLEL_BENCHMARK.csv').exists():
        write_rows(ROOT/'THESIS_PARALLEL_BENCHMARK.csv',bench,list(bench[0]))
    blocks=[]
    for item in completed:
        episodes=[]
        for path in (ROOT/'Saved/Experiments'/f"Run_{item['run_id']}").rglob('episode_summary.csv'):
            episodes.extend(csv.DictReader(path.open(encoding='utf-8-sig')))
        for start in range(0,len(episodes),50):
            block=episodes[start:start+50]
            blocks.append(dict(run_id=item['run_id'],algorithm=item['algorithm'],seed=item['seed'],
                first_episode=start+1,last_episode=start+len(block),episodes=len(block),
                goal_rate=mean('GoalReached' in r['FinishReason'] for r in block),
                mean_reward=mean(float(r['TotalReward']) for r in block),
                mean_duration=mean(float(r['EpisodeDuration']) for r in block)))
    if blocks:
        out=ROOT/'Saved/ThesisTrainingAnalysis';out.mkdir(exist_ok=True)
        write_rows(out/'learning_blocks_50.csv',blocks,list(blocks[0]))
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        fig,axes=plt.subplots(3,1,figsize=(10,12))
        for item in completed:
            points=[b for b in blocks if b['run_id']==item['run_id']]
            for ax,key in zip(axes,('goal_rate','mean_reward','mean_duration')):
                ax.plot([p['last_episode'] for p in points],[p[key] for p in points],
                        label=f"{item['algorithm']} seed {item['seed']}")
                ax.set_ylabel(key);ax.set_xlabel('Completed episode');ax.grid(alpha=.3)
        axes[0].legend(fontsize=7);fig.tight_layout();fig.savefig(out/'learning_curves.png');plt.close(fig)


if __name__=='__main__':
    main()
