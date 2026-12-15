# Хостинг бэкенда — сравнение для ⏳ Q104 (AG-0058)

Собрано 12.12.2026. Критерии — `spec/docs/backend/nfr.md` §7: ПДн в РФ, управляемые СУБД и хранилище, стоимость
стенда и `prod`, деплой из CI. Цены — ₽ с НДС, месяц = 720 ч.

## Вывод

**Yandex Cloud, регион `ru-central1`.** По цене три облака на нашем масштабе расходятся на 1–3 тыс. ₽/мес — это
не довод. Решают интеграция и надёжность:

- **YandexGPT в том же облаке.** ВМ с привязанным сервисным аккаунтом получает IAM-токен из метаданных: статического
  ключа модели нет вовсе (запрет 1 держится проще). У других облаков — ключ сервисного аккаунта Yandex в их
  секретах и трафик к модели через интернет.
- **Один обработчик ПДн вместо двух.** Маскированный текст и так уходит в Yandex Cloud (D93); хостинг там же
  не добавляет третье лицо. Правовую сторону решает ⏳ Q26 (4) — здесь только инженерный довод.
- **Всё нужное — управляемое в одном месте:** PostgreSQL (Q105), Object Storage с подписанными ссылками (⏳ Q106,
  B7), Lockbox для секретов, Container Registry, Cloud Logging, очереди (B5), почта Postbox (⏳ Q107 — проверить
  в B2).
- **Аттестат ИСПДн УЗ-1 на платформу целиком**, не отдельный сегмент; три зоны доступности; SLA единичной ВМ 99,95 %.

Дешевле всех по стороннему сравнению — Cloud.ru (≈ −15–20 % на PostgreSQL), но интеграции с YandexGPT у него нет.

## Стоимость Yandex Cloud — официальные прайсы (обновлены 13.11.2026)

| Ресурс | Цена |
|---|---|
| ВМ Ice Lake, vCPU 100 % / 50 % / 20 % | 1,24 / 0,75 / 0,52 ₽ за vCPU·ч |
| ВМ, RAM | 0,33 ₽ за ГБ·ч |
| Быстрый диск (SSD) | 0,0199 ₽ за ГБ·ч (≈ 14,3 ₽/ГБ·мес) |
| Публичный IPv4 | 0,26352 ₽/ч |
| Managed PostgreSQL Ice Lake, vCPU 100 % / 50 % | 1,8792 / 1,0892 ₽ за vCPU·ч |
| Managed PostgreSQL, RAM | 0,5072 ₽ за ГБ·ч |
| Managed PostgreSQL, сетевой SSD | 0,0218 ₽ за ГБ·ч; бэкапы бесплатно до объёма хранилища |
| Object Storage, стандартное | ≈ 2,38 ₽/ГБ·мес, 1 ГБ бесплатно |
| Container Registry | 0,004575 ₽ за ГБ·ч (≈ 3,3 ₽/ГБ·мес) |
| Сетевой балансировщик | 0,92 ₽/ч |
| Исходящий трафик | 100 ГБ/мес бесплатно, дальше 1,42 ₽/ГБ |

**Стенд `dev` — выбран бюджетный вариант** (≈ $20/мес; поднимается отдельной задачей B0, см. анализ):

| Состав | ₽/мес |
|---|---|
| ВМ 2 vCPU 20 % / 2 ГБ RAM | ≈ 1 225 |
| SSD 20 ГБ | ≈ 285 |
| Публичный IP | ≈ 190 |
| PostgreSQL — контейнер на той же ВМ (Docker Compose); логи — на диске с ротацией 14 дней | 0 |
| Container Registry | копейки |
| **Итого** | **≈ 1 700** |

Цена экономии: нет паритета с `prod` по СУБД (там — управляемый PostgreSQL, B12; major-версия та же), 20 % vCPU —
медленно под нагрузкой (рендер B7 может потребовать 50 %, +≈ 330 ₽), бэкапов на `dev` нет — данные синтетические.
Тесты с СУБД в CI — PostgreSQL сервис-контейнером GitHub Actions, бесплатно.

Отвергнуто для `dev`:
- управляемый PostgreSQL `b3-c1-m4` (2 vCPU 50 % / 4 ГБ, 20 ГБ SSD) — ≈ 3 340 ₽ сверху, итого ≈ 5 900 ₽/мес;
- остановка ВМ на ночь и выходные — ≈ 900 ₽, но стенд недоступен по расписанию;
- прерываемая ВМ — гасится минимум раз в сутки.

**`prod`** (B12, оценка порядка):

