# Вимірювання покриття тестами

12.12.2026, `coverage.py --branch`, команда:

```powershell
uv run --with-requirements Python/DSimBridge/requirements.txt --with coverage python -m coverage run --branch --source=Python/DSimBridge -m unittest discover -s Python/DSimBridge -p 'test_*.py' -q
uv run --with-requirements Python/DSimBridge/requirements.txt --with coverage python -m coverage json -o Saved/validation_coverage.json
```

Область вимірювання: **усі** `.py` у `Python/DSimBridge`, включно з CLI, аналізаторами та тестовими файлами. 734/1974 виконаних statements = 37.18%; 183/624 branches = 29.33%; комбіновано 35.30%. Основні продукційні модулі: `gym_env.py` 205/260 statements і 66/106 branches; `protocol.py` 75/83 і 35/44; `performance_report.py` 41/66 і 11/20; `valid_ppo.py` 57/70 і 16/26. Неохоплені ділянки деталізовано у `Saved/validation_coverage.json`. Багато runner/benchmark scripts мають 0%, бо unit suite не запускає зовнішній UE процес.

Методична межа 80% **не досягнута**. Не слід виключати основні модулі зі знаменника для штучного підвищення відсотка. UE/MSVC C++ coverage не виміряно: поточна збірка не інструментована для line/branch coverage; автоматизаційні PASS не є відсотком покриття. Потрібна окрема узгоджена UE 5.8/MSVC instrumentation build і збір профілів для визначених C++ модулів, після чого звіт можна доповнити.
