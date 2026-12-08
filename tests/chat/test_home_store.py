"""The Bids-page chat's conversation on disk, and what the model is sent of it. No model is called."""

from homekit import two_bids
from chatkit import ScriptedChat

from fact_extractor.chat.home import HomeStore
from fact_extractor.chat.home.history import home_history
from fact_extractor.store import Layout


def msg(role: str, text: str, *context: str) -> dict[str, object]:
    return {"role": role, "text": text, "context": [*context]}


def test_the_conversation_lives_in_its_own_folder_and_is_cleared_apart_from_any_bid(tmp_path):
    home = two_bids(tmp_path, ScriptedChat())
    store = home.agent.store
    sid = store.session()
    store.append_message(msg("user", "hello"))
    store.append_events(sid, [{"event": "tool", "name": "x"}])
    assert (Layout(tmp_path / "runs").home_chat / f"{sid}.jsonl").is_file()
    assert [m["text"] for m in store.messages()] == ["hello"]
    assert [s["session_id"] for s in store.sessions()] == [sid] and store.sessions()[0]["current"]
    for bid in home.rows:  # a bid's own chat folder is untouched
        assert not list(home.layout.bid(bid.bid_id).chat.glob("*")) if home.layout.bid(bid.bid_id).chat.exists() else True
    store.clear()
    assert store.messages() == [] and store.session() != sid
    assert len(store.sessions()) == 2


def test_two_stores_of_one_runs_folder_share_a_lock(tmp_path):
    layout = Layout(tmp_path / "runs")
    assert HomeStore(layout).lock is HomeStore(layout).lock


def test_only_turns_with_the_same_bids_in_context_are_sent():
    stored = [msg("user", "q1"), msg("assistant", "a1"),  # no bid
              msg("user", "q2", "alpha"), msg("assistant", "a2", "alpha"),
              msg("user", "q3", "alpha", "beta"), msg("assistant", "a3", "alpha", "beta")]
    assert [m["content"] for m in home_history(stored, [])] == ["q1", "a1"]
    assert [m["content"] for m in home_history(stored, ["alpha"])] == ["q2", "a2"]
    assert [m["content"] for m in home_history(stored, ["beta", "alpha"])] == ["q3", "a3"]  # the same set, in any order
    assert home_history(stored, ["beta"]) == []
