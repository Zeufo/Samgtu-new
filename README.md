
# SamGTU schedule bot

An asynchronous Telegram bot designed to display group schedules and instantly notify users about changes in real time.

## Screenshots

<img width="272" height="473" alt="Снимок экрана_20260622_123640" src="https://github.com/user-attachments/assets/898a7a4d-cdfa-44e8-af1b-f22acec52346" />

<img width="296" height="478" alt="Снимок экрана_20260622_123600" src="https://github.com/user-attachments/assets/a8f40cd1-a896-4946-9ab1-10e59e31dd04" />

## Run with Docker

```bash
docker compose up -d
```

## Features

- [x] View group schedule

- [x] Receive change notifications

- [ ] Student work archive

## Technologies Used

| Layer | Technologies |
|------|-----------|
| **Telegram bot** | Python 3.14, aiogram 3 |
| **Database** | PostgreSQL 16, SQLAlchemy, asyncpg, Psycopg |
| **Migrations** | Alembic |
| **Data parsing** | aiohttp, requests, BeautifulSoup 4, lxml |
| **Tooling & deployment** | uv, Docker Compose |

## 📂 Project Structure

```text
├── alembic/                 # Database migration environment
├── src/
│   ├── database/            # Database connections and models
│   ├── handlers/            # Telegram command and message handlers
│   ├── parse/               # Schedule parsing and data cleaning
│   ├── services/            # Registration, schedule, notification, and file services
│   ├── utils/               # Logging, middleware, and monitoring
│   ├── config.py            # Application configuration
│   ├── exceptions.py        # Application exceptions
│   ├── keyboards.py         # Telegram reply keyboards
│   ├── main.py              # Application entry point
│   ├── process.py           # Bot process orchestration
│   └── stub_when_prod_down.py
├── tests/                   # Automated tests
├── Dockerfile
├── docker-compose.yml
├── pyproject.toml           # Project dependencies and tool configuration
├── uv.lock
└── README.md
```

## Environment Variables

To run this project, you need to add the following environment variables to your `.env` file in the bot directory:

| Variable      | Description                                      |
|---------------|--------------------------------------------------|
| `BOT_TOKEN`   | Your bot token from BotFather                    |
| `PROXY_LINK`  | URL to fetch the current week number (university website) |
| `DB_HOST`     | Database host                                    |
| `DB_PORT`     | Database port                                    |
| `DB_NAME`     | Database name                                    |
| `DB_USER`     | Database user                                    |
| `DB_PASSWORD` | Database password                                |

## Roadmap

- [ ] Redesign UI
- [x] Add more functionality
- [x] Optimize database queries

## Run Locally

Clone the project

```bash
  git clone https://github.com/Zeufo/Samgtu-new
```

Go to the project directory

```bash
  cd Samgtu-new
```

Install dependencies

```bash
  uv sync
```

Run the program

```bash
  uv run src/main.py
```

## 👤 Author

- GitHub: <https://github.com/Zeufo>
- Telegram: @Zeufo

## License

[MIT](https://choosealicense.com/licenses/mit/)
