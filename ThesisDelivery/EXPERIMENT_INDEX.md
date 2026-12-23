# Індекс основних експериментів

Це навігаційний індекс, а не об'єднаний метааналіз. Повний пофайловий реєстр — [COMPLETE_RESEARCH_INVENTORY.csv](COMPLETE_RESEARCH_INVENTORY.csv). Джерельний зріз для передачі: `2f58cb4f2415c5aac02fb2a55d4bf91075453b1a`; окремі експерименти мають власні Git SHA в `manifest.json`.

| Група | Runs / сирі дані | Звіт / протокол | Допустимий висновок |
| --- | --- | --- | --- |
| Ранні 1D/2D Q та реінжиніринг | Старі `Saved/Experiments/Run_*`, архівні ZIP, Git `3afe03f` | `docs/history/`, початковий C++ | Історія розвитку; порівнювати тільки в межах того самого сценарію |
| Надійність, фіксований крок, масштабування | 8032–8034, 8103–8117, 8120–8131; `Saved/ReliabilityValidation/Hybrid/Scaling/` | `docs/hybrid_scaling_analysis.md` | Пропускна здатність дій і накладні витрати, не прискорення CPU-фізики |
| Тактична фізика, AttackDive V2 | Серії 82xx–90xx, крокові та подієві траси | `docs/drone_collision_validation.md`, `docs/attack_dive_v2_validation.md`, `docs/attack_v2_integration_resolution.md` | Контракт контакту, видимості, реальних терміналів для конкретних конфігурацій |
| 300 природних епізодів | 10101–10105; заморожені 10200–10224 | `Saved/ThesisOvernight/`, протокол `Python/DSimBridge/configs/thesis_overnight_training_v1.json` | Технічно завершені п'ять конфігурацій; по одній незалежній навчальній seed |
| Чотири методи, 200 см/с | 10400–10629 | `docs/four_tabular_zero_success_diagnosis.md` | Нульова успішність через інший фізичний режим; не порівнювати з 800 см/с |
| 800 см/с контроль | Нові контролі в `docs/four_tabular_corrected_800_pilot.md` | Версіонований протокол 800 см/с | Стеля GoalReached для простих контролів |
| Sweep і 400 см/с | 11000–11200 | `docs/four_tabular_scenario_discrimination_study.md`, `four_tabular_speed_sweep_v1.json` | Дискримінативна, але одна ефективна фізична умова |
| Чотири методи, 10 епізодів | `docs/data/four_tabular_400_*`, RunId у таблиці | `docs/four_tabular_400_learning_pilot.md` | Обмежений механістичний пілот |
| Чотири методи, 30 епізодів | 11500–11511; оцінки 11600–11839 | `docs/four_tabular_400_30episode_stability.md`, протокол `four_tabular_tactical_400_30_v1.json` | Коливання замороженої якості між seed і контрольними точками |
| Стан v1/v2 | 12400–12423; оцінки 12500–12739 | `docs/four_tabular_state_representation_study.md`, протокол v2 | v2 усуває задокументоване aliasing cover, але не доводить кращий GoalReached |
| Абляція A/B/C/D | 12900–12923; оцінки 13000–13239 | `docs/four_tabular_state_feature_ablation.md`, протокол `four_tabular_feature_ablation_v1.json` | Ознаки cover і drone змінюють стан/поведінку; ефект нестабільний |

Для кожного Run перевіряти `manifest.json`, `run_summary.json`, природні episode rows, transition/event traces і, де передбачено, незалежний контракт. Не переносити статус PASS з іншого Git SHA або сценарію.
