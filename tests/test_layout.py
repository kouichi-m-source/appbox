import random

import pytest

LAYOUTS = ["grid", "fan", "pile"]


def places(app, name, n, w, h):
    if name == "pile":
        return app.layout_pile(n, w, h, random.Random(1))
    return getattr(app, "layout_" + name)(n, w, h)


@pytest.mark.parametrize("name", LAYOUTS)
@pytest.mark.parametrize("n", [1, 5, 40, 500])
def test_every_item_is_shown_or_counted_as_hidden(app, name, n):
    out, hidden = places(app, name, n, 200, 120)
    assert len(out) + hidden == n
    assert sorted(p[0] for p in out) == list(range(len(out)))


@pytest.mark.parametrize("name", LAYOUTS)
def test_same_input_gives_same_layout(app, name):
    assert places(app, name, 9, 200, 120) == places(app, name, 9, 200, 120)
