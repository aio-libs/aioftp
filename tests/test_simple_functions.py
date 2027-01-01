import asyncio
import datetime
import itertools
import os
import pathlib
from unittest.mock import patch

import pytest

import aioftp


def test_parse_directory_response():
    s = 'foo "baz "" test nop" """""fdfs """'
    parsed = aioftp.Client.parse_directory_response(s)
    assert parsed == pathlib.PurePosixPath('baz " test nop')


@pytest.mark.asyncio
async def test_connection_del_future():
    loop = asyncio.new_event_loop()
    c = aioftp.Connection(loop=loop)
    c.foo = "bar"
    del c.future.foo


@pytest.mark.asyncio
async def test_connection_not_in_storage():
    loop = asyncio.new_event_loop()
    c = aioftp.Connection(loop=loop)
    with pytest.raises(AttributeError):
        getattr(c, "foo")


def test_available_connections_too_much_acquires():
    ac = aioftp.AvailableConnections(3)
    ac.acquire()
    ac.acquire()
    ac.acquire()
    with pytest.raises(ValueError):
        ac.acquire()


def test_available_connections_too_much_releases():
    ac = aioftp.AvailableConnections(3)
    ac.acquire()
    ac.release()
    with pytest.raises(ValueError):
        ac.release()


def test_parse_pasv_response():
    p = aioftp.Client.parse_pasv_response
    assert p("(192,168,1,0,1,0)") == ("192.168.1.0", 256)


def test_parse_epsv_response():
    p = aioftp.Client.parse_epsv_response
    assert p("some text (ha-ha) (|||665|) ((((666() (|fd667s).") == (None, 666)
    assert p("some text (ha-ha) (|||665|) (6666666).") == (None, 666)


def _c_locale_time(d, format="%b %d %H:%M"):
    with aioftp.common.setlocale("C"):
        return d.strftime(format)


def test_parse_ls_date_of_leap_year():
    def date_to_p(d):
        return d.strftime("%Y%m%d%H%M00")

    p = aioftp.Client.parse_ls_date
    # Leap year date to test
    d = datetime.datetime(year=2000, month=2, day=29)
    current_and_expected_dates = (
        # 2016 (leap)
        (
            datetime.datetime(year=2016, month=2, day=29),
            datetime.datetime(year=2016, month=2, day=29),
        ),
        # 2017
        (
            datetime.datetime(year=2017, month=2, day=28),
            datetime.datetime(year=2016, month=2, day=29),
        ),
        (
            datetime.datetime(year=2017, month=3, day=1),
            datetime.datetime(year=2016, month=2, day=29),
        ),
        # 2018
        (
            datetime.datetime(year=2018, month=2, day=28),
            datetime.datetime(year=2016, month=2, day=29),
        ),
        (
            datetime.datetime(year=2018, month=3, day=1),
            datetime.datetime(year=2020, month=2, day=29),
        ),
        # 2019
        (
            datetime.datetime(year=2019, month=2, day=28),
            datetime.datetime(year=2020, month=2, day=29),
        ),
        (
            datetime.datetime(year=2019, month=3, day=1),
            datetime.datetime(year=2020, month=2, day=29),
        ),
        # 2020 (leap)
        (
            datetime.datetime(year=2020, month=2, day=29),
            datetime.datetime(year=2020, month=2, day=29),
        ),
    )
    for now, expected in current_and_expected_dates:
        assert p(_c_locale_time(d), now=now) == date_to_p(expected)


