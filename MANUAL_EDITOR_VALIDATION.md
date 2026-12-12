# Ручні перевірки в Unreal Editor

Станом на 12.12.2026 перевірки колізії `BP_Cover`, фактичного `ECC_Visibility` trace і NavMesh path автоматизовано у game runtime тесті `DSim.Map.RuntimeCoverGeometry`. Відкривати або зберігати карту вручну для цих перевірок не потрібно. Доказ: `Saved/Logs/ThesisRuntimeCoverGeometry2.log` із записами `[RuntimeCoverTrace]` та `[RuntimeCoverPath]`.

Якщо потрібні скриншоти для магістерської, відкрийте `E:\projects\ds\DSim_ue58_integrated\DSim.uproject` в UE 5.8, зробіть скриншоти `L_TestMap` і Details укриття, але не зберігайте карту: її Git-версія й поточний локальний варіант мають різні SHA-256. Скріншоти не замінюють runtime-тест.
