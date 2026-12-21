# AGENTS.md

## Project overview

Async Telegram bot for SamGTU group schedules, change notifications, and student materials.
Stack: Python 3.14 (uv), aiogram 3.26, PostgreSQL 16, SQLAlchemy 2 (async), Alembic.
Entry point: `src/main.py`; Lifecycle: `src/process.py`.

## Commands & Verification

Always run checks before finishing tasks:
```bash
uv sync                                    # Sync dependencies
uv run src/main.py                         # Run bot locally
pytest                                     # Run test suite
pytest tests/test_file_flow.py             # Focused test
python -m compileall -q src tests          # Syntax check
uv run ruff check .                        # Linting (fix imports/syntax)
uv run alembic revision --autogenerate -m "msg"  # Create migration
uv run alembic upgrade head                # Apply migrations
