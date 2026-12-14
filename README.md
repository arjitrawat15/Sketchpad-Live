# Sketchpad Live

A real-time collaborative whiteboard application built with Next.js, WebSockets,
PostgreSQL, and HTML5 Canvas. Create rooms, invite collaborators, and draw
together in real-time — like Excalidraw, but self-hostable.

## Architecture

![Sketchpad Live](./apps/web/public/sketchpad-live.png)

## Monorepo Structure

This project uses **Turborepo** + **pnpm workspaces** for monorepo management.

### Apps

| App               | Description                                              | Port |
| ----------------- | -------------------------------------------------------- | ---- |
| `apps/web`        | Next.js 15 frontend + API routes (Auth, Rooms, AI Proxy) | 3000 |
| `apps/ws-backend` | Standalone WebSocket server for real-time collaboration  | 8080 |
| `apps/ai-service` | FastAPI skeleton for future AI features                  | 8000 |

### Shared Packages

| Package                   | Description                           |
| ------------------------- | ------------------------------------- |
| `@repo/prisma`            | Prisma client, schema, and migrations |
| `@repo/zod`               | Shared Zod validation schemas         |
| `@repo/typescript-config` | Shared TypeScript configurations      |
| `@repo/eslint-config`     | Shared ESLint configurations          |
| `@repo/ui`                | Shared UI components                  |

## API Endpoints

| Method | Route                      | Auth | Description                         |
| ------ | -------------------------- | ---- | ----------------------------------- |
| POST   | `/api/signup`              | No   | Create a new user                   |
| POST   | `/api/signin`              | No   | Authenticate and get JWT token      |
| POST   | `/api/room`                | Yes  | Create or join a room by slug       |
| GET    | `/api/room?slug=<code>`    | Yes  | Get room details                    |
| GET    | `/api/health`              | No   | Health check                        |
| GET    | `/api/ping`                | No   | Ping WebSocket server status        |
| GET    | `/api/ai/health`           | No   | AI service health check             |
| POST   | `/api/ai/ask`              | Yes  | Proxy question to AI service        |
| POST   | `/api/ai/generate-diagram` | Yes  | Proxy diagram generation request    |
| POST   | `/api/ai/cleanup-sketch`   | Yes  | Proxy sketch cleanup request        |
| POST   | `/api/ai/explain`          | Yes  | Proxy selection explanation request |
| POST   | `/api/ai/summarize-room`   | Yes  | Proxy room summary request          |
| GET    | `/api/ai/search?q=...`     | Yes  | Proxy search query to AI service    |

## Drawing Tools & Shortcuts

| Key       | Tool              |
| --------- | ----------------- |
| `V` / `1` | Select            |
| `H` / `2` | Hand (pan)        |
| `R` / `3` | Rectangle         |
| `D` / `4` | Diamond           |
| `O` / `5` | Ellipse           |
| `A` / `6` | Arrow             |
| `L` / `7` | Line              |
| `P` / `8` | Pencil (freehand) |
| `T` / `9` | Text              |
| `E` / `0` | Eraser            |

**Actions:** `Ctrl+Z` Undo · `Ctrl+Shift+Z` Redo · `Ctrl+A` Select All ·
`Delete` Remove · `Ctrl+/−` Zoom · `Ctrl+0` Reset Zoom · `Alt+Drag` Duplicate

## Tech Stack

| Layer            | Technology                                      |
| ---------------- | ----------------------------------------------- |
| Monorepo         | Turborepo + pnpm workspaces                     |
| Frontend         | Next.js 15 (App Router), React 19, Tailwind CSS |
| UI Components    | Radix UI, Lucide icons, shadcn/ui               |
| Canvas           | Raw HTML5 Canvas 2D API                         |
| WebSocket Server | Node.js `ws` library                            |
| Database         | PostgreSQL 16                                   |
| ORM              | Prisma 7                                        |
| Auth             | JWT (`jsonwebtoken`)                            |
| Validation       | Zod                                             |
| Containerization | Docker + Docker Compose                         |

## Getting Started

### Prerequisites

- [Node.js](https://nodejs.org/) (v20+)
- [pnpm](https://pnpm.io/) package manager
- [Docker](https://www.docker.com/) & Docker Compose

### Installation

1. **Clone the repository:**

   ```bash
   git clone https://github.com/arjitrawat15/Sketchpad-Live.git
   cd Sketchpad-Live
   ```

2. **Install dependencies:**

   ```bash
   pnpm install
   ```

3. **Set up environment variables:**

   Create a `.env` file in the root:

   ```env
   DATABASE_URL="postgresql://user:password@localhost:5432/db"
   SECRET_KEY="your-secret-key"
   NODE_ENV=development
   WEBSOCKET_PORT=8080
   NEXT_PUBLIC_HTTP_BACKEND_URL=http://localhost:3001
   NEXT_PUBLIC_WS_URL=ws://localhost:8080
   BCRYPT_ROUNDS=10
   AI_SERVICE_URL=http://localhost:8000
   INTERNAL_API_KEY="replace-with-a-long-random-shared-secret"
   LOG_LEVEL=info
   ```

   > When running the full stack in Docker Compose (`make start`), set
   > `DATABASE_URL="postgresql://user:password@database:5432/db"` in `.env` so
   > containerized services resolve the `database` service hostname.

4. **Start the database:**

   ```bash
   docker compose up -d
   ```

5. **Run database migrations:**

   ```bash
   pnpm --filter @repo/prisma db:push
   ```

6. **Generate Prisma client:**

   ```bash
   pnpm --filter @repo/prisma build
   ```

7. **Start development servers:**

   ```bash
   pnpm dev
   ```

   This starts both the Next.js app (port 3000) and the WebSocket server (port
   8080).

### Docker Deployment

Use the provided `Makefile` for containerized deployment:

| Command              | Description                                           |
| -------------------- | ----------------------------------------------------- |
| `make start`         | Build images and start all services                   |
| `make build`         | Build frontend, backend, and AI service Docker images |
| `make build-web`     | Build frontend image only                             |
| `make build-backend` | Build backend image only                              |
| `make build-ai`      | Build AI service image only                           |
| `make run`           | Start database, run migrations, launch all containers |
| `make stop`          | Stop and remove all containers                        |
| `make clean`         | Remove containers, built images, and network          |
| `make help`          | Show all available commands                           |

**Services after `make start`:**

| Service    | URL                   |
| ---------- | --------------------- |
| Frontend   | http://localhost:3000 |
| WebSocket  | ws://localhost:8080   |
| AI Service | http://localhost:8000 |
| PostgreSQL | localhost:5432        |
