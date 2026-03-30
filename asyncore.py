"""
Simple asyncore backport for Python 3.13+.
asyncore was removed from the standard library in Python 3.13.
"""

import os
import select
import socket
import sys
import time
import traceback
from collections import defaultdict


class file_dispatcher:
    """Base class for file descriptor-based dispatchers (asyncore compatibility)."""

    debug = 0
    map = {}
    _close_list = []

    def __init__(self, fd=None, map=None):
        if map is None:
            map = self.map
        self._file_obj = fd
        self._sock = fd
        self._rdata = b''
        self._wdata = b''
        self.connected = True
        self.connecting = False
        if fd is not None:
            self.connect(fd)

    def connect(self, fd):
        self._sock = fd
        self._file_obj = fd
        self.connected = True
        self.connecting = False

    def close(self):
        self.connected = False
        self.connecting = False
        if self._sock is not None:
            try:
                if hasattr(self._sock, 'close'):
                    self._sock.close()
            except:
                pass
            self._sock = None
            self._file_obj = None

    def fileno(self):
        if self._sock is None:
            raise ValueError("socket not set")
        if hasattr(self._sock, 'fileno'):
            return self._sock.fileno()
        return self._sock

    def readable(self):
        return True

    def writable(self):
        return bool(self._wdata)

    def handle_connect(self):
        pass

    def handle_read(self):
        pass

    def handle_write(self):
        pass

    def handle_expt(self):
        pass

    def handle_close(self):
        pass

    def handle_error(self):
        if self.debug:
            traceback.print_exc()

    def handle(self):
        try:
            if self.readable():
                self._read_event()
            if self.writable():
                self._write_event()
        except:
            self.handle_error()

    def _read_event(self):
        try:
            self.handle_read()
        except:
            self.handle_error()

    def _write_event(self):
        try:
            self.handle_write()
        except:
            self.handle_error()

    def send(self, data):
        if not self.connected:
            raise OSError("socket is not connected")
        if self.connecting:
            self._wdata += data
            return len(data)
        try:
            return self._sock.send(data)
        except BlockingIOError:
            self._wdata += data
            return 0

    def recv(self, bufsize):
        if not self.connected:
            raise OSError("socket is not connected")
        try:
            return self._sock.recv(bufsize)
        except BlockingIOError:
            return b''


class dispatcher(file_dispatcher):
    """Base class for dispatching I/O events (asyncore compatibility)."""

    @property
    def socket(self):
        """Get the socket object (asyncore compatibility)."""
        return self._sock

    def create_socket(self, family, type, proto=0):
        """Create a socket (asyncore compatibility)."""
        sock = socket.socket(family, type, proto)
        sock.setblocking(False)
        self._sock = sock
        self._file_obj = sock
        return sock

    def bind(self, address):
        """Bind the socket to an address."""
        if self._sock is not None:
            self._sock.bind(address)

    def listen(self, backlog=5):
        """Start listening for connections."""
        if self._sock is not None:
            self._sock.listen(backlog)

    def accept(self):
        """Accept a connection."""
        if self._sock is not None:
            return self._sock.accept()

    def sendto(self, data, address):
        """Send data to an address (UDP)."""
        if self._sock is not None:
            return self._sock.sendto(data, address)

    def recvfrom(self, bufsize):
        """Receive data from an address (UDP)."""
        if self._sock is not None:
            return self._sock.recvfrom(bufsize)

    def setsockopt(self, level, optname, value):
        """Set a socket option."""
        if self._sock is not None:
            self._sock.setsockopt(level, optname, value)

    def shutdown(self, how):
        """Shutdown the socket."""
        if self._sock is not None:
            self._sock.shutdown(how)


# Alias for compatibility
Dispatcher = dispatcher


class DispatcherMixIn:
    """Mixin class for socket-based dispatchers."""

    def __init__(self, *args, **kwargs):
        self._sock = None
        self._file_obj = None
        self._rdata = b''
        self._wdata = b''
        self.connected = False
        self.connecting = False
        super().__init__(*args, **kwargs)


def read(readables, timeout=None):
    """Read from a list of file descriptors."""
    if not readables:
        return []
    try:
        ready, _, _ = select.select(readables, [], [], timeout)
        return ready
    except select.error:
        return []


def write(writables, timeout=None):
    """Write to a list of file descriptors."""
    if not writables:
        return []
    try:
        _, ready, _ = select.select([], writables, [], timeout)
        return ready
    except select.error:
        return []


def readwrite(readables, writables, timeout=None):
    """Read/write from/to a list of file descriptors."""
    try:
        r, w, _ = select.select(readables, writables, [], timeout)
        return r, w
    except select.error:
        return [], []


class SocketType:
    """Simple socket type wrapper."""
    pass


def loop(timeout=30, use_poll=False, count=0):
    """Main event loop."""
    import time as time_module
    start = time_module.time()
    while True:
        if count > 0:
            count -= 1
            if count == 0:
                break
        if timeout is not None:
            elapsed = time_module.time() - start
            if elapsed >= timeout:
                break
        handle_events()
        time_module.sleep(0.01)


def handle_events():
    """Handle all pending events."""
    for fd, obj in list(Dispatcher.map.items()):
        try:
            obj.handle()
        except:
            obj.handle_error()


def close_all():
    """Close all dispatchers."""
    for obj in list(Dispatcher.map.values()):
        obj.close()
    Dispatcher.map.clear()


def debug(flag=1):
    """Enable/disable debug mode."""
    Dispatcher.debug = flag


class WaitableEvent:
    """Simple waitable event for synchronization."""

    def __init__(self):
        self._flag = False
        self._waiters = []

    def set(self):
        self._flag = True
        for waiter in self._waiters:
            waiter.set()

    def clear(self):
        self._flag = False

    def is_set(self):
        return self._flag

    def wait(self, timeout=None):
        if self._flag:
            return True
        import time
        start = time.time()
        while not self._flag:
            if timeout is not None:
                elapsed = time.time() - start
                if elapsed >= timeout:
                    return False
            time.sleep(0.01)
        return True


def _get_event_loop():
    """Get the event loop (asyncio compatibility)."""
    try:
        import asyncio
        return asyncio.get_event_loop()
    except:
        return None


__all__ = [
    'Dispatcher',
    'dispatcher',
    'DispatcherMixIn',
    'file_dispatcher',
    'read',
    'write',
    'readwrite',
    'loop',
    'handle_events',
    'close_all',
    'debug',
    'WaitableEvent',
    '_get_event_loop',
]