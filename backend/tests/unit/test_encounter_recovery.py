"""Coordinamento di un incontro: checkpoint, premi e tentativi ripetuti senza servizi reali."""
import copy
import pytest


@pytest.fixture
def encounter():
    """Esito gia calcolato: il test riguarda solo il completamento degli effetti."""
    return {"encounter_id":"enc-1", "player_id":"p", "request_id":"request-1", "status":"pending",
            "outcome":"win", "upgrades":[{"monster_id":"a", "amount":5}], "rewards":[]}


@pytest.fixture
def completion(services, monkeypatch):
    """Sostituisce RPC e salvataggi con registri in memoria, conservando il loro ordine."""
    module = services["us14"].app
    events, saved = [], []
    catalog = [{"id":"a", "rarity":"comune"}, {"id":"prize", "rarity":"epico"}]
    owned = [{"id":"a"}]
    settings = {"thresholds":[150], "total":150, "fail":None, "exhausted":False}

    def save(cursor, result):
        saved.append(copy.deepcopy(result))
        events.append(("save", copy.deepcopy(result)))

    def remote(service, method, path, body=None):
        kind = "upgrade" if path.endswith("/upgrades") else "xp" if path.endswith("/xp") else "catalog" if service == "catalog" else "reward"
        events.append((kind, service, method, path, copy.deepcopy(body)))
        if settings["fail"] == kind:
            raise module.Problem("upstream_timeout", "temporary", 504)
        if kind == "xp":
            return {"xp_earned":50, "xp_after":settings["total"], "reward_thresholds":settings["thresholds"]}
        if kind == "upgrade":
            return {"items":[{"player_id":"p", "monster_id":"a", "amount":5}]}
        if kind == "catalog":
            return {"items":catalog}
        return {"ok":True}

    def choose(candidates, owned_ids):
        events.append(("choose", set(owned_ids)))
        return None if settings["exhausted"] else next(m for m in candidates if m["id"] not in owned_ids)

    monkeypatch.setattr(module.db, "save", save)
    monkeypatch.setattr(module, "remote", remote)
    monkeypatch.setattr(module, "collection", lambda player: list(owned))
    monkeypatch.setattr(module.rules, "choose_reward", choose)
    return module, events, saved, settings, owned


def test_completed_encounter_has_no_more_effects(completion, encounter):
    """Un risultato completato torna subito, senza nuove RPC o salvataggi."""
    module, events, saved, settings, owned = completion
    encounter["status"] = "completed"
    assert module.finish(object(), encounter) is encounter
    assert events == saved == []


def test_reward_is_saved_before_delivery_and_uses_stable_ids(completion, encounter):
    """La scelta del premio viene salvata prima della consegna, con ID ripetibili."""
    module, events, saved, settings, owned = completion
    result = module.finish(object(), encounter)
    assert result["status"] == "completed"
    assert result["xp_after"] == 150
    assert result["rewards"] == [{"reward_id":"enc-1:threshold:150", "threshold_xp":150, "monster":{"id":"prize", "rarity":"epico"}, "status":"assigned"}]
    upgrade = next(item for item in events if item[0] == "upgrade")
    xp = next(item for item in events if item[0] == "xp")
    reward_index = next(i for i,item in enumerate(events) if item[0] == "reward")
    assert upgrade[4] == {"items":[{"amount":5, "operation_id":"enc-1:a", "monster_id":"a"}]}
    assert xp[4] == {"encounter_id":"enc-1", "outcome":"win"}
    assert result["xp_earned"] == 50
    assert events[reward_index][4] == {"monster_id":"prize", "operation_id":"enc-1:threshold:150"}
    # Se il processo termina subito dopo la consegna, questa scelta e gia persistita.
    assert events[reward_index-1][0] == "save"
    assert events[reward_index-1][1]["status"] == "pending"
    assert events[reward_index-1][1]["rewards"] == result["rewards"]
    assert saved[-1]["status"] == "completed"


@pytest.mark.parametrize("failure", ["upgrade", "xp", "catalog", "reward"])
def test_failure_at_each_downstream_stage_preserves_pending_result(completion, encounter, failure):
    """Ogni guasto conserva lo stesso esito e registra un incontro ancora pendente."""
    module, events, saved, settings, owned = completion
    before = copy.deepcopy(encounter)
    settings["fail"] = failure
    result = module.finish(object(), encounter)
    assert result["status"] == "pending"
    assert result["encounter_id"] == before["encounter_id"]
    assert result["outcome"] == before["outcome"]
    assert result["upgrades"] == before["upgrades"]
    assert result["last_error"] == {"error":"upstream_timeout", "message":"temporary"}
    assert saved[-1] == result
    if failure == "reward":
        assert result["rewards"][0]["monster"]["id"] == "prize"


def test_retry_reuses_selected_reward_without_catalog_or_new_drawing(completion, encounter):
    """Dopo una consegna fallita si ritenta lo stesso premio con lo stesso operation_id."""
    module, events, saved, settings, owned = completion
    settings["fail"] = "reward"
    module.finish(object(), encounter)
    choice = copy.deepcopy(encounter["rewards"])
    first_delivery = next(item for item in events if item[0] == "reward")
    events.clear()
    settings["fail"] = None
    result = module.finish(object(), encounter)
    assert result["status"] == "completed"
    assert "last_error" not in result
    assert result["rewards"] == choice
    assert not any(item[0] in ("choose", "catalog") for item in events)
    assert next(item for item in events if item[0] == "reward") == first_delivery


def test_exhausted_catalog_is_saved_without_reward_delivery(completion, encounter):
    """Un catalogo esaurito completa il premio senza chiedere aggiunte a Collezione."""
    module, events, saved, settings, owned = completion
    settings["exhausted"] = True
    result = module.finish(object(), encounter)
    assert result["status"] == "completed"
    assert result["rewards"][0]["status"] == "exhausted"
    assert result["rewards"][0]["monster"] is None
    assert not any(item[0] == "reward" for item in events)


def test_no_new_threshold_means_no_catalog_or_prize_lookup(completion, encounter):
    """Senza nuove soglie si completano gli effetti senza cercare premi."""
    module, events, saved, settings, owned = completion
    settings["thresholds"] = []
    result = module.finish(object(), encounter)
    assert result["status"] == "completed"
    assert result["rewards"] == []
    assert not any(item[0] in ("choose", "catalog", "reward") for item in events)


@pytest.mark.parametrize("created, state, expected", [(True,"completed",201), (False,"completed",200), (True,"pending",202), (False,"pending",202)])
def test_response_status_distinguishes_creation_retry_and_pending(services, monkeypatch, created, state, expected):
    """Controlla 201 alla creazione, 200 alla ripetizione e 202 per effetti pendenti."""
    module = services["us14"].app
    result = {"status":state, "encounter_id":"e"}
    monkeypatch.setattr(module, "finish", lambda cursor, encounter: result)
    with module.app.app_context():
        response, status = module.finished_response(object(), result, created=created)
    assert response.get_json() == result
    assert status == expected
