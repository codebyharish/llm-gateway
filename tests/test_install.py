import httpx
import pytest

from app import updates
from app.clean_up import clean_up
from tests.fakes import MemoryKeys


def github(status=200, **body):
    return httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(status, json=body)))


@pytest.mark.anyio
@pytest.mark.parametrize("tag, state", [("v0.2.0", "new"), ("v0.1.10", "new"), ("v0.1.9", "latest"), ("v0.0.9", "latest")])
async def test_versions_are_compared_as_numbers(tag, state):
    assert (await updates.check(github(tag_name=tag), now="0.1.9"))["state"] == state


@pytest.mark.anyio
async def test_no_release_or_a_strange_reply():
    assert (await updates.check(github(404, message="Not Found")))["state"] == "unknown"
    assert (await updates.check(github(tag_name=None)))["state"] == "unknown"


def test_clean_up_removes_keys_and_only_our_files(tmp_path):
    folder = tmp_path / "LLMGateway"
    folder.mkdir()
    (folder / "gateway.db").write_text("x")
    (folder / "holiday.jpg").write_text("not ours")
    keys = MemoryKeys(gemini="k")
    clean_up(folder, keys)
    assert [f.name for f in folder.iterdir()] == ["holiday.jpg"] and keys.keys == {}
    (folder / "holiday.jpg").unlink()
    clean_up(folder, keys)
    assert not folder.exists()
    clean_up(folder, keys)  # a second time is fine
