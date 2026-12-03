# Цифровий двійник роботизованого художнього манекена

Створення проєкту за вимогами предмету:
«Архітектура імерсивних систем та платформ цифрових двійників»

## Мета проєкту

Спроєктувати архітектуру платформи цифрового двійника роботизованого художнього манекена. Платформа має підтримувати отримання телеметрії, синхронізацію фактичної пози, дистанційне керування, збереження історії та іменованих поз, 3D-візуалізацію й журналювання команд і подій.

Навчальна модель охоплює шість керованих осей і 11 сигналів.
Локальні обмеження руху та аварійне зупинення виконує контролер незалежно від доступності сервера й мережі.

## Архітектурний підхід і засоби

- **ISO 23247** — еталонна модель для розподілу відповідальності між збиранням даних, керуванням, службами двійника та користувацьким застосунком.
- **Мова моделі: SysML 1.6.**
- **Середовище моделювання: Eclipse Papyrus.**
- **Mermaid** — контекстне, компонентне подання, розгортання та потік даних.
- **Python 3.9+** — розрахункова модель затримок.

Архітектурними рішеннями обрано MQTT для обміну з контролером, PostgreSQL для збереження даних і локальне розгортання серверної частини на навчальному ПК.

## Матеріали роботи

| Файл або каталог | Зміст |
|---|---|
| [docs/requirements.md](docs/requirements.md) | Опис об’єкта, зацікавлені сторони, реєстр сигналів, розрахунок обсягу даних, 8 FR і 6 NFR, архітектурні подання |
| [docs/sources.md](docs/sources.md) | Наукові джерела, порівняння підходів та обґрунтування вибору |
| [docs/iso23247-mapping.md](docs/iso23247-mapping.md) | Категорії OME, відповідність сутностям ISO 23247 і розрахунок покриття |
| [docs/diagrams/](docs/diagrams/) | Чотири діаграми у форматах Mermaid і SVG |
| [docs/latency.md](docs/latency.md) | Модель затримок, результати розрахунку та гіпотеза Г-01 |
| [docs/latency.py](docs/latency.py) | Скрипт розрахунку затримок і порівняння конфігурацій |
| [docs/adr/](docs/adr/) | Рішення щодо зберігання, транспорту повідомлень і розміщення обчислень |
| [docs/traceability.md](docs/traceability.md) | Відповідність вимог архітектурним елементам і запланованим перевіркам |
| [model/](model/) | Модель SysML 1.6 у Papyrus: вимоги, структура, поведінка, перевірки та зв’язки Satisfy і Verify |
| [model/export/](model/export/) | Шість діаграм моделі, експортованих у PNG для перегляду без Papyrus |

## Перегляд моделі

Модель створено в Eclipse Papyrus із підтримкою SysML 1.6.
Для її редагування потрібно імпортувати проєкт із каталогу
`model/` у Papyrus та відкрити `MannequinDT.di`.
Файли `.di`, `.uml` і `.notation` необхідно зберігати разом.

Діаграми моделі можна переглянути без Papyrus:

- [Вимоги DCE](model/export/Req_DCE.png)
- [Вимоги DTE](model/export/Req_DTE.png)
- [Вимоги UE](model/export/Req_UE.png)
- [Наскрізні вимоги](model/export/Req_CC.png)
- [Структура платформи](model/export/PlatStrucT.png)
- [Оброблення телеметрії](model/export/TelemetryProc.png)

Архітектурні подання у форматах Mermaid і SVG містяться
в каталозі [docs/diagrams/](docs/diagrams/).

## Поточний стан

Репозиторій містить архітектурний опис і модель системи: 14 вимог, архітектурні блоки, сценарій оброблення телеметрії
та 14 елементів перевірок TestCase.

Кожна вимога пов’язана з архітектурними блоками відношеннями Satisfy та з відповідною перевіркою відношенням Verify.

Покриття трасами: Cт = 14 / 14 × 100 % = 100 %.
Покриття визначеними перевірками: Cв = 14 / 14 × 100 % = 100 %.

