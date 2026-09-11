# Прототип ИС поддержки оценки участия обучающихся в групповых дискуссиях

Прототип реализует сквозной сценарий:

**учебная группа → дискуссия → реплики участников → анализ → показатели → визуализация**.

## Стек

- Frontend: React + TypeScript + Vite
- Backend: FastAPI + SQLAlchemy
- База данных: SQLite для прототипа (слой ORM позволяет позднее перейти на PostgreSQL)
- Авторизация: упрощённая JWT-авторизация с одной демонстрационной учётной записью
- Аналитический модуль: детерминированный прототип анализатора текста реплик. Он имитирует будущий ИИ-модуль и выдаёт оценки по шкалам лидерства, аргументированности, логичности, вовлечённости и взаимодействия.

> Важно: текущий анализатор не является полноценной ML/LLM-моделью. Он специально сделан прозрачным и воспроизводимым для прототипа; интерфейс сервиса можно заменить реальной моделью анализа речи/текста без изменения остальной архитектуры.

## Архитектура

```text
React UI
   |
REST API / FastAPI
   |
+-----------------------------+
| Application services        |
| - groups                    |
| - discussions               |
| - utterances                |
| - analysis                  |
+-----------------------------+
   |
SQLAlchemy ORM
   |
SQLite

AnalysisService -> HeuristicParticipationAnalyzer
                 (заменяемый адаптер будущего ИИ)
```

## Сущности

- Group — учебная группа
- Student — обучающийся
- GroupMember — принадлежность обучающегося группе
- Discussion — конкретная групповая дискуссия
- Utterance — реплика участника
- Criterion — критерий оценивания и его вес
- AnalysisResult — итог по критерию для конкретного участника в конкретной дискуссии

## Запуск backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\\Scripts\\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Backend: `http://localhost:8000`, Swagger: `http://localhost:8000/docs`.

Демонстрационная учётная запись по умолчанию:

- login: `teacher`
- password: `demo123`

Их можно переопределить переменными окружения `DEMO_USERNAME`, `DEMO_PASSWORD`, `JWT_SECRET`.

## Запуск frontend

```bash
cd frontend
npm install
npm run dev
```

Frontend: `http://localhost:5173`.

При необходимости задайте `VITE_API_URL`, например:

```bash
VITE_API_URL=http://localhost:8000 npm run dev
```

## Запуск одной командой через Docker Compose

Установите Docker Desktop (или Docker Engine с Compose) и из корня проекта выполните:

```bash
docker compose up --build
```

После запуска доступны:

- приложение: `http://localhost:5173`;
- backend API: `http://localhost:8000`;
- Swagger: `http://localhost:8000/docs`.

SQLite-база сохраняется в Docker volume `backend_data`, поэтому данные не пропадут после перезапуска контейнеров. Остановить приложение можно командой `docker compose down`. Чтобы также удалить сохранённую базу, выполните `docker compose down -v`.

Демонстрационные логин и пароль по умолчанию — `teacher` / `demo123`. Их и JWT-секрет можно переопределить перед запуском:

```bash
DEMO_USERNAME=admin DEMO_PASSWORD=secret JWT_SECRET=change-me docker compose up --build
```

## Быстрая демонстрация

После входа нажмите **«Создать демонстрационные данные»**. Будут созданы группа, три обучающихся, дискуссия и несколько реплик. Затем откройте дискуссию и нажмите **«Выполнить анализ»**.

## Что показывать в отчёте

1. Архитектурную схему из этого README.
2. ER-модель по SQLAlchemy-моделям в `backend/app/models.py`.
3. Интерфейс анализатора и алгоритм в `backend/app/analyzer.py`.
4. REST API в `backend/app/main.py`.
5. Сквозной пример: реплики → анализ → итоговые показатели.
6. Скриншот страницы результатов React-приложения.
