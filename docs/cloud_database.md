# Cloud Database Setup

Бот поддерживает облачную PostgreSQL-базу через переменную `DATABASE_URL`.

## Что выбрать

Для простого старта подойдут:

* Supabase — удобно, если нужен веб-интерфейс для просмотра таблиц.
* Neon — удобно, если нужна легкая serverless PostgreSQL-база.

## Какие данные сохраняются

После еженедельного запуска бот сохраняет:

* запись о сформированном отчете;
* период отчета;
* Markdown-текст отчета;
* пути к Markdown, DOCX и PDF-файлам, если они были созданы;
* факт отправки в Telegram;
* все ссылки, встроенные в отчет;
* общий реестр источников и количество повторных появлений ссылки.

## Как подключить локально

1. Создайте PostgreSQL-базу в Supabase или Neon.
2. Скопируйте connection string в формате `postgresql://...`.
3. Добавьте строку в файл `.env`:

```text
DATABASE_URL=postgresql://USER:PASSWORD@HOST:PORT/DATABASE?sslmode=require
```

4. Установите зависимости:

```powershell
python -m pip install -r requirements.txt
```

5. Создайте таблицы:

```powershell
python -m ptisim_competitive_bot db-init
```

6. Проверьте подключение:

```powershell
python -m ptisim_competitive_bot db-status
```

## Как подключить в GitHub Actions

1. Откройте репозиторий на GitHub.
2. Перейдите в `Settings` -> `Secrets and variables` -> `Actions`.
3. Добавьте secret:

```text
DATABASE_URL
```

4. Вставьте connection string от Supabase или Neon.
5. Запустите workflow вручную через `Actions` -> `PT ISIM Weekly Competitive Report` -> `Run workflow`.

Если `DATABASE_URL` не задан, бот продолжит формировать и отправлять отчет как раньше, но ничего не сохранит в базу.
