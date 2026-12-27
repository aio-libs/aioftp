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
