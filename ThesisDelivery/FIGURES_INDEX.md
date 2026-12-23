# Індекс рисунків

Рисунки відтворюються командою `uv run --no-project --with matplotlib python ThesisDelivery/tools/build_thesis_tables.py`. Векторні `.svg` редагуються; `.png` призначені для вставлення в шаблон. Вихідні CSV збережено окремо від графіків.

| Файл | Підпис українською | Джерело та одиниця аналізу |
| --- | --- | --- |
| `Figures/01_four_tabular_checkpoint_stability.svg` / `.png` | Зміна GoalReached заморожених табличних політик після 0, 10, 20 і 30 природних епізодів | `docs/data/four_tabular_400_30_checkpoint_curves.csv`; 12 незалежних seed-моделей, кожна точка 5 development evaluations. Лінії позначають **ті самі моделі в контрольних точках**, не безперервну інтерпольовану криву. |
| `Figures/02_state_feature_ablation.svg` / `.png` | Кількість GoalReached після 10 епізодів для абляції A/B/C/D | `docs/data/four_tabular_feature_ablation_training_models.csv`; 3 навчальні моделі на комірку, 5 evaluation episodes на модель. Колонки не є 15 незалежними навчальними повторами. |
| `Figures/03_tactical_speed_screen.svg` / `.png` | Природні термінали трьох контрольних політик на швидкостях 200–800 см/с | `docs/data/four_tabular_speed_sweep_stage1.csv`; один Run на точку, фізичні режими не усереднено. |
| `Figures/04_multi_arena_throughput.svg` / `.png` | Пропускна здатність прийнятих дій при 1, 2 та 4 аренах | `Saved/ReliabilityValidation/Hybrid/Scaling/scaling_runs.csv`, Runs 8103–8117, п'ять парних повторів; 120 дій на Run. Не еквівалентна CPU-фізична робота. |
| `Figures/05_overnight_training_outcomes.svg` / `.png` | Природні результати п'яти 300-епізодних навчальних Runs | `Saved/Experiments/Run_10101`–`Run_10105`/`run_summary.json`; одна навчальна seed на конфігурацію. |

Історичні графіки `docs/figures/` та `Saved/ReliabilityValidation/Hybrid/Scaling/*.png` лишаються доступними в оригіналах та істотному архіві. Для кожної осі в підписі дисертації слід указати режим (400 см/с чи GoalOnly), число незалежних навчальних seed і джерельні RunIds.
