import pytest

from app import ctx, picture


def part(kind, data):
    return bytes([0xFF, kind]) + (len(data) + 2).to_bytes(2, "big") + data


def jpeg(width=60, height=40, extra=b""):
    size = b"\x08" + height.to_bytes(2, "big") + width.to_bytes(2, "big") + b"\x01\x01\x11\x00"
    return b"\xff\xd8" + extra + part(0xDB, b"\x00" * 65) + part(0xC0, size) + part(0xC4, b"\x00" * 20) + part(0xDA, b"\x01\x01\x00\x00\x3f\x00") + b"\x12\xff\x00\x34\xff\xd0\x56\xff\xd9"


HIDDEN = part(0xE0, b"JFIF miniature") + part(0xE1, b"Exif\x00\x00GPS 47.2 -1.5") + part(0xFE, b"commentaire")


def test_donnees_cachees_retirees():
    assert picture.clean(jpeg(extra=HIDDEN) + b"video GPS") == jpeg()
    colors = part(0xEE, b"Adobe")
    assert picture.clean(jpeg(extra=colors)) == jpeg(extra=colors)


@pytest.mark.parametrize("raw", [b"", b"\xff\xd8", b"<svg onload=x>", b"\x89PNG\r\n", jpeg()[:-2], jpeg()[:40], b"\xff\xd8\xff\xd9", jpeg(width=0), jpeg(width=5000)])
def test_images_refusees(raw):
    with pytest.raises(picture.Refused):
        picture.clean(raw)


def test_image_sur_les_pages(host, guest, party, add):
    _, token = add()
    assert "<img" not in guest.get(f"/i/{token}").text.split("<details>")[0] and guest.get(f"/i/{token}/photo.jpg").status_code == 404
    assert host.post(f"/api/events/{party}/picture", content=jpeg(extra=HIDDEN)).status_code == 200
    page, shown = guest.get(f"/i/{token}").text, guest.get(f"/i/{token}/photo.jpg")
    assert f'<main><img class="bandeau" src="{token}/photo.jpg?v=' in page and "og:image" not in page
    assert shown.content == jpeg() and shown.headers["content-type"] == "image/jpeg" and shown.headers["cache-control"].startswith("private")
    assert guest.get(f"/i/{token}").headers["cache-control"] == "no-store"
    assert 'src="picture.jpg"' in host.get(f"/api/events/{party}/preview").text and host.get(f"/api/events/{party}/picture.jpg").content == jpeg()


def test_image_et_lien_commun(host, guest, party):
    host.post(f"/api/events/{party}/picture", content=jpeg())
    event = host.get(f"/api/events/{party}").json()["event"]
    assert host.put(f"/api/events/{party}", json=event | {"picture": ""}).status_code == 200  # la fiche ne touche pas à l'image
    host.put("/api/settings", json={"public_url": "https://fete.exemple.fr"})
    host.post(f"/api/events/{party}/join", json={"open": True})
    token = ctx.store.one("SELECT join_token FROM events")["join_token"]
    page = guest.get(f"/e/{token}").text
    assert f'<main><img class="bandeau" src="{token}/photo.jpg?v={event["picture"]}" alt="">' in page
    assert f'og:image" content="https://fete.exemple.fr/e/{token}/photo.jpg?v=' in page and guest.get(f"/e/{token}/photo.jpg").status_code == 200
    host.post(f"/api/events/{party}/join", json={"open": False})
    assert guest.get(f"/e/{token}/photo.jpg").status_code == 404


def test_illustration_proposee(host, party):
    drawn = host.get("/api/illustration.jpg")
    assert drawn.headers["content-type"] == "image/jpeg" and host.post(f"/api/events/{party}/picture", content=drawn.content).status_code == 200


def test_image_refusee_ou_retiree(host, guest, party, add):
    _, token = add()
    assert host.post(f"/api/events/{party}/picture", content=b"GIF89a").status_code == 400
    assert host.post(f"/api/events/{party}/picture", content=b"\xff" * (picture.MAX_SIZE + 1)).status_code == 413
    assert host.post("/api/events/999/picture", content=jpeg()).status_code == 404
    host.post(f"/api/events/{party}/picture", content=jpeg())
    assert host.delete(f"/api/events/{party}/picture").status_code == 200 and not ctx.store.rows("SELECT * FROM pictures")
    assert "photo.jpg" not in guest.get(f"/i/{token}").text
    host.post(f"/api/events/{party}/picture", content=jpeg())
    host.delete(f"/api/events/{party}")
    assert not ctx.store.rows("SELECT * FROM pictures")


def test_cadrage(host, guest, party, add):
    _, token = add()
    frame = lambda **f: host.put(f"/api/events/{party}/picture/frame", json={"x": 0, "y": -1, "w": 3, "h": 4} | f).status_code  # noqa: E731
    assert frame() == 404 and "picture.jpg" not in host.get(f"/api/events/{party}/preview").text  # pas encore d'image
    host.post(f"/api/events/{party}/picture", content=jpeg())
    assert frame() == 200
    for wrong in ({"y": -2.5}, {"x": 1}, {"w": 2}, {"h": 1}, {"w": 5000}, {"x": "a"}):
        assert frame(**wrong) == 422
    page = guest.get(f"/i/{token}").text
    assert 'y="-1.0" width="3.0" height="4.0"' in page and "style=" not in page
    host.post(f"/api/events/{party}/picture", content=jpeg(width=61))  # une autre image repart centrée
    assert ctx.store.one("SELECT frame FROM events")["frame"] == "" and '<img class="bandeau"' in guest.get(f"/i/{token}").text
