"""The photo fetcher used when making media reports (009 T9; CodeAnt on #410)."""

from getaudits_media.files import fetcher


def test_links_that_are_not_https_or_local_are_not_fetched():
    fetch = fetcher(None)
    assert fetch("http://files.example/a.png") is None
    assert fetch("/api/media/local-files/a") is None
    assert fetcher("https://gateway.example")("/api/x") is None


def test_a_malformed_link_leaves_the_photo_out():
    fetch = fetcher(None)
    assert fetch("https://files.example:99999/a.png") is None
    assert fetch("https://[::1/a.png") is None
