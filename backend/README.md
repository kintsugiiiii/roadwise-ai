# Roadwise backend

Run `bun run dev` from the repository root to start the frontend, FastAPI, and PostgreSQL and apply the database migrations. Python 3.12 is the recommended runtime for the development environment.

The local API listens at `http://127.0.0.1:4000`. Check `GET /api/health` for service health and open `/docs` for the API reference. The Project Assistant uses `/api/project-agent`. Its capabilities are defined in `app/tools/skills.py` and its system prompts in `app/prompts/project.py`.

## Configuration

- Set your own DeepSeek key in the local app's API Key Settings, or supply `DEEPSEEK_API_KEY` as a backend environment variable. Model and base URL defaults are listed in `.env.example`.
- The default sign-in screen uses local email and password authentication. Optional OAuth endpoints require provider app credentials and callback configuration. Local testing requires no provider OAuth app.
- Use `DATABASE_URL` to select a PostgreSQL database. For a deployment outside your machine, set `ROADWISE_AUTH_REQUIRED=true`, a random `ROADWISE_JWT_SECRET` of at least 32 characters, and the correct frontend URL, API URL, and CORS origins.
- Optional discovery integrations can use `OPENALEX_EMAIL` and `TAVILY_API_KEY`. Live availability depends on each source.

## MCP integrations

Optional tools are defined in `app/integrations/mcp_servers.json`. Review each tool's scope and configure credentials via environment variables before enabling it.
