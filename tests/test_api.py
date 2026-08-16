from custom_components.foraeldreintra.api import Child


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
