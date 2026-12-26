#!/usr/bin/env python3
"""A pretend RT95 on a virtual serial cable, to try the app without a radio.

    fake_radio.py LINK MODE_FILE FLASH_OUT [SPEED]

LINK becomes a serial port to give to the app (RT95_PORT=LINK). MODE_FILE holds one word and can be changed at any time:
  normal | update | off | old (a first-version RT95) | nak:N | silent:N (block N fails, always) | pull:N (cable pulled at block N)
  badsum (on normally, but every read of its memory comes back damaged) | stuck (on normally, takes a write but forgets it)
It answers only at the right baud rate, echoes like the one-wire cable, and saves what was written to FLASH_OUT.
On normally it also has a memory with the settings block at 0x3200 (volume, sounds) that can be read and written. It keeps what is
written until this program ends, and prints it.
"""
import fcntl, os, pty, select, struct, sys, time, tty

link, modefile, out = sys.argv[1:4]
speed = float(sys.argv[4]) if len(sys.argv) > 4 else 1.0
BASE = 0x08002000


memory = bytearray(b'\xff' * 0x8000)
# Like a radio in use: the block at 0x3200. Byte 0 volume 3, byte 3 the colour style 2 with SCI-FI and everything on
memory[0x3200:0x3210] = bytes([3, 4, 1, 2, 4, 4, 30, 0, 1, 1, 0, 0, 1, 3, 3, 0])


def settings(b):
    v = b[3] % 200
    return 'volume %d, start-up sound %s, transfer %s, key beeps %s, colour %d (bytes: %s)' % (
        b[0] & 7, 'off' if v // 50 % 2 else 'on', ['SCI-FI', 'BLIPS', 'SCALE', 'PACKETS', 'OFF'][v // 10 % 5], 'off' if v // 100 else 'on', v % 10, b.hex(' '))


def new_port():
    m, s = pty.openpty()
    tty.setraw(s)
    if os.path.islink(link):
        os.remove(link)
    os.symlink(os.ttyname(s), link)
    return m, s


def mode():
    try:
        return open(modefile).read().strip()
    except OSError:
        return 'off'


def baud_of(fd):
    # TCGETS2: the only call that also reports speeds set by number
    return struct.unpack_from('<I', fcntl.ioctl(fd, 0x802C542A, bytes(44)), 40)[0]


m, s = new_port()
flash = bytearray(b'\xff' * 0x1E000)
buf = b''
pc = False
deaf = 0
blocks = 0
print('ready', os.readlink(link), flush=True)
while True:
    r, _, _ = select.select([m], [], [], 0.05)
    now = mode()
    if not r:
        continue
    try:
        got = os.read(m, 4096)
    except OSError:
        time.sleep(0.05)
        continue
    baud = baud_of(s)
    kind, _, n = now.partition(':')
    n = int(n or 0)
    updating = kind in ('update', 'nak', 'silent', 'pull')
    right = baud == (115200 if updating else 9600)
    time.sleep(len(got) * 10 / max(baud, 9600) * speed)
    os.write(m, got)  # the one-wire cable's echo comes back whatever the radio does
    if kind == 'off' or not right:
        buf = b''
        continue
    buf += got
    while buf:
        if buf.startswith(b'PROGRAM'):
            buf = buf[7:]
            blocks = 0
            if time.time() >= deaf:
                pc = not updating
                os.write(m, b'\x06' if updating else b'QX\x06')
                print('PROGRAM ok', baud, flush=True)
        elif not updating and buf[:1] == b'\x02':
            buf = buf[1:]
            if pc:
                os.write(m, b'I' + (b'RT95\0\0\0' if kind == 'old' else b'RT95-P\0') + b'\x01V100\0\0\x06')
        elif not updating and buf[:1] == b'R':
            if len(buf) < 4:
                break
            at, buf = int.from_bytes(buf[1:3], 'big'), buf[4:]
            if pc:
                body = at.to_bytes(2, 'big') + b'\x10' + memory[at:at + 16]
                os.write(m, b'W' + body + bytes([(sum(body) + (kind == 'badsum')) & 255, 6]))
                time.sleep(22 * 10 / 9600 * speed)
        elif not updating and buf[:1] == b'W':
            if len(buf) < 22:
                break
            f, buf = buf[:22], buf[22:]
            at = int.from_bytes(f[1:3], 'big')
            if pc:
                good = f[3] == 16 and sum(f[1:20]) & 255 == f[20] and f[21] == 6
                assert at == 0x3200, 'the app must not write anything but the settings block: %04x' % at
                if good and kind != 'stuck':
                    memory[at:at + 16] = f[4:20]
                os.write(m, b'\x06' if good else b'\x0a')
                print('SETTINGS', settings(f[4:20]) if good else 'bad checksum', flush=True)
        elif not updating and buf.startswith(b'END'):
            buf = buf[3:]
            if pc:
                deaf = time.time() + 3 * speed
            pc = False
            print('END', flush=True)
        elif updating and buf[:1] == b'\x18':
            buf = buf[1:]
            os.write(m, b'\x06')
            open(out, 'wb').write(flash)
            print('COMPLETE after', blocks, 'blocks', flush=True)
        elif updating and buf[:1] == b'\x01':
            if len(buf) < 1032:
                break
            f, buf = buf[:1032], buf[1032:]
            addr = int.from_bytes(f[1:5], 'little')
            ok = f[-1] == 6 and sum(f[1:0x405]) & 0xffff == int.from_bytes(f[0x405:0x407], 'little') and BASE <= addr <= 0x0801FC00
            assert ok, 'bad frame'
            if kind != 'update' and blocks + 1 >= n:
                if kind == 'nak':
                    os.write(m, b'\x15')
                if kind == 'pull':
                    print('cable pulled', flush=True)
                    os.close(m)
                    os.close(s)
                    time.sleep(1.5)
                    m, s = new_port()
                    buf = b''
                continue
            flash[addr - BASE:addr - BASE + 1024] = f[5:1029]
            blocks += 1
            time.sleep(0.03 * speed)
            os.write(m, b'\x06')
        elif b'PROGRAM'.startswith(buf) or b'END'.startswith(buf):
            break
        else:
            buf = buf[1:]
