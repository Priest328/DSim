# Ілюстрації підсумкового профілювання

Усі значення походять з `UNREAL_INSIGHTS_FINAL_RUNS.csv`, побудовані `Python/DSimBridge/final_insights_figures.py`. Точки — середні **трьох незалежних Runs** на N; лінії лише з'єднують конфігурації N=1,2,4, а не траєкторії навчання. Первинні `.utrace` — у відповідних `Saved/Experiments/Run_<id>/`.

| Рисунок | PNG / редагований SVG | Runs | Межа інтерпретації |
|---|---|---|---|
| Робота кадру Game Thread, мс/крок | [PNG](Figures/UnrealInsightsFinal/game_thread_work.png) / [SVG](Figures/UnrealInsightsFinal/game_thread_work.svg) | 12200–12208 | Inclusive wall-duration; nonlimiter — верхня межа, не CPU time. |
| AI й частковий Chaos, мс/крок | [PNG](Figures/UnrealInsightsFinal/ai_partial_physics.png) / [SVG](Figures/UnrealInsightsFinal/ai_partial_physics.svg) | 12200–12208 | `Chaos.PF` — лише частина фізики. |
| Бар'єр Shared-Q, мс/Run | [PNG](Figures/UnrealInsightsFinal/shared_q_sync.png) / [SVG](Figures/UnrealInsightsFinal/shared_q_sync.svg) | 12220,12221,12223–12229 | Inclusive вкладені події; різна кількість бар'єрів між N. |
| Корисна пропускна здатність, дій/активну с | [PNG](Figures/UnrealInsightsFinal/throughput_and_work.png) / [SVG](Figures/UnrealInsightsFinal/throughput_and_work.svg) | 12200–12208; 12220,12221,12223–12229 | Порівняння режимів показує workload, не навчальну якість. CPU time не виміряно. |
| Paced кадр і time update, мс/крок | [PNG](Figures/UnrealInsightsFinal/paced_frame_distribution.png) / [SVG](Figures/UnrealInsightsFinal/paced_frame_distribution.svg) | 12220,12221,12223–12229 | Time update включає frame limiter; це не чистий idle. |

Окремий рисунок «throughput на CPU-секунду» не створено, бо точний CPU time потоків у трасах відсутній. Його заміна wall time була б некоректною.
