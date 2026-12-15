import app


def test_empty_strict_search_uses_ranked_topic_scoped_fallback(monkeypatch):
    calls = []

    class Database:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def execute(self, sql, params):
            calls.append((sql, params))
            self.sql = sql
            return self
        def fetchone(self): return (3,)
        def fetchall(self):
            if "replace(plainto_tsquery" in self.sql:
                assert "c.topic_id = %s" in self.sql and "r.status = 'extracted'" in self.sql
                assert calls[-1][1] == (3, "charge pushed between plates", "charge pushed between plates")
                return [(1, "resource", "notes.txt", 2, "Electric field between plates", 91173)]
            return []

    monkeypatch.setattr(app, "connect", Database)
    rows = app.search_resources(3, "charge pushed between plates")
    assert rows[0]["content"] == "Electric field between plates"
    assert len(calls) == 4  # topic check, strict chunks/pages, relaxed chunks


def test_a_page_listing_what_a_word_means_is_left_out_of_search(monkeypatch):
    class Database:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def execute(self, sql, params): return self
        def fetchone(self): return (2,)
        def fetchall(self):
            return [(1, "web", "Web - Graph.md", 1, "# Graph\n\nGraph may refer to:\n\nGraph theory", None),
                    (2, "notes", "Study notes.md", 1, "A graph of y = 2x + 1 is a straight line.", None)]

    monkeypatch.setattr(app, "connect", Database)
    assert [row["filename"] for row in app.search_resources(2, "graph")] == ["Study notes.md"]
