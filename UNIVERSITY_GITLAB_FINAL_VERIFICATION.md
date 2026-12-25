# Перевірка університетського GitLab для магістерської роботи

**Дата:** 25.12.2026

**Університетський репозиторій:** https://git.ztu.edu.ua/ipz/2025-2026/ipzm-25-2/martynyuk-maksym/DSim

**GitHub:** https://github.com/Priest328/DSim
**Локальна демонстраційна гілка:** `demo/editor-thesis-2026`

## Стан синхронізації

GitLab додано як окремий remote `university`; `origin` збережено. Після авторизації `git ls-remote --heads --tags university` підтвердив наявні гілки й тег. Раніше відсутню `demo/editor-thesis-2026` надіслано звичайним `git push university demo/editor-thesis-2026` без force; повторний `ls-remote` показав `4036339c3787d61af83a23c7a0bd0b0142f73ae7`. Цей самий SHA підтверджено для GitHub. `main` і `experiment/reliability-validation` на обох серверах — `57dfd5876f2b70bedadd1bc12e7a841b723e6079`.

Наявний анотований тег `thesis-2026-final` вказує на `57dfd5876f2b70bedadd1bc12e7a841b723e6079` на обох серверах і не переміщувався. Це рекомендований тег для перевірки замороженої експериментальної редакції. Для демонстрації в Unreal Editor рекомендовано `demo/editor-thesis-2026`. Також у GitLab доступні `ml-drone-automation`, `reengineering-2d-rl` і `release/ue58-final-stable`; їхні SHA збігаються з GitHub.

## Локальна належність ревізій до гілок

Коміти перевірено через `git fetch university`, `git ls-remote university` та `git merge-base --is-ancestor <SHA> university/<branch>`. Прямі посилання відкриваються користувачам із доступом до приватного GitLab.

| Коміт | Локальна гілка, що містить коміт | GitLab |
|---|---|---|
| [`2f58cb4f2415c5aac02fb2a55d4bf91075453b1a`](https://git.ztu.edu.ua/ipz/2025-2026/ipzm-25-2/martynyuk-maksym/DSim/-/commit/2f58cb4f2415c5aac02fb2a55d4bf91075453b1a) | `experiment/reliability-validation`, `demo/editor-thesis-2026` | Підтверджено |
| [`777ceb1ac2a9cb0405f9e8b96735d96250a395fc`](https://git.ztu.edu.ua/ipz/2025-2026/ipzm-25-2/martynyuk-maksym/DSim/-/commit/777ceb1ac2a9cb0405f9e8b96735d96250a395fc) | обидві | Підтверджено |
| [`bb22008f09bc2d7c3313ef4f56c2a8fda37d28f3`](https://git.ztu.edu.ua/ipz/2025-2026/ipzm-25-2/martynyuk-maksym/DSim/-/commit/bb22008f09bc2d7c3313ef4f56c2a8fda37d28f3) | обидві | Підтверджено |
| [`99eb6de4c481a6b7895d580d0de6a4d2d3dd3aae`](https://git.ztu.edu.ua/ipz/2025-2026/ipzm-25-2/martynyuk-maksym/DSim/-/commit/99eb6de4c481a6b7895d580d0de6a4d2d3dd3aae) | обидві | Підтверджено |
| [`57dfd5876f2b70bedadd1bc12e7a841b723e6079`](https://git.ztu.edu.ua/ipz/2025-2026/ipzm-25-2/martynyuk-maksym/DSim/-/commit/57dfd5876f2b70bedadd1bc12e7a841b723e6079) | обидві, `main`, ціль тегу | Підтверджено |
| [`a2954276b4af04415fa163145e790e64b35d7b19`](https://git.ztu.edu.ua/ipz/2025-2026/ipzm-25-2/martynyuk-maksym/DSim/-/commit/a2954276b4af04415fa163145e790e64b35d7b19) | `demo/editor-thesis-2026` | Підтверджено |
| [`f42c92e85c9e2cb72655e9ee91fa65c944a0bfc3`](https://git.ztu.edu.ua/ipz/2025-2026/ipzm-25-2/martynyuk-maksym/DSim/-/commit/f42c92e85c9e2cb72655e9ee91fa65c944a0bfc3) | `demo/editor-thesis-2026` | Підтверджено |
| [`eac431f59b353624496777c662349b6b9dabf4b7`](https://git.ztu.edu.ua/ipz/2025-2026/ipzm-25-2/martynyuk-maksym/DSim/-/commit/eac431f59b353624496777c662349b6b9dabf4b7) | `demo/editor-thesis-2026` | Підтверджено |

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

## Підсумок

Зіставлено SHA віддалених `main`, `experiment/reliability-validation`, `demo/editor-thesis-2026` і тегу на GitHub та GitLab. Кожен запитаний історичний коміт є предком однієї чи обох опублікованих GitLab-гілок. Git LFS об'єктів у репозиторії немає; передавання LFS не потрібне. Приватність GitLab означає, що перегляд вебпосилань іншим користувачем залежить від його власних прав доступу. Жодної гілки не зливали, історію не переписували, історичні Runs та `Exports/` не змінювали.

**UNIVERSITY_GITLAB_VERIFIED**