Опис перевірок наведено в [docs/traceability.md](docs/traceability.md).

Ці показники стосуються повноти трасовності ЛР 1. Фактичне виконання перевірок і межі висновків наведено в [плані V&V](docs/vv-plan.md) і [підсумку робіт](docs/summary.md).

## Відтворення стенда з нуля

Приклад для Windows 11 і PowerShell. Потрібні Git for Windows із Git Bash та OpenSSL, Python 3.11, Node.js 22 з npm, Docker Desktop із Docker Compose і доступ до GitHub та реєстрів пакетів і контейнерів. Модульні перевірки нижче також виконано на Linux із Python 3.12 та Node.js 24. Адреси та облікові дані Compose призначені для локального навчального стенда. Перед зовнішнім розгортанням потрібне окреме налаштування доступу.

### 1. Клонування і залежності

~~~powershell
git clone https://github.com/Axepent/dt-platform.git
Set-Location dt-platform
git clone --depth 1 --branch 3.9.7 https://github.com/eclipse-ditto/ditto.git platform/ditto

py -3.11 -m venv .venv
. .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt pytest

npm.cmd ci --prefix scene
npm.cmd ci --prefix session
node scene/tools/make-tiles.mjs
~~~

Пакет pytest встановлюється явно, оскільки у поточному requirements.txt його немає. Клон Eclipse Ditto створюється в ігнорованому каталозі platform/ditto. Тег 3.9.7 відповідає DITTO_VERSION у platform/.env. Моделі GLB вже в репозиторії. Генератор створює scene/tiles/site/v1/tileset.json і 341 тайл. Якщо PowerShell блокує активацію, у поточному терміналі виконайте Set-ExecutionPolicy -Scope Process RemoteSigned і повторіть активацію або запускайте Python як .\.venv\Scripts\python.exe.

### 2. Локальні ключі й сертифікати

Виконайте в корені проєкту. Для стандартної інсталяції Git for Windows:

~~~powershell
$gitBash = Join-Path $env:ProgramFiles 'Git\bin\bash.exe'
if (-not (Test-Path platform/certs/ca.crt)) {
    & $gitBash -c 'export PATH="/usr/bin:$PATH"; sh security/pki.sh'
    if ($LASTEXITCODE -ne 0) { throw 'Не вдалося створити PKI.' }
}
New-Item -ItemType Directory -Force security/keys | Out-Null
if (-not (Test-Path security/keys/mannequin-01.key)) {
    python -c "from pathlib import Path; import secrets; Path('security/keys/mannequin-01.key').open('x', encoding='ascii').write(secrets.token_hex(32) + '\n')"
    if ($LASTEXITCODE -ne 0) { throw 'Не вдалося створити ключ HMAC.' }
}
& $gitBash -c 'export PATH="/usr/bin:$PATH"; openssl verify -CAfile platform/certs/ca.crt platform/certs/server.crt platform/certs/mannequin-01.crt platform/certs/verifier.crt platform/certs/ditto.crt'
git check-ignore platform/certs/server.key security/keys/mannequin-01.key
~~~

Якщо Git установлено в іншому місці, виправте шлях до bash.exe або виконайте sh security/pki.sh із Git Bash у корені репозиторію. Сертифікати, ключі та файл лічильника емулятора є локальними. Повторне виконання команд зберігає наявний комплект.

### 3. Платформа, політика і двійник

Запустіть Docker Desktop і дочекайтеся готовності рушія. Для перевірки з чистими томами використайте окремий Compose-проєкт dt-clean. Якщо попередній стенд займає локальні порти, спочатку зупиніть його зі старого каталогу командою docker compose stop. Вона зберігає томи. Команди нижче запускаються з кореня нового клону.

~~~powershell
Push-Location platform
docker compose -p dt-clean config --quiet
if ($LASTEXITCODE -eq 0) {
    docker compose -p dt-clean up -d
    docker compose -p dt-clean ps
}
Pop-Location

curl.exe -fsS http://127.0.0.1:8080/health
~~~

