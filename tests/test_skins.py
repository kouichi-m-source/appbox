import pytest


def render(app, skin, shape, w=192, h=192, n=4):
    d = app.normalize_opts({"skin": skin, "opts": {"形": shape}})
    im, _ = app.render_closed([str(i) for i in range(n)], w, h, "grid", skin, app.variant_names(skin)[0], 1,
                              opts=d, icon_fn=lambda p, size=128: app.placeholder_icon("a", size))
    return im


@pytest.mark.parametrize("skin", ["simple", "line"])
@pytest.mark.parametrize("w", [192, 384])
def test_shapes_cut_the_corners(app, skin, w):
    assert render(app, skin, "丸", w).getpixel((3, 3)) == app.KEY_RGB
    assert render(app, skin, "丸み", w).getpixel((3, 3)) == app.KEY_RGB
    assert render(app, skin, "四角", w).getpixel((0, 0)) != app.KEY_RGB


def test_bundled_lids_are_listed_and_drawn(app):
    for skin, count in (("wood", 5), ("tin", 8)):
        choices = dict((g, c) for g, c, _ in app.option_groups(skin))["蓋"]
        assert len(choices) == count
        for choice in choices[2:]:
            d = app.normalize_opts({"skin": skin, "opts": {"蓋": choice}})
            im, _ = app.render_closed([], 192, 192, "grid", skin, app.variant_names(skin)[0], 1, opts=d)
            none, _ = app.render_closed([], 192, 192, "grid", skin, app.variant_names(skin)[0], 1)
            assert im.tobytes() != none.tobytes()
