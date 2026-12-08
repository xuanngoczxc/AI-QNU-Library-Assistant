"""Case-by-case tests for Multi-Turn DST and SQLite WAL persistence."""

from lib import state, dialogue_state


class TestDialogueStateTrackingCases:
    def test_tc_dst_001_narrow_topic_and_working_set(self, isolated_sqlite):
        sid = "dst_case_001"
        st = dialogue_state.get_dialogue_state(sid)
        st.primary_topic = "công nghệ thông tin"
        st.topics.append("công nghệ thông tin")
        st.set_working_set(
            [
                {"title": "Nhập môn CNTT", "year": "2020"},
                {"title": "Trí tuệ nhân tạo cơ bản", "year": "2022"},
                {"title": "Học máy ứng dụng", "year": "2023"},
            ]
        )
        dialogue_state.save_dialogue_state(sid, st)

        # Simulate cache eviction / worker restart
        dialogue_state._dialogue_state_store.clear()
        reloaded = dialogue_state.get_dialogue_state(sid)
        assert reloaded.primary_topic == "công nghệ thông tin"
        assert len(reloaded.working_set) == 3
        assert len(reloaded.all_session_docs) == 3

    def test_tc_dst_002_year_filter_set_and_clear(self, isolated_sqlite):
        sid = "dst_case_002"
        st = dialogue_state.get_dialogue_state(sid)
        st.primary_topic = "lập trình python"
        st.year_min = 2020
        dialogue_state.save_dialogue_state(sid, st)

        st.clear_filter("year")
        dialogue_state.save_dialogue_state(sid, st)

        dialogue_state._dialogue_state_store.clear()
        reloaded = dialogue_state.get_dialogue_state(sid)
        assert reloaded.primary_topic == "lập trình python"
        assert reloaded.year_min is None
        assert reloaded.year_max is None


class TestSQLitePersistenceCases:
    def test_session_history_persists_across_cache_eviction(self, isolated_sqlite):
        sid = "hist_case_001"
        history = [
            {"role": "user", "content": "Tìm sách Python"},
            {"role": "assistant", "content": "Thư viện có 5 sách Python."},
        ]
        state.save_session_history(sid, history)
        state.session_history.clear()
        assert state.get_session_history(sid) == history

    def test_admin_token_lifecycle_persists_in_sqlite(self, isolated_sqlite):
        tok = "tok_test_qnu_001"
        state.ADMIN_TOKENS.add(tok)
        state.persist_admin_tokens(added_token=tok)

        # Evict from RAM set -> still valid via SQLite
        state.ADMIN_TOKENS.clear()
        assert state.is_valid_admin_token(tok) is True

        # Revoke token -> invalid even after eviction
        state.ADMIN_TOKENS.discard(tok)
        state.persist_admin_tokens(removed_token=tok)
        assert state.is_valid_admin_token(tok) is False
