import json
from unittest.mock import MagicMock, patch

from birdxplorer_etl.lib.lambda_handler.note_status_update_lambda import lambda_handler


def _make_record(note_id: str, message_id: str = None, processing_type: str = "note_status_update") -> dict:
    """SQSレコードを生成するヘルパー"""
    if message_id is None:
        message_id = f"msg-{note_id}"
    return {
        "messageId": message_id,
        "body": json.dumps({"note_id": note_id, "processing_type": processing_type}),
    }


def _make_note_record(note_id: str, current_status_history: str = "[]") -> MagicMock:
    """NoteRecordのモックを生成"""
    note = MagicMock()
    note.note_id = note_id
    note.current_status_history = current_status_history
    return note


def _conn(session: MagicMock) -> MagicMock:
    """UPDATE を流す接続"""
    return session.get_bind.return_value.connect.return_value


class TestBulkNotesLookup:
    """バルククエリでIN句が使われることを検証"""

    @patch("birdxplorer_etl.lib.lambda_handler.note_status_update_lambda.init_postgresql")
    def test_batch_uses_in_clause_for_notes_lookup(self, mock_init_pg):
        """複数メッセージでnotesテーブルへのqueryが1回のみ呼ばれる"""
        mock_session = MagicMock()
        mock_init_pg.return_value = mock_session

        note1 = _make_note_record("note_1")
        note2 = _make_note_record("note_2")
        note3 = _make_note_record("note_3")

        # query().filter().all() が全NoteRecordを返す
        mock_session.query.return_value.filter.return_value.all.return_value = [note1, note2, note3]

        # execute() でステータス取得
        mock_session.execute.return_value.all.return_value = [
            MagicMock(
                note_id="note_1",
                current_status="CURRENTLY_RATED_HELPFUL",
                locked_status=None,
                timestamp_millis_of_current_status=1700000000000,
            ),
            MagicMock(
                note_id="note_2",
                current_status="NEEDS_MORE_RATINGS",
                locked_status=None,
                timestamp_millis_of_current_status=1700000001000,
            ),
            MagicMock(
                note_id="note_3",
                current_status="CURRENTLY_RATED_NOT_HELPFUL",
                locked_status=None,
                timestamp_millis_of_current_status=1700000002000,
            ),
        ]

        event = {
            "Records": [
                _make_record("note_1"),
                _make_record("note_2"),
                _make_record("note_3"),
            ]
        }

        result = lambda_handler(event, {})

        # notesテーブルへのqueryは1回のみ（バルクIN句）
        assert mock_session.query.call_count == 1
        assert result["batchItemFailures"] == []


class TestSkipNotesNotInTable:
    """notesテーブルに存在しないnoteはスキップされる"""

    @patch("birdxplorer_etl.lib.lambda_handler.note_status_update_lambda.init_postgresql")
    def test_skips_notes_not_in_notes_table(self, mock_init_pg):
        mock_session = MagicMock()
        mock_init_pg.return_value = mock_session

        # note_1のみ存在、note_2は存在しない
        note1 = _make_note_record("note_1")
        mock_session.query.return_value.filter.return_value.all.return_value = [note1]

        mock_session.execute.return_value.all.return_value = [
            MagicMock(
                note_id="note_1",
                current_status="CURRENTLY_RATED_HELPFUL",
                locked_status=None,
                timestamp_millis_of_current_status=1700000000000,
            ),
        ]

        event = {
            "Records": [
                _make_record("note_1"),
                _make_record("note_2"),
            ]
        }

        result = lambda_handler(event, {})

        assert result["batchItemFailures"] == []
        # note_2のUPDATEは実行されない（UPDATEはnote_1のみ）
        assert _conn(mock_session).execute.call_count == 1


class TestSkipNotesWithoutStatus:
    """row_note_statusにステータスが存在しないnoteはスキップされる"""

    @patch("birdxplorer_etl.lib.lambda_handler.note_status_update_lambda.init_postgresql")
    def test_skips_notes_without_status(self, mock_init_pg):
        mock_session = MagicMock()
        mock_init_pg.return_value = mock_session

        note1 = _make_note_record("note_1")
        note2 = _make_note_record("note_2")
        mock_session.query.return_value.filter.return_value.all.return_value = [note1, note2]

        # note_1のステータスのみ存在
        mock_session.execute.return_value.all.return_value = [
            MagicMock(
                note_id="note_1",
                current_status="CURRENTLY_RATED_HELPFUL",
                locked_status=None,
                timestamp_millis_of_current_status=1700000000000,
            ),
        ]

        event = {
            "Records": [
                _make_record("note_1"),
                _make_record("note_2"),
            ]
        }

        result = lambda_handler(event, {})

        assert result["batchItemFailures"] == []
        # UPDATE(note_1のみ)
        assert _conn(mock_session).execute.call_count == 1


