# Цільове розширення Python-тестів і повторне вимірювання покриття

**Дата:** 23.12.2026. **Область:** увесь `Python/DSimBridge`, включно з тестовими файлами; окремо наведено продукційні модулі без `test_*.py`. Базовий зріз, команда, Python 3.12.16, `coverage.py` 7.18.0 і правила підрахунку зафіксовані в [`coverage_protocol_v1.json`](coverage_protocol_v1.json). Код симулятора, алгоритми й експериментальні дані не змінювалися.

## Відтворювана команда

З кореня проєкту `E:\projects\ds\DSim_ue58_integrated`:

```powershell
$env:COVERAGE_FILE='ThesisDelivery/.coverage_after'
uv run --no-project --python 3.12 --with-requirements Python/DSimBridge/requirements.txt --with coverage python -m coverage run --branch --source=Python/DSimBridge -m unittest discover -s Python/DSimBridge -p 'test_*.py' -q
uv run --no-project --python 3.12 --with-requirements Python/DSimBridge/requirements.txt --with coverage python -m coverage json -o ThesisDelivery/COVERAGE_AFTER.json
```

Порівняння з базою використовує ті самі `--branch`, `--source`, маску тестів і залежності. Змінилася лише назва файлу результатів coverage. Оригінальні сирі дані: [`COVERAGE_CURRENT.json`](COVERAGE_CURRENT.json), [`COVERAGE_AFTER.json`](COVERAGE_AFTER.json); журнал повторного запуску: [`COVERAGE_AFTER_TEST_LOG.txt`](COVERAGE_AFTER_TEST_LOG.txt).

## Фактичні результати

| Область | До: рядки | Після: рядки | До: гілки | Після: гілки | Комбінований coverage.py |
| --- | ---: | ---: | ---: | ---: | ---: |
| Увесь `Python/DSimBridge` | 3017/9873 = 30,56% | 3472/10114 = 34,33% | 669/3182 = 21,02% | 769/3192 = 24,09% | 28,23% → 31,87% |
| Продукційні `.py` без `test_*.py` | 1835/8642 = 21,23% | 2028/8642 = 23,47% | 539/3026 = 17,81% | 624/3026 = 20,62% | 20,35% → 22,73% |

У продукційній області знаменники **не змінилися**: 8642 виконувані рядки та 3026 гілок у 91 файлі. Показник «увесь каталог» має більший знаменник через новий тестовий файл і переведення трьох наявних перевірок у `unittest`. Базовий запуск: **102/102 PASS**; повторний: **117/117 PASS**. Кількість тестів не є відсотком покриття.

## Що перевірено

Новий [`test_coverage_targeted_contracts.py`](../Python/DSimBridge/test_coverage_targeted_contracts.py) додає 12 поведінкових тестів: валідацію хешів і змінених конфігурацій, відмову при брудному source/cutoff, побудову команд з природними епізодами та paced clock, атомарний запис стану, відмову від перезапису RunId, відновлення черги без повтору завершених RunId, цілісність Q/PPO checkpoint та frozen evaluation, відхилення невіднесеної terminal reward і точну фіналізацію відкладеної Gym-винагороди. Тести використовують тимчасові синтетичні артефакти й mock процесів; вони **не замінюють** фізичні UE runtime-контракти.

У [`test_thesis_overnight_controller.py`](../Python/DSimBridge/test_thesis_overnight_controller.py) три наявні перевірки були вільними pytest-функціями, тому фіксована команда `unittest discover` їх не виконувала. Їх перетворено на методи `unittest.TestCase` без зміни суті перевірок. Це пояснює додаткові три тести у підсумку.

Найпомітніший приріст у продукційному `thesis_overnight_controller.py`: 41/356 → 182/356 рядків та 1/140 → 60/140 гілок. Для `shared_q_contract.py`: 67/124 → 97/124 рядків та 30/78 → 53/78 гілок. Для `gym_env.py`: 213/268 → 214/268 рядків; перевірено відкладену terminal reward. Інші широкі CLI/експериментальні модулі лишаються мало покритими, тому глобальний показник низький.

## Цілісність і висновок

SHA-256 сирого JSON після запуску: `F69DDF10EE31E525435D7A2A9549232090B23DA6E84D73450FCA22424D857599`. Контрольний журнал закінчується `Ran 117 tests ... OK`; повідомлення про відхилені вхідні дані у ньому очікувані для негативних тестів.

**Поріг 80% для виміряного Python-коду не досягнуто.** Для Unreal C++/Blueprint інструментоване покриття не вимірювалося; вимога для цієї частини **не підтверджена**. UE Automation test count не є показником C++ coverage. Цей звіт доводить приріст на незмінній Python-області, а не покриття всього DSim чи нову якість завершених RL-експериментів.
