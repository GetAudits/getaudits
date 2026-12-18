import pytest
from getaudits_shared.pagination import Page, PageParams
from pydantic import ValidationError


def test_page_shape_is_camel_case():
    page = Page[int].build([1, 2], total=5, params=PageParams(page=2, size=2))
    assert page.model_dump(by_alias=True) == {
        "items": [1, 2],
        "total": 5,
        "totalPages": 3,
        "page": 2,
        "size": 2,
    }


def test_empty_total_has_zero_pages():
    assert Page[int].build([], 0, PageParams()).total_pages == 0


@pytest.mark.parametrize("kwargs", [{"page": 0}, {"size": 0}, {"size": 101}])
def test_params_bounds(kwargs):
    with pytest.raises(ValidationError):
        PageParams(**kwargs)


def test_offset():
    assert PageParams(page=3, size=10).offset == 20
