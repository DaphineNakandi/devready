from core import memory_store


def test_messages_are_isolated_by_project(tmp_path, monkeypatch):
    monkeypatch.setattr(memory_store, "DATABASE_PATH", tmp_path / "memory.sqlite3")

    memory_store.save_message("project-a", "user", "How does checkout work?")
    memory_store.save_message("project-a", "assistant", "It calls validate.")
    memory_store.save_message("project-b", "user", "Explain the UI.")

    assert memory_store.load_recent_messages("project-a") == [
        {"role": "user", "content": "How does checkout work?"},
        {"role": "assistant", "content": "It calls validate."},
    ]
    assert memory_store.load_recent_messages("project-b") == [
        {"role": "user", "content": "Explain the UI."}
    ]


def test_recent_messages_are_returned_in_chronological_order(tmp_path, monkeypatch):
    monkeypatch.setattr(memory_store, "DATABASE_PATH", tmp_path / "memory.sqlite3")

    for index in range(5):
        memory_store.save_message("project-a", "user", f"message {index}")

    assert memory_store.load_recent_messages("project-a", limit=2) == [
        {"role": "user", "content": "message 3"},
        {"role": "user", "content": "message 4"},
    ]


def test_clear_memory_only_deletes_selected_project(tmp_path, monkeypatch):
    monkeypatch.setattr(memory_store, "DATABASE_PATH", tmp_path / "memory.sqlite3")

    memory_store.save_message("project-a", "user", "A")
    memory_store.save_message("project-b", "user", "B")

    assert memory_store.clear_project_memory("project-a") == 1
    assert memory_store.load_recent_messages("project-a") == []
    assert memory_store.load_recent_messages("project-b") == [
        {"role": "user", "content": "B"}
    ]


def test_invalid_roles_are_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(memory_store, "DATABASE_PATH", tmp_path / "memory.sqlite3")

    try:
        memory_store.save_message("project-a", "system", "not allowed")
    except ValueError as error:
        assert "valid message role" in str(error)
    else:
        raise AssertionError("Invalid message role should be rejected.")


def test_conversations_are_isolated_within_one_project(tmp_path, monkeypatch):
    monkeypatch.setattr(memory_store, "DATABASE_PATH", tmp_path / "memory.sqlite3")

    first = memory_store.create_conversation("project-a")
    second = memory_store.create_conversation("project-a")

    memory_store.save_message("project-a", "user", "Question one", first)
    memory_store.save_message("project-a", "assistant", "Answer one", first)
    memory_store.save_message("project-a", "user", "Question two", second)

    assert memory_store.load_recent_messages(
        "project-a", conversation_id=first
    ) == [
        {"role": "user", "content": "Question one"},
        {"role": "assistant", "content": "Answer one"},
    ]
    assert memory_store.load_recent_messages(
        "project-a", conversation_id=second
    ) == [{"role": "user", "content": "Question two"}]
    assert len(memory_store.list_conversations("project-a")) == 2


def test_deleting_one_conversation_preserves_other_conversations(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(memory_store, "DATABASE_PATH", tmp_path / "memory.sqlite3")

    first = memory_store.create_conversation("project-a")
    second = memory_store.create_conversation("project-a")
    memory_store.save_message("project-a", "user", "Keep this", second)
    memory_store.save_message("project-a", "user", "Delete this", first)

    assert memory_store.delete_conversation("project-a", first) == 1
    assert memory_store.load_recent_messages(
        "project-a", conversation_id=second
    ) == [{"role": "user", "content": "Keep this"}]
    assert len(memory_store.list_conversations("project-a")) == 1


def test_legacy_project_messages_are_migrated_into_one_conversation(
    tmp_path, monkeypatch
):
    import sqlite3

    database = tmp_path / "memory.sqlite3"
    monkeypatch.setattr(memory_store, "DATABASE_PATH", database)

    with sqlite3.connect(database) as connection:
        connection.execute(
            """
            CREATE TABLE messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        connection.execute(
            """
            INSERT INTO messages (project_id, role, content, created_at)
            VALUES ('project-old', 'user', 'Earlier question', '2026-01-01')
            """
        )

    conversations = memory_store.list_conversations("project-old")
    assert len(conversations) == 1
    assert conversations[0]["title"] == "Earlier conversation"
    assert memory_store.load_recent_messages("project-old") == [
        {"role": "user", "content": "Earlier question"}
    ]
