/* API client for US-06 and US-10. All game data comes from the Gateway. */
const API_ROOT = "https://localhost:8000/api/v1";
// Use the authenticated player identity; backend services also enforce resource ownership.
const ACCESS_TOKEN = sessionStorage.getItem("monsterTamerAccessToken");
const PLAYER_ID = sessionStorage.getItem("monsterTamerPlayerId");
if (!ACCESS_TOKEN || !PLAYER_ID) window.location.replace("index.html");
const imageCache = new Map();

// Clear tab-scoped credentials before returning to the login page.
function logout() {
  sessionStorage.removeItem("monsterTamerAccessToken");
  sessionStorage.removeItem("monsterTamerPlayerId");
  window.location.replace("index.html");
}

async function loadProtectedImages() {
  // Image tags cannot attach a bearer token, so fetch protected images with an authenticated request.
  for (const img of document.querySelectorAll(".view.active img[data-monster-image], dialog[open] img[data-monster-image]")) {
    const url = img.dataset.monsterImage;
    if (typeof url !== "string" || !img.isConnected || !url.startsWith(`${API_ROOT}/catalog/monsters/`)) continue;
    img.removeAttribute("data-monster-image");
    try {
      if (!imageCache.has(url)) {
        imageCache.set(url, fetch(url, { cache: "no-cache", headers: { Authorization: `Bearer ${ACCESS_TOKEN}` } })
          .then(async response => {
            if (!response.ok) throw new Error("Immagine non disponibile");
            return URL.createObjectURL(await response.blob());
          }));
      }
      img.src = await imageCache.get(url);
    } catch {
      imageCache.delete(url);
      img.dataset.monsterImage = url;
      img.alt = "Immagine non disponibile";
    }
  }
}

document.querySelector("#logout").addEventListener("click", logout);
const labels = { home: "Panoramica", catalog: "Catalogo", collection: "Collezione" };
let catalogMonsters = [];
let playerMonsters = [];
let collectionFilter = "tutti";
let catalogFilter = "tutti";
let collectionQuery = "";
let catalogQuery = "";

// Escape untrusted API values before inserting them into generated card markup.
function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, char => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  })[char]);
}

function setGatewayStatus(message, state) {
  const badge = document.querySelector("#gateway-status");
  badge.classList.remove("connected", "disconnected");
  if (state) badge.classList.add(state);
  badge.innerHTML = `<i></i>${escapeHtml(message)}`;
}

