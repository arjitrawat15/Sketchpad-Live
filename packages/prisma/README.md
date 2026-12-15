# `@repo/prisma`

Prisma 7 schema, generated client, and PostgreSQL + `pgvector` setup for
Sketchpad Live.

## How `pgvector` and the HNSW Index Work with Prisma 7

`prisma.config.ts` loads `DATABASE_URL` from the repository root `.env` (unless
`DATABASE_URL` is already set in the shell environment).

Because Prisma 7's `schema.prisma` cannot declare an HNSW vector index directly,
and `CREATE EXTENSION IF NOT EXISTS vector;` must exist before pushing tables
with `Unsupported("vector(...)")` columns:

1. **Fresh volumes:** `docker-compose.yaml` mounts
   `prisma/sql/01-enable-pgvector.sql` into `/docker-entrypoint-initdb.d/` so
   `vector` is enabled on initial database creation.
2. **`db:push` workflow:** `pnpm --filter @repo/prisma db:push` executes:
   - `prisma db execute --file prisma/sql/01-enable-pgvector.sql`
   - `prisma db push`
   - `prisma db execute --file prisma/sql/02-hnsw-index.sql`

All SQL scripts are idempotent (`IF NOT EXISTS`) and safe to re-run.

## Running from Your Laptop vs. Inside Docker

The root `.env` uses host `database` (the Docker Compose service name). When
running Prisma CLI commands from your host machine, override `DATABASE_URL`
inline to point at `localhost`:

```powershell
# PowerShell
$env:DATABASE_URL="postgresql://user:password@localhost:5432/db"
pnpm --filter @repo/prisma db:push
```

```bash
# bash / zsh
DATABASE_URL="postgresql://user:password@localhost:5432/db" pnpm --filter @repo/prisma db:push
```

## Existing Volume One-Time Extension Setup

Because `/docker-entrypoint-initdb.d/` does not re-run on an already-initialized
`db_data` volume, you can also enable `pgvector` directly via `psql` if needed:

```bash
docker exec SketchpadLive psql -U user -d db -c "CREATE EXTENSION IF NOT EXISTS vector;"
```
