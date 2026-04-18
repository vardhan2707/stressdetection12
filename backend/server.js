import express from "express";
import cors from "cors";
import session from "express-session";
import dotenv from "dotenv";
import path from "path";
import { fileURLToPath } from "url";

import wearableRouter from "./routes/wearable.js";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

// Load env from backend/.env (preferred) then fall back to project root .env
dotenv.config({ path: path.join(__dirname, ".env") });
dotenv.config({ path: path.join(__dirname, "..", ".env") });

const app = express();

const port = process.env.PORT ? Number(process.env.PORT) : 3001;

const publicDir = path.join(__dirname, "public");

app.use(
  cors({
    origin: process.env.CORS_ORIGIN || true,
    credentials: true,
  }),
);
app.use(express.json({ limit: "1mb" }));
app.use(express.urlencoded({ extended: true }));

app.use(express.static(publicDir, { index: "index.html" }));

app.use(
  session({
    name: "wearable.sid",
    secret: process.env.SESSION_SECRET || "dev-secret-change-me",
    resave: false,
    saveUninitialized: false,
    cookie: {
      httpOnly: true,
      sameSite: "lax",
      secure: false, // set true behind https
      maxAge: 1000 * 60 * 60 * 4, // 4h
    },
  }),
);

app.get("/health", (_req, res) => res.json({ ok: true }));
app.use("/", wearableRouter);

app.listen(port, () => {
  // eslint-disable-next-line no-console
  console.log(`Wearable API listening on http://localhost:${port}`);
});

