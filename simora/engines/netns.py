# Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
"""A network of its own for esp-emulator (Linux): the scenario's services at the fixed guest addresses, and nothing else.

esp-emulator puts the firmware's connections out as host sockets and cannot map a guest address to a host port. So it runs in a
network namespace (unprivileged: a user namespace around it) where GUEST_IP is an address of the loopback device. The firmware's
10.0.2.100:1883 is then a real listener, runs in parallel do not meet, and firmware under test cannot reach the internet.

`python netns.py FD IP TCP_PORTS UDP_PORTS RESOLV -- command ...` sets the namespace up, sends the listening sockets through the
unix socket FD, leaves a child that hands out more sockets of the namespace, and becomes the command. Class NetNs is the other end:
it carries each connection to the service's port on the host and gives datagrams to the UDP services."""
import ctypes
import fcntl
import os
import socket
import struct
import subprocess
import sys
import threading

CLONE_NEWNS, CLONE_NEWUSER, CLONE_NEWNET = 0x20000, 0x10000000, 0x40000000
MS_BIND, MS_REC, MS_PRIVATE = 0x1000, 0x4000, 0x40000
SIOCSIFFLAGS, SIOCSIFADDR, IFF_UP = 0x8914, 0x8916, 1


def _enter(ip: str, resolv: str):
    libc = ctypes.CDLL(None, use_errno=True)

    def call(name, *args):
        if getattr(libc, name)(*args):
            n = ctypes.get_errno()
            raise OSError(n, f"{name}: {os.strerror(n)}")
    uid, gid = os.getuid(), os.getgid()
    call("unshare", CLONE_NEWUSER | CLONE_NEWNET | CLONE_NEWNS)
    for name, text in (("setgroups", "deny"), ("uid_map", f"{uid} {uid} 1"), ("gid_map", f"{gid} {gid} 1")):
        with open(f"/proc/self/{name}", "w") as f:
            f.write(text)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        fcntl.ioctl(s, SIOCSIFFLAGS, struct.pack("16sH14x", b"lo", IFF_UP))
        fcntl.ioctl(s, SIOCSIFADDR, struct.pack("16sHH4s8x", b"lo:1", socket.AF_INET, 0, socket.inet_aton(ip)))
    if resolv:   # the emulator's DNS server asks who this file names
        call("mount", b"none", b"/", None, MS_REC | MS_PRIVATE, None)
        call("mount", resolv.encode(), b"/etc/resolv.conf", None, MS_BIND, None)


def main(argv: list):
    fd, ip, tcp, udp, resolv = argv[:5]
    command = argv[argv.index("--") + 1:]
    up = socket.socket(fileno=int(fd))
    try:
        _enter(ip, resolv)
        socks = []
        for kind, ports in ((socket.SOCK_STREAM, tcp), (socket.SOCK_DGRAM, udp)):
            for at in filter(None, ports.split(",")):
                host, _, port = at.rpartition(":")
                s = socket.socket(socket.AF_INET, kind)
                s.bind((host or ip, int(port)))
                if kind == socket.SOCK_STREAM:
                    s.listen(16)
                socks.append(s)
    except OSError as e:
        up.sendall(f"-{e}".encode())
        return 1
    socket.send_fds(up, [b"+"], [s.fileno() for s in socks])
    if os.fork() == 0:   # hands out sockets until the other end goes
        for s in socks:
            s.close()
        for f in (0, 1, 2):
            os.dup2(os.open(os.devnull, os.O_RDWR), f)
        while up.recv(1):
            with socket.socket() as s:
                socket.send_fds(up, [b"+"], [s.fileno()])
        os._exit(0)
    up.close()
    os.execv(command[0], command)


def _carry(a: socket.socket, b: socket.socket):
    """Everything a says goes to b; a's end of file too."""
    try:
        while data := a.recv(65536):
            b.sendall(data)
        b.shutdown(socket.SHUT_WR)
    except OSError:
        for s in (a, b):
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


def join(a: socket.socket, b: socket.socket):
    """Two connections become one."""
    for s in (a, b):
        s.settimeout(None)
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

    def both():
        t = threading.Thread(target=_carry, args=(b, a), daemon=True)
        t.start()
        _carry(a, b)
        t.join()
        a.close()
        b.close()
    threading.Thread(target=both, daemon=True).start()


class NetNs:
    """tcp: guest port (or "address:port") -> host port; udp: port -> fn(datagram) -> (answer or None); serve: host port ->
    the same port of the namespace's loopback, which the emulator forwards to a server on the device."""

    def __init__(self, command: list, ip: str, tcp: dict, udp: dict, serve=(), resolv: str = "", **popen):
        if sys.platform != "linux":
            raise OSError("the simulated Wi-Fi needs Linux (its network namespaces), or Windows with WSL2; docs/network.md, \"Wi-Fi\"")
        self.lock, self.socks = threading.Lock(), []
        self.up, theirs = socket.socketpair()
        with theirs:
            self.proc = subprocess.Popen([sys.executable, __file__, str(theirs.fileno()), ip, ",".join(map(str, tcp)),
                                          ",".join(map(str, udp)), resolv, "--", *command], pass_fds=[theirs.fileno()], **popen)
        self.up.settimeout(20)
        try:
            said, fds, _, _ = socket.recv_fds(self.up, 4096, len(tcp) + len(udp))
        except OSError as e:
            said, fds = f"-{e}".encode(), []
        if said != b"+":
            self.proc.kill()
            self.proc.wait(timeout=10)
            self.close()
            raise OSError("no network namespace for esp-emu (" + (said[1:].decode(errors="replace") or "it ended") + "); docs/network.md, \"Wi-Fi\"")
        socks = [socket.socket(fileno=fd) for fd in fds]
        for s, host in zip(socks, tcp.values()):
            self._listen(s, lambda host=host: socket.create_connection(("127.0.0.1", host), timeout=10))
        for s, fn in zip(socks[len(tcp):], udp.values()):
            self.socks.append(s)
            threading.Thread(target=self._datagrams, args=(s, fn), daemon=True).start()
        for port in serve:
            s = socket.create_server(("127.0.0.1", port))
            self._listen(s, lambda port=port: self.connect(port))

    def connect(self, port: int, timeout: float = 10) -> socket.socket:
        """A connection to 127.0.0.1:port inside."""
        with self.lock:
            self.up.sendall(b"s")
            _, fds, _, _ = socket.recv_fds(self.up, 1, 1)
        if not fds:
            raise ConnectionRefusedError("the emulator's network has gone")
        s = socket.socket(fileno=fds[0])
        s.settimeout(timeout)
        try:
            s.connect(("127.0.0.1", port))
        except OSError:
            s.close()
            raise
        return s

    def _listen(self, listener: socket.socket, there):
        self.socks.append(listener)

        def run():
            while True:
                try:
                    a, _ = listener.accept()
                except OSError:
                    return
                try:
                    join(a, there())
                except OSError:   # nobody there: the caller sees its connection closed
                    a.close()
        threading.Thread(target=run, daemon=True).start()

    @staticmethod
    def _datagrams(s: socket.socket, fn):
        while True:
            try:
                data, who = s.recvfrom(65536)
                answer = fn(data)
                if answer is not None and who:   # no address: the socket was closed
                    s.sendto(answer[0] if isinstance(answer, tuple) else answer, who)
            except OSError:
                return

    def close(self):
        for s in self.socks:
            try:
                s.shutdown(socket.SHUT_RDWR)   # wakes the thread in accept() or recvfrom()
            except OSError:
                pass
            s.close()
        self.up.close()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
