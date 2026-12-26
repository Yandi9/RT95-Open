#!/usr/bin/env python3
"""The real front-panel firmware, running in rt95-open's emulator, as a radio at the end of the cable. tests/emulator.rs starts it.

    emulated_radio.py RT95_OPEN_DIR FIRMWARE REPORT [ADDRESS=VALUE ...]

FIRMWARE is a front-panel image as it is in the radio (Retevis's .CDD file, or one that RT95-Open changed). The memory chip gets made-up
contents; ADDRESS=VALUE (hexadecimal) changes a byte of it first. What comes in on stdin goes to the radio, and is echoed as the one-wire
cable does; the radio's answers go to stdout. At the end of stdin it writes REPORT: {"changed": [[address, before, after], ...],
"writes": [[address, length], ...], "visits": times that END was heard, "alive": the radio shows its channel screen again}.
"""
import json, os, pathlib, select, struct, sys

os.environ.setdefault('RT95_BUILD', '/nonexistent')  # no symbols: they only make it faster
sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(sys.argv[1]) / 'tests'))
from emu import Head


def memory():
    """A radio with four channels, as CHIRP would save it. Nobody's data."""
    m = bytearray(b'\xff' * 0x32A0)

    def channel(at, mhz, name):
        m[at:at + 32] = bytes.fromhex('%08d' % (mhz * 100000)) + bytes([0, 6, 0, 0, 0, 8, 8, 0, 9, 9, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]) + name + struct.pack('<H', 0x05F2)
    for i in range(4):
        channel(32 * i, 145 + i, b'\0CH %02d' % i)
    channel(0x1900, 146, b'\0     ')
    channel(0x1920, 440, b'\0     ')
    m[0x1940:0x1980] = (b'\x0f' + bytes(31)) * 2
    m[0x1980:0x1987] = b'N0CALL '
    m[0x1990:0x1AD0] = b'\x10' * 0x140
    m[0x1AD0:0x1C40] = bytes.fromhex('0e0a00641464000001019600') + bytes(0x164)
    m[0x1C40:0x1C56] = bytes.fromhex('00000005460102030405006496006414010d0f141432')
    m[0x30E0:0x30F0] = b'\x01' + bytes(15)
    m[0x3200:0x3240] = bytes.fromhex('03000200010114000102010101030300' '02000f00020405080000000d00040302') + bytes(32)
    m[0x3240:0x3250] = b'123456' + bytes(10)
    m[0x3250:0x3260] = bytes.fromhex('01020d1103040e0c0805060b00000000')
    m[0x3260:0x3270] = bytes.fromhex('00000000000000010000000000010000')
    return m


def main():
    m = memory()
    for c in sys.argv[4:]:
        at, v = c.split('=')
        m[int(at, 16)] = int(v, 16)
    h = Head(open(sys.argv[2], 'rb').read(), bytes(m), tick=60000)
    h.boot()
    h.run(ticks=420)
    before, seen, visits, idle, heard = bytes(h.main.ee), len(h.pc_out), 0, 0, b''
    h.main.eewrites.clear()
    while True:
        # Its time runs only for as long as something is going on.
        if select.select([0], [], [], 0.5 if idle > 100 else 0)[0]:
            got = os.read(0, 4096)
            if not got:
                break
            os.write(1, got)
            h.pc_rx.extend(got)
            heard, idle = heard[-8:] + got, 0
            if heard.endswith(b'END'):
                heard, visits = b'', visits + 1
                h.run(ticks=1500)  # the radio restarts now
                assert h.r8(0x20000114) == 8, 'no channel screen after END'
                h.cut()
                h.run(ticks=420)
        if idle <= 100:
            h.run(ticks=1)
            idle += 1
        if len(h.pc_out) > seen:
            os.write(1, bytes(h.pc_out[seen:]))
            seen, idle = len(h.pc_out), 0
    report = {'changed': [[i, a, b] for i, (a, b) in enumerate(zip(before, h.main.ee)) if a != b],
              'writes': [[a, len(d)] for a, d in h.main.eewrites], 'visits': visits, 'alive': h.r8(0x20000114) == 8}
    pathlib.Path(sys.argv[3]).write_text(json.dumps(report))


main()
