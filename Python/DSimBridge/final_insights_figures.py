"""Thesis figures from independently measured run-level Insights summaries."""

import csv
import statistics
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "ThesisDelivery"
FIG = OUT / "Figures/UnrealInsightsFinal"


def rows(name):
    with (OUT/name).open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def save(name, title, ylabel, series):
    fig, ax = plt.subplots(figsize=(7, 4.2))
    for label, values in series.items():
        ax.plot((1,2,4), values, marker="o", linewidth=2, label=label)
    ax.set_xticks((1,2,4))
    ax.set_xlabel("Кількість арен N")
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    ax.grid(alpha=.25)
    ax.legend(fontsize=8)
    fig.tight_layout()
    for ext in ("png", "svg"):
        path = FIG/f"{name}.{ext}"
        fig.savefig(path, dpi=180)
        if ext == "svg":
            path.write_text("\n".join(line.rstrip() for line in path.read_text(encoding="utf-8").splitlines()) + "\n",
                            encoding="utf-8")
    plt.close(fig)


def main():
    FIG.mkdir(parents=True, exist_ok=True)
    r = rows("UNREAL_INSIGHTS_FINAL_RUNS.csv")
    def avg(group, field):
        return [statistics.mean(float(x[field]) for x in r if x["Group"]==group and int(x["Arenas"])==n)
                for n in (1,2,4)]
    save("game_thread_work", "Робота кадру Game Thread: Run_12200–12208", "мс на крок світу",
         {"Увесь кадр, uncapped":avg("a","FrameMeanMs"),
          "Без time update/limiter (верхня межа)":avg("a","NonlimiterFrameMsPerStep"),
          "World Tick, inclusive":avg("a","WorldTickInclusiveMsPerStep")})
    save("ai_partial_physics", "AI і частковий Chaos: Run_12200–12208", "мс на крок світу, inclusive",
         {"StateTree":avg("a","StateTreeInclusiveMsPerStep"),
          "Behavior Tree":avg("a","BehaviorTreeInclusiveMsPerStep"),
          "Chaos.PF (частковий таймер)":avg("a","ChaosPFTimerPartialMsPerStep")})
    save("shared_q_sync", "Shared-Q: Run_12220–12229", "мс за весь запуск, inclusive",
         {"Бар'єр, включно з вкладеними подіями":avg("b","SharedQBarrierInclusiveTotalMs"),
          "Синхронізація Q":avg("b","SharedQSyncInclusiveTotalMs"),
          "Запис checkpoints":avg("b","CheckpointInclusiveTotalMs")})
    save("throughput_and_work", "Корисна пропускна здатність: Run_12200–12208", "дій / активну секунду",
         {"Скриптований workload, uncapped":avg("a","ActionsPerActiveWallSecond"),
          "Shared-Q, paced":avg("b","ActionsPerActiveWallSecond")})
    save("paced_frame_distribution", "Paced кадр і time update: Run_12220–12229", "мс на крок світу",
         {"Кадр":avg("b","FrameMeanMs"),
          "Time update + frame limiter":avg("b","TimeUpdateAndLimiterMsPerStep"),
          "Без time update/limiter (верхня межа)":avg("b","NonlimiterFrameMsPerStep")})


if __name__ == "__main__":
    main()
