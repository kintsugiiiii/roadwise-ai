<p align="center">
  <img src="media/roadwise-logo.png" alt="Roadwise logo" width="240">
</p>

# Roadwise AI

Roadwise is a local project assistant and discovery workspace. Bring a project brief or an attachment to Chat, or use Work to find research, funding news, competitions, and calls for papers.

![Roadwise demo showing the project assistant and discovery workspace](media/roadwise-demo.gif)

[Download the demo as MP4](media/roadwise-demo.mp4)

## Try it locally

Install [Git](https://git-scm.com/), [Bun](https://bun.sh/), [Node.js](https://nodejs.org/) 22 or later, [Python 3.12](https://www.python.org/downloads/), and Docker with Compose v2. Docker Desktop includes Compose. Start Docker before running these commands. On Windows, run the commands in WSL2 with Docker integration enabled.

```bash
git clone https://github.com/kintsugiiiii/roadwise-ai-v1.git
cd roadwise-ai-v1
bun run dev
```

Open [http://localhost:3000](http://localhost:3000). The first start installs dependencies, prepares PostgreSQL, and applies database migrations. The API listens on port 4000. The database uses port 5432 by default. You can supply a connection URL for a PostgreSQL database you already manage by setting `DATABASE_URL` before starting.

1. **Browse Work.** Expand Explore to open Technology, Funding Trends, Competitions, or Calls for Papers. Public feeds can be browsed without a model key. Some feeds may be temporarily unavailable upstream.
2. **Create a local account.** Use the account menu at the lower left to register with an email address and a password of at least 12 characters. Sign in to keep your conversation history tied to your account.
3. **Try the Project Assistant.** In the account menu, open API Key Settings (the key icon) and enter your own DeepSeek key. Start a conversation, attach a sample brief, or ask the assistant to break a project down into milestones, tasks, and acceptance criteria. For example, type `/project_review` and attach a progress report.
4. **Revisit a conversation.** Open it from the Chat sidebar or from the assistant panel in Work. Use the conversation menu to pin, rename, or delete it.

The interface is currently in Chinese. The Workbench, Inspiration Space, and Project Space are under development.

## Project Assistant commands

| Command | What it does |
| --- | --- |
| `/project_create` | Draft a plan with milestones, tasks, and acceptance criteria. |
| `/project_edit` | Revise a plan based on updated goals, constraints, or progress. |
| `/project_review` | Review a plan or deliverable against the available evidence and suggest improvements. |
| `/grill-me` | Challenge an idea, its assumptions, and its feasibility. |

## APIs and data sources

After starting Roadwise, open the [local API reference](http://127.0.0.1:4000/docs). The FastAPI routes are defined in [`backend/app/main.py`](backend/app/main.py).

| Feature | Roadwise endpoint | Sources and implementation |
| --- | --- | --- |
| Technology | `GET /api/technology-frontier` | GitHub, Hugging Face, arXiv, OpenAlex, Hacker News via Algolia, and optional Tavily. See [opportunities.py](backend/app/services/opportunities.py). |
| Funding | `GET /api/opportunities/investment` | Bing News and Google News RSS. See [opportunities.py](backend/app/services/opportunities.py). |
| Competitions | `GET /api/competitions` | Curated events with official pages and notices. See [opportunities.py](backend/app/services/opportunities.py). |
| Calls for papers | `GET /api/paper-calls` | CCFDDL data, CEPR event feeds, and selected university and conference websites. See [paper_calls.py](backend/app/services/paper_calls.py). |
| Assistant web search | `GET /api/search` | Bing News RSS, available after sign-in. See [web_search.py](backend/app/services/web_search.py). |

## Data and configuration

The development setup is intended for your local machine. The backend stores chat history in PostgreSQL. Model requests can send your prompts and extracted attachment content to the model provider you configure. Use sample materials if you are evaluating the app.

Keep real provider keys and database credentials in local configuration. The example environment files contain placeholders. A model provider may bill usage according to your account and plan.

The frontend uses React, TypeScript, and Vite. The backend uses FastAPI and LangGraph. PostgreSQL migrations are managed by Alembic. See the [backend configuration guide](backend/README.md) for API and integration details.
