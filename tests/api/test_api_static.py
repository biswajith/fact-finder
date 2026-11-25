"""The built frontend: a placeholder when it is not built, its files, the index as the fallback for a client route, the cache
headers, and the paths that must never leave the folder."""

import pytest
from apikit import bid_with_pdf, client, create_app, make_services, settings_for

BUILD = "npm --prefix web install && npm --prefix web run build"


@pytest.fixture
def static(tmp_path):
    folder = tmp_path / "static"
    (folder / "assets").mkdir(parents=True)
    (folder / "index.html").write_text("<html>app</html>")
    (folder / "assets" / "a.js").write_text("console.log(1)")
    (folder / "assets" / "b.css").write_text("body{}")
    (folder / "favicon.svg").write_text("<svg/>")
    (tmp_path / "secret.txt").write_text("secret")
    (tmp_path / "static2").mkdir()
    (tmp_path / "static2" / "other.txt").write_text("other")  # a folder whose name starts like the static one
    return folder


@pytest.fixture
async def sc(tmp_path, static):
    """A client of an app that serves the frontend in `static` and holds bid b1."""
    bid_with_pdf(tmp_path)
    root = tmp_path / "runs"
    async with client(create_app(settings_for(root), make_services(root, static=static))) as sc:
        yield sc


@pytest.fixture
async def nc(tmp_path):
    """A client of an app whose frontend is not built (the folder is not there)."""
    bid_with_pdf(tmp_path)
    root = tmp_path / "runs"
    async with client(create_app(settings_for(root), make_services(root, static=tmp_path / "missing"))) as nc:
        yield nc


async def test_frontend_placeholder_when_not_built(nc):
    r = await nc.get("/")
    assert r.status_code == 200 and "text/html" in r.headers["content-type"]
    assert BUILD in r.text and "The frontend is not built" in r.text
    assert (await nc.get("/some/client/route")).text == r.text  # every path says so
    assert (await nc.get("/assets/a.js")).text == r.text
    assert (await nc.get("/api/bids")).status_code == 200  # the API still wins
    assert (await nc.get("/api/bids/b1/facts")).status_code == 200
    r = await nc.get("/api/nothing")
    assert r.status_code == 404 and r.json() == {"detail": "not found"}


async def test_placeholder_when_the_folder_has_no_index(tmp_path):
    empty = tmp_path / "static"
    empty.mkdir()
    bid_with_pdf(tmp_path)
    root = tmp_path / "runs"
    async with client(create_app(settings_for(root), make_services(root, static=empty))) as c:
        assert BUILD in (await c.get("/")).text
        (empty / "other.html").write_text("x")  # files without an index.html: still not built
        assert BUILD in (await c.get("/other.html")).text


async def test_default_static_folder_is_not_the_test_folder(tmp_path):
    bid_with_pdf(tmp_path)
    root = tmp_path / "runs"
    services = make_services(root)
    assert services.static == tmp_path / "no-static"  # the test services serve no frontend unless asked


async def test_frontend_files_and_index_fallback(sc):
    assert (await sc.get("/")).text == "<html>app</html>"
    assert (await sc.get("/index.html")).text == "<html>app</html>"
    assert (await sc.get("/assets/a.js")).text == "console.log(1)"
    assert (await sc.get("/assets/b.css")).text == "body{}"
    assert (await sc.get("/favicon.svg")).text == "<svg/>"
    assert (await sc.get("/some/client/route")).text == "<html>app</html>"
    assert (await sc.get("/assets/missing.js")).text == "<html>app</html>"  # a missing file falls back to the index
    assert (await sc.get("/assets")).text == "<html>app</html>"  # a folder is not a file
    assert (await sc.get("/assets/")).text == "<html>app</html>"
    assert (await sc.get("/bids/b1")).status_code == 200  # a page of the app, not the API


async def test_content_types(sc):
    assert "text/html" in (await sc.get("/")).headers["content-type"]
    assert "javascript" in (await sc.get("/assets/a.js")).headers["content-type"]
    assert "text/css" in (await sc.get("/assets/b.css")).headers["content-type"]
    assert "svg" in (await sc.get("/favicon.svg")).headers["content-type"]


