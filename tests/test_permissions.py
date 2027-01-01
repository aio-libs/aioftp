import asyncio
import pathlib
from unittest.mock import patch

import pytest

import aioftp


@pytest.mark.asyncio
async def test_permission_denied(
    pair_factory,
    Server,
    expect_codes_in_exception,
):
    s = Server(
        [
            aioftp.User(permissions=[aioftp.Permission(writable=False)]),
        ],
    )
    async with pair_factory(None, s) as pair:
        with expect_codes_in_exception("550"):
            await pair.client.make_directory("foo")


@pytest.mark.asyncio
async def test_permission_overriden(pair_factory, Server):
    s = Server(
        [
            aioftp.User(
                permissions=[
                    aioftp.Permission("/", writable=False),
                    aioftp.Permission("/foo"),
                ],
            ),
        ],
    )
    async with pair_factory(None, s) as pair:
        await pair.client.make_directory("foo")
        await pair.client.remove_directory("foo")


class PathPermissionsServer(aioftp.Server):
    """Server with a command requiring *both* read and write permission."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.commands_mapping["rwok"] = self.rwok

    @aioftp.ConnectionConditions(aioftp.ConnectionConditions.login_required)
    @aioftp.PathPermissions(
        aioftp.PathPermissions.readable,
        aioftp.PathPermissions.writable,
    )
    async def rwok(self, connection, rest):
        connection.response("200", "ok")
        return True


@pytest.mark.asyncio
async def test_every_requested_permission_is_checked(
    pair_factory,
    Server,
    expect_codes_in_exception,
):
    """Each permission of a multi-permission decorator must be enforced.

    The readable check passes, so a short-circuiting implementation never
    reaches the writable one and wrongly runs the handler.
    """
    s = Server(
        [
            aioftp.User(permissions=[aioftp.Permission(writable=False)]),
        ],
    )
    async with pair_factory(
        None,
        s,
        server_factory=PathPermissionsServer,
    ) as pair:
        with expect_codes_in_exception("550"):
            await pair.client.command("RWOK /foo", "200")


@pytest.mark.asyncio
async def test_every_requested_permission_is_granted(
    pair_factory,
    Server,
):
    s = Server([aioftp.User(permissions=[aioftp.Permission()])])
    async with pair_factory(
        None,
        s,
        server_factory=PathPermissionsServer,
    ) as pair:
        await pair.client.command("RWOK /foo", "200")


def test_path_permissions_requires_permissions():
    with pytest.raises(ValueError):
        aioftp.PathPermissions()


@pytest.mark.asyncio
async def test_rename_from_is_dropped_on_user(
    pair_factory,
    expect_codes_in_exception,
):
    """`RNFR` state must not survive a `USER` command.

    It holds a real path resolved and authorized against the previous user.
    """
    async with pair_factory() as pair:
        await pair.make_server_files("foo.txt")
        await pair.client.command("RNFR foo.txt", "350")
        await pair.client.login()
        with expect_codes_in_exception("503"):
            await pair.client.command("RNTO bar.txt", "250")
        assert await pair.server_paths_exists("foo.txt")
        assert await pair.server_paths_exists("bar.txt") is False


def hidden_subpath_user():
    """User, who is allowed to read "/", but not "/secret"."""
    return aioftp.User(
        permissions=[
            aioftp.Permission("/"),
            aioftp.Permission("/secret", readable=False),
        ],
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("raw_command", ["MLSD", "LIST"])
async def test_list_hides_unreadable_paths(pair_factory, Server, raw_command):
    s = Server([hidden_subpath_user()])
    async with pair_factory(None, s) as pair:
        await pair.make_server_files("public/data.txt", "secret/data.txt", size=1)
        files = await pair.client.list(raw_command=raw_command)
        assert [path for path, _ in files] == [pathlib.PurePosixPath("public")]


@pytest.mark.asyncio
async def test_list_unreadable_path_denied(
    pair_factory,
    Server,
    expect_codes_in_exception,
):
    s = Server([hidden_subpath_user()])
    async with pair_factory(None, s) as pair:
        await pair.make_server_files("secret/data.txt", size=1)
        with expect_codes_in_exception("550"):
            await pair.client.list("secret")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("permissions", "code"),
    [
        ([aioftp.Permission("/")], "200"),
        ([aioftp.Permission("/", readable=False)], "550"),
        ([aioftp.Permission("/", writable=False)], "550"),
    ],
)
async def test_path_permissions_checks_every_permission(
    pair_factory,
    Server,
    permissions,
    code,
):
    class CustomServer(aioftp.Server):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.commands_mapping["custom"] = self.custom

        @aioftp.ConnectionConditions(aioftp.ConnectionConditions.login_required)
        @aioftp.PathPermissions(
            aioftp.PathPermissions.readable,
            aioftp.PathPermissions.writable,
        )
        async def custom(self, connection, rest):
            connection.response("200", "")
            return True

    s = Server([aioftp.User(permissions=permissions)])
    async with pair_factory(None, s, server_factory=CustomServer) as pair:
        await pair.client.command("custom /foo", code)


@pytest.mark.asyncio
async def test_default_permissions_allow_everything():
    user = aioftp.User()
    permission = await user.get_permissions(pathlib.PurePosixPath("/foo/bar"))
    assert permission.readable
    assert permission.writable


@pytest.mark.asyncio
async def test_uncovered_path_denied():
    user = aioftp.User(permissions=[aioftp.Permission("/foo")])
    permission = await user.get_permissions(pathlib.PurePosixPath("/foo/bar"))
    assert permission.readable
    assert permission.writable
    permission = await user.get_permissions(pathlib.PurePosixPath("/bar"))
    assert not permission.readable
    assert not permission.writable


@pytest.mark.asyncio
async def test_uncovered_path_denied_on_server(
    pair_factory,
    Server,
    expect_codes_in_exception,
):
    s = Server([aioftp.User(permissions=[aioftp.Permission("/foo")])])
    async with pair_factory(None, s) as pair:
        await pair.client.make_directory("/foo/bar")
        with expect_codes_in_exception("550"):
            await pair.client.make_directory("/bar")


class SlowExistsMemoryPathIO(aioftp.MemoryPathIO):
    async def exists(self, path):
        await asyncio.sleep(0.05)
        return await super().exists(path)


@pytest.mark.asyncio
async def test_pipelined_user_does_not_change_pending_command_permissions(
    pair_factory,
    Server,
):
    s = Server(
        [
            aioftp.User(
                "foo",
                "bar",
                permissions=[
                    aioftp.Permission("/", readable=False, writable=False),
                    aioftp.Permission("/foo"),
                ],
            ),
            aioftp.User(
                permissions=[
                    aioftp.Permission("/", readable=False, writable=False),
                    aioftp.Permission("/anon", writable=False),
                ],
            ),
        ],
        path_io_factory=SlowExistsMemoryPathIO,
    )
    async with pair_factory(None, s, logged=False) as pair:
        await pair.client.login("foo", "bar")
        await pair.make_server_files("/foo/secret.txt")
        await pair.client.login()
        reader, writer = await pair.client.get_passive_connection()
        await pair.client.stream.write(b"DELE /foo/secret.txt\r\nUSER foo\r\n")
        codes = {(await pair.client.parse_response())[0] for _ in range(2)}
        writer.close()
        assert codes == {"550", "331"}
        await pair.client.command("PASS bar", "230")
        assert await pair.server_paths_exists("/foo/secret.txt")


@pytest.mark.asyncio
async def test_windows_mixed_case_permission():
    with patch("os.name", "nt"):
        permissions = [aioftp.Permission("/"), aioftp.Permission("/Hidden", readable=False)]
    user = aioftp.User(permissions=permissions)
    with patch("os.name", "nt"):
        assert not await user.is_path_readable(pathlib.PurePosixPath("/Hidden"))
