"""Regenerate compact thesis tables and figures from read-only source evidence."""

import csv
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "ThesisDelivery"
TABLES = OUT / "Tables"
FIGURES = OUT / "Figures"


def read_csv(path):
    with path.open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def write_csv(name, fields, rows):
    TABLES.mkdir(parents=True, exist_ok=True)
    with (TABLES / name).open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def main():
    TABLES.mkdir(parents=True, exist_ok=True)
    FIGURES.mkdir(parents=True, exist_ok=True)
    overnight = read_csv(ROOT / "Saved/ThesisOvernight/training_runs.csv")
    evals = read_csv(ROOT / "Saved/ThesisOvernight/evaluation_runs.csv")
    byrun = defaultdict(list)
    for row in evals:
        byrun[row["training_run_id"]].append(row)
    training = []
    for row in overnight:
        if row["run_id"] == "10100":
            continue
        rid = row["run_id"]
        summ = json.loads((ROOT / f"Saved/Experiments/Run_{rid}/run_summary.json").read_text(encoding="utf-8"))
        ev = byrun[rid]
        training.append({
            "run_id": rid, "configuration": row["kind"], "natural_episodes": row["episodes"],
            "environment_transitions": row["actions"], "algorithm_updates_or_optimizer_steps": row["updates"],
            "goal_reached_training": summ.get("GoalReached", ""),
            "bot_killed_training": summ.get("BotKilledByDrone", ""),
            "drone_crashed_training": summ.get("DroneCrashed", ""),
            "timeout_training": summ.get("Timeout", ""),
            "training_wall_s": round(summ.get("WallSeconds", 0), 2),
            "frozen_goal_of_5": sum("GoalReached" in x["finish_reason"] for x in ev),
            "frozen_death_of_5": sum("BotKilledByDrone" in x["finish_reason"] for x in ev),
            "frozen_crash_of_5": sum("DroneCrashed" in x["finish_reason"] for x in ev),
            "frozen_timeout_of_5": sum("Timeout" in x["finish_reason"] for x in ev),
            "mean_frozen_return": round(sum(float(x["return"]) for x in ev) / len(ev), 5) if ev else "",
            "source": "Saved/ThesisOvernight/training_runs.csv; Saved/ThesisOvernight/evaluation_runs.csv; " + f"Saved/Experiments/Run_{rid}/run_summary.json",
        })
    write_csv("01_300_episode_training_and_frozen.csv", list(training[0]), training)

    curves = read_csv(ROOT / "docs/data/four_tabular_400_30_checkpoint_curves.csv")
    fields = ["algorithm", "train_seed", "training_run_id", "checkpoint_episode", "cumulative_transitions", "goal_reached_of_5", "bot_killed_of_5", "drone_crashed_of_5", "timeout_of_5", "mean_return", "unique_step_sha", "source"]
    rows = []
    for r in curves:
        rows.append(dict(zip(fields, [r["algorithm"], r["train_seed"], r["training_run_id"], r["checkpoint_episode"], r["cumulative_transitions"], r["goal_reached"], r["bot_killed"], r["drone_crashed"], r["timeout"], r["mean_return"], r["unique_step_sha"], "docs/data/four_tabular_400_30_checkpoint_curves.csv"])))
    write_csv("02_four_tabular_30_checkpoint_stability.csv", fields, rows)

    state = read_csv(ROOT / "docs/data/four_tabular_state_training_models.csv")
    fields = ["algorithm", "training_seed", "encoding", "checkpoint_episode", "training_run_id", "training_transitions", "frozen_goals_of_5", "frozen_deaths_of_5", "frozen_crashes_of_5", "frozen_timeouts_of_5", "distinct_decision_keys", "source"]
    rows = []
    for r in state:
        if r["checkpoint_episode"] != "10":
            continue
        rows.append({k: v for k, v in zip(fields, [r.get("algorithm", ""), r.get("training_seed", ""), r.get("state_version", ""), 10, r.get("training_run_id", ""), r.get("training_transitions", ""), r.get("frozen_goals_of_5", ""), r.get("frozen_deaths_of_5", ""), r.get("frozen_crashes_of_5", ""), r.get("frozen_timeouts_of_5", ""), r.get("visited_state_keys", ""), "docs/data/four_tabular_state_training_models.csv"])})
    write_csv("03_state_v1_v2_paired.csv", fields, rows)

    ablation = read_csv(ROOT / "docs/data/four_tabular_feature_ablation_training_models.csv")
    fields = ["algorithm", "training_seed", "variant", "encoding_version", "training_run_id", "training_transitions", "distinct_decision_keys", "frozen_goals_of_5", "frozen_deaths_of_5", "frozen_crashes_of_5", "frozen_timeouts_of_5", "mean_frozen_return", "source"]
    variants = {"1": "A_v1", "3": "B_v1_cover", "4": "C_v1_drone", "5": "D_v1_cover_drone"}
    rows = []
    for r in ablation:
        if r["checkpoint_episode"] != "10":
            continue
        rows.append(dict(zip(fields, [r["algorithm"], r["training_seed"], variants.get(r["encoding"], "unknown"), r["encoding"], r["training_run_id"], r["training_transitions"], r["training_distinct_decision_keys"], r["frozen_goals_of_5"], r["frozen_deaths_of_5"], r["frozen_crashes_of_5"], r["frozen_timeouts_of_5"], r["frozen_mean_return"], "docs/data/four_tabular_feature_ablation_training_models.csv"])))
    write_csv("04_state_feature_ablation.csv", fields, rows)

    sweep = read_csv(ROOT / "docs/data/four_tabular_speed_sweep_stage1.csv")
    write_csv("05_tactical_speed_sweep_rawlinked.csv", list(sweep[0]), sweep)

    scaling = read_csv(ROOT / "Saved/ReliabilityValidation/Hybrid/Scaling/scaling_runs.csv")
    write_csv("06_multi_arena_scaling_rawlinked.csv", list(scaling[0]), scaling)

    algos = [
        ["Episodic return", "Complete natural episode discounted returns; historical Q clamp [-1,1]", "one table", "natural episode", "docs/four_tabular_algorithms_integration.md"],
        ["TD Q-Learning", "Q += alpha*(r + gamma*max_a Q(next,a) - Q); terminal bootstrap=0", "one table", "finalized transition", "docs/four_tabular_algorithms_integration.md"],
        ["SARSA", "Q += alpha*(r + gamma*Q(next,actual next behavior action) - Q)", "one table", "finalized transition plus selected next action", "docs/four_tabular_algorithms_integration.md"],
        ["Double Q-Learning", "Seeded update of one table; other table evaluates selected next action", "two tables", "finalized transition", "docs/four_tabular_algorithms_integration.md"],
    ]
    write_csv("07_four_tabular_methods.csv", ["method", "update_rule", "storage", "update_trigger", "source"], [dict(zip(["method", "update_rule", "storage", "update_trigger", "source"], r)) for r in algos])

    architecture = [
        ["Unreal World and fixed-step manager", "Physical simulation, natural episode lifecycle, per-pair telemetry", "Source/DSim/AI/Training/DSimSimulationManager.cpp"],
        ["Bot AI and navigation", "Behavior Tree action execution and MoveTo", "Source/DSim/"],
        ["Drone AI", "StateTree, AttackDive V2, swept collision and source-attributed damage", "Source/DSim/Character/Drone/"],
        ["Observation/Reward v2", "Agent observations and attributable terminal rewards", "Source/DSim/AI/Training/"],
        ["Tabular tactical adapters", "Episodic, TD, SARSA, Double Q on identical state encoding", "docs/four_tabular_algorithms_integration.md"],
        ["Shared-Q/Hybrid", "Episode-boundary synchronized global Q for 1/2/4 physical arenas", "docs/hybrid_medium_integration.md"],
        ["Gym/PPO bridge", "Natural terminal collector and SB3 optimizer", "docs/ppo_terminal_collector_contract.md"],
    ]
    write_csv("08_dsim_architecture.csv", ["module", "role", "source"], [dict(zip(["module", "role", "source"], r)) for r in architecture])

    contexts = [
        ["PPO", "single", "parameterized actor-critic; Gym bridge", "natural_episode_rollout_v1", "10103", "10210-10214", "one training seed; no cross-method superiority inference"],
        ["Shared-Q v1", "single", "TD Q on state v1", "episode_boundary_v1", "10101", "10200-10204", "one training seed; success ceiling in development controls"],
        ["Shared-Q v2", "single", "TD Q on threat-aware state v2", "episode_boundary_v1", "10102", "10205-10209", "different state and transition count from v1"],
        ["Hybrid Shared-Q v1", "four", "central TD Q from four physical arenas", "episode-boundary barrier", "10104", "10215-10219", "arena experience distributions differ"],
        ["Hybrid Shared-Q v2", "four", "central TD Q from four physical arenas", "episode-boundary barrier", "10105", "10220-10224", "arena experience distributions differ"],
    ]
    cf = ["method", "physical_arenas", "implementation", "learning_protocol", "training_run_id", "frozen_run_ids", "limitation"]
    write_csv("09_ppo_sharedq_hybrid_context.csv", cf, [dict(zip(cf, r)) for r in contexts])

    tests = [
        ["Feature ablation C++", "UE 5.8 Development build", "PASS", "docs/four_tabular_state_feature_ablation.md"],
        ["Feature ablation Automation", "38/38", "PASS", "Saved/Logs/DSim_FeatureAblation_Automation.log"],
        ["Feature ablation Python", "102/102", "PASS", "docs/four_tabular_state_feature_ablation.md"],
        ["Four tabular 30 independent contracts", "252/252", "PASS", "docs/four_tabular_400_30episode_stability.md"],
        ["Four tabular 30 Python", "98/98", "PASS", "docs/four_tabular_400_30episode_stability.md"],
        ["State v1/v2 Automation", "26/26", "PASS", "Saved/Logs/DSim_StateV1V2_Automation_Final.log"],
        ["State v1/v2 Python", "99/99", "PASS", "docs/four_tabular_state_representation_study.md"],
    ]
    tf = ["scope", "actual_test_scope", "reported_result", "source"]
    write_csv("10_testing_reproducibility.csv", tf, [dict(zip(tf, r)) for r in tests])

    claims = [
        ["400 cm/s direct", "11006,11100-11111", "BotKilledByDrone", "one effective fixed physical condition", "docs/four_tabular_scenario_discrimination_study.md"],
        ["400 cm/s cover only", "11007,11100-11111", "Timeout at 65 s", "defensive reference, not successful navigation", "docs/four_tabular_scenario_discrimination_study.md"],
        ["400 cm/s CoverThenGoal", "11008,11100-11111", "GoalReached and physical AttackBlocked", "not an independently learned policy", "docs/four_tabular_scenario_discrimination_study.md"],
        ["State v1 alias", "11600-11839", "21 distinct keys in 71 run/key records mix cover conditions", "finalized-next observation linked to next action; decision-time instrumentation in later study", "docs/four_tabular_400_30episode_stability.md"],
        ["Ablation A/B/C/D", "12900-13239", "B sometimes improves cover-to-goal; C/D 0 goals", "3 training seeds and unequal transitions", "docs/four_tabular_state_feature_ablation.md"],
    ]
    qf = ["claim", "run_ids", "observed_result", "limitation", "source_report"]
    write_csv("11_tactical_cover_state_findings.csv", qf, [dict(zip(qf, r)) for r in claims])

    scaling_summary = [
        [1, 120, 22.84, 21.41, 24.28, 1.0, "uncapped GoalOnly scripted; not equal physics work"],
        [2, 120, 41.04, 39.65, 42.44, 1.799, "uncapped GoalOnly scripted; not equal physics work"],
        [4, 120, 76.02, 71.74, 80.31, 3.330, "uncapped GoalOnly scripted; not equal physics work"],
    ]
    sf = ["arenas", "accepted_actions_per_run", "mean_actions_per_active_s", "ci95_low", "ci95_high", "paired_active_wall_ratio_vs_1", "caveat"]
    write_csv("12_multi_arena_scaling_summary.csv", sf, [dict(zip(sf, r)) for r in scaling_summary])

    # Editable vector figures: each line is an observed seed-model, not an interpolated learning curve.
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10})
    fig, ax = plt.subplots(figsize=(8, 4.5))
    method_colors = {"double_q_learning": "#356b9c", "episodic_discounted_return": "#d37b39", "sarsa": "#9468aa", "td_q_learning": "#3e9665"}
    method_labels = {"double_q_learning": "Double Q", "episodic_discounted_return": "Епізодичний", "sarsa": "SARSA", "td_q_learning": "TD Q"}
    seed_styles = {"16020": "-", "16021": "--", "16022": ":"}
    for algo in sorted({r["algorithm"] for r in curves}):
        for r in [x for x in curves if x["algorithm"] == algo]:
            if r["checkpoint_episode"] != "30":
                continue
            seed = r["train_seed"]
            part = sorted((x for x in curves if x["algorithm"] == algo and x["train_seed"] == seed), key=lambda x: int(x["checkpoint_episode"]))
            ax.plot([int(x["checkpoint_episode"]) for x in part], [int(x["goal_reached"]) for x in part],
                    marker="o", alpha=.75, color=method_colors[algo], linestyle=seed_styles[seed])
    ax.set(xlabel="Природні епізоди навчання", ylabel="GoalReached з 5 оцінювань", title="Стабільність заморожених табличних політик, 400 см/с")
    ax.set_xticks([0, 10, 20, 30]); ax.set_ylim(-.2, 5.3)
    methods = ax.legend(handles=[Line2D([0], [0], color=method_colors[a], label=method_labels[a]) for a in sorted(method_colors)],
                        title="Метод", fontsize=7, title_fontsize=8, loc="upper left")
    ax.add_artist(methods)
    ax.legend(handles=[Line2D([0], [0], color="#333", linestyle=seed_styles[s], label=s) for s in sorted(seed_styles)],
              title="Seed моделі", fontsize=7, title_fontsize=8, loc="upper right")
    fig.tight_layout(); fig.savefig(FIGURES / "01_four_tabular_checkpoint_stability.svg"); fig.savefig(FIGURES / "01_four_tabular_checkpoint_stability.png", dpi=200); plt.close(fig)

    fig, ax = plt.subplots(figsize=(8, 4.5))
    grouped = defaultdict(list)
    for r in rows:
        grouped[(r.get("algorithm"), r.get("variant"))].append(int(r.get("frozen_goals_of_5", 0)))
    keys = sorted(grouped)
    labels = [f"{a.replace('_q_learning','')}\n{v.split('_')[0]}" for a, v in keys]
    values = [sum(grouped[k]) for k in keys]
    ax.bar(range(len(keys)), values, color="#3977a8")
    ax.set_xticks(range(len(keys)), labels, rotation=0)
    ax.set(ylabel="GoalReached з 15 оцінювань", title="Абляція ознак стану: три моделі на варіант")
    ax.text(.99, .98, "5 епізодів моделі ≠ 5 незалежних моделей", transform=ax.transAxes, ha="right", va="top", fontsize=8)
    fig.tight_layout(); fig.savefig(FIGURES / "02_state_feature_ablation.svg"); fig.savefig(FIGURES / "02_state_feature_ablation.png", dpi=200); plt.close(fig)

    # Individual runs remain visible in the speed-screen figure; no smoothed threshold.
    fig, ax = plt.subplots(figsize=(8, 4.5))
    terminal_code = {"BotKilledByDrone": 0, "DroneCrashed": 1, "Timeout": 2, "GoalReached": 3}
    colors = {"TowardGoal": "#b94c4c", "TowardCover": "#4169a1", "CoverThenGoal": "#4a8f55"}
    offsets = {"TowardGoal": -7, "TowardCover": 0, "CoverThenGoal": 7}
    for policy in colors:
        part = [r for r in sweep if r["policy"] == policy]
        ax.scatter([int(r["speed_cm_s"]) + offsets[policy] for r in part],
                   [terminal_code[r["terminal"]] for r in part], label=policy, color=colors[policy], s=45)
    ax.set(xlabel="Швидкість бота, см/с", title="Природний результат тактичних контролів за швидкістю")
    ax.set_yticks(range(4), ["BotKilledByDrone", "DroneCrashed", "Timeout", "GoalReached"])
    ax.set_xticks([200, 300, 400, 500, 600, 700, 800]); ax.legend(ncol=3, fontsize=8)
    fig.tight_layout(); fig.savefig(FIGURES / "03_tactical_speed_screen.svg"); fig.savefig(FIGURES / "03_tactical_speed_screen.png", dpi=200); plt.close(fig)

    fig, ax = plt.subplots(figsize=(7, 4.5))
    for arenas, color in [(1, "#9b5b39"), (2, "#4b7fa8"), (4, "#4f956b")]:
        part = [r for r in scaling if int(r["arenas"]) == arenas]
        ax.scatter([arenas] * len(part), [float(r["actions_per_active_second"]) for r in part], color=color, alpha=.8, s=35)
    ax.plot([1, 2, 4], [22.84, 41.04, 76.02], color="#333333", marker="o", label="Середнє, n=5")
    ax.set(xlabel="Фізичні арени", ylabel="Прийняті дії / активну секунду", title="Пропускна здатність GoalOnly, 120 дій на запуск")
    ax.set_xticks([1, 2, 4]); ax.legend()
    fig.tight_layout(); fig.savefig(FIGURES / "04_multi_arena_throughput.svg"); fig.savefig(FIGURES / "04_multi_arena_throughput.png", dpi=200); plt.close(fig)

    fig, ax = plt.subplots(figsize=(8, 4.5))
    labels = [r["configuration"] for r in training]
    bottom = [0] * len(training)
    for field, label, color in [("goal_reached_training", "GoalReached", "#4a8f55"),
                                ("bot_killed_training", "BotKilledByDrone", "#b94c4c"),
                                ("drone_crashed_training", "DroneCrashed", "#c3913d"),
                                ("timeout_training", "Timeout", "#5c71a9")]:
        vals = [int(r[field]) for r in training]
        ax.bar(range(len(training)), vals, bottom=bottom, label=label, color=color)
        bottom = [a + b for a, b in zip(bottom, vals)]
    ax.set_xticks(range(len(labels)), labels, rotation=25, ha="right")
    ax.set(ylabel="Природні навчальні епізоди", title="Результати п'яти 300-епізодних запусків")
    ax.legend(ncol=2, fontsize=8)
    fig.tight_layout(); fig.savefig(FIGURES / "05_overnight_training_outcomes.svg"); fig.savefig(FIGURES / "05_overnight_training_outcomes.png", dpi=200); plt.close(fig)

    # Matplotlib emits trailing spaces in SVG path commands; normalize for Git review.
    for path in FIGURES.glob("*.svg"):
        value = path.read_text(encoding="utf-8")
        path.write_text("\n".join(line.rstrip() for line in value.splitlines()) + "\n", encoding="utf-8")

    print(json.dumps({"tables": len(list(TABLES.glob('*.csv'))), "figures": len(list(FIGURES.iterdir()))}))


if __name__ == "__main__":
    main()