class TestAppendsToStatusHistory:
    """ステータス履歴に新しいエントリが追加される"""

    @patch("birdxplorer_etl.lib.lambda_handler.note_status_update_lambda.init_postgresql")
    def test_appends_to_status_history(self, mock_init_pg):
        mock_session = MagicMock()
        mock_init_pg.return_value = mock_session

        existing_history = json.dumps([{"status": "NEEDS_MORE_RATINGS", "date": 1699000000000}])
        note1 = _make_note_record("note_1", current_status_history=existing_history)
        mock_session.query.return_value.filter.return_value.all.return_value = [note1]

        mock_session.execute.return_value.all.return_value = [
            MagicMock(
                note_id="note_1",
                current_status="CURRENTLY_RATED_HELPFUL",
                locked_status=None,
                timestamp_millis_of_current_status=1700000000000,
            ),
        ]

        event = {"Records": [_make_record("note_1")]}

        result = lambda_handler(event, {})

        assert result["batchItemFailures"] == []
        assert _conn(mock_session).execute.call_count == 1


class TestInvalidMessagesSkipped:
    """不正なメッセージはスキップされる"""

    @patch("birdxplorer_etl.lib.lambda_handler.note_status_update_lambda.init_postgresql")
    def test_invalid_messages_are_skipped(self, mock_init_pg):
        mock_session = MagicMock()
        mock_init_pg.return_value = mock_session

        note1 = _make_note_record("note_1")
        mock_session.query.return_value.filter.return_value.all.return_value = [note1]

        mock_session.execute.return_value.all.return_value = [
            MagicMock(
                note_id="note_1",
                current_status="CURRENTLY_RATED_HELPFUL",
                locked_status=None,
                timestamp_millis_of_current_status=1700000000000,
            ),
        ]

        event = {
            "Records": [
                _make_record("note_1"),
                # processing_typeが不正
                {
                    "messageId": "msg-bad-type",
                    "body": json.dumps({"note_id": "note_bad", "processing_type": "wrong_type"}),
                },
                # note_idがない
                {
                    "messageId": "msg-no-id",
                    "body": json.dumps({"processing_type": "note_status_update"}),
                },
                # bodyが不正JSON
                {
                    "messageId": "msg-bad-json",
                    "body": "not-json",
                },
            ]
        }

        lambda_handler(event, {})

        # 不正JSONのメッセージはbatch_item_failuresに入るが、
        # 不正なprocessing_typeやnote_id欠損はスキップされるだけ
        # バルクではnote_1のみが処理される
        assert mock_session.query.call_count == 1


class TestDuplicateHistoryEntryNotAdded:
    """重複するステータス履歴エントリは追加されない"""

    @patch("birdxplorer_etl.lib.lambda_handler.note_status_update_lambda.init_postgresql")
    def test_duplicate_history_entry_not_added(self, mock_init_pg):
        mock_session = MagicMock()
        mock_init_pg.return_value = mock_session

        # 既に同じステータス＆日付のエントリが存在
        existing_history = json.dumps([{"status": "CURRENTLY_RATED_HELPFUL", "date": 1700000000000}])
        note1 = _make_note_record("note_1", current_status_history=existing_history)
        mock_session.query.return_value.filter.return_value.all.return_value = [note1]

        mock_session.execute.return_value.all.return_value = [
            MagicMock(
                note_id="note_1",
                current_status="CURRENTLY_RATED_HELPFUL",
                locked_status=None,
                timestamp_millis_of_current_status=1700000000000,
            ),
        ]

        event = {"Records": [_make_record("note_1")]}

        result = lambda_handler(event, {})

        assert result["batchItemFailures"] == []
        # UPDATEは実行されるが、historyは変わらない
        assert _conn(mock_session).execute.call_count == 1


def _status_row(note_id: str, current_status: str = "CURRENTLY_RATED_HELPFUL") -> MagicMock:
    return MagicMock(
        note_id=note_id,
        current_status=current_status,
        locked_status=None,
        timestamp_millis_of_current_status=1700000000000,
    )


def _session(note_ids: list) -> MagicMock:
    session = MagicMock()
    session.query.return_value.filter.return_value.all.return_value = [_make_note_record(n) for n in note_ids]
    session.execute.return_value.all.return_value = [_status_row(n) for n in note_ids]
    return session


def _run(session: MagicMock, note_ids: list, remaining_millis: int = 30000) -> dict:
    context = MagicMock()
    context.get_remaining_time_in_millis.return_value = remaining_millis
    with patch("birdxplorer_etl.lib.lambda_handler.note_status_update_lambda.init_postgresql", return_value=session):
        return lambda_handler({"Records": [_make_record(n) for n in note_ids]}, context)


