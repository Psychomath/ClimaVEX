// Prisma 7 config — the CLI (migrate/generate/studio/seed) reads connection
// info from here instead of schema.prisma. Application code gets its own
// connection via the driver adapter in src/lib/db.ts.
import "dotenv/config";
import { defineConfig, env } from "prisma/config";

export default defineConfig({
  schema: "prisma/schema.prisma",
  migrations: {
    path: "prisma/migrations",
    seed: "tsx prisma/seed.ts",
  },
  datasource: {
    url: env("DATABASE_URL"),
  },
});
