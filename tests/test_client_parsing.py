"""Testy jednostkowe parsowania (bez HA)."""

import cbor2

from custom_components.samsung_local import client


def test_rep_from_response():
    body = cbor2.dumps({"temperature": 5})
    assert client._rep_from_response(0x45, body) == {"temperature": 5}
    assert client._rep_from_response(0x84, body) is None
    assert client._rep_from_response(0x45, b"") == {}


def test_hrefs_extracted_recursively():
    payload = [{"href": "/a", "links": [{"href": "/b"}]}, {"href": "/c"}]
    assert client._hrefs_in_links(payload) == {"/a", "/b", "/c"}
