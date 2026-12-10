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
