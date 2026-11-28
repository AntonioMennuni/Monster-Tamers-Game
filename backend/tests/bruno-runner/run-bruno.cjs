/* Ottiene una credenziale di fixture senza cambiare le protezioni dei servizi. */
const fs = require("node:fs");
const https = require("node:https");
const { spawnSync } = require("node:child_process");
function login(password) {
  return new Promise((resolve, reject) => {
    const data = new URLSearchParams({ grant_type: "password", username: "security-admin", password }).toString();
    const request = https.request("https://auth:5000/token", {
      method: "POST", ca: fs.readFileSync("/run/secrets/ca-bundle.pem"),
      headers: { "Content-Type": "application/x-www-form-urlencoded", "Content-Length": Buffer.byteLength(data) }
    }, response => {
      let body = "";
      response.on("data", chunk => { body += chunk; });
      response.on("end", () => {
        if (response.statusCode !== 200) return reject(new Error("Login di fixture fallito"));
        try { resolve(JSON.parse(body).access_token); } catch { reject(new Error("Risposta Auth non valida")); }
      });
    });
    request.setTimeout(15000, () => request.destroy(new Error("Timeout Auth")));
    request.on("error", reject); request.end(data);
  });
}
(async () => {
  const args = process.argv.slice(2);
  const passwordPath = "/run/secrets/test-admin-password";
  const password = fs.existsSync(passwordPath) ? fs.readFileSync(passwordPath, "utf8").trim() : "";
  const token = process.env.TOKEN_FILE ? fs.readFileSync(process.env.TOKEN_FILE, "utf8").trim() : await login(password);
  // Bruno riceve solo token brevi: la password serve al login e non passa nei suoi argomenti.
  args.push("--env-var", `accessToken=${token}`);
  if (fs.existsSync("/run/secrets/expired-token")) args.push("--env-var", `expiredToken=${fs.readFileSync("/run/secrets/expired-token", "utf8").trim()}`);
  const result = spawnSync("bru", args, { stdio: "inherit", shell: false });
  process.exit(result.status === null ? 1 : result.status);
})().catch(() => { console.error("Preparazione del token fallita"); process.exit(1); });
