"""slskd's API paths carry a Soulseek user name, which is whatever its owner typed: it's quoted,
so one holding `/`, `?` or `#` can't point a call at another slskd endpoint."""

import httpx
import pytest

from bears.config import settings
from bears.modules.downloader import slskd

USERNAME = "dj/../../searches?x=1#y z"
QUOTED = "dj%2F..%2F..%2Fsearches%3Fx%3D1%23y%20z"


@pytest.fixture(autouse=True)
def slskd_configured(monkeypatch):
    monkeypatch.setattr(settings, "slskd_url", "http://slskd:5030")


async def test_a_transfer_is_looked_up_and_cancelled_under_the_quoted_user_name(http_wire):
    http_wire.respond(lambda request: httpx.Response(404))

    await slskd.get_transfer(USERNAME, "t-1")
    await slskd.cancel_transfer(USERNAME, "t-1")

    assert [(r.method, r.url.raw_path.decode()) for r in http_wire.requests] == [
        ("GET", f"/api/v0/transfers/downloads/{QUOTED}/t-1"),
        ("DELETE", f"/api/v0/transfers/downloads/{QUOTED}/t-1?remove=true"),
    ]
