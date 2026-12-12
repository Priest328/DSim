# Вимірювання покриття тестами

12.12.2026, `coverage.py --branch`, команда:

```powershell
uv run --with-requirements Python/DSimBridge/requirements.txt --with coverage python -m coverage run --branch --source=Python/DSimBridge -m unittest discover -s Python/DSimBridge -p 'test_*.py' -q
uv run --with-requirements Python/DSimBridge/requirements.txt --with coverage python -m coverage json -o Saved/validation_coverage.json
```

Область вимірювання: **усі** `.py` у `Python/DSimBridge`, включно з CLI, аналізаторами та тестовими файлами. 734/1974 виконаних statements = 37.18%; 183/624 branches = 29.33%; комбіновано 35.30%. Основні продукційні модулі: `gym_env.py` 205/260 statements і 66/106 branches; `protocol.py` 75/83 і 35/44; `performance_report.py` 41/66 і 11/20; `valid_ppo.py` 57/70 і 16/26. Неохоплені ділянки деталізовано у `Saved/validation_coverage.json`. Багато runner/benchmark scripts мають 0%, бо unit suite не запускає зовнішній UE процес.

Методична межа 80% **не досягнута**. Не слід виключати основні модулі зі знаменника для штучного підвищення відсотка. UE/MSVC C++ coverage не виміряно: поточна збірка не інструментована для line/branch coverage; автоматизаційні PASS не є відсотком покриття. Потрібна окрема узгоджена UE 5.8/MSVC instrumentation build і збір профілів для визначених C++ модулів, після чого звіт можна доповнити.

## Повторне вимірювання 12.12.2026

Після трьох додаткових негативних тестів `test_performance_report.py`: 16/16 PASS. Повний каталог: 757/1990 statements (38.04%), 187/624 branches (29.97%). Продукційні модулі, виключено **лише** `test_*.py`: 463/1681 statements (27.54%), 154/582 branches (26.46%). Сирий звіт `Saved/validation_coverage_new.json`; команда та область вимірювання залишаються як вище.

| Продукційний модуль | Statements | Branches |
| --- | ---: | ---: |
| `gym_env.py` | 78.8% | 61.3% |
| `performance_report.py` | 72.7% | 80.0% |
| `protocol.py` | 90.4% | 79.5% |
| `server.py` | 75.9% | 68.8% |
| `valid_ppo.py` | 81.4% | 61.5% |
| CLI runners і benchmark/analysis scripts | переважно 0% | переважно 0% |

Вказані 27.54% — окрема аналітична область, а не заміна повного показника. C++ coverage досі невиміряне; нуль або довільний відсоток йому не приписується.