// Attach the current bearer token to every protected Gateway call and normalize API errors.
async function gatewayRequest(path, options = {}) {
  const response = await fetch(`${API_ROOT}${path}`, {
    ...options,
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${ACCESS_TOKEN}`, ...(options.headers || {}) }
  });
  const contentType = response.headers.get("content-type") || "";
  const payload = contentType.includes("application/json") ? await response.json() : null;
  if (response.status === 401) { logout(); throw new Error("Sessione scaduta: accedi nuovamente."); }
  if (!response.ok) {
    const messages = {
      invalid_team: "Seleziona da uno a tre mostri distinti della tua collezione. Puoi salvare una squadra vuota, ma non usarla in un incontro.",
      player_busy: "È già in corso un'operazione. Riprova tra poco.",
      encounter_pending: "Completa l'incontro pendente prima di cambiare squadra o iniziare una nuova sfida."
    };
    const message = messages[payload?.error] || payload?.message || `Richiesta non riuscita (${response.status})`;
    const error = new Error(message);
    error.status = response.status;
    throw error;
  }
  return payload;
}

// Names and club details come from Catalog; encounter history keeps its original snapshot values.
function catalogIdentity(monster) {
  return catalogMonsters.find(item => item.id === monster.id) || monster;
}

function cardMarkup(monster, mode = "") {
  const identity = catalogIdentity(monster);
  const stats = monster.stats || {};
  const snapshot = mode === "snapshot";
  const detail = mode === "detail";
  const rarity = monster.rarity || identity.rarity || "comune";
  const image = identity.image_url || monster.image_url || "";
  const name = identity.name || monster.name;
  const labels = { comune: "Comune", raro: "Raro", epico: "Epico" };
  return `<article class="monster-card football-card ${snapshot ? "snapshot-card" : ""}" data-rarity="${escapeHtml(rarity)}">
    <div class="card-ribbon"><span class="rarity">${escapeHtml(labels[rarity] || rarity)}</span></div>
    <div class="monster-art"><img data-monster-image="${escapeHtml(image)}" alt="${escapeHtml(name)}, mostro ispirato a ${escapeHtml(identity.club || "un club calcistico")}" loading="lazy" decoding="async"></div>
    <div class="monster-details"><h3>${escapeHtml(name)}</h3><span class="club-caption"><span class="club-monogram">${escapeHtml(identity.club_monogram || "MT")}</span>${escapeHtml(identity.club || "Monster Tamers")}<small>${escapeHtml(identity.club_country || "")}</small></span></div>
    <div class="mini-stats">${[["FOR", "Forza", "forza"], ["SAL", "Salute", "salute"], ["VEL", "Velocità", "velocita"], ["RES", "Resistenza in secondi", "resistenza"]].map(([short, full, key]) => `<span title="${full}"><span>${short}</span><b>${escapeHtml(stats[key] ?? "—")}${key === "resistenza" ? "<small>s</small>" : ""}</b></span>`).join("")}</div>
    ${snapshot ? `<div class="card-footnote"><span>Indice incontro</span><b>${escapeHtml(monster.score ?? "—")} pt</b></div>` : detail ? '<div class="card-footnote">Il tuo prossimo fuoriclasse.</div>' : `<button class="card-details-button" type="button" data-open-monster="${escapeHtml(monster.id)}" aria-label="Dettagli di ${escapeHtml(name)}">Scopri la card <span aria-hidden="true">↗</span></button>`}
  </article>`;
}

// Reuse already loaded data for details instead of adding requests or API endpoints.
document.addEventListener("click", event => {
  const button = event.target.closest("[data-open-monster]");
  if (!button) return;
  const monster = playerMonsters.find(item => item.id === button.dataset.openMonster) || catalogMonsters.find(item => item.id === button.dataset.openMonster);
  if (!monster) return;
  document.querySelector("#card-detail-title").textContent = catalogIdentity(monster).name;
  document.querySelector("#card-detail-content").innerHTML = cardMarkup(monster, "detail");
  document.querySelector("#card-detail").showModal();
  loadProtectedImages();
});
document.querySelector("#card-detail-close").addEventListener("click", () => document.querySelector("#card-detail").close());

function matching(monsters, filter, query) {
  const normalized = query.trim().toLocaleLowerCase("it");
  return monsters.filter(monster => {
    const rarityMatch = filter === "tutti" || monster.rarity === filter;
    const textMatch = !normalized || [monster.name, catalogIdentity(monster).name, catalogIdentity(monster).club, monster.id].filter(Boolean).join(" ").toLocaleLowerCase("it").includes(normalized);
    return rarityMatch && textMatch;
  });
}

function renderCollection() {
  const shown = matching(playerMonsters, collectionFilter, collectionQuery);
  document.querySelector("#collection-monsters").innerHTML = shown.length
    ? shown.map(cardMarkup).join("")
    : `<div class="catalog-note">${playerMonsters.length ? "Nessun mostro corrisponde alla ricerca." : "La collezione non contiene ancora mostri."}</div>`;
  document.querySelector("#collection-total").textContent = String(playerMonsters.length);
  document.querySelectorAll("[data-player-monster-count]").forEach(node => node.textContent = String(playerMonsters.length).padStart(2, "0"));
}

function renderCatalog() {
  const shown = matching(catalogMonsters, catalogFilter, catalogQuery);
  document.querySelector("#catalog-monsters").innerHTML = shown.length
    ? shown.map(cardMarkup).join("")
    : `<div class="catalog-note">Nessun mostro corrisponde alla ricerca.</div>`;
  document.querySelector("#catalog-count").textContent = String(catalogMonsters.length).padStart(2, "0");
  document.querySelector("#catalog-filter-total").textContent = String(catalogMonsters.length);
  document.querySelector("#home-catalog-count").textContent = String(catalogMonsters.length);
}

function renderHome() {
  document.querySelector("#home-monsters").innerHTML = playerMonsters.length
    ? playerMonsters.map(cardMarkup).join("")
    : `<div class="catalog-note">La tua collezione è vuota.</div>`;
}

function renderAll() {
  renderHome();
  renderCatalog();
  renderCollection();
  renderGameplay();
  loadProtectedImages();
}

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
  loadProtectedImages();
}

document.querySelectorAll("[data-view]").forEach(button => button.addEventListener("click", event => {
  event.preventDefault();
  showView(button.dataset.view);
}));
document.querySelectorAll("[data-go]").forEach(button => button.addEventListener("click", () => showView(button.dataset.go)));

document.querySelector("#collection-search").addEventListener("input", event => {
  collectionQuery = event.target.value;
  renderCollection();
  loadProtectedImages();
});
document.querySelectorAll("[data-collection-filter]").forEach(button => button.addEventListener("click", () => {
  collectionFilter = button.dataset.collectionFilter;
  document.querySelectorAll("[data-collection-filter]").forEach(item => item.classList.toggle("selected", item === button));
  renderCollection();
  loadProtectedImages();
}));
document.querySelector("#catalog-search").addEventListener("input", event => {
  catalogQuery = event.target.value;
  renderCatalog();
  loadProtectedImages();
});
document.querySelectorAll("[data-catalog-filter]").forEach(button => button.addEventListener("click", () => {
  catalogFilter = button.dataset.catalogFilter;
  document.querySelectorAll("[data-catalog-filter]").forEach(item => item.classList.toggle("selected", item === button));
  renderCatalog();
  loadProtectedImages();
}));

async function loadGameData() {
  setGatewayStatus("Connessione al Gateway…", null);
  try {
    const [collection, catalog] = await Promise.all([
      gatewayRequest(`/players/${PLAYER_ID}/collection`),
      gatewayRequest("/catalog/monsters")
    ]);
    playerMonsters = collection.items || [];
    // UEFA ordering affects only the display shelf and never the matchmaking logic.
    catalogMonsters = (catalog.items || []).slice().sort((a, b) => (a.club_rank ?? 999) - (b.club_rank ?? 999));
    await loadGameplay();
    renderAll();
    const featured = catalogMonsters[0];
    if (featured) {
      document.querySelector("#hero-monster").innerHTML = `<img data-monster-image="${escapeHtml(featured.image_url)}" alt="${escapeHtml(featured.name)}">`;
      loadProtectedImages();
    }
    setGatewayStatus("Gateway collegato", "connected");
  } catch (error) {
    setGatewayStatus("Gateway non raggiungibile", "disconnected");
    document.querySelector("#home-monsters").innerHTML = `<div class="catalog-note">${escapeHtml(error.message)}. Riprova tra qualche istante.</div>`;
    document.querySelector("#catalog-monsters").innerHTML = `<div class="catalog-note">Catalogo non disponibile: controlla che il Gateway sia attivo su localhost:8000.</div>`;
    document.querySelector("#collection-monsters").innerHTML = `<div class="catalog-note">Collezione non disponibile: controlla che il Gateway sia attivo su localhost:8000.</div>`;
  }
}

// gameplay.js starts the page after registering the encounter controls.
