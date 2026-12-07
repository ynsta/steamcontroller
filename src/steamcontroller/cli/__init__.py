# The MIT License (MIT)
#
# Copyright (c) 2015 Stany MARCEL <stanypub@gmail.com>
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in
# all copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
# THE SOFTWARE.

"""Command line tools and shared daemon launcher."""

import argparse
import contextlib
import gc

from steamcontroller import SteamController
from steamcontroller.daemon import Daemon


def run_daemon_cli(description, evminit, keep_alive=False):
    """Parse start|stop|restart|debug [-i INDEX] and drive a SteamController daemon.

    evminit: function returning a configured EventMapper
    keep_alive: wait for the controller instead of exiting when it disconnects
    """

    def run_once():
        evm = evminit()
        sc = SteamController(callback=evm.process, keep_alive=keep_alive)
        sc.run()
        del sc
        del evm
        gc.collect()

    class SCDaemon(Daemon):
        def run(self):
            run_once()

    parser = argparse.ArgumentParser(description=description)
    parser.add_argument('command', choices=['start', 'stop', 'restart', 'debug'])
    parser.add_argument('-i', '--index', type=int, choices=[0, 1, 2, 3], default=None)
    args = parser.parse_args()

    if args.index is not None:
        daemon = SCDaemon(f'/tmp/steamcontroller{args.index:d}.pid')
    else:
        daemon = SCDaemon('/tmp/steamcontroller.pid')

    if args.command == 'start':
        daemon.start()
    elif args.command == 'stop':
        daemon.stop()
    elif args.command == 'restart':
        daemon.restart()
    elif args.command == 'debug':
        with contextlib.suppress(KeyboardInterrupt):
            run_once()
