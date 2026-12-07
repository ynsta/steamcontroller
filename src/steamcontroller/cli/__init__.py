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
import os
import sys

from steamcontroller import SteamController
from steamcontroller.daemon import Daemon


def run_convert_cli(prog, description, convert, src_kind, dst_kind):
    """Command line for a stream converter: ``convert(input_stream) -> str``"""
    parser = argparse.ArgumentParser(prog=prog, description=description)
    parser.add_argument('-i', '--input', help=f'input {src_kind} file (stdin if not specified)')
    parser.add_argument('-o', '--output', help=f'output {dst_kind} file (stdout if not specified)')
    args = parser.parse_args()

    with contextlib.ExitStack() as stack:
        src = stack.enter_context(open(args.input)) if args.input else sys.stdin
        result = convert(src)
        dst = stack.enter_context(open(args.output, 'w')) if args.output else sys.stdout
        dst.write(result)


def default_pidfile(index=None):
    """Pid file in /run for root, in $XDG_RUNTIME_DIR (or /tmp) otherwise"""
    directory = '/run' if os.geteuid() == 0 else os.environ.get('XDG_RUNTIME_DIR') or '/tmp'
    suffix = '' if index is None else str(index)
    return os.path.join(directory, f'steamcontroller{suffix}.pid')


def run_daemon_cli(description, evminit, keep_alive=False):
    """Parse start|stop|restart|debug [-i INDEX] and drive a SteamController daemon.

    evminit: function returning a configured EventMapper
    keep_alive: wait for the controller instead of exiting when it disconnects
    """

    def run_once():
        evm = evminit()
        sc = SteamController(callback=evm.process, keep_alive=keep_alive)
        try:
            sc.run()
        finally:
            sc.close()
        del sc
        del evm
        gc.collect()

    class SCDaemon(Daemon):
        def run(self):
            run_once()

    parser = argparse.ArgumentParser(description=description)
    parser.add_argument('command', choices=['start', 'stop', 'restart', 'debug'])
    parser.add_argument(
        '-i',
        '--index',
        type=int,
        choices=[0, 1, 2, 3],
        default=None,
        help='daemon instance number, to run one daemon per controller',
    )
    args = parser.parse_args()

    daemon = SCDaemon(default_pidfile(args.index))

    if args.command == 'start':
        daemon.start()
    elif args.command == 'stop':
        daemon.stop()
    elif args.command == 'restart':
        daemon.restart()
    elif args.command == 'debug':
        with contextlib.suppress(KeyboardInterrupt):
            run_once()