async def test_cache_headers(sc):
    assert (await sc.get("/")).headers["cache-control"] == "no-cache"
    assert (await sc.get("/index.html")).headers["cache-control"] == "no-cache"
    assert (await sc.get("/some/client/route")).headers["cache-control"] == "no-cache"  # the index again
    assert (await sc.get("/assets/missing.js")).headers["cache-control"] == "no-cache"
    assert (await sc.get("/favicon.svg")).headers["cache-control"] == "no-cache"  # not hashed: check it each time
    for name in ("a.js", "b.css"):
        assert (await sc.get(f"/assets/{name}")).headers["cache-control"] == "public, max-age=31536000, immutable"
    assert "immutable" in (await sc.get("/assets/a.js")).headers["cache-control"]


async def test_api_routes_are_not_shadowed_by_the_frontend(sc, static):
    (static / "api").mkdir()
    (static / "api" / "x.txt").write_text("not an api")
    assert (await sc.get("/api/bids/b1/facts")).status_code == 200
    assert (await sc.get("/api/x.txt")).json() == {"detail": "not found"}  # a file under api/ is never served


@pytest.mark.parametrize("path", ["/api/unknown", "/api/", "/api", "/api/bids/b1/nothing", "/api/bids/b1/facts/x/y/z", "/api/unknown/deeper/still"])
async def test_an_unknown_api_path_is_a_json_404_not_the_index(sc, path):
    r = await sc.get(path)
    assert r.status_code == 404 and "detail" in r.json() and "<html>" not in r.text
    if path.count("/") <= 2:
        assert r.json() == {"detail": "not found"}  # the frontend's own answer; deeper paths may be a route's (`no such bid`)


async def test_a_path_that_starts_with_api_but_is_not_the_api_is_a_page(sc):
    assert (await sc.get("/apixyz")).text == "<html>app</html>"
    assert (await sc.get("/apis/x")).text == "<html>app</html>"


@pytest.mark.parametrize("path", ["/..%2fsecret.txt", "/%2e%2e/secret.txt", "/%2e%2e%2fsecret.txt", "/assets/..%2f..%2fsecret.txt",
                                  "/assets/%2e%2e/%2e%2e/secret.txt", "/..%2fstatic2%2fother.txt", "/%2e%2e%2fstatic2/other.txt",
                                  "/..%5csecret.txt", "/....//secret.txt", "/%2e%2e%2f%2e%2e%2fetc%2fpasswd", "//etc/passwd",
                                  "/assets/..%2f..%2f..%2f..%2f..%2f..%2f..%2fetc%2fpasswd"])
async def test_a_path_that_leaves_the_static_folder_is_never_served(sc, path):
    r = await sc.get(path)
    assert "secret" not in r.text and "other" not in r.text and "root:" not in r.text
    assert r.status_code == 404 or r.text == "<html>app</html>"  # refused, or just the index of the app


@pytest.mark.parametrize("path", ["/%00", "/assets/a.js%00.png", "/assets/%00"])
async def test_a_null_byte_in_the_path_is_refused(sc, path):
    r = await sc.get(path)
    assert r.status_code == 400 and "detail" in r.json()  # the ValueError handler (a path cannot hold a NUL): not a 500


@pytest.mark.parametrize("path", ["/..%2fsecret.txt", "/%2e%2e%2fsecret.txt", "/assets/..%2f..%2fsecret.txt", "/..%2fstatic2%2fother.txt"])
async def test_an_encoded_escape_is_404(sc, path):
    r = await sc.get(path)
    assert r.status_code == 404 and r.json() == {"detail": "not found"}


async def test_a_link_that_leads_out_of_the_folder_is_404(sc, static, tmp_path):
    (static / "leak.txt").symlink_to(tmp_path / "secret.txt")
    r = await sc.get("/leak.txt")
    assert r.status_code == 404 and "secret" not in r.text
    (static / "out").symlink_to(tmp_path / "static2", target_is_directory=True)
    r = await sc.get("/out/other.txt")
    assert r.status_code == 404 and "other" not in r.text
    (static / "inside.txt").symlink_to(static / "assets" / "a.js")  # a link that stays inside is fine
    assert (await sc.get("/inside.txt")).text == "console.log(1)"


async def test_only_get_serves_the_frontend(sc):
    for method in ("POST", "PUT", "DELETE", "PATCH"):
        assert (await sc.request(method, "/some/route")).status_code == 405
    assert (await sc.head("/")).status_code in (200, 405)
