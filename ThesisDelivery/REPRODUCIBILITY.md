# Відтворюваність і перевірка матеріалів

## Заморожені джерела

- Робоча гілка: `experiment/reliability-validation`; вихідний зріз для цієї передачі: `2f58cb4f2415c5aac02fb2a55d4bf91075453b1a`.
- UE: 5.8 Development; Python-скрипти `Python/DSimBridge/`; залежності `Python/DSimBridge/requirements.txt` та доступні lock/config файли.
- Мапа `Content/Maps/L_TestMap.umap`: SHA-256 `7842558569847F16E67B879580BB9CCB48E78F676201FDEDDA934A9D21FC3772` у фінальних тактичних маніфестах. Тактичний JSON `TacticalMediumV2_LateralHornbeam`: `2C1E348B8E4C9A29E170298443029F050C404E7E219DEA1D72F7138ACF519A5A`. Перед повторенням звірити хеші **фактичних файлів**.
- Кожний експеримент має власну ревізію у `Saved/Experiments/Run_<id>/manifest.json`; не переносити SHA поточного зрізу на старі Runs. Протоколи в `Python/DSimBridge/configs/`, зокрема `thesis_overnight_training_v1.json`, `four_tabular_tactical_400_30_v1.json`, `four_tabular_state_v1_v2_400_v2.json`, `four_tabular_feature_ablation_v1.json`.

## Де шукати докази

`COMPLETE_RESEARCH_INVENTORY.csv` індексує живі Runs і звіти. `EXPERIMENT_INDEX.md` групує головні досліди. У кожному Run: маніфест, `run_summary.json`, per-arena episode summaries, переходи, події, step trace, performance samples і чекпойнти, якщо цей режим їх записував. Логи UE — `Saved/Logs/DSim_Cpp_<id>.log` або зазначений у маніфесті файл. `Saved/ThesisOvernight/morning_report.json` містить контролерні підсумки фінальних Runs. Вихідні таблиці й звіти в `docs/data/`, `docs/figures/`, `Saved/ReliabilityValidation/`. Невдалі спроби залишаються діагностикою.

`Archives/DSim_Thesis_ALL_CSV_AND_TABLES.zip` має `MASTER_TABLE_INDEX.csv`, SHA кожного включеного файлу, джерельні шляхи і вміст історичних ZIP. Архів не містить усі raw checkpoint binaries; для них використовувати оригінали або перевірений історичний/фінальний raw архів у `Exports/`. `Archives/DSim_Thesis_Essential_Evidence.zip` — компактний пакет звітів, таблиць, рисунків, конфігурацій та вибраних маніфестів. Обидва ZIP мають окремі `.sha256` файли.

## Повторне створення похідних матеріалів

У корені проєкту запустити:

```powershell
uv run --no-project python ThesisDelivery/tools/build_inventory.py
uv run --no-project --with matplotlib python ThesisDelivery/tools/build_thesis_tables.py
```

Скрипт інвентаризації читає джерела й пише тільки в `ThesisDelivery/`. Табличний ZIP створює `ThesisDelivery/tools/build_table_archive.py` і **відмовляється перезаписати наявний архів**; перед регенерацією в іншій копії проєкту вивчити його код і перенести попередній архів в окреме місце. Для незалежної перевірки:

```powershell
Get-FileHash ThesisDelivery/Archives/DSim_Thesis_ALL_CSV_AND_TABLES.zip -Algorithm SHA256
Get-FileHash ThesisDelivery/Archives/DSim_Thesis_Essential_Evidence.zip -Algorithm SHA256
uv run --no-project python -c "import zipfile; p='ThesisDelivery/Archives/DSim_Thesis_ALL_CSV_AND_TABLES.zip'; z=zipfile.ZipFile(p); print(z.testzip())"
```

`None` від `testzip()` означає, що CRC не знайшов помилки. Повна перевірка SHA всіх entries виконується архівним скриптом і зберігається у `table_archive_verification.json`. Не запускати старі експериментальні runner-и для простого відновлення таблиць.

## Межі повторюваності

Fixed 60 Hz paced є основним валідованим clock для Medium. Позначка EpisodeSeed не гарантує фізично різної траєкторії, якщо політика не споживає RNG. PPO frozen checkpoint придатний до inference; повний UE/Python process resume для нього не підтверджено. Episode-boundary Shared-Q checkpoint не означає точну рівність переходів між методами. Medium uncapped має задокументовані розходження траєкторій; не об'єднувати їх із paced якістю. Існуючі `Exports/` є історичними архівами; їх не змінено.
