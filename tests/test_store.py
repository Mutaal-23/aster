from aster.engine.store import SCHEMA_VERSION, Store


def test_schema_version_recorded(tmp_path):
    store = Store(tmp_path / "aster.db")
    assert store.conn.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
    store.close()


def test_messages_roundtrip_in_order(tmp_path):
    store = Store(tmp_path / "aster.db")
    store.add_message("s1", "user", "hey")
    store.add_message("s1", "assistant", "back already?")
    rows = store.recent_messages("s1")
    assert [r["role"] for r in rows] == ["user", "assistant"]
    assert rows[0]["text"] == "hey"
    store.close()


def test_facts_keep_one_current_value(tmp_path):
    store = Store(tmp_path / "aster.db")
    store.remember("editor", "vscode")
    store.remember("editor", "nvim")
    assert store.facts() == {"editor": "nvim"}
    store.close()


def test_tasks_and_ledger(tmp_path):
    store = Store(tmp_path / "aster.db")
    task_id = store.add_task("ship prototype", "write state schema")
    assert task_id == 1
    assert store.open_tasks()[0]["next_step"] == "write state schema"
    store.log("miss", "read the wrong file")
    assert store.misses()[0]["detail"] == "read the wrong file"
    store.close()


def test_meta_upsert(tmp_path):
    store = Store(tmp_path / "aster.db")
    store.set_meta("mood", '{"valence": 0.2}')
    store.set_meta("mood", '{"valence": 0.4}')
    assert store.get_meta("mood") == '{"valence": 0.4}'
    store.close()


def test_recall_finds_journal_entries(tmp_path):
    store = Store(tmp_path / "aster.db")
    store.journal("the build kept failing on migrations")
    store.journal("ordered chai and watched the rain")
    hits = store.recall("why is the build failing")
    assert hits and "build" in hits[0]
    store.close()


def test_recall_is_empty_for_short_queries(tmp_path):
    store = Store(tmp_path / "aster.db")
    store.journal("something")
    assert store.recall("a b") == []
    store.close()


def test_usage_records_and_sums_today(tmp_path):
    store = Store(tmp_path / "aster.db")
    store.record_usage("glm-5.3-flash", 100, 50, 0.00006)
    store.record_usage("glm-5.3-flash", 100, 50, 0.00004)
    assert abs(store.spend_today() - 0.0001) < 1e-9
    store.close()
