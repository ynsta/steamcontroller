"""Generic Linux daemon base class"""

# Adapted from http://www.jejik.com/files/examples/daemon3x.py
# Thanks to the original author

import atexit
import gc
import os
import signal
import sys
import syslog
import time
import traceback

import psutil


def _prog_name():
    return os.path.basename(sys.argv[0])


def _read_pid(pidfile):
    try:
        with open(pidfile) as pidf:
            return int(pidf.read().strip())
    except (OSError, ValueError):
        return None


class Daemon:
    """A generic daemon class.

    Usage: subclass the daemon class and override the run() method."""

    def __init__(self, pidfile):
        self.pidfile = pidfile

    def daemonize(self):
        """Daemonize class. UNIX double fork mechanism."""
        try:
            pid = os.fork()
            if pid > 0:
                # Exit first parent
                sys.exit(0)
        except OSError as err:
            sys.stderr.write(f'fork #1 failed: {err}\n')
            sys.exit(1)

        # Decouple from parent environment
        os.chdir('/')
        os.setsid()
        os.umask(0o022)

        # Do second fork
        try:
            pid = os.fork()
            if pid > 0:
                # Exit from second parent
                sys.exit(0)
        except OSError as err:
            sys.stderr.write(f'fork #2 failed: {err}\n')
            sys.exit(1)

        # Redirect standard file descriptors
        sys.stdout.flush()
        sys.stderr.flush()
        with open(os.devnull) as stdi, open(os.devnull, 'a+') as stdo:
            os.dup2(stdi.fileno(), sys.stdin.fileno())
            os.dup2(stdo.fileno(), sys.stdout.fileno())
            os.dup2(stdo.fileno(), sys.stderr.fileno())

        # Write pidfile
        atexit.register(self.delpid)
        # Exit through SystemExit on SIGTERM so atexit and finally blocks run
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))

        with open(self.pidfile, 'w+') as pidf:
            pidf.write(f'{os.getpid()}\n')

    def delpid(self):
        """Delete pid file"""
        if os.path.exists(self.pidfile):
            os.remove(self.pidfile)

    def start(self):
        """Start the daemon."""
        # Check for a pidfile to see if the daemon is already running
        pid = _read_pid(self.pidfile)
        if pid and psutil.pid_exists(pid):
            sys.stderr.write(f'pidfile {self.pidfile} already exist. Daemon already running?\n')
            sys.exit(1)
        if os.path.exists(self.pidfile):
            sys.stderr.write(f'removing stale pidfile {self.pidfile}\n')
            os.remove(self.pidfile)

        # Start the daemon
        self.daemonize()
        syslog.syslog(syslog.LOG_INFO, f'{_prog_name()}: started')
        while True:
            # Check if Steam is running
            if not any(p.info['name'] == 'steam' for p in psutil.process_iter(['name'])):
                try:
                    self.run()
                except Exception as err:
                    syslog.syslog(syslog.LOG_ERR, f'{_prog_name()}: {err!s}')
                    syslog.syslog(syslog.LOG_ERR, traceback.format_exc())
                    gc.collect()
            else:
                syslog.syslog(syslog.LOG_INFO, f'{_prog_name()}: steam client is running')
            time.sleep(2)

    def stop(self):
        """Stop the daemon."""
        pid = _read_pid(self.pidfile)
        if not pid:
            sys.stderr.write(f'pidfile {self.pidfile} does not exist. Daemon not running?\n')
            return  # Not an error in a restart

        # Try killing the daemon process until it is gone
        try:
            while True:
                os.kill(pid, signal.SIGTERM)
                time.sleep(0.1)
        except ProcessLookupError:
            if os.path.exists(self.pidfile):
                os.remove(self.pidfile)
        except OSError as err:
            print(err)
            sys.exit(1)
        syslog.syslog(syslog.LOG_INFO, f'{_prog_name()}: stopped')

    def restart(self):
        """Restart the daemon."""
        self.stop()
        self.start()

    def run(self):
        """You should override this method when you subclass Daemon.

        It will be called after the process has been daemonized by start() or restart().
        """
