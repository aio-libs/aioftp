.. server_api:

Server API
==========

.. autoclass :: aioftp.Server
    :members: start, close, serve_forever, run
    :show-inheritance:

.. autofunction :: aioftp.server.abortable

.. autoclass :: aioftp.User
    :members:

.. autoclass :: aioftp.Permission
    :members:

.. autoclass :: aioftp.AbstractUserManager
    :members:
    :exclude-members: GetUserResponse

.. autoclass :: aioftp.server.MemoryUserManager
    :members:

.. autoclass :: aioftp.Connection
    :members:
    :show-inheritance:

.. autoclass :: aioftp.AvailableConnections
    :members:

.. autoclass :: aioftp.ConnectionConditions
    :members:

.. autoclass :: aioftp.PathConditions
    :members:

.. autoclass :: aioftp.PathPermissions
    :members:
