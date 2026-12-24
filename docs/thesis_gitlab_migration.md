# Перенесення фінального DSim до університетського GitLab

Ця інструкція **не** створює проєкт і не виконує push до `git.ztu.edu.ua`. Спершу власник має створити порожній репозиторій у дозволеній групі університету й отримати його точну URL та доступ на запис.

## Що переноситься

Git-історія, опубліковані гілки й тег `thesis-2026-final` охоплюють відстежувані C++, Python, UE map/Blueprint, конфігурації, документацію й протоколи. У поточному репозиторії немає submodules і Git LFS pointers (`git submodule status`, `git lfs ls-files` порожні). Великі `Saved/Experiments/`, `ThesisDelivery/Archives/` і `Exports/` **не входять до Git**. Їх потрібно передати окремо, з `.sha256` файлами, якщо університет вимагає первинні дані. Зовнішні UE assets перелічено у `docs/assets/README.md`.

## Варіант через інтерфейс GitLab

Якщо адміністратор `git.ztu.edu.ua` увімкнув GitHub importer, оберіть **New project → Import project → GitHub**, авторизуйте доступ до `Priest328/DSim`, імпортуйте у потрібну університетську групу. Далі перевірте гілки, теги та SHA. [Офіційна інструкція GitLab з імпорту GitHub](https://docs.gitlab.com/user/project/import/github/). Цей варіант залежить від налаштувань конкретного університетського сервера; доступність не перевірена без університетського облікового запису.

## Надійний Git-only варіант для порожнього цільового репозиторію

Підставте точну URL щойно створеного **порожнього** проєкту замість `<UNIVERSITY_GITLAB_URL>`:

```powershell
git clone --bare https://github.com/Priest328/DSim.git DSim-thesis-transfer.git
Set-Location DSim-thesis-transfer.git
git remote add university <UNIVERSITY_GITLAB_URL>
git show-ref --heads
git show-ref --tags
git push university 'refs/heads/*:refs/heads/*'
git push university 'refs/tags/*:refs/tags/*'
git ls-remote --heads university
git ls-remote --tags university
```

Порівняйте SHA `main`, `experiment/reliability-validation` і `refs/tags/thesis-2026-final^{}` з GitHub та локальним фінальним SHA. `git push` без `--force` не переписує розбіжну історію. Якщо цільова гілка вже існує й відхиляє push, припиніть перенесення та з'ясуйте розбіжність, а не застосовуйте force. За потреби гілки можна передавати по одній.

Якщо в майбутньому з'являться LFS pointers, після перенесення Git refs окремо перевірте їхню доступність та виконайте `git lfs fetch --all origin` і `git lfs push --all university` з робочого клону, який має обидва remotes. [GitLab LFS troubleshooting](https://docs.gitlab.com/topics/git/lfs/troubleshooting/) описує ручне `git lfs push --all`. У поточному фінальному DSim LFS-об'єктів немає, тож цю дію не потрібно імітувати.

GitHub Releases, їхні вкладення, Issues, Pull Requests, дозволи користувачів і налаштування CI не є Git refs; Git-only варіант їх не переносить. За потреби перевірте ці об'єкти окремо в GitLab importer. Після Git-перенесення склонуйте університетську версію в нову директорію й звірте README, map/Blueprint files та фінальний тег. Не запускайте експерименти лише для перевірки перенесення.
