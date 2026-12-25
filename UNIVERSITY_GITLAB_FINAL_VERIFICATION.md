# Перевірка університетського GitLab для магістерської роботи

**Дата:** 25.12.2026

**Університетський репозиторій:** https://git.ztu.edu.ua/ipz/2025-2026/ipzm-25-2/martynyuk-maksym/DSim

**GitHub:** https://github.com/Priest328/DSim
**Локальна демонстраційна гілка:** `demo/editor-thesis-2026`

## Стан синхронізації

GitHub має `main` і `experiment/reliability-validation` на `57dfd5876f2b70bedadd1bc12e7a841b723e6079` та `demo/editor-thesis-2026` з результатами незалежного паралельного навчання. GitLab додано як окремий remote `university`; `origin` збережено. **Доступ до GitLab через Git наразі потребує авторизації**: повторний `git ls-remote university` після входу користувача до вебінтерфейсу завершився `could not read Username`; спроба SSH — `Permission denied (publickey,password)`. Вхід до вебінтерфейсу не надав Git credential. Отже, склад віддалених гілок і тегів GitLab, доступність комітів та LFS на ньому **ще не підтверджено**. До цієї перевірки статус `UNIVERSITY_GITLAB_VERIFIED` не застосовується.

Наявний анотований тег `thesis-2026-final` вказує на `57dfd5876f2b70bedadd1bc12e7a841b723e6079` і не переміщувався. Це рекомендований тег для перевірки замороженої експериментальної редакції. Для демонстрації в Unreal Editor рекомендовано `demo/editor-thesis-2026`.

## Локальна належність ревізій до гілок

Прямі посилання наведено для перевірки **після** підтвердження синхронізації GitLab. Локальна наявність та ancestry не доводять віддалену доступність.

| Коміт | Локальна гілка, що містить коміт | GitLab |
|---|---|---|
| [`2f58cb4f2415c5aac02fb2a55d4bf91075453b1a`](https://git.ztu.edu.ua/ipz/2025-2026/ipzm-25-2/martynyuk-maksym/DSim/-/commit/2f58cb4f2415c5aac02fb2a55d4bf91075453b1a) | `experiment/reliability-validation`, `demo/editor-thesis-2026` | Не підтверджено |
| [`777ceb1ac2a9cb0405f9e8b96735d96250a395fc`](https://git.ztu.edu.ua/ipz/2025-2026/ipzm-25-2/martynyuk-maksym/DSim/-/commit/777ceb1ac2a9cb0405f9e8b96735d96250a395fc) | обидві | Не підтверджено |
| [`bb22008f09bc2d7c3313ef4f56c2a8fda37d28f3`](https://git.ztu.edu.ua/ipz/2025-2026/ipzm-25-2/martynyuk-maksym/DSim/-/commit/bb22008f09bc2d7c3313ef4f56c2a8fda37d28f3) | обидві | Не підтверджено |
| [`99eb6de4c481a6b7895d580d0de6a4d2d3dd3aae`](https://git.ztu.edu.ua/ipz/2025-2026/ipzm-25-2/martynyuk-maksym/DSim/-/commit/99eb6de4c481a6b7895d580d0de6a4d2d3dd3aae) | обидві | Не підтверджено |
| [`57dfd5876f2b70bedadd1bc12e7a841b723e6079`](https://git.ztu.edu.ua/ipz/2025-2026/ipzm-25-2/martynyuk-maksym/DSim/-/commit/57dfd5876f2b70bedadd1bc12e7a841b723e6079) | обидві, `main`, ціль тегу | Не підтверджено |
| [`a2954276b4af04415fa163145e790e64b35d7b19`](https://git.ztu.edu.ua/ipz/2025-2026/ipzm-25-2/martynyuk-maksym/DSim/-/commit/a2954276b4af04415fa163145e790e64b35d7b19) | `demo/editor-thesis-2026` | Не підтверджено |
| [`f42c92e85c9e2cb72655e9ee91fa65c944a0bfc3`](https://git.ztu.edu.ua/ipz/2025-2026/ipzm-25-2/martynyuk-maksym/DSim/-/commit/f42c92e85c9e2cb72655e9ee91fa65c944a0bfc3) | `demo/editor-thesis-2026` | Не підтверджено |
| [`eac431f59b353624496777c662349b6b9dabf4b7`](https://git.ztu.edu.ua/ipz/2025-2026/ipzm-25-2/martynyuk-maksym/DSim/-/commit/eac431f59b353624496777c662349b6b9dabf4b7) | `demo/editor-thesis-2026` | Не підтверджено |

## Ресурси й відтворення

У Git відстежуються 180 файлів `.uasset` і 2 `.umap`; Git LFS показує **0** відстежуваних об'єктів. Submodules немає. `README.md` містить вимоги Unreal Engine 5.8, складання, Python-залежності, запуск тестів і посилання на протоколи. Додаткові візуальні пакети, на які посилається проєкт, описано в `docs/assets/README.md` та не всі включено до Git. `Saved/Experiments/` і `Exports/` залишаються поза репозиторієм; їх слід передавати окремо за архівами та контрольними сумами.

Для клонування після отримання доступу:

```powershell
git clone https://git.ztu.edu.ua/ipz/2025-2026/ipzm-25-2/martynyuk-maksym/DSim.git
cd DSim
git switch demo/editor-thesis-2026
git lfs pull
uv run --with-requirements Python/DSimBridge/requirements.txt python -m unittest discover -s Python/DSimBridge -p 'test_*.py' -v
```

Для замороженої редакції замість `git switch` використати `git checkout thesis-2026-final`. Для запуску в UE потрібна встановлена **Unreal Engine 5.8** та ресурси, зазначені в `README.md` і `docs/assets/README.md`.

## Завершальна перевірка після авторизації

1. `git ls-remote --heads --tags university` — порівняти SHA гілок і тегу з локальними та GitHub.
2. Якщо `demo/editor-thesis-2026` відсутня, виконати звичайний `git push university demo/editor-thesis-2026` без force.
3. Переконатися, що `experiment/reliability-validation`, `main` і `thesis-2026-final` доступні; надсилати лише відсутні refs без переписування історії.
4. Повторити `git ls-remote` та перевірити прямі посилання на кожен коміт. До цього моменту не позначати GitLab як перевірений.
