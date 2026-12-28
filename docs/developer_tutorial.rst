.. developer_tutorial:

Developer tutorial
==================

Both, client and server classes are inherit-minded when created. So, you need
to inherit class and override and/or add methods to bring your functionality.

Client
------

For simple commands, which requires no extra connection, realization of new
method is pretty simple. You just need to use :py:meth:`aioftp.Client.command`
(or even don't use it). For example, lets realize «NOOP» command, which do
nothing:

::

    class MyClient(aioftp.Client):
        async def noop(self):
            await self.command("NOOP", "2xx")

Lets take a look to a more complex example. Say, we want to collect some data
via extra connection. For this one you need one of «extra connection» methods:
:py:meth:`aioftp.Client.download_stream`,
:py:meth:`aioftp.Client.upload_stream`, :py:meth:`aioftp.Client.append_stream`
or (for more complex situations) :py:meth:`aioftp.Client.get_stream`
Here we implements some «COLL x» command. I don't know why, but it
retrieve some data via extra connection. And the size of data is equal to «x».

::

    class MyClient(aioftp.Client):

        async def collect(self, count):
            collected = []
            async with self.get_stream("COLL " + str(count), "1xx") as stream:
                async for block in stream.iter_by_block(8):
                    i = int.from_bytes(block, "big")
                    print("received:", block, i)
                    collected.append(i)
            return collected

Client retrieve passive (or active in future versions) via `get_stream` and
read blocks of data until connection is closed. Then finishing stream and
return result. Most of client functions (except low-level from BaseClient)
are made in pretty same manner. It is a good idea you to see source code of
:py:class:`aioftp.Client` in client.py to see when and why this or that
techniques used.

Server
------

Server class based on dispatcher, which wait for result of tasks via
:py:meth:`asyncio.wait`. Tasks are different: command-reader, result-writer,
commander-action. FTP methods dispatched by name.

Lets say we want implement «NOOP» command for server again:

::

    class MyServer(aioftp.Server):

        async def noop(self, connection, rest):
            connection.response("200", "boring")
            return True

What we have here? Dispatcher calls our method with some arguments:

* `connection` is state of connection, this can hold and wait for futures.
  There many connection values you can interest in: addresses, throttles,
  timeouts, response, etc. You can add your own flags and values
  to the «connection» and edit the existing ones of course. It's better to see
  source code of server, cause connection is heart of dispatcher ↔ task and
  task ↔ task interaction and state container.
* `rest`: rest part of command string

There is some decorators, which can help for routine checks: is user logged,
can he read/write this path, etc.
:py:class:`aioftp.ConnectionConditions`
:py:class:`aioftp.PathConditions`
:py:class:`aioftp.PathPermissions`

Path abstraction layer
----------------------

Since file io is blocking and aioftp tries to be non-blocking ftp library, we
need some abstraction layer for filesystem operations. That is why pathio
exists. If you want to create your own pathio, then you should inherit
:py:class:`aioftp.AbstractPathIO` and override it methods.

User Manager
------------

User manager purpose is to split retrieving user information from network or
database and server logic. You can create your own user manager by inherit
:py:class:`aioftp.AbstractUserManager` and override it methods. The new user
manager should be passed to server as `users` argument when initialize server.
