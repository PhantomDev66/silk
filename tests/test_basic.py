import pytest
from silk.models import SearchResult, Page

def test_models_importable():
    # Just verify that models can be instantiated
    sr = SearchResult(title="Test", url="https://test.com", snippet="Test")
    assert sr.title == "Test"
    assert sr.domain == "test.com"

    page = Page(url="https://test.com", markdown="# Test")
    assert page.status_code == 200
