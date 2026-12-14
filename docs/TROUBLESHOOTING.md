# Устранение неполадок

[Русский — оригинал](TROUBLESHOOTING.md) | [English](TROUBLESHOOTING.en.md)

Начните с диагностики:

~~~powershell
tinvest-devkit doctor
python -m tinvest_devkit doctor
~~~

## Установка и конфигурация

| Симптом | Действие |
|---|---|
| t-tech-investments не устанавливается | Проверьте сеть, TLS, Python 3.11+, pip и доступность закреплённого архива Invest-SDK. SHA-256 находится в requirements.txt и pyproject.toml; поддерживается 1.49.3. |
| TINVEST_TOKEN is required | Создайте локальный .env из .env.example, внесите действующий read-only токен. Не записывайте токен в пример. |
| TINVEST_ACCOUNT_ID is required | Укажите брокерский ID в .env или явно в аргументе метода. |
| Несколько счетов | Выберите конкретный ID; первый счёт не считается автоматически нужным. |
| No module named tinvest_devkit | Установите пакет в фактически используемое виртуальное окружение. |
| Console script не найден | Проверьте .venv/Scripts/tinvest-devkit.exe на Windows; переустановите пакет в текущем venv. |

~~~powershell
python -m pip install -r requirements.txt
python -m pip install -e .
$PY = Join-Path $PWD ".venv/Scripts/python.exe"
& $PY -m pip install -e .
& $PY -m tinvest_devkit --help
~~~

~~~text
TINVEST_TOKEN=
TINVEST_ACCOUNT_ID=
~~~

Пример получения ID (вывод держите локально):

~~~python
from tinvest_devkit.client import TInvestReadClient
from tinvest_devkit.config import load_settings

client = TInvestReadClient(load_settings())
for account in client.get_accounts():
    print(account.account_id, account.name)
~~~

## Соединение и doctor

Broker API connection failed: возможны сеть, DNS/TLS, недоступность сервиса, неверный или отозванный токен, временная ошибка gRPC. Исправляйте первый подтверждённый FAIL; не повторяйте одинаковую команду без новых сведений.

UNAVAILABLE: клиент повторяет до трёх попыток, задержки 0,5 и 1,0 с. Если все неуспешны, проверьте сеть и состояние API. UNAUTHENTICATED не повторяется: проверьте токен, отзыв, пробелы, правильный .env и приоритет переменных окружения. Не отключайте TLS.

NOT READY означает блокирующую ошибку: токен, SDK, соединение, недоступный или невыбранный счёт, позиции, портфель или рынок. READY WITH WARNINGS означает отсутствие FAIL, но предупреждение требует внимания. READY означает успешную текущую проверку, не гарантию будущих запросов.

## Предупреждения FIGI

SDK 1.49.3 может выдавать DeprecationWarning: GetCandlesRequest.figi is deprecated. Наличие устаревшего поля в классе SDK не означает, что devkit передаёт этот параметр. Используйте instrument_id и определите источник предупреждения, прежде чем подавлять его. Исторический снимок 61 passed, 16 warnings относится к 0.1.0; исходный CI 14.12.2026 — 79 passed, 16 warnings. Предупреждение не равно упавшему тесту.

## Новый проект и bootstrap

| Симптом | Действие |
|---|---|
| Project already exists | new не перезаписывает существующий каталог; выберите другой destination/имя. Удалять только подтверждённо временные проекты. |
| Project name is rejected | Допустимы ASCII-буквы, цифры, дефис, подчёркивание; начало — буква или цифра. Для корректного импорта выбирайте имя, начинающееся с буквы, не ключевое слово Python. |
| Имя пакета отличается | Demo-Invest преобразуется в demo_invest: нижний регистр и замена дефиса на подчёркивание. |
| Нужны только файлы | Используйте --no-bootstrap. |
| Не нужен Git | Используйте --no-git. |
| Сбой venv | Проверьте python --version, права и свободное место. |
| Сбой pip | Проверьте сеть, официальный закреплённый архив, pip и Python; bootstrap не скрывает код ошибки. |
| Git не найден | git --version либо --no-git. |
| Тесты нового проекта падают | Запустите pytest и compileall в его .venv. |
| Devkit недоступен из PyPI | Bootstrap устанавливает локальный editable devkit из checkout; не записывайте абсолютный путь в исходники нового проекта. |

Недопустимые примеры имён: -project, _project, bad name, project/path, project!. Ограничение генератора не гарантирует, что любое принятое имя будет допустимым Python-идентификатором.

~~~powershell
tinvest-devkit new MyProject --no-bootstrap
tinvest-devkit new MyProject --no-git
python --version
git --version
$PY = Join-Path $PWD ".venv/Scripts/python.exe"
& $PY -m pytest
& $PY -m compileall -q src tests
~~~

## Git и секреты

Если .env опубликован, немедленно отзовите токен, создайте новый, исключите .env из tracked files, проверьте .gitignore и историю, не используйте старый токен. См. [безопасность](SECURITY.md).

При случайном вложенном репозитории сначала проверьте изменения и историю. Удалять только при отсутствии нужной работы. git diff --stat не показывает untracked; используйте git status --short, после staging — git diff --cached --stat.

~~~powershell
git -C "./tinvest-devkit" status
git -C "./tinvest-devkit" log -3 --oneline
git status --short
git diff --cached --stat
git check-attr -a -- README.md
git ls-files --eol
~~~

Предупреждение LF/CRLF: .gitattributes задаёт LF для Python/Markdown/TOML/INI и CRLF для PowerShell/CMD/BAT.

## PowerShell

При приглашении >> оболочка ожидает продолжения незакрытой строки, кавычек, скобок, блока или here-string. Для отмены нажмите Ctrl+C. Ошибка else is not recognized возможна при отдельной отправке else после завершённого if: отправляйте конструкцию целиком. Для больших Markdown-файлов с вложенными примерами here-string используйте безопасную запись UTF-8 (при передаче Base64 декодируйте перед записью); проверяйте результат.

## Сообщение о проблеме

Удалите токены, ID и частные финансовые сведения. Укажите точную очищенную ошибку, Python, SDK и commit devkit:

~~~powershell
python --version
python -m pip show t-tech-investments
git rev-parse --short HEAD
git status
~~~

[Содержание](INDEX.md)
