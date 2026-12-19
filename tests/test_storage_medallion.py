"""Tests for the storage backends and the bronze/silver/gold medallion helper."""

import pandas as pd
import pytest

from athletics_performance.medallion import PerformanceMedallion
from athletics_performance.storage import (
    LocalDataStore,
    get_default_data_store,
)


@pytest.fixture
def store(tmp_path):
    return LocalDataStore(tmp_path)


@pytest.fixture
def df():
    return pd.DataFrame(
        {"perf_id": ["a", "a", "b"], "result_value": [12.5, 12.5, 11.9]}
    )


class TestLocalDataStore:
    def test_round_trip(self, store, df):
        assert not store.exists("x/y.parquet")
        store.write_parquet(df, "x/y.parquet")
        assert store.exists("x/y.parquet")
        pd.testing.assert_frame_equal(store.read_parquet("x/y.parquet"), df)

    def test_list_and_delete(self, store, df):
        assert store.list_files("nothing") == []
        store.write_parquet(df, "d/one.parquet")
        assert store.list_files("d") == ["one.parquet"]
        store.delete("d/one.parquet")
        store.delete("d/one.parquet")  # deleting twice is harmless
        assert store.list_files("d") == []

    def test_read_missing_file(self, store):
        with pytest.raises(FileNotFoundError):
            store.read_parquet("missing.parquet")

    def test_default_base_path_is_under_home(self, monkeypatch, tmp_path):
        monkeypatch.setattr("pathlib.Path.home", lambda: tmp_path)
        s = LocalDataStore()
        assert s.base_path == tmp_path / ".athletics_performance" / "data"
        assert s.base_path.exists()


class TestDefaultDataStore:
    def test_local_from_config(self, tmp_path):
        s = get_default_data_store({"type": "local", "path": str(tmp_path)})
        assert isinstance(s, LocalDataStore)
        assert s.base_path == tmp_path

    def test_local_from_environment(self, tmp_path, monkeypatch):
        monkeypatch.setenv("ATHLETICS_STORAGE_TYPE", "local")
        monkeypatch.setenv("ATHLETICS_STORAGE_PATH", str(tmp_path))
        assert get_default_data_store().base_path == tmp_path

    def test_s3_requires_a_bucket(self, monkeypatch):
        monkeypatch.delenv("ATHLETICS_S3_BUCKET", raising=False)
        with pytest.raises(ValueError, match="bucket"):
            get_default_data_store({"type": "s3"})


class TestMedallion:
    def test_layers_round_trip(self, store, df):
        m = PerformanceMedallion(store)
        assert m.save_bronze(df, "club") == "bronze/club.parquet"
        assert m.save_silver(df, "club") == "silver/club.parquet"
        assert m.save_gold(df, "club") == "gold/club.parquet"
        for load in (m.load_bronze, m.load_silver, m.load_gold):
            pd.testing.assert_frame_equal(load("club"), df)
        assert m.list_bronze() == m.list_silver() == m.list_gold() == ["club.parquet"]

    @pytest.mark.parametrize("layer", ["bronze", "silver", "gold"])
    def test_existing_dataset_needs_overwrite(self, store, df, layer):
        m = PerformanceMedallion(store)
        save = getattr(m, f"save_{layer}")
        save(df, "club")
        with pytest.raises(FileExistsError):
            save(df, "club")
        save(df, "club", overwrite=True)

    def test_pipelines(self, store, df):
        m = PerformanceMedallion(store)
        m.save_bronze(df, "club")
        silver = m.process_pipeline(
            "club",
            "club_clean",
            [lambda d: d.drop_duplicates(subset=["perf_id"])],
        )
        assert len(silver) == 2
        gold = m.analytics_pipeline(
            "club_clean", "best", lambda d: d.nsmallest(1, "result_value")
        )
        assert gold["perf_id"].tolist() == ["b"]
        assert m.load_gold("best")["result_value"].tolist() == [11.9]

    @pytest.mark.parametrize("layer", ["bronze", "silver", "gold"])
    def test_loading_unknown_dataset_fails(self, store, layer):
        with pytest.raises(FileNotFoundError):
            getattr(PerformanceMedallion(store), f"load_{layer}")("nope")


class _FakeClientError(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.response = {"Error": {"Code": code}}


class _FakeS3Client:
    """Minimal stand-in for ``boto3.client('s3')``."""

    class exceptions:  # noqa: N801 - mirrors the boto3 attribute name
        ClientError = _FakeClientError

    def __init__(self, keys=(), head_error="404"):
        self.keys = set(keys)
        self.head_error = head_error
        self.deleted = []

    def head_object(self, Bucket, Key):  # noqa: N803
        if Key not in self.keys:
            raise _FakeClientError(self.head_error)

    def list_objects_v2(self, Bucket, Prefix):  # noqa: N803
        found = [{"Key": k} for k in sorted(self.keys) if k.startswith(Prefix)]
        return {"Contents": found} if found else {}

    def delete_object(self, Bucket, Key):  # noqa: N803
        self.keys.discard(Key)
        self.deleted.append(Key)


@pytest.fixture
def s3_store(monkeypatch):
    import sys
    import types

    from athletics_performance.storage import S3DataStore

    client = _FakeS3Client(
        keys={"pre/bronze/a.parquet", "pre/bronze/notes.txt"},
    )
    fake_boto3 = types.SimpleNamespace(client=lambda *a, **k: client)
    monkeypatch.setitem(sys.modules, "boto3", fake_boto3)
    return S3DataStore(bucket="b", prefix="pre/"), client


class TestS3DataStore:
    def test_missing_boto3_gives_actionable_error(self, monkeypatch):
        import sys

        from athletics_performance.storage import S3DataStore

        monkeypatch.setitem(sys.modules, "boto3", None)
        with pytest.raises(ImportError, match=r"athletics_performance\[s3\]"):
            S3DataStore(bucket="b")

    def test_exists_distinguishes_missing_from_errors(self, s3_store):
        store, client = s3_store
        assert store.exists("bronze/a.parquet")
        assert not store.exists("bronze/zzz.parquet")
        client.head_error = "403"
        with pytest.raises(_FakeClientError):
            store.exists("bronze/zzz.parquet")

    def test_list_only_returns_parquet_files(self, s3_store):
        store, _ = s3_store
        assert store.list_files("bronze") == ["a.parquet"]
        assert store.list_files("silver") == []

    def test_delete_is_idempotent(self, s3_store):
        store, client = s3_store
        store.delete("bronze/a.parquet")
        store.delete("bronze/a.parquet")
        assert client.deleted == ["pre/bronze/a.parquet"]

    def test_factory_builds_s3_store(self, monkeypatch):
        import sys
        import types

        from athletics_performance.storage import S3DataStore

        monkeypatch.setitem(
            sys.modules,
            "boto3",
            types.SimpleNamespace(client=lambda *a, **k: _FakeS3Client()),
        )
        store = get_default_data_store(
            {"type": "s3", "bucket": "b", "prefix": "p", "region": "eu-west-3"}
        )
        assert isinstance(store, S3DataStore)
        assert store._s3_path("x/y.parquet") == "p/x/y.parquet"