def _record_calls(session: MagicMock) -> list:
    calls = []
    conn = _conn(session)
    session.commit.side_effect = lambda: calls.append("session.commit")
    session.get_bind.return_value.connect.side_effect = lambda: calls.append("connect") or conn
    conn.exec_driver_sql.side_effect = lambda sql: calls.append(sql)
    conn.execute.side_effect = lambda *a, **k: calls.append("execute")
    conn.commit.side_effect = lambda: calls.append("commit")
    return calls


class TestCommitPerNote:
    """1呼び出しで複数行のロックを持つと、notes を一括 UPDATE する Extract の Helpfuled 再計算とデッドロックする"""

    def test_each_update_is_committed_before_the_next(self):
        session = _session(["note_1", "note_2", "note_3"])
        calls = _record_calls(session)

        result = _run(session, ["note_1", "note_2", "note_3"])

        assert result["batchItemFailures"] == []
        assert calls.count("execute") == 3
        assert all(calls[i + 1] == "commit" for i, c in enumerate(calls) if c == "execute")

    def test_the_read_transaction_is_closed_before_writing(self):
        session = _session(["note_1"])
        calls = _record_calls(session)

        _run(session, ["note_1"])

        assert calls.index("session.commit") < calls.index("connect")

    def test_all_updates_share_one_connection(self):
        """NullPool では Session の commit ごとに接続し直しになる"""
        session = _session(["note_1", "note_2", "note_3"])

        _run(session, ["note_1", "note_2", "note_3"])

        assert session.get_bind.return_value.connect.call_count == 1
        assert _conn(session).close.call_count == 1

    def test_a_failed_update_fails_that_note_alone(self):
        session = _session(["note_1", "note_2", "note_3"])
        conn = _conn(session)
        conn.execute.side_effect = [None, Exception("canceling statement due to lock timeout"), None]

        result = _run(session, ["note_1", "note_2", "note_3"])

        assert result["batchItemFailures"] == [{"itemIdentifier": "msg-note_2"}]
        assert conn.rollback.call_count == 1
        assert conn.execute.call_count == 3

    def test_a_failed_commit_fails_that_note_alone(self):
        session = _session(["note_1", "note_2"])
        calls = _record_calls(session)
        conn = _conn(session)

        def _commit():
            calls.append("commit")
            if calls.count("execute") == 1:
                raise Exception("DB connection lost")

        conn.commit.side_effect = _commit

        result = _run(session, ["note_1", "note_2"])

        assert result["batchItemFailures"] == [{"itemIdentifier": "msg-note_1"}]

    def test_history_is_not_reread_after_a_commit(self):
        """commit で ORM オブジェクトが expire され、history を読むたびに SELECT が走らないこと"""
        session = _session(["note_1", "note_2"])
        committed = []
        session.commit.side_effect = lambda: committed.append(True)

        def _history(self):
            if committed:
                raise AssertionError("read after commit")
            return "[]"

        for note in session.query.return_value.filter.return_value.all.return_value:
            type(note).current_status_history = property(_history)

        result = _run(session, ["note_1", "note_2"])

        assert result["batchItemFailures"] == []
        assert _conn(session).execute.call_count == 2


class TestLockTimeout:
    """Extract の一括 UPDATE を待ち続けると Lambda の timeout でバッチ全体がやり直しになる"""

    def test_lock_timeout_is_committed_before_the_first_update(self):
        session = _session(["note_1"])
        calls = _record_calls(session)

        _run(session, ["note_1"])

        assert calls[calls.index("connect") + 1 :][:3] == ["SET lock_timeout = '2s'", "commit", "execute"]

    def test_the_rest_are_returned_when_time_is_running_out(self):
        session = _session(["note_1", "note_2", "note_3", "note_4"])
        session.execute.return_value.all.return_value = [
            _status_row("note_1"),
            _status_row("note_2"),
            _status_row("note_3", current_status=None),
            _status_row("note_4"),
        ]
        conn = _conn(session)
        conn.execute.side_effect = [None, Exception("canceling statement due to lock timeout")]

        result = _run(session, ["note_1", "note_2", "note_3", "note_4"], remaining_millis=3000)

        # note_3 は UPDATE しないノートなので返さない
        assert result["batchItemFailures"] == [{"itemIdentifier": "msg-note_2"}, {"itemIdentifier": "msg-note_4"}]
        assert conn.execute.call_count == 2

    def test_the_rest_are_returned_when_the_connection_was_lost(self):
        session = _session(["note_1", "note_2", "note_3"])
        conn = _conn(session)
        err = Exception("server closed the connection unexpectedly")
        err.connection_invalidated = True
        conn.execute.side_effect = [None, err]

        result = _run(session, ["note_1", "note_2", "note_3"])

        assert result["batchItemFailures"] == [{"itemIdentifier": "msg-note_2"}, {"itemIdentifier": "msg-note_3"}]
        assert conn.execute.call_count == 2