| Состав | ₽/мес |
|---|---|
| 2 ВМ 2 vCPU 100 % / 4 ГБ / 20 ГБ SSD в разных зонах | ≈ 6 050 |
| Сетевой балансировщик + IP | ≈ 850 |
| Managed PostgreSQL 2 хоста `s3-c2-m8` (2 vCPU / 8 ГБ), 50 ГБ SSD каждый (HA) | ≈ 12 830 |
| Object Storage 50 ГБ | ≈ 120 |
| **Итого** | **≈ 20 тыс.** (+ логи, трафик, воркер хода B5) |

## Сравнение облаков

| | Yandex Cloud | Selectel | VK Cloud | Cloud.ru |
|---|---|---|---|---|
| PostgreSQL 1 хост 2 vCPU / 8 ГБ / 50 ГБ, тыс. ₽/мес ¹ | 6,4 | 5,9 | 5,2 | 5,1 |
| Бюджет «стенд», тыс. ₽/мес ¹ | 9 | 8 | 8 | 7 |
| Бюджет «первый публичный запуск», тыс. ₽/мес ¹ | 23 | 28 | 27 | 23 |
| ВМ 2 vCPU 100 % / 4 ГБ / 20 ГБ, ₽/мес | ≈ 3 020 ² | от 948,50 (конфиг не указан) ³ | ≈ 3 370 ⁴ | — |
| Дробные vCPU (дешёвый стенд) | да, 20 / 50 % | shared line, цены не прочитаны | не нашла | — |
| SLA | ВМ 99,95 %; MDB — документ от 15.10.2025, % не проверен | PostgreSQL с репликой 99,95 % запись / 99,99 % чтение; ВМ — не нашла | не прочитан ⁵ | — |
| 152-ФЗ | аттестат ИСПДн, УЗ-1, вся платформа | УЗ-1 заявлен для managed DB; ВМ — отдельный аттестованный сегмент, цена не найдена | не прочитано ⁵ | — |
| Модель YandexGPT | в том же облаке, IAM без ключа | через интернет, ключ в секретах | так же | так же |
| Terraform | есть | есть | есть | есть |

¹ Сторонняя оценка: Хабр, «пять облаков и три ступени PostgreSQL», цены 18–20.11.2026 с НДС. Для Yandex совпадает
с расчётом по официальному прайсу (6,41 тыс.).
² Официальный прайс, без IP.
³ Официальная страница Selectel; таблицы прайса не отрисовались, калькулятор не читался.
⁴ По прайс-листу VK из поисковой выдачи (vCPU 989,09 ₽, RAM 270,95 ₽/ГБ, SSD 15,47 ₽/ГБ за 30 дней); обзор
hostpulse от 15.10.2026 даёт ниже. Сам сайт cloud.vk.ru с этой машины не открывался (DNS).
⁵ cloud.vk.ru недоступен отсюда; в выдаче поиска данных нет.

## Что проверить перед заведением аккаунта

- Процент SLA Managed PostgreSQL в актуальной редакции (yandex.com/legal/cloud_sla_mdb).
- Цены Cloud Logging и Lockbox на наш объём.
- Деплой из GitHub Actions: авторизованный ключ сервисного аккаунта в секретах GitHub или федерация удостоверений
  (OIDC), если Yandex Cloud её поддерживает, — решается в задаче стенда.

## Источники

- Yandex Cloud, прайсы: [Compute](https://yandex.cloud/ru/docs/compute/pricing),
  [Managed PostgreSQL](https://yandex.cloud/ru/docs/managed-postgresql/pricing),
  [Object Storage](https://yandex.cloud/ru/docs/storage/pricing),
  [Container Registry](https://yandex.cloud/ru/docs/container-registry/pricing),
  [VPC](https://yandex.cloud/ru/docs/vpc/pricing),
  [Network Load Balancer](https://yandex.cloud/ru/docs/network-load-balancer/pricing)
- Yandex Cloud: [152-ФЗ](https://yandex.cloud/ru/security/standards/152-fz),
  [SLA Compute](https://yandex.ru/legal/cloud_sla_compute), [SLA Managed Databases](https://yandex.com/legal/cloud_sla_mdb)
- Selectel: [Managed PostgreSQL](https://selectel.ru/services/cloud/managed-databases/postgresql/),
  [облачные серверы](https://selectel.ru/services/cloud/servers/), [цены](https://selectel.ru/prices/)
- VK Cloud: [прайс-лист](https://cloud.vk.ru/pricelist/) (через выдачу поиска),
  [hostpulse, обзор VK Cloud](https://hostpulse.ru/obzory/vkcloud/), [koddo, Managed PostgreSQL](https://koddo.ru/handbook/dba/managed-vs-self-hosted-postgres)
- Сравнение: [Хабр, пять облаков и PostgreSQL](https://habr.com/ru/articles/1117222/),
  [tproger, облачные серверы на одной конфигурации](https://tproger.ru/articles/oblachnye-servery-v-rossii-sravnivaem-provajderov-na-odinakovoj)
