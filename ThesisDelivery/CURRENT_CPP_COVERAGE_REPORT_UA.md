# Інструментоване покриття C++ модуля DSim

**Вимірювання:** 23.12.2026, Git `9c68f329069a961831c0ffb4950a9ae5e7da0141`, UE 5.8 Development Editor, `Microsoft.CodeCoverage.Console` 18.10.0.0. Це окреме вимірювання C++; Python coverage наведено в [`COVERAGE_TARGETED_IMPROVEMENT_REPORT_UA.md`](COVERAGE_TARGETED_IMPROVEMENT_REPORT_UA.md).

## Результат

| Область інструментованого DLL | Покриті / вимірювані рядки | Частка |
| --- | ---: | ---: |
| `UnrealEditor-DSim.dll`, усі вихідні файли у звіті | 711 / 2115 | **33,62%** |
| Продукційні файли `Source/DSim`, без `Tests/` | 661 / 2065 | **32,01%** |
| Файли `Tests/`, лише для пояснення різниці | 50 / 50 | 100,00% |

Вимірювач включив 74 вихідні файли: 66 продукційних і 8 тестових. У дереві `Source/DSim` є 90 `.cpp/.h`, з них 82 продукційні. Відсутні у Cobertura файли **не можна автоматично вважати ані покритими, ані нульовими**: збірка, inline/оптимізація та наявність виконуваних інструкцій впливають на список вимірюваних рядків. Отже, 32,01% стосується **продукційних рядків, які інструментував цей DLL-звіт**, а не всього C++/Blueprint проєкту.

Файл Cobertura містить `branch-rate="1"`, проте **жодного** запису `branch="true"`. Це означає відсутність придатного знаменника для branch coverage; значення `1` **не є доказом 100% покриття гілок**. Для Blueprint цей профіль не збирає покриття. Вимога 80% за цим результатом **не виконана** для виміряних C++ рядків; для всього DSim її виконання не підтверджено.

## Як виконано

Для `Binaries/Win64/UnrealEditor-DSim.dll` використано окремий [фільтр інструментування](cpp_coverage_dsim_only.config), який включає лише цей модуль і вихідні файли `Source/DSim`. Команда запускала реальний UE Automation процес:

```powershell
$c='C:\Program Files (x86)\Microsoft Visual Studio\18\BuildTools\Common7\IDE\Extensions\Microsoft\CodeCoverage.Console\Microsoft.CodeCoverage.Console.exe'
$ue='E:\UE\UE_5.8\Engine\Binaries\Win64\UnrealEditor-Cmd.exe'
& $c collect -s 'ThesisDelivery\cpp_coverage_dsim_only.config' -f cobertura `
  -o 'ThesisDelivery\cpp_automation_dsim_only.cobertura.xml' -- `
  $ue 'E:\projects\ds\DSim_ue58_integrated\DSim.uproject' `
  -unattended -nop4 -nullrhi '-ExecCmds=Automation RunTests DSim' `
  '-TestExit=Automation Test Queue Empty' '-log=DSim_CPP_Coverage_DSimOnly.log'
```

Команда завершилася з кодом 0; UE log `Saved/Logs/DSim_CPP_Coverage_DSimOnly.log` містить **38 успішних тестів**, нуль `Test Completed` із Failure, та `Automation Test Queue Empty 38 tests performed`. Самі 38 тестів — доказ успіху прогону, **не відсоток покриття**. Звіт профілювача — [`cpp_automation_dsim_only.cobertura.xml`](cpp_automation_dsim_only.cobertura.xml); похідна [таблиця за файлами](CPP_COVERAGE_BY_FILE.csv) створена відтворюваним [`analyze_cpp_coverage.py`](tools/analyze_cpp_coverage.py). Скрипт об'єднує рядки класів у межах одного файла за номером рядка, щоб не рахувати той самий рядок двічі; його підсумок 711/2115 дорівнює заголовку Cobertura.

Перший нефільтрований збір теж виконав 38 тестів, але профілювач завершився `System.OutOfMemoryException` і не створив придатного звіту. Його [`cpp_coverage_command.log`](cpp_coverage_command.log) збережено як невдалу діагностику. Другий збір звужено **до модуля DSim**, а не до файлів, що вже відомі як покриті.

## Походження та перевірка

- DLL SHA-256: `FE57CCCE61A967831810727615E20060881A5AAA0931332BC506A58E2399AFF9`.
- PDB SHA-256: `669822701CE3EECA4F30806AEA80D3185E1AB284C70366AEB61A7CEDB549610F`.
- Cobertura SHA-256: `98B090B215082EEAA00FC702C970CC4510BA10B1B59A2B8C31ECECC24A6DB45D`.
- UE log SHA-256: `66E07442C91FCD64E34A469774216137D789D3DD9B8EF3698326B1197E1F50F9`.
- Фільтр SHA-256: `5D7AA4939A1D16C874A3106B7D2E67D36CACF22B17AD8EDEA98C62214B5E2F4C`.

Практичний висновок для магістерської роботи: тепер є фактичний інструментований показник **32,01% рядків для виміряної продукційної частини C++ DSim**. Водночас методичний поріг 80% не слід позначати виконаним; C++ branch і Blueprint coverage залишаються невиміряними.
