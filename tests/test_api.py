import asyncio

from custom_components.foraeldreintra.api import Child, ForaldreIntraClient


def test_child_uses_preserved_path_name_for_urls():
    child = Child(
        id="123",
        name="Anna Bøgh",
        path_name="Anna_B%C3%B8gh",
    )
    assert child.url_name == "Anna_B%C3%B8gh"


def test_child_builds_encoded_url_name_from_display_name():
    child = Child(id="123", name="Anna Bøgh")
    assert child.url_name == "Anna_B%C3%B8gh"


def test_http_requests_allow_large_response_headers():
    class FakeResponse:
        status = 200
        url = "https://example.com/parent/123/Test_Barn/page"

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def text(self):
            return "ok"

    class FakeSession:
        def __init__(self):
            self.kwargs = None

        def get(self, url, **kwargs):
            self.kwargs = kwargs
            return FakeResponse()

    session = FakeSession()
    client = ForaldreIntraClient(session, "user", "password", "https://example.com")

    result = asyncio.run(
        client._get_text("https://example.com/parent/123/Test_Barn/page")
    )

    assert result == "ok"
    assert session.kwargs["max_line_size"] == 64 * 1024
    assert session.kwargs["max_field_size"] == 64 * 1024
