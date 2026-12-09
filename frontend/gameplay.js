/*
 * Encounter, team, profile, and history interactions for the authenticated game page.
 * This module renders backend responses and sends user actions through the Gateway;
 * it does not calculate outcomes, XP, rewards, or persistent ownership.
 */
Object.assign(labels, { team: "Squadra e incontri", history: "Storico", result: "Risultato incontro" });
let selectedTeam = new Set();
let playerProfile = null;
let encounterOptions = [];
let encounterHistory = { items: [], count: 0 };
let lastEncounter = null;
let historyOffset = 0;
let gameplayBusy = false;
let busyButtonLabel = "";
const REQUEST_KEY = `monsterTamerPendingEncounter:${PLAYER_ID}`;

// Fetch the profile, saved team, recent history, and available encounter sizes together.
async function loadGameplay() {
  const [profile, team, history, options] = await Promise.all([
    gatewayRequest(`/players/${PLAYER_ID}`),
    gatewayRequest(`/players/${PLAYER_ID}/team`),
    gatewayRequest(`/players/${PLAYER_ID}/encounters?limit=20&offset=${historyOffset}`),
    gatewayRequest("/encounter-options")
  ]);
  playerProfile = profile;
  selectedTeam = new Set(team.monster_ids);
  document.querySelector("#team-picker").open = selectedTeam.size === 0;
  encounterHistory = history;
  encounterOptions = options.items;
  if (!lastEncounter && history.items.length) lastEncounter = history.items[0];
}

// Render the current backend state into profile, team, encounter, and history panels.
function renderGameplay() {
  // The display name comes from the authorized profile; textContent prevents HTML interpretation.
  document.querySelector("#authenticated-name").textContent = playerProfile?.display_name || "Giocatore";
  document.querySelector("#player-xp").textContent = playerProfile?.xp ?? "—";
  document.querySelector("#next-reward").textContent = playerProfile?.next_reward_at ?? "—";
  document.querySelector("#team-members").innerHTML = playerMonsters.map(monster =>
    `<label class="team-option"><input type="checkbox" data-team-id="${escapeHtml(monster.id)}" ${selectedTeam.has(monster.id) ? "checked" : ""} ${gameplayBusy ? "disabled" : ""}><span class="selection-label">${selectedTeam.has(monster.id) ? "Nella formazione" : "Aggiungi alla formazione"}</span>${cardMarkup(monster)}</label>`
  ).join("");
  renderLineup();
  document.querySelector("#encounter-options").textContent = encounterOptions.map(item => item.label).join(" · ");
  document.querySelector("#save-team").disabled = gameplayBusy;
  const start = document.querySelector("#start-encounter");
  start.disabled = gameplayBusy || selectedTeam.size < 1 || selectedTeam.size > 3;
  start.textContent = busyButtonLabel || (sessionStorage.getItem(REQUEST_KEY) ? "Riprendi richiesta incontro" : "Inizia incontro →");
  const encounterDialog = document.querySelector("#encounter-loading");
  if (gameplayBusy && busyButtonLabel && !encounterDialog.open) encounterDialog.showModal();
  else if ((!gameplayBusy || !busyButtonLabel) && encounterDialog.open) encounterDialog.close();
  const encounterResult = document.querySelector("#encounter-result");
  encounterResult.innerHTML = gameplayBusy && busyButtonLabel
    ? `<p role="status"><b>${escapeHtml(busyButtonLabel)}</b> Attendi qualche secondo mentre il backend calcola l'esito e aggiorna i progressi.</p>`
    : lastEncounter ? encounterMarkup(lastEncounter) : '<div class="result-empty"><h2>La tua storia comincia in campo.</h2><p>Al termine del primo incontro troverai qui le card delle due squadre e il risultato.</p></div>';
  document.querySelector("#resume-encounter").hidden = lastEncounter?.status !== "pending";
  document.querySelector("#resume-encounter").disabled = gameplayBusy;
  document.querySelector("#encounter-history").innerHTML = encounterHistory.items.length
    ? encounterHistory.items.map(e => `<button class="history-entry" data-encounter-id="${escapeHtml(e.encounter_id)}"><b>${escapeHtml(outcomeLabel(e.outcome))}</b><span>${escapeHtml(new Date(e.created_at).toLocaleString("it-IT"))}</span><span>${e.player_score} – ${e.opponent_score} · +${e.xp_earned} XP${e.status === "pending" ? " · Da completare" : ""}</span></button>`).join("")
    : "<p>Lo storico è ancora vuoto.</p>";
  document.querySelector("#history-page").textContent = `${historyOffset + (encounterHistory.items.length ? 1 : 0)}–${historyOffset + encounterHistory.items.length} di ${encounterHistory.count}`;
  document.querySelector("#history-prev").disabled = gameplayBusy || historyOffset === 0;
  document.querySelector("#history-next").disabled = gameplayBusy || historyOffset + 20 >= encounterHistory.count;
  // This render replaces the team cards, so reload their authenticated SVG images.
  loadProtectedImages();
}

