# Додаткові тести без зміни роботи симулятора

**Дата:** 23.12.2026. **Вихідний Git SHA:** `4014cb9133371f9f8e8df7a9e3650fa850c9e22d`. Змінено лише файли тестів; код симулятора, Python bridge, алгоритми, карти, конфігурації та історичні експерименти залишилися без змін.

## Додані перевірки

- Шість Python `unittest` у [`test_tactical_episode_analysis_contracts.py`](../Python/DSimBridge/test_tactical_episode_analysis_contracts.py): узгодженість episode summary і RunId, відмова від дублікатів і невідповідного числа дій, перевірка source/map/clock/seed і відсутнього trace, підрахунок фізичного cover-захисту з реального формату логів, розділення спостережень за ареною й епізодом, відмова від хибних/порожніх derived tables. Тільки тимчасові синтетичні файли; UE або навчання не запускаються цими тестами.
- Один UE Automation тест `DSim.Learning.SynchronizedQDefensiveContract`: хибні конфігурації, невірні Q-таблиці, нечислові винагороди, відсутня дія, недійсний epsilon, блокування колектора та одна валідна фіксація оновлення. Додано також перевірку відповідності fixed scripted `TowardGoal`/`TowardCover` реальним action ID в наявний `DSim.Policy.ScriptedIsolation`.

## Python: та сама область та команда

Застосовано команду з [`coverage_protocol_v1.json`](coverage_protocol_v1.json) без зміни `--source`, `--branch`, test discovery або залежностей; змінено тільки `COVERAGE_FILE=ThesisDelivery/.coverage_extension`. Повний результат: **123/123 PASS**, [лог](COVERAGE_EXTENSION_PYTHON_TEST_LOG.txt), [JSON](COVERAGE_EXTENSION_PYTHON.json).

| Область | До додаткових тестів | Після додаткових тестів |
| --- | ---: | ---: |
| Продукційні рядки, 91 файл | 2028/8642 = 23,47% | **2201/8642 = 25,47%** |
| Продукційні гілки | 624/3026 = 20,62% | **685/3026 = 22,64%** |
| Увесь `Python/DSimBridge`, рядки | 3472/10114 = 34,33% | 3773/10243 = 36,83% |
| Увесь каталог, гілки | 769/3192 = 24,09% | 831/3194 = 26,02% |

Продукційний знаменник **не змінився**. Новий тестовий файл збільшив знаменник усього каталогу. JSON SHA-256: `9CC8D98919D814216CBECC317FE0E72A173C0485FD625829E4B916C0C4EDE4F0`.

## C++: збірка, Automation та обмеження профілювача

UE 5.8 Development Editor [збірка](COVERAGE_EXTENSION_UE_BUILD.log) — **PASS**. Тестова черга `Automation RunTests DSim` — **39/39 PASS** в обох повторних профілях. Застосовано той самий [фільтр лише DSim DLL](cpp_coverage_dsim_only.config), що у [першому C++ звіті](CURRENT_CPP_COVERAGE_REPORT_UA.md). Сирі профілі: [перший](cpp_automation_extension.cobertura.xml), [повтор](cpp_automation_extension_repeat.cobertura.xml); похідні таблиці за файлами: [перший](CPP_COVERAGE_EXTENSION_BY_FILE.csv), [повтор](CPP_COVERAGE_EXTENSION_REPEAT_BY_FILE.csv).

| Профіль | Продукційні рядки DLL без `Tests/` | Усі рядки DLL |
| --- | ---: | ---: |
| Попередній, 38 Automation tests | 661/2065 = 32,01% | 711/2115 = 33,62% |
| Після тестів, перший прогін 39/39 | 773/2230 = 34,66% | 825/2282 = 36,15% |
| Після тестів, повтор тієї самої DLL 39/39 | 649/2073 = 31,31% | 701/2125 = 32,99% |

**Висновок:** обидва післятестові профілі успішні, але їхні знаменники відрізняються між собою навіть без повторної збірки DLL. Тому за цим динамічним інструментуванням **не можна надійно кількісно приписати C++ приріст доданим тестам**. Окремі нові шляхи shared-Q були виконані, проте агрегатний відсоток нестабільний. [Документація Microsoft](https://learn.microsoft.com/en-us/visualstudio/test/customizing-code-coverage-analysis?view=vs-2022#static-and-dynamic-native-instrumentation) рекомендує статичне інструментування native-коду для стабільності; воно потребує спеціальної збірки з `/PROFILE` та окремого узгодження методики. Cobertura у поточних прогонах не містить branch-записів, отже показник C++ branch coverage **невідомий**. Blueprint не охоплений.

Контрольні SHA-256: DLL `5D6D6F4BEB082D7E075F62C8CE81F31F83E6A65DD59FD3AEF176B09782E7EE89`, PDB `0E21FD4ED4AD4F4412D4F7994B84B8332FCA7F80F5BD62FDE1FC1BB6F18114C7`, перший Cobertura `16857E324E1F6C5B87AC0D1388CD6B06B8A7953B62FECD09212F56BA57A1E743`, повторний Cobertura `8C3407A857E734BE54EA8788E8665C4AEB60550925606F08A029CF8A8D1F5E47`.

## Чесний підсумок

Додаткові тести збільшили виміряне Python coverage на незмінній продукційній області. UE збірка й Automation пройшли без зміни поведінки симулятора. **80% для виміряного Python-коду не досягнуто; C++ 80% не підтверджено**. Кількість успішних тестів не є відсотком покриття. Жодний новий RL Run не створювався.
