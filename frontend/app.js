/*
 * Legacy standalone UI prototype retained for reference and static analysis.
 * The current pages do not load this file, and the production Dockerfile does
 * not copy it into Apache's document root. Its in-memory monster list and toast
 * messages are presentation scaffolding only; it does not call the Gateway or
 * implement authoritative authentication, persistence, encounters, XP, or rewards.
 */
const AUTH_TOKEN_KEY = "monsterTamerAccessToken";
if (!sessionStorage.getItem(AUTH_TOKEN_KEY)) window.location.replace("index.html");
let playerMonsters = [];

const labels = { home: "Panoramica", collection: "Collezione", team: "La mia squadra", encounters: "Incontri", history: "Cronologia" };
const selectedTeam = new Set();
let rarityFilter = "tutti";
let query = "";
let toastTimer;

// Render one item from the local mock dataset, optionally as a selectable team card.
function monsterCard(monster, selectable = false) {
  const chosen = selectedTeam.has(monster.id);
  return `<article class="monster-card ${selectable ? "selectable" : ""} ${chosen ? "chosen" : ""}" data-id="${monster.id}" data-rarity="${monster.rarity}" ${selectable ? `tabindex="0" role="checkbox" aria-checked="${chosen}" aria-label="Seleziona ${monster.name}"` : ""}>
    ${selectable ? `<span class="select-mark" aria-hidden="true">✓</span>` : ""}
    <div class="monster-art" aria-hidden="true">${monster.emoji}</div>
    <div class="monster-details"><div><h3>${monster.name}</h3><span class="monster-type">${monster.type}</span></div><span class="rarity ${monster.rarity}">${monster.rarity}</span></div>
    <div class="mini-stats"><span>FOR <b>${monster.strength}</b></span><span>SAL <b>${monster.health}</b></span><span>VEL <b>${monster.speed}</b></span><span>RES <b>${monster.resistance}s</b></span></div>
  </article>`;
}

// Populate any legacy home, collection, and team panels present in the document.
function renderMonsters() {
  const home = document.querySelector("#home-monsters");
  const collection = document.querySelector("#collection-monsters");
  const team = document.querySelector("#team-monsters");
  if (home) home.innerHTML = playerMonsters.map(monster => monsterCard(monster)).join("");
  if (collection) {
    const filtered = playerMonsters.filter(monster =>
      (rarityFilter === "tutti" || monster.rarity === rarityFilter) &&
      monster.name.toLocaleLowerCase("it").includes(query.toLocaleLowerCase("it"))
    );
    collection.innerHTML = filtered.length
      ? filtered.map(monster => monsterCard(monster)).join("")
      : `<div class="catalog-note">Nessun mostro corrisponde alla ricerca.</div>`;
  }
  if (team) team.innerHTML = playerMonsters.map(monster => monsterCard(monster, true)).join("");
  updateTeamSummary();
}

// Synchronize the selected-team count, preview, and action-button state.
function updateTeamSummary() {
  const count = selectedTeam.size;
  document.querySelectorAll("[data-player-monster-count]").forEach(node => node.textContent = String(playerMonsters.length).padStart(2, "0"));
  document.querySelector("#filter-total").textContent = String(playerMonsters.length);
  document.querySelector("#selected-count").textContent = String(count);
  document.querySelector("#team-hint").textContent = count
    ? `${count} ${count === 1 ? "mostro selezionato" : "mostri selezionati"}. La selezione sarà inviata al backend quando il Gateway sarà disponibile.`
    : "Seleziona almeno un mostro per continuare.";
  document.querySelector("#save-team").disabled = count === 0;
  document.querySelector("#start-encounter").disabled = count === 0;
  const preview = document.querySelector("#selected-team-preview");
  preview.innerHTML = [...selectedTeam].map(id => playerMonsters.find(monster => monster.id === id)).filter(Boolean)
    .map(monster => `<span class="selected-chip"><span>${monster.emoji}</span>${monster.name}</span>`).join("");
}

// Display a temporary message and reset the timer whenever another message appears.
function showToast(message) {
  const toast = document.querySelector("#toast");
  toast.textContent = message;
  toast.classList.add("show");
  window.clearTimeout(toastTimer);
  toastTimer = window.setTimeout(() => toast.classList.remove("show"), 3200);
}

// Switch between page sections and keep the active navigation item accessible.
function showView(name) {
  if (!labels[name]) return;
  document.querySelectorAll(".view").forEach(view => view.classList.toggle("active", view.id === `view-${name}`));
  document.querySelectorAll(".nav-link").forEach(link => {
    const active = link.dataset.view === name;
    link.classList.toggle("active", active);
    if (active) link.setAttribute("aria-current", "page"); else link.removeAttribute("aria-current");
  });
  document.querySelector("#page-label").textContent = labels[name];
  window.scrollTo({ top: 0, behavior: "smooth" });
}

document.querySelectorAll("[data-view]").forEach(button => button.addEventListener("click", event => {
  event.preventDefault();
  showView(button.dataset.view);
}));
document.querySelectorAll("[data-go]").forEach(button => button.addEventListener("click", () => showView(button.dataset.go)));

document.querySelector("#team-monsters").addEventListener("click", event => {
  const card = event.target.closest(".monster-card[data-id]");
  if (!card) return;
  const id = card.dataset.id;
  if (selectedTeam.has(id)) selectedTeam.delete(id);
  else if (selectedTeam.size < 3) selectedTeam.add(id);
  else showToast("La squadra può contenere al massimo 3 mostri.");
  renderMonsters();
});
document.querySelector("#team-monsters").addEventListener("keydown", event => {
  if ((event.key === "Enter" || event.key === " ") && event.target.matches(".monster-card")) {
    event.preventDefault();
    event.target.click();
  }
});
document.querySelector("#save-team").addEventListener("click", () => showToast("Gateway non collegato: la squadra non è stata salvata."));
document.querySelector("#start-encounter").addEventListener("click", () => showToast("Gateway non collegato: l’incontro non è stato avviato."));

document.querySelector("#monster-search").addEventListener("input", event => {
  query = event.target.value.trim();
  renderMonsters();
});
document.querySelectorAll(".filter-pill").forEach(button => button.addEventListener("click", () => {
  rarityFilter = button.dataset.filter;
  document.querySelectorAll(".filter-pill").forEach(pill => pill.classList.toggle("selected", pill === button));
  renderMonsters();
}));

document.querySelector("#logout").addEventListener("click", () => {
  sessionStorage.removeItem(AUTH_TOKEN_KEY);
  playerMonsters = [];
  selectedTeam.clear();
  window.location.replace("index.html");
});

renderMonsters();