def test_parse_ls_date_not_older_than_6_month_format():
    def date_to_p(d):
        return d.strftime("%Y%m%d%H%M00")

    p = aioftp.Client.parse_ls_date
    dates = (
        datetime.datetime(year=2002, month=1, day=1),
        datetime.datetime(year=2002, month=12, day=31),
    )
    dt = datetime.timedelta(seconds=15778476 // 2)
    deltas = (datetime.timedelta(), dt, -dt)
    for now, delta in itertools.product(dates, deltas):
        d = now + delta
        assert p(_c_locale_time(d), now=now) == date_to_p(d)


def test_parse_ls_date_older_than_6_month_format():
    def date_to_p(d):
        return d.strftime("%Y%m%d%H%M00")

    p = aioftp.Client.parse_ls_date
    dates = (
        datetime.datetime(year=2002, month=1, day=1),
        datetime.datetime(year=2002, month=12, day=31),
    )
    dt = datetime.timedelta(seconds=15778476, days=30)
    deltas = (dt, -dt)
    for now, delta in itertools.product(dates, deltas):
        d = now + delta
        if delta.total_seconds() > 0:
            expect = date_to_p(d.replace(year=d.year - 1))
        else:
            expect = date_to_p(d.replace(year=d.year + 1))
        assert p(_c_locale_time(d), now=now) == expect


def test_parse_ls_date_short():
    def date_to_p(d):
        return d.strftime("%Y%m%d%H%M00")

    p = aioftp.Client.parse_ls_date
    dates = (
        datetime.datetime(year=2002, month=1, day=1),
        datetime.datetime(year=2002, month=12, day=31),
    )
    for d in dates:
        s = _c_locale_time(d, format="%b %d  %Y")
        assert p(s) == date_to_p(d)


def test_parse_list_line_unix():
    lines = {
        "file": [
            "-rw-rw-r--  1 poh  poh   6595 Feb 27 04:14 history.rst",
            "lrwxrwxrwx  1 poh  poh      6 Mar 23 05:46 link-tmp.py -> tmp.py",
        ],
        "dir": [
            "drw-rw-r--  1 poh  poh   6595 Feb 27 04:14 history.rst",
            "drw-rw-r--  1 poh  poh   6595 Jan 03 2016  changes.rst",
            "drw-rw-r--  1 poh  poh   6595 Mar 10  1996 README.rst",
        ],
        "unknown": [
            "Erw-rw-r--  1 poh  poh   6595 Feb 27 04:14 history.rst",
        ],
    }
    p = aioftp.Client(encoding="utf-8").parse_list_line_unix
    for t, stack in lines.items():
        for line in stack:
            _, parsed = p(line.encode("utf-8"))
            assert parsed["type"] == t
    with pytest.raises(ValueError):
        p(b"-rw-rw-r--  1 poh  poh   6xx5 Feb 27 04:14 history.rst")
    with pytest.raises(ValueError):
        p(b"-rw-rw-r--  xx poh  poh   6595 Feb 27 04:14 history.rst")

    _, parsed = p(b"lrwxrwxrwx  1 poh  poh      6 Mar 23 05:46 link-tmp.py -> tmp.py")
    assert parsed["type"] == "file"
    assert parsed["link_dst"] == "tmp.py"

    _, parsed = p(b"lrwxrwxrwx  1 poh  poh      6 Mar 23 05:46 link-tmp.py -> /tmp.py")
    assert parsed["type"] == "file"
    assert parsed["link_dst"] == "/tmp.py"


@pytest.mark.parametrize("owner", ["s", "x", "-", "E"])
@pytest.mark.parametrize("group", ["s", "x", "-", "E"])
@pytest.mark.parametrize("others", ["t", "x", "-", "E"])
@pytest.mark.parametrize("read", ["r", "-"])
@pytest.mark.parametrize("write", ["w", "-"])
def test_parse_unix_mode(owner, group, others, read, write):
    s = f"{read}{write}{owner}{read}{write}{group}{read}{write}{others}"
    if "E" in {owner, group, others}:
        with pytest.raises(ValueError):
            aioftp.Client.parse_unix_mode(s)
    else:
        assert isinstance(aioftp.Client.parse_unix_mode(s), int)


def test_parse_list_line_failed():
    with pytest.raises(ValueError):
        aioftp.Client(encoding="utf-8").parse_list_line(b"what a hell?!")


def test_reprs_works():
    repr(aioftp.Throttle())
    repr(aioftp.Permission())
    repr(aioftp.User())


def test_throttle_reset():
    t = aioftp.Throttle(limit=1, reset_rate=1)
    t.append(b"-" * 3, 0)
    assert t._start == 0
    assert t._sum == 3
    t.append(b"-" * 3, 2)
    assert t._start == 2
    assert t._sum == 4


def test_permission_is_parent():
    p = aioftp.Permission("/foo/bar")
    assert p.is_parent(pathlib.PurePosixPath("/foo/bar/baz"))
    assert not p.is_parent(pathlib.PurePosixPath("/bar/baz"))


def test_server_mtime_build():
    now = datetime.datetime(year=2002, month=1, day=1).timestamp()
    past = datetime.datetime(year=2001, month=1, day=1).timestamp()
    b = aioftp.Server.build_list_mtime
    assert b(now, now) == "Jan  1 00:00"
    assert b(past, now) == "Jan  1  2001"


@pytest.mark.asyncio
async def test_get_paths_windows_traverse():
    base_path = pathlib.PureWindowsPath("C:\\ftp")
    user = aioftp.User()
    user.base_path = base_path
    connection = aioftp.Connection(
        current_directory=pathlib.PurePosixPath("/"),
        user=user,
        path_io=aioftp.MemoryPathIO(),
    )

    real, virtual = aioftp.Server.get_paths(
        connection,
        pathlib.PurePosixPath("/..\\admin\\secret.txt"),
    )
    assert virtual == pathlib.PurePosixPath("/")
    assert real == base_path

    # memory path io can't resolve "..", so the path is not trusted
    real, virtual = aioftp.Server.get_paths(
        connection,
        pathlib.PurePosixPath("foo\\bar\\..\\admin\\secret.txt"),
    )
    assert virtual == pathlib.PurePosixPath("/")
    assert real == base_path

    real, virtual = aioftp.Server.get_paths(
        connection,
        pathlib.PurePosixPath("/C:\\x"),
    )
    assert virtual == pathlib.PurePosixPath("/")
    assert real == base_path

    with patch("os.name", "nt"):
        origin = pathlib.PurePosixPath("/PaTh. /FiLe.TxT..  ..")
        real, virtual = aioftp.Server.get_paths(
            connection,
            origin,
        )
        print(real, virtual)
        assert virtual == pathlib.PurePosixPath("/path/file.txt")
        assert real.parts == base_path.parts + origin.parts[1:]


@pytest.mark.parametrize(
    "path",
    [
        "/secret.txt::$DATA",
        "/secret.txt:stream",
        "/private::$INDEX_ALLOCATION/secret.txt",
        "/x/C:../C:../admin/secret.txt",
    ],
)
@pytest.mark.asyncio
async def test_get_paths_windows_colon(path):
    base_path = pathlib.PureWindowsPath("C:\\ftp")
    user = aioftp.User()
    user.base_path = base_path
    connection = aioftp.Connection(
        current_directory=pathlib.PurePosixPath("/"),
        user=user,
        path_io=aioftp.MemoryPathIO(),
    )
    with patch("os.name", "nt"):
        real, virtual = aioftp.Server.get_paths(connection, path)
    assert virtual == pathlib.PurePosixPath("/")
    assert real == base_path


def make_real_connection(base_path, **kwargs):
    return aioftp.Connection(
        current_directory=pathlib.PurePosixPath("/"),
        user=aioftp.User(base_path=base_path, **kwargs),
        path_io=aioftp.PathIO(),
    )


def make_link(link, target):
    try:
        link.symlink_to(target, target_is_directory=target.is_dir())
    except OSError:
        pytest.skip("can't create links here")


@pytest.mark.asyncio
async def test_get_paths_real_path(tmp_path):
    base_path = tmp_path / "base"
    (base_path / "foo").mkdir(parents=True)
    connection = make_real_connection(base_path)
    real, virtual = aioftp.Server.get_paths(connection, "/foo/bar/../baz.txt")
    assert virtual == pathlib.PurePosixPath("/foo/baz.txt")
    assert real == base_path.resolve() / "foo" / "baz.txt"


@pytest.mark.asyncio
async def test_get_paths_base_path_is_link(tmp_path):
    (tmp_path / "data" / "foo").mkdir(parents=True)
    make_link(tmp_path / "base", tmp_path / "data")
    connection = make_real_connection(tmp_path / "base")
    real, virtual = aioftp.Server.get_paths(connection, "/foo")
    assert virtual == pathlib.PurePosixPath("/foo")
    assert real == (tmp_path / "data" / "foo").resolve()


@pytest.mark.parametrize(
    "path",
    [
        "/dir_link",
        "/dir_link/secret.txt",
        "/dir_link/new.txt",
        "/file_link",
        "/broken_link",
    ],
)
@pytest.mark.asyncio
async def test_get_paths_link_out_of_base_path(tmp_path, path):
    base_path = tmp_path / "base"
    base_path.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("secret")
    make_link(base_path / "dir_link", outside)
    make_link(base_path / "file_link", outside / "secret.txt")
    make_link(base_path / "broken_link", outside / "new.txt")
    connection = make_real_connection(base_path)
    real, virtual = aioftp.Server.get_paths(connection, path)
    assert virtual == pathlib.PurePosixPath("/")
    assert real == base_path


@pytest.mark.asyncio
async def test_get_paths_link_to_denied_directory(tmp_path):
    base_path = tmp_path / "base"
    (base_path / "private").mkdir(parents=True)
    (base_path / "public").mkdir()
    make_link(base_path / "public" / "link", base_path / "private")
    permissions = [
        aioftp.Permission("/"),
        aioftp.Permission("/private", readable=False, writable=False),
    ]
    connection = make_real_connection(base_path, permissions=permissions)
    real, virtual = aioftp.Server.get_paths(connection, "/public/link/secret.txt")
    assert virtual == pathlib.PurePosixPath("/private/secret.txt")
    assert real == base_path.resolve() / "private" / "secret.txt"
    assert not await connection.user.is_path_readable(virtual)


@pytest.mark.skipif(os.name != "nt", reason="names, which only windows understands")
@pytest.mark.parametrize(
    ("path", "same_file"),
    [
        ("/PRIVATE FOLDER/SECRET.TXT", True),
        ("/private folder./secret.txt", True),
        ("/private folder\\secret.txt", True),
        ("/private folder::$INDEX_ALLOCATION/secret.txt", True),
        ("/private folder/secret.txt::$DATA", True),
        ("/private folder/secret.txt:stream", False),
        ("/x/{drive}../{drive}../outside/secret.txt", False),
        ("/..\\outside\\secret.txt", False),
        ("/{outside}\\secret.txt", False),
    ],
)
@pytest.mark.asyncio
async def test_get_paths_windows_real_path(tmp_path, path, same_file):
    base_path = tmp_path / "base"
    (base_path / "private folder").mkdir(parents=True)
    (base_path / "private folder" / "secret.txt").write_text("secret")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("secret")
    connection = make_real_connection(base_path)
    path = path.format(drive=base_path.resolve().drive, outside=outside)
    real, virtual = aioftp.Server.get_paths(connection, path)
    if same_file:
        assert virtual == pathlib.PurePosixPath("/private folder/secret.txt")
        assert real == base_path.resolve() / "private folder" / "secret.txt"
    else:
        assert virtual == pathlib.PurePosixPath("/")
        assert real == base_path


@pytest.mark.skipif(os.name != "nt", reason="names, which only windows understands")
@pytest.mark.asyncio
async def test_get_paths_windows_short_name(tmp_path):
    import ctypes

    base_path = tmp_path / "base"
    (base_path / "private folder").mkdir(parents=True)
    buffer = ctypes.create_unicode_buffer(1024)
    ctypes.windll.kernel32.GetShortPathNameW(str(base_path / "private folder"), buffer, 1024)
    short_name = pathlib.Path(buffer.value).name
    if short_name == "private folder":
        pytest.skip("no short names on this disk")
    connection = make_real_connection(base_path)
    real, virtual = aioftp.Server.get_paths(connection, f"/{short_name}/secret.txt")
    assert virtual == pathlib.PurePosixPath("/private folder/secret.txt")
    assert real == base_path.resolve() / "private folder" / "secret.txt"


@pytest.mark.asyncio
async def test_maybe_sanitize_windows_path():
    with patch("os.name", "nt"):
        p = pathlib.PurePosixPath("/a/../B/c")
        assert aioftp.maybe_sanitize_windows_path(p) == pathlib.PurePosixPath("/a/../b/c")
        p = pathlib.PurePosixPath("/PaTh. /FiLe.TxT..  ..")
        assert aioftp.maybe_sanitize_windows_path(p) == pathlib.PurePosixPath("/path/file.txt")

    p = pathlib.PurePosixPath("/a/../B/c")
    assert aioftp.maybe_sanitize_windows_path(p) == p
    p = pathlib.PurePosixPath("/PaTh. /FiLe.TxT..  ..")
    assert aioftp.maybe_sanitize_windows_path(p) == p