document.querySelector("#encounter-loading").addEventListener("cancel", event => event.preventDefault());

// Translate backend outcome codes into labels used by the interface.
function outcomeLabel(outcome) {
  return { win: "Vittoria", draw: "Pareggio", loss: "Sconfitta" }[outcome] || outcome;
}

// Display only values returned by the backend; keep encounter snapshots separate
// from any monster attributes that may have been upgraded since the encounter.
function encounterMarkup(e) {
  if (e.status !== "completed") {
    return '<div class="pending-board"><div class="eyebrow">INCONTRO DA COMPLETARE</div><h2>Manca ancora il fischio finale.</h2><p>I progressi sono ancora in aggiornamento. Riprendi questo incontro per completarlo e vedere il risultato.</p></div>';
  }
  const teamCards = team => `<div class="result-cards" data-count="${team.length}">${team.map(monster => cardMarkup(monster, "snapshot")).join("")}</div>`;
  const growth = (e.upgrade_results || []).map(u => {
    const current = catalogMonsters.find(monster => monster.id === u.monster_id);
    return `<li><b>${escapeHtml(current?.name || u.monster_id)}</b>: incremento richiesto +${escapeHtml(u.amount)} per caratteristica. ${Object.entries(u.stats).map(([key, value]) => `${escapeHtml(key)} ${escapeHtml(value)}`).join(" · ")}${u.maxed ? " · Massimali raggiunti" : ""}.</li>`;
  }).join("");
  const rewards = (e.rewards || []).map(reward => {
    const identity = reward.monster ? catalogIdentity(reward.monster) : null;
    return `<div class="reward-notice"><div><small>Soglia ${escapeHtml(reward.threshold_xp)} XP</small><strong>${identity ? "Una nuova card nella tua collezione" : "Hai completato il catalogo"}</strong></div><span>${identity ? escapeHtml(identity.name) : "Tutti i mostri sono già tuoi"}</span></div>`;
  }).join("");
  return `<article class="result-board" data-outcome="${escapeHtml(e.outcome)}">
    <header class="result-header"><div class="eyebrow">${e.player_team.length}v${e.opponent_team.length} · INCONTRO COMPLETATO</div><h2>${escapeHtml(outcomeLabel(e.outcome))}</h2><div class="result-score"><strong>${escapeHtml(e.player_score)}</strong><span>—</span><strong>${escapeHtml(e.opponent_score)}</strong></div><div class="result-score-caption">Punteggio delle squadre</div></header>
    <div class="result-teams"><section class="result-side"><div class="result-side-title">LA TUA SQUADRA <small>${e.player_team.length} ${e.player_team.length === 1 ? "mostro" : "mostri"}</small></div>${teamCards(e.player_team)}</section><section class="result-side"><div class="result-side-title">GLI AVVERSARI <small>${e.opponent_team.length} ${e.opponent_team.length === 1 ? "mostro" : "mostri"}</small></div>${teamCards(e.opponent_team)}</section></div>
    <p class="snapshot-note">Le card mostrano le caratteristiche usate all'inizio dell'incontro.</p>
    <div class="result-progress"><span class="xp-earned">+${escapeHtml(e.xp_earned)} <small>XP GUADAGNATI</small></span>${e.xp_after !== undefined ? `<span class="xp-total">Totale dopo questo incontro: <b>${escapeHtml(e.xp_after)} XP</b></span>` : ""}</div>${rewards}
  </article>${growth ? `<details class="growth-details"><summary>Potenziamenti della tua squadra · ${e.upgrade_results.length} ${e.upgrade_results.length === 1 ? "mostro" : "mostri"}</summary><ul>${growth}</ul></details>` : ""}`;
}

// Update the lineup preview from local selection; opponents are requested only at encounter start.
function renderLineup() {
  const members = playerMonsters.filter(monster => selectedTeam.has(monster.id));
  const grid = document.querySelector("#lineup-preview");
  grid.dataset.size = String(members.length);
  grid.innerHTML = members.length ? members.map(monster => cardMarkup(monster)).join("") : '<div class="lineup-empty"><b>Il campo aspetta i tuoi mostri.</b><p>Apri la collezione qui sotto e scegli da uno a tre compagni per la prossima sfida.</p></div>';
  if (!members.length) grid.dataset.size = "1";
  document.querySelector("#team-selection-count").textContent = selectedTeam.size;
  document.querySelector("#lineup-mode").textContent = selectedTeam.size >= 1 && selectedTeam.size <= 3 ? `${selectedTeam.size}v${selectedTeam.size}` : selectedTeam.size > 3 ? "Max 3" : "—";
  document.querySelector("#start-encounter").disabled = gameplayBusy || selectedTeam.size < 1 || selectedTeam.size > 3;
  loadProtectedImages();
}

