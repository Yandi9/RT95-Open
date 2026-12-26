# SPDX-License-Identifier: GPL-3.0-or-later
# CHIRP module for the rt95-open front-panel firmware on the Retevis RT95 VOX (RT95-P).
# Load it in CHIRP (Help > Developer Mode, restart, then File > Load Module). The radio is then listed as
# Retevis "RT95 VOX rt95-open": 14-character names, zones on the Banks tab, and an rt95-open page under Settings.
# CHIRP without this module still reads and writes the radio, and keeps all of this data untouched.
import logging
from chirp import chirp_common, directory, errors
from chirp.drivers import anytone778uv
from chirp.settings import RadioSetting, RadioSettingGroup, RadioSettingValueBoolean, RadioSettingValueList, RadioSettingValueString

LOG = logging.getLogger(__name__)
A_CHAN, A_NAMES, A_ZONES, A_SET = 0x0000, 0x1C80, 0x30F0, 0x3220
NAMES_END = 0x28E0
NAME_CHARS = ''.join(ch for ch in map(chr, range(32, 127)) if ch not in '"$%;<=>@[\\]^`{}~')     # the others have no picture in the radio
NAME_LEN, NAME_REC, ZONES, ZNAME, ZREC, ZLEN = 14, 15, 8, 8, 33, 272
F_NAMES, F_ZONES, F_COLORS = 1, 2, 4
TX_POLICY = ['Stock (transmit anywhere the band setting allows)', 'Outside the ham bands: press PTT twice', 'Ham bands only']
A_STYLE = 0x3203                       # a settings byte that nothing in the stock firmware uses. It holds four settings as one sum:
P_STYLE, P_TRANSFER, P_START_OFF, P_KEY_OFF = (1, 10), (10, 5), (50, 2), (100, 2)       # what one step of each counts for, how many choices it has
CUSTOM = 9
STYLES = ['Grey', 'Blue', 'Teal', 'Green', 'Violet', 'Orange', 'Pink', 'Night (red)', 'Day (light)', 'Custom']
TRANSFER = ['Sci-fi', 'Blips', 'Scale', 'Packets', 'Off']
DWELL = [('Normal (60 ms a step)', 0), ('Fast (30 ms)', 6), ('Slow (120 ms)', 24), ('Slowest (250 ms, as stock scan)', 50)]
COLORS = [('bg', 'Background'), ('panel', 'Panels'), ('labels', 'Labels'), ('text', 'Text'), ('accent', 'Highlight'), ('shift', 'Shift and warnings'),
          ('rx', 'Receive'), ('tx', 'Transmit and alarms')]
_RX, _TX = 0x34D17E, 0xFF4B4B
PRESETS = [(0x000000, 0x1B1E22, 0x8E959E, 0xF5F6F7, 0xC2C8CF, 0xFFB224, _RX, _TX), (0x000000, 0x151C2B, 0x8A97A6, 0xF4F7FA, 0x2EA6FF, 0xFFB224, _RX, _TX),
           (0x000000, 0x10201F, 0x86A09C, 0xF2F8F7, 0x1FD0B8, 0xFFB224, _RX, _TX), (0x000000, 0x122014, 0x8AA08C, 0xF3F8F3, 0x5BD672, 0xFFB224, _RX, _TX),
           (0x000000, 0x1B1729, 0x9A92AE, 0xF6F4FA, 0x9B7BFF, 0xFFB224, _RX, _TX), (0x000000, 0x231B12, 0xA8998A, 0xFAF7F3, 0xFF9A3C, 0xFFE066, _RX, _TX),
           (0x000000, 0x25161E, 0xAE94A0, 0xFAF4F7, 0xFF6FA8, 0xFFB224, _RX, _TX), (0x000000, 0x200808, 0x9A3228, 0xFF6A58, 0xD0342A, 0xFF9A3C, _RX, _TX),
           (0xFFFFFF, 0xDDE2E8, 0x56606B, 0x101418, 0x3A4450, 0xB35A00, _RX, _TX)]


def to565(rgb):
    return rgb >> 8 & 0xF800 | rgb >> 5 & 0x07E0 | rgb >> 3 & 0x001F


def from565(v):
    r, g, b = v >> 11, v >> 5 & 63, v & 31
    return (r << 3 | r >> 2) << 16 | (g << 2 | g >> 4) << 8 | b << 3 | b >> 2


def parse_color(text):
    h = str(text).strip().lstrip('#')
    if len(h) != 6 or set(h.lower()) - set('0123456789abcdef'):
        raise errors.InvalidValueError('A color is # and six hex digits, like #FF9A3C')
    return int(h, 16)


