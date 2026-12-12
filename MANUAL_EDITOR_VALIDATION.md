# Перевірки, що залишилися після CLI-автоматизації

1. Відкрийте **лише** `E:\projects\ds\DSim_ue58_integrated\DSim.uproject` в UE 5.8. Збережіть поточні хеші `Content/Maps/L_TestMap.umap` і BuiltData до будь-якого Save; не зберігайте карту після огляду.
2. У `L_TestMap` виберіть `BP_Cover` на кожній активній арені. Збережіть скриншоти Details для Static Mesh, Collision Enabled, `Visibility`, `Pawn`, `WorldStatic` та положення. Підтверджений CLI-експорт: 184 компоненти Mesh, `/Game/EuropeanHornbeam/Geometry/SimpleWind/SM_EuropeanHornbeam_Field_03`, QueryAndPhysics, Visibility Block.
3. У PIE/Game runtime виконайте `LineTraceSingleByChannel(ECC_Visibility)` між зафіксованими точками по різні боки обраного укриття, з ботом і дроном у контрольованих позиціях. Запишіть start/end, hit actor, hit component, blocking hit, initial penetration та скриншот/лог. Editor commandlet повертав `None`, тому без цього фізичний LoS — SKIP.
4. Увімкніть відображення NavMesh (`P`), перевірте bot start, goal і вибране укриття для кожної активної арени. Запишіть `FindPathToLocationSynchronously` або еквівалентний path result, довжину шляху та скриншот. Не зараховуйте тільки зелений колір NavMesh як доказ маршруту.
5. Запустіть дію `TowardCover` і запишіть початкову/кінцеву позицію бота, target cover, executed action, причину завершення й trace LoS. Збережіть UE-лог та telemetry.

Після цих перевірок повторіть 1×5 і 2×5 на **нових RunId** з `slomo 1`; старі Run_901/902 залиште незмінними. Для 2×5 дочекайтеся п'яти рядків `episode_summary.csv` у кожній арені й наявності `run_summary.json`.
