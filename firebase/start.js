// Starts the Auth emulator and keeps its accounts (and MFA enrolments) in ./data between runs.
const { spawn } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");

const dataDir = path.join(__dirname, "data");
fs.mkdirSync(dataDir, { recursive: true });
const args = ["emulators:start", "--only", "auth", "--project", "demo-handlooms", `--export-on-exit=${dataDir}`];
if (fs.existsSync(path.join(dataDir, "firebase-export-metadata.json"))) args.push(`--import=${dataDir}`);

const bin = path.join(__dirname, "node_modules", ".bin", process.platform === "win32" ? "firebase.cmd" : "firebase");
const child = spawn(bin, args, { stdio: "inherit", shell: process.platform === "win32" });
const stop = (sig) => child.kill(sig);
process.on("SIGINT", () => stop("SIGINT"));
process.on("SIGTERM", () => stop("SIGINT"));
child.on("exit", (code) => process.exit(code ?? 0));