def crc8(data, c=0x5A):
    for b in data:
        c ^= b
        for _ in range(8):
            c = (c << 1) & 0xFF ^ (0x07 if c & 0x80 else 0)
    return c


def crc16(data, c=0xFFFF):
    for b in data:
        c ^= b << 8
        for _ in range(8):
            c = (c << 1) & 0xFFFF ^ (0x1021 if c & 0x8000 else 0)
    return c


def name_check(name14, chan):
    return crc8(bytes(chan[0:4]) + bytes(chan[24:30]) + name14)


class ZoneModel(chirp_common.MTOBankModel):
    """The eight zones, shown on CHIRP's Banks tab"""

    def __init__(self, radio):
        super().__init__(radio, name='Zones')
        self._zones = [Zone(self, i) for i in range(ZONES)]

    def get_num_mappings(self):
        return ZONES

    def get_mappings(self):
        return self._zones

    def _bit(self, number, zone, value=None):
        r, i = self._radio, number - 1
        at = zone.addr + ZNAME + i // 8
        old = r.peek(at, 1)[0]
        if value is None:
            return bool(old >> (i % 8) & 1)
        r.zones_init()
        old = r.peek(at, 1)[0]
        r.poke(at, bytes([old | 1 << (i % 8) if value else old & ~(1 << (i % 8))]))
        r.zones_seal()

    def add_memory_to_mapping(self, memory, zone):
        self._bit(memory.number, zone, True)

    def remove_memory_from_mapping(self, memory, zone):
        if not self._radio.zones_ok() or not self._bit(memory.number, zone):
            raise Exception('Memory %i is not in zone %s' % (memory.number, zone))
        self._bit(memory.number, zone, False)

    def get_mapping_memories(self, zone):
        if not self._radio.zones_ok():
            return []
        return [self._radio.get_memory(n) for n in range(1, 201) if self._bit(n, zone)]

    def get_memory_mappings(self, memory):
        if not self._radio.zones_ok():
            return []
        return [z for z in self._zones if self._bit(memory.number, z)]


class Zone(chirp_common.NamedBank):
    def __init__(self, model, i):
        super().__init__(model, i, 'Zone %d' % (i + 1))
        self.addr = A_ZONES + 8 + i * ZREC

    def get_name(self):
        r = self._model._radio
        if not r.zones_ok():
            return self._name
        n = r.peek(self.addr, ZNAME).decode('ascii', 'replace').rstrip()
        return n or self._name

    def set_name(self, name):
        r = self._model._radio
        r.zones_init()
        n = ''.join(c if c in anytone778uv.CHARSET_ASCII_PLUS else ' ' for c in name.upper())
        r.poke(self.addr, n[:ZNAME].ljust(ZNAME).encode('ascii'))
        r.zones_seal()


