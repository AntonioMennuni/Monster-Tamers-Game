/* Send passwords only during login; attach the JWT to subsequent Gateway requests. */
const AUTH_TOKEN_KEY = "monsterTamerAccessToken";
const AUTH_PLAYER_KEY = "monsterTamerPlayerId";
const GATEWAY = "https://localhost:8000";
let registering = false;
const form = document.querySelector("#auth-form");
const status = document.querySelector("#auth-status");

function setAuthMode(mode) {
  registering = mode === "register";
  document.querySelectorAll(".auth-tab").forEach(tab => {
    const active = tab.dataset.authMode === mode;
    tab.classList.toggle("active", active);
    tab.setAttribute("aria-selected", String(active));
  });
  document.querySelector("#auth-heading").textContent = registering ? "Crea il tuo account" : "Accedi al tuo account";
  document.querySelector("#auth-submit").textContent = registering ? "Crea account" : "Accedi";
  document.querySelector("#auth-password").autocomplete = registering ? "new-password" : "current-password";
  status.textContent = "";
}

document.querySelectorAll(".auth-tab").forEach(tab => tab.addEventListener("click", () => setAuthMode(tab.dataset.authMode)));

form.addEventListener("submit", async event => {
  event.preventDefault();
  const button = document.querySelector("#auth-submit");
  const username = form.elements.username.value;
  const password = form.elements.password.value;
  button.disabled = true;
  status.textContent = "Accesso in corso...";
  try {
    if (registering) {
      const response = await fetch(`${GATEWAY}/register`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username, password })
      });
      if (!response.ok) {
        const error = await response.json();
        throw new Error(error.message || "Registrazione non disponibile.");
      }
    }
    // Submit the OAuth2 password grant; credentials are sent in the request body, never in the URL.
    const response = await fetch(`${GATEWAY}/token`, {
      method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams({ grant_type: "password", username, password })
    });
    const payload = await response.json();
    if (!response.ok) throw new Error(response.status === 401 ? "Username o password errati." : payload.message || "Accesso non disponibile.");
    if (typeof payload.access_token !== "string" || typeof payload.player_id !== "string") throw new Error("Risposta di accesso non valida.");
    // Keep the token scoped to this browser tab; do not persist passwords or tokens across sessions.
    sessionStorage.setItem(AUTH_TOKEN_KEY, payload.access_token);
    sessionStorage.setItem(AUTH_PLAYER_KEY, payload.player_id);
    window.location.replace("game.html");
  } catch (error) {
    status.textContent = error.message || "Gateway non raggiungibile.";
  } finally {
    form.elements.password.value = "";
    button.disabled = false;
  }
});