Якщо /health повертає 502 одразу після запуску, повторіть запит після ініціалізації Ditto. Далі **лише на новому стенді** створіть політику й двійник. Введіть пароль локального користувача Ditto на запит curl (стандартне навчальне налаштування — ditto).

~~~powershell
$api = 'http://127.0.0.1:8080/api/2'
$id = 'org.pzks:mannequin-01'
curl.exe -fsS -u ditto -X PUT -H 'Content-Type: application/json' --data-binary '@twin/policy.json' "$api/policies/$id"
if ($LASTEXITCODE -ne 0) { throw 'Політику не створено.' }
curl.exe -fsS -u ditto -X PUT -H 'Content-Type: application/json' --data-binary '@twin/mannequin-01.json' "$api/things/$id"
if ($LASTEXITCODE -ne 0) { throw 'Двійник не створено.' }
python platform/connection.py
~~~

Очікується «Стан з'єднання: open». Зв’язок використовує MQTT із mTLS на порту 8883. Вебпроксі на 8090 обслуговує REST, SSE та [3D-сцену](http://127.0.0.1:8090/scene/?view=near). Вебподання доступне за [адресою /ui/](http://127.0.0.1:8090/ui/), Grafana — [порт 3000](http://127.0.0.1:3000/). Для спільного сеансу 3D-сцени додатково виконайте npm.cmd --prefix session start в окремому терміналі. Сервер сеансу використовує порт 8091.

### 4. Перевірки

У кожному терміналі відкрийте корінь проєкту й активуйте .venv. Модульні тести виконуються без запущеного Docker:

~~~powershell
python -m pytest tests/test_unit.py -q
python -m unittest discover -s security -p "test_verifier.py" -q
~~~

Для повного прогону запустіть python security/verifier.py у другому терміналі, python sync/historian.py — у третьому. Дочекайтеся підключення історика до потоку Ditto. Якщо конфігурацію InfluxDB змінено, перед запуском історика задайте INFLUX_TOKEN у його терміналі. Емулятор і Locust мають бути зупинені: інтеграційні тести самі надсилають повідомлення. У першому терміналі:

~~~powershell
$dittoCredential = Get-Credential -UserName 'ditto' -Message 'Пароль API Ditto'
$influxToken = Read-Host 'Токен InfluxDB' -AsSecureString
$env:DT_TEST_DITTO_USER = $dittoCredential.UserName
$env:DT_TEST_DITTO_PASSWORD = $dittoCredential.GetNetworkCredential().Password
$env:DT_TEST_INFLUX_TOKEN = ([pscredential]::new('influx', $influxToken)).GetNetworkCredential().Password
try {
    python -m pytest -v -rP --junitxml=results/tests-local.xml
} finally {
    Remove-Item Env:DT_TEST_DITTO_USER,Env:DT_TEST_DITTO_PASSWORD,Env:DT_TEST_INFLUX_TOKEN
}
~~~

Для чистого навчального InfluxDB токен визначено параметром DOCKER_INFLUXDB_INIT_ADMIN_TOKEN у platform/docker-compose.yml. Очікується 14 модульних і 2 інтеграційні тести. Локальний XML не перезаписує [зафіксований звіт](results/tests.xml).

Для ручної демонстрації після тестів залиште перевіряльник та історик запущеними і виконайте python emulator/emulator.py --rate 10 --count 300. Дайте історику завершити запис, потім за потреби запустіть python sync/consistency.py. Остання команда оновлює results/consistency.md. Зафіксовані результати лабораторій збережено в окремих звітах.

### Перевірка чистого клону

На свіжому клоні a03aab5 перевірено клонування Ditto 3.9.7, встановлення Python/npm-залежностей, генерацію 341 тайлу, випуск PKI, перевірку сертифікатів OpenSSL та ігнорування ключів у Git. Пройшли 14 модульних тестів pytest і 5 окремих тестів перевіряльника. Запуск Compose та інтеграційні тести в цьому чистому середовищі не перевірялися через відсутність Docker-рушія. Історичний звіт з успішними 16/16 тестами наведено для робочого стенда.