@directory.register
class RT95Open(anytone778uv.RetevisRT95vox):
    """Retevis RT95 VOX with the rt95-open front-panel firmware"""
    VENDOR = 'Retevis'
    MODEL = 'RT95 VOX'
    VARIANT = 'rt95-open'
    ALLOWED_RADIO_TYPES = {'RT95-P': ['V100']}

    # --- raw access ---
    def peek(self, addr, n):
        return bytes(self._mmap[addr:addr + n])

    def poke(self, addr, data):
        for i, b in enumerate(data):
            self._mmap[addr + i] = bytes([b])

    # --- settings block ---
    def cfg(self):
        b = self.peek(A_SET, 32)
        return bytearray(b) if b[0:2] == b'Y\x01' and crc8(b[:31]) == b[31] else bytearray(b'Y\x01' + bytes(30))

    def set_cfg(self, **kw):
        b = self.cfg()
        for k, v in kw.items():
            if k == 'names':
                b[2] = b[2] | F_NAMES if v else b[2] & ~F_NAMES
            elif k == 'zones':
                b[2] = b[2] | F_ZONES if v else b[2] & ~F_ZONES
            else:
                b[{'tx': 3, 'zone_a': 4, 'zone_b': 5, 'dwell': 6}[k]] = v
        b[31] = crc8(b[:31])
        self.poke(A_SET, b)

    # --- colours and sounds: one byte ---
    def _part(self, part):
        return self.peek(A_STYLE, 1)[0] // part[0] % part[1]

    def _set_part(self, part, v):
        self.poke(A_STYLE, bytes([(self.peek(A_STYLE, 1)[0] + (v - self._part(part)) * part[0]) % 200]))    # 200 more means the same

    def style(self):
        return self._part(P_STYLE)

    def set_style(self, v):
        self._set_part(P_STYLE, v)

    def transfer_sound(self):
        return self._part(P_TRANSFER)

    def set_transfer_sound(self, v):
        self._set_part(P_TRANSFER, v)

    def start_sound(self):
        return not self._part(P_START_OFF)

    def set_start_sound(self, on):
        self._set_part(P_START_OFF, 0 if on else 1)

    def key_beep(self):
        return not self._part(P_KEY_OFF)

    def set_key_beep(self, on):
        self._set_part(P_KEY_OFF, 0 if on else 1)

    def colors(self):
        """The eight colours in use, as 0xRRGGBB"""
        s, c = self.style(), self.cfg()
        if s == CUSTOM and c[2] & F_COLORS:
            return [from565(c[8 + 2 * i] | c[9 + 2 * i] << 8) for i in range(8)]
        return list(PRESETS[s if s < CUSTOM else 0])

    def set_colors(self, rgb):
        b = self.cfg()
        b[2] |= F_COLORS
        for i, v in enumerate(rgb):
            b[8 + 2 * i], b[9 + 2 * i] = to565(v) & 0xFF, to565(v) >> 8
        b[31] = crc8(b[:31])
        self.poke(A_SET, b)

    def _apply_colors(self, group):
        """A colour changed by hand makes the style Custom; otherwise the chosen style counts"""
        got = {e.get_name().split('.')[1]: str(e.value) for e in group if '.c_' in e.get_name() or e.get_name().endswith('.style')}
        now = (got['style'], tuple(to565(parse_color(got['c_' + k])) for k, _ in COLORS))
        seen, self._seen = getattr(self, '_seen', None) or now, now
        if now[1] != seen[1] or now[0] == STYLES[CUSTOM]:
            self.set_colors([parse_color(got['c_' + k]) for k, _ in COLORS])
            self.set_style(CUSTOM)
        elif now[0] != seen[0]:
            self.set_style(STYLES.index(now[0]))

    # --- long names ---
    def names_ok(self):
        return self.peek(A_NAMES, 4) == b'YLN\x01'

    def names_free(self):
        """True when the area holds our table or nothing. Real 5-tone entries there are never overwritten"""
        return self.names_ok() or not set(self.peek(A_NAMES, NAMES_END - A_NAMES)) - {0x00, 0xFF}

    def names_init(self):
        if not self.names_ok():
            if not self.names_free():
                raise errors.RadioError('5-tone entries 1-99 are in use; long names need that space')
            self.poke(A_NAMES, b'YLN\x01' + b'\xff' * (NAMES_END - A_NAMES - 4))
            self.set_cfg(names=True)

    def _name_at(self, number):
        return A_NAMES + 16 + (number - 1) * NAME_REC

    def long_name(self, number):
        if not self.names_ok():
            return None
        r = self.peek(self._name_at(number), NAME_REC)
        if any(c < 0x20 or c > 0x7E for c in r[:NAME_LEN]) or not r[:NAME_LEN].strip():
            return None
        ok = name_check(r[:NAME_LEN], self.peek(A_CHAN + (number - 1) * 32, 32)) == r[NAME_LEN]
        return r[:NAME_LEN].decode('ascii').rstrip() if ok else None

    # --- zones ---
    def zones_ok(self):
        b = self.peek(A_ZONES, ZLEN)
        return b[0:3] == b'YZ\x01' and b[3] <= ZONES and crc16(b[8:]) == b[4] | b[5] << 8

    def zones_init(self):
        if not self.zones_ok():
            self.poke(A_ZONES, b'YZ\x01\x08' + bytes(4) + (b' ' * ZNAME + bytes(25)) * ZONES)
            self.zones_seal()
            self.set_cfg(zones=True)

    def zones_seal(self):
        c = crc16(self.peek(A_ZONES + 8, ZLEN - 8))
        self.poke(A_ZONES + 4, bytes([c & 0xFF, c >> 8]))

    # --- CHIRP interface ---
    def get_features(self):
        rf = super().get_features()
        rf.has_bank = True
        rf.has_bank_names = True
        rf.valid_characters = NAME_CHARS
        try:
            rf.valid_name_length = NAME_LEN if self.names_free() else self.NAME_LENGTH
        except Exception:
            rf.valid_name_length = NAME_LEN
        return rf

    def get_mapping_models(self):
        return [ZoneModel(self)]

    def get_memory(self, number):
        mem = super().get_memory(number)
        if not mem.empty:
            mem.name = self.long_name(mem.number) or mem.name
        return mem

    def set_memory(self, mem):
        full = ''.join(ch if ch in NAME_CHARS else ' ' for ch in mem.name or '').rstrip()[:NAME_LEN]
        m = mem.dupe()
        m.name = full[:self.NAME_LENGTH]
        super().set_memory(m)
        if mem.empty:
            if self.names_ok():
                self.poke(self._name_at(mem.number), b'\xff' * NAME_REC)
            if self.zones_ok():
                model = ZoneModel(self)
                for z in model.get_memory_mappings(mem):
                    model.remove_memory_from_mapping(mem, z)
            return
        if len(full) > self.NAME_LENGTH or self.names_ok():
            self.names_init()
            if len(full) > self.NAME_LENGTH:
                n = full.ljust(NAME_LEN).encode('ascii', 'replace')
                rec = n + bytes([name_check(n, self.peek(A_CHAN + (mem.number - 1) * 32, 32))])
            else:
                rec = b'\xff' * NAME_REC
            self.poke(self._name_at(mem.number), rec)

    def get_settings(self):
        top = super().get_settings()
        g = RadioSettingGroup('rt95open', 'rt95-open firmware')
        c = self.cfg()
        zones = ['All channels'] + [z.get_name() for z in ZoneModel(self).get_mappings()]

        def add(key, label, value, fn):
            rs = RadioSetting('rt95open.' + key, label, value)
            rs.set_apply_callback(lambda s: self.set_cfg(**{key: fn(s)}))
            g.append(rs)
        style = RadioSetting('rt95open.style', 'Screen colors', RadioSettingValueList(STYLES, current_index=self.style()))
        style.set_doc('Also on the radio: hold FUNC, FUNC MENU, COLOR')
        g.append(style)
        for (k, label), v in zip(COLORS, self.colors()):
            rs = RadioSetting('rt95open.c_' + k, 'Color: ' + label, RadioSettingValueString(7, 7, '#%06X' % v))
            rs.set_doc('# and six hex digits. Changing one makes the style Custom')
            g.append(rs)

        def sound(key, label, item, value, fn, more=''):
            rs = RadioSetting('rt95open.' + key, label, value)
            rs.set_doc('Also on the radio: hold FUNC, FUNC MENU, %s. Silent while Beep volume is 0%s' % (item, more))
            rs.set_apply_callback(lambda s: fn(s.value))
            g.append(rs)
        sound('start_sound', 'Start-up sound', 'BOOT SND', RadioSettingValueBoolean(self.start_sound()), lambda v: self.set_start_sound(bool(v)))
        sound('transfer_sound', 'PC transfer sound', 'PC SND', RadioSettingValueList(TRANSFER, current_index=self.transfer_sound()), lambda v: self.set_transfer_sound(TRANSFER.index(str(v))))
        sound('key_beep', 'Key beeps', 'KEY BEEP', RadioSettingValueBoolean(self.key_beep()), lambda v: self.set_key_beep(bool(v)), '. Off silences only the keys and the knob')
        self._seen = (STYLES[self.style()], tuple(to565(v) for v in self.colors()))
        add('names', 'Long channel names', RadioSettingValueBoolean(bool(c[2] & F_NAMES)), lambda s: bool(s.value))
        add('zones', 'Zones (on the DIR key)', RadioSettingValueBoolean(bool(c[2] & F_ZONES)), lambda s: bool(s.value))
        add('tx', 'Transmit guard', RadioSettingValueList(TX_POLICY, current_index=min(c[3], 2)), lambda s: TX_POLICY.index(str(s.value)))
        add('zone_a', 'Zone at power-on, side A', RadioSettingValueList(zones, current_index=min(c[4], ZONES)), lambda s: zones.index(str(s.value)))
        add('zone_b', 'Zone at power-on, side B', RadioSettingValueList(zones, current_index=min(c[5], ZONES)), lambda s: zones.index(str(s.value)))
        names = [n for n, _ in DWELL]
        add('dwell', 'Spectrum and search speed', RadioSettingValueList(names, current_index=next((i for i, (_, v) in enumerate(DWELL) if v == c[6]), 0)), lambda s: dict(DWELL)[str(s.value)])
        for group in top:                                   # stock's own setting, under the name it now has on the radio
            for rs in group:
                if rs.get_name() == 'starting_display.line':
                    rs.set_shortname('Callsign on the start-up screen')
                    rs.set_doc('Also on the radio: hold FUNC, FUNC MENU, CALL')
        top.append(g)
        return top

    def set_settings(self, settings):
        ours = [e for e in settings if not isinstance(e, RadioSetting) and e.get_name() == 'rt95open']
        super().set_settings([e for e in settings if e not in ours])
        for group in ours:
            for e in group:
                if e.has_apply_callback():
                    e.run_apply_callback()
            self._apply_colors(group)