document.querySelector("#edit-team").addEventListener("click", () => {
  document.querySelector("#team-picker").open = true;
  document.querySelector("#team-picker").scrollIntoView({ behavior: "smooth", block: "start" });
});

let gameplayToastTimer;
// Show transient feedback for a failed or completed user action.
function gameplayMessage(message) {
  const toast = document.querySelector("#toast");
  toast.textContent = message;
  toast.classList.add("show");
  clearTimeout(gameplayToastTimer);
  gameplayToastTimer = setTimeout(() => toast.classList.remove("show"), 5000);
}

// Serialize UI actions and provide a shared busy state while a Gateway call is pending.
async function gameplayAction(action, buttonLabel = "") {
  if (gameplayBusy) return;
  document.querySelector("#toast").classList.remove("show");
  gameplayBusy = true;
  busyButtonLabel = buttonLabel;
  renderGameplay();
  try { await action(); }
  catch (error) { gameplayMessage(error.message); }
  finally { gameplayBusy = false; busyButtonLabel = ""; renderGameplay(); }
}

// Update the local lineup selection when a collection checkbox changes.
document.querySelector("#team-members").addEventListener("change", event => {
  const id = event.target.dataset.teamId;
  if (!id) return;
  if (event.target.checked) selectedTeam.add(id); else selectedTeam.delete(id);
  document.querySelector("#toast").classList.remove("show");
  const label = event.target.closest(".team-option").querySelector(".selection-label");
  if (label) label.textContent = event.target.checked ? "Nella formazione" : "Aggiungi alla formazione";
  renderLineup();
});

// Persist the selected team through the Gateway; the service validates ownership and size.
document.querySelector("#save-team").addEventListener("click", () => gameplayAction(async () => {
  await gatewayRequest(`/players/${PLAYER_ID}/team`, { method: "PUT", body: JSON.stringify({ monster_ids: [...selectedTeam] }) });
  gameplayMessage("Squadra salvata.");
}));

// Save the team, assign a stable request key, then ask the backend to create the encounter.
document.querySelector("#start-encounter").addEventListener("click", () => gameplayAction(async () => {
  let key = sessionStorage.getItem(REQUEST_KEY);
  if (!key) {
    await gatewayRequest(`/players/${PLAYER_ID}/team`, { method: "PUT", body: JSON.stringify({ monster_ids: [...selectedTeam] }) });
    key = crypto.randomUUID();
    sessionStorage.setItem(REQUEST_KEY, key);
  }
  try {
    lastEncounter = await gatewayRequest(`/players/${PLAYER_ID}/encounters`, { method: "POST", body: JSON.stringify({ request_id: key }) });
  } catch (error) {
    // A rejected start has no durable encounter, so a corrected team may use a new key.
    // A timeout may follow a committed request, so retain the key for an idempotent retry.
    if (error.status === 400 || error.status === 404) sessionStorage.removeItem(REQUEST_KEY);
    throw error;
  }
  if (lastEncounter.status === "completed") sessionStorage.removeItem(REQUEST_KEY);
  historyOffset = 0;
  await loadGameData();
  showView("result");
}, "Incontro in corso…"));

// Resolve an already pending encounter without creating a second encounter request.
document.querySelector("#resume-encounter").addEventListener("click", () => gameplayAction(async () => {
  lastEncounter = await gatewayRequest(`/players/${PLAYER_ID}/encounters/${lastEncounter.encounter_id}/resolve`, { method: "POST", body: "{}" });
  if (lastEncounter.status === "completed") sessionStorage.removeItem(REQUEST_KEY);
  await loadGameData();
  showView("result");
}));

// Open a selected historical encounter by fetching its stored result from the Gateway.
document.querySelector("#encounter-history").addEventListener("click", event => {
  const button = event.target.closest("[data-encounter-id]");
  if (button) gameplayAction(async () => {
    lastEncounter = await gatewayRequest(`/players/${PLAYER_ID}/encounters/${button.dataset.encounterId}`);
    showView("result");
  });
});

// Move through history in pages of twenty records.
for (const [id, change] of [["history-prev", -20], ["history-next", 20]]) {
  document.querySelector(`#${id}`).addEventListener("click", () => gameplayAction(async () => {
    historyOffset += change;
    await loadGameplay();
  }));
}

loadGameData();
