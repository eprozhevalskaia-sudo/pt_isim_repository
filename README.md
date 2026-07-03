# PT ISIM Competitive Bot

Бот для конкурентного мониторинга PT ISIM и рынка OT/ICS security.

Сейчас бот использует только:

- локальную базу продуктов и конкурентов;
- Telegram для рассылки;
- OpenAI API для AI-брифа;
- прямое сканирование заранее заданных страниц-источников.

## Быстрый старт

```powershell
python -m ptisim_competitive_bot report
python -m ptisim_competitive_bot compare nozomi_guardian
python -m ptisim_competitive_bot sources
python -m ptisim_competitive_bot scan
python -m ptisim_competitive_bot weekly
```

Сохранить отчет в файл:

```powershell
python -m ptisim_competitive_bot report --out reports\ptisim_competitive_report.md
```

## OpenAI

Откройте `.env`:

```powershell
notepad .env
```

Добавьте или заполните:

```text
OPENAI_API_KEY=ваш_openai_api_key
OPENAI_MODEL=gpt-5.4-mini
OPENAI_WEB_MODEL=gpt-5.4-mini
```

Проверить ключ:

```powershell
python -m ptisim_competitive_bot openai-test
```

Сформировать AI-бриф по карте мониторинга:

```powershell
python -m ptisim_competitive_bot openai-brief
```

Сформировать конкурентный бриф по актуальным новостям из сети:

```powershell
python -m ptisim_competitive_bot openai-news-brief
```

Сфокусировать поиск на периоде:

```powershell
python -m ptisim_competitive_bot openai-news-brief --days 14
```

Еженедельный отчет с OpenAI-брифом и отправкой в Telegram:

```powershell
python -m ptisim_competitive_bot weekly --openai-brief --news-brief --pdf --send-telegram
```

Сделать PDF без отправки в Telegram:

```powershell
python -m ptisim_competitive_bot weekly --news-brief --pdf
```

Конвертировать уже готовый Markdown-отчет в PDF:

```powershell
python -m ptisim_competitive_bot pdf reports\weekly\report.md
```

## Telegram

В `.env` должны быть:

```text
TELEGRAM_BOT_TOKEN=123456:telegram-token
TELEGRAM_CHAT_ID=123456789
```

Проверить отправку:

```powershell
python -m ptisim_competitive_bot telegram-test
```

Запустить интерактивного Telegram-бота:

```powershell
python -m ptisim_competitive_bot telegram
```

Команды Telegram:

- `/help` - список команд;
- `/report` - общий отчет;
- `/compare nozomi_guardian` - сравнение с конкурентом;
- `/sources` - список источников;
- `/chat_id` - id текущего чата;
- `/competitors` - доступные конкуренты.

Если `TELEGRAM_CHAT_ID` неизвестен:

```powershell
python -m ptisim_competitive_bot telegram-chats
```

Перед этим напишите боту любое сообщение в нужном личном или групповом чате.

## Еженедельная рассылка

Разовый прогон:

```powershell
python -m ptisim_competitive_bot weekly --openai-brief --news-brief --pdf --send-telegram
```

Прогон со сканированием заранее заданных страниц-источников:

```powershell
python -m ptisim_competitive_bot weekly --scan --openai-brief --news-brief --pdf --send-telegram
```

Установить запуск каждый понедельник в 09:00 через Планировщик заданий Windows:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install_weekly_task.ps1
```

Изменить день и время:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install_weekly_task.ps1 -DayOfWeek Wednesday -At 10:30
```

Планировщик запускает `scripts\run_weekly_analysis.ps1`, пишет логи в `logs\` и отчеты в `reports\weekly\`.

## Где править данные

База продуктов:

```text
ptisim_competitive_bot\data\products.json
```

Карта мониторинга из 21 раздела:

```text
ptisim_competitive_bot\data\monitoring_taxonomy.json
```

OpenAI-промпт строится на основе этой карты мониторинга. Чтобы изменить фокус еженедельного анализа, правьте `monitoring_taxonomy.json`.

## Ограничение

Бот не заменяет ручную конкурентную разведку. Он помогает собрать структуру, черновик анализа и рассылку, но факты для sales/marketing нужно проверять по официальным источникам, датам, внедрениям, RFP и требованиям заказчиков.
