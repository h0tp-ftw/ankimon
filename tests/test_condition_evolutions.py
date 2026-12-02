from types import SimpleNamespace

from Ankimon.functions.condition_evolutions import record_stantler_move_use
from Ankimon.services import services


class _MemoryDB:
    def __init__(self, records):
        self.records = records
        self.saved = []

    def get_pokemon(self, individual_id):
        record = self.records.get(individual_id)
        return dict(record) if record is not None else None

    def save_pokemon(self, record):
        self.saved.append(dict(record))
        self.records[record["individual_id"]] = dict(record)
        return True


def test_move_use_count_is_saved_to_the_matching_stantler_record(monkeypatch):
    db = _MemoryDB(
        {
            "stantler-a": {
                "individual_id": "stantler-a",
                "id": 234,
                "evo_condition": 19,
            },
            "stantler-b": {
                "individual_id": "stantler-b",
                "id": 234,
                "evo_condition": 4,
            },
        }
    )
    monkeypatch.setattr(services, "db", db)
    pokemon = SimpleNamespace(id=234, individual_id="stantler-a")

    assert record_stantler_move_use(pokemon, "Psyshield Bash") == 20
    assert pokemon.evo_condition == 20
    assert db.records["stantler-a"]["evo_condition"] == 20
    assert db.records["stantler-b"]["evo_condition"] == 4
    assert db.saved[0]["individual_id"] == "stantler-a"


def test_other_moves_and_species_do_not_increment_stantler_condition(monkeypatch):
    db = _MemoryDB(
        {
            "stantler-a": {
                "individual_id": "stantler-a",
                "id": 234,
                "evo_condition": 3,
            }
        }
    )
    monkeypatch.setattr(services, "db", db)

    assert record_stantler_move_use(
        SimpleNamespace(id=234, individual_id="stantler-a"), "Tackle"
    ) is None
    assert record_stantler_move_use(
        SimpleNamespace(id=25, individual_id="other"), "Psyshield Bash"
    ) is None
    assert db.records["stantler-a"]["evo_condition"] == 3
    assert db.saved == []
