#!/usr/bin/env python3
"""Linux/X11 Neo switch experiment through XKB LEDs, not raw USB requests.

Uses Python's standard library, xinput and system libX11. Restores the original
indicator maps/state when the target remains present. Observes USB identity
through sysfs, without claiming a USB device.
"""
import argparse
import ctypes as C
import ctypes.util
from pathlib import Path
import sys
import time
import subprocess
import signal


class Mods(C.Structure):
    _fields_ = [('mask', C.c_ubyte), ('real_mods', C.c_ubyte), ('vmods', C.c_ushort)]


class IndicatorMap(C.Structure):
    _fields_ = [('flags', C.c_ubyte), ('which_groups', C.c_ubyte),
                ('groups', C.c_ubyte), ('which_mods', C.c_ubyte),
                ('mods', Mods), ('ctrls', C.c_uint)]


class Led(C.Structure):
    _fields_ = [('led_class', C.c_ushort), ('led_id', C.c_ushort),
                ('phys_indicators', C.c_uint), ('maps_present', C.c_uint),
                ('names_present', C.c_uint), ('state', C.c_uint),
                ('names', C.c_ulong * 32), ('maps', IndicatorMap * 32)]


class DeviceInfo(C.Structure):
    _fields_ = [('name', C.c_char_p), ('type', C.c_ulong), ('device_spec', C.c_ushort),
                ('has_own_state', C.c_int), ('supported', C.c_ushort),
                ('unsupported', C.c_ushort), ('num_btns', C.c_ushort),
                ('btn_acts', C.c_void_p), ('sz_leds', C.c_ushort),
                ('num_leds', C.c_ushort), ('dflt_kbd_fb', C.c_ushort),
                ('dflt_led_fb', C.c_ushort), ('leds', C.POINTER(Led))]


class XError(C.Structure):
    _fields_ = [('type', C.c_int), ('display', C.c_void_p), ('resourceid', C.c_ulong),
                ('serial', C.c_ulong), ('error_code', C.c_ubyte),
                ('request_code', C.c_ubyte), ('minor_code', C.c_ubyte)]


def log(message):
    print(time.strftime('%H:%M:%S')+' '+message, flush=True)


def neos():
    result = []
    for path in Path('/sys/bus/usb/devices').glob('*'):
        try:
            if (path/'idVendor').read_text().strip() == '081e':
                pid = (path/'idProduct').read_text().strip()
                if pid in ('bd01', 'bd04'):
                    result.append((path.name, pid))
        except OSError:
            pass
    return sorted(result)


def kernel_leds(port):
    mask = 0
    for bit, name in enumerate(('numlock', 'capslock', 'scrolllock')):
        candidates = [p for p in Path('/sys/class/leds').glob('*::'+name)
                      if port+':1.0' in p.resolve().parts]
        if len(candidates) != 1:
            return None
        if int((candidates[0]/'brightness').read_text()):
            mask |= 1 << bit
    return mask


def watch(seconds):
    """Read kernel LED/PID changes only; polling is not a USB packet capture."""
    deadline = time.monotonic() + seconds
    previous = None
    log('READ-ONLY WATCH: connect the Neo in keyboard mode, then use the laptop lock keys.')
    log('Kernel state polling only: brief intermediate states/duplicate USB reports can be missed.')
    while time.monotonic() < deadline:
        devices = neos()
        state = tuple((port, pid, kernel_leds(port) if pid == 'bd04' else None)
                      for port, pid in devices)
        if state != previous:
            if not state:
                log('No Neo connected; waiting.')
            for port, pid, mask in state:
                if mask is None:
                    log('Neo {}: 081e:{}; no keyboard LED feedback'.format(port, pid))
                else:
                    log('Neo {}: 081e:{} LED={:02x} Num={} Caps={} Scroll={}'.format(
                        port, pid, mask, bool(mask & 1), bool(mask & 2), bool(mask & 4)))
            previous = state
        time.sleep(min(0.01, max(0, deadline-time.monotonic())))
    log('Read-only watch complete.')
    return 0


class Xkb:
    STATE = 1 << 4
    CORE, DEFAULT_CLASS, DEFAULT_ID = 0x100, 0x300, 0x400

    def __init__(self, device=CORE):
        self.device = device
        library = ctypes.util.find_library('X11')
        if not library:
            raise RuntimeError('System libX11 not found')
        self.lib = C.CDLL(library)
        signatures = {
            'XOpenDisplay': ([C.c_char_p], C.c_void_p),
            'XCloseDisplay': ([C.c_void_p], C.c_int),
            'XSync': ([C.c_void_p, C.c_int], C.c_int),
            'XInternAtom': ([C.c_void_p, C.c_char_p, C.c_int], C.c_ulong),
            'XkbGetNamedDeviceIndicator': ([C.c_void_p, C.c_uint, C.c_uint, C.c_uint,
                C.c_ulong, C.POINTER(C.c_int), C.POINTER(C.c_int), C.c_void_p, C.POINTER(C.c_int)], C.c_int),
            'XkbGetDeviceInfo': ([C.c_void_p, C.c_uint, C.c_uint, C.c_uint, C.c_uint], C.POINTER(DeviceInfo)),
            'XkbSetDeviceInfo': ([C.c_void_p, C.c_uint, C.POINTER(DeviceInfo)], C.c_int),
            'XkbFreeDeviceInfo': ([C.POINTER(DeviceInfo), C.c_uint, C.c_int], None),
        }
        for name, (args, result) in signatures.items():
            function = getattr(self.lib, name)
            function.argtypes, function.restype = args, result
        self.display = self.lib.XOpenDisplay(None)
        if not self.display:
            raise RuntimeError('Cannot open the X11 display. Run from a terminal in your desktop session.')
        self.errors = []
        callback_type = C.CFUNCTYPE(C.c_int, C.c_void_p, C.POINTER(XError))
        def error_handler(display, event):
            e = event.contents
            self.errors.append('X11 error {} request {}.{}'.format(e.error_code, e.request_code, e.minor_code))
            return 0
        self.callback = callback_type(error_handler)
        self.lib.XSetErrorHandler.argtypes = [callback_type]
        self.lib.XSetErrorHandler.restype = C.c_void_p
        self.old_handler = self.lib.XSetErrorHandler(self.callback)
        self.info = None

    def sync(self):
        self.lib.XSync(self.display, 0)
        if self.errors:
            messages, self.errors = self.errors, []
            raise RuntimeError('; '.join(messages))

    def read(self):
        info = self.lib.XkbGetDeviceInfo(self.display, 0x1c, self.device,
                                         self.DEFAULT_CLASS, self.DEFAULT_ID)
        self.sync()
        if not info or info.contents.num_leds != 1:
            if info:
                self.lib.XkbFreeDeviceInfo(info, 0, 1)
            raise RuntimeError('Expected one XKB core keyboard LED feedback')
        return info

    def initialize(self):
        self.info = self.read()
        self.original = self.info.contents.leds[0].state
        led = self.info.contents.leds[0]
        self.original_maps = bytes(led.maps)
        log('XKB device={} supported={:x} feedback={}:{} physical={:x}'.format(
            self.info.contents.device_spec, self.info.contents.supported,
            led.led_class, led.led_id, led.phys_indicators))
        self.bits = []
        for name in ('Num Lock', 'Caps Lock', 'Scroll Lock'):
            atom = self.lib.XInternAtom(self.display, name.encode(), 1)
            index, state, real = C.c_int(), C.c_int(), C.c_int()
            if not atom or not self.lib.XkbGetNamedDeviceIndicator(self.display, self.device,
                    self.DEFAULT_CLASS, self.DEFAULT_ID, atom, C.byref(index), C.byref(state), None, C.byref(real)):
                raise RuntimeError('XKB indicator unavailable: '+name)
            self.sync()
            if not 0 <= index.value < 32:
                raise RuntimeError('Invalid XKB indicator index')
            self.bits.append(1 << index.value)
            log('{}: indicator {}, original {}'.format(name, index.value+1, bool(self.original & self.bits[-1])))
            log('  map flags={:02x}'.format(led.maps[index.value].flags))

    def state(self):
        info = self.read()
        try:
            return info.contents.leds[0].state
        finally:
            self.lib.XkbFreeDeviceInfo(info, 0, 1)

    def set_state(self, state, include_maps=False):
        led = self.info.contents.leds[0]
        led.state = state
        # XkbSetDeviceLedInfo is an unimplemented false-returning stub in the
        # installed libX11. The general SetDeviceInfo API implements state writes.
        accepted = self.lib.XkbSetDeviceInfo(self.display, self.STATE | (8 if include_maps else 0), self.info)
        self.sync()
        if not accepted:
            raise RuntimeError('XKB rejected the LED request')

    def explicit_maps(self):
        # Temporarily allow explicit LED control without driving logical lock
        # modifiers. Default Num/Caps maps prohibit explicit control (flag 80).
        led = self.info.contents.leds[0]
        for index in range(32):
            if (1 << index) in self.bits:
                led.maps[index].flags = (led.maps[index].flags & ~0xa0) | 0x40

    def restore(self):
        maps = self.info.contents.leds[0].maps
        C.memmove(C.addressof(maps), self.original_maps, len(self.original_maps))
        self.set_state(self.original, include_maps=True)

    def hid_state(self, state):
        return sum(1 << i for i, bit in enumerate(self.bits) if state & bit)

    def close(self):
        if self.info:
            self.lib.XkbFreeDeviceInfo(self.info, 0, 1)
        self.lib.XSetErrorHandler.argtypes = [C.c_void_p]
        self.lib.XSetErrorHandler(self.old_handler)
        self.lib.XCloseDisplay(self.display)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sequence', choices=('led-a', 'led-b'), nargs='?', default='led-a')
    parser.add_argument('--inspect', action='store_true', help='read states only; do not change LEDs')
    parser.add_argument('--watch', type=float, metavar='SECONDS', help='read-only kernel LED/USB identity monitor; no X11 connection')
    parser.add_argument('--device', default='neo', help='neo (default), core, or an explicit XInput keyboard ID')
    parser.add_argument('--wait', type=float, default=5, help='bounded re-enumeration deadline in seconds')
    args = parser.parse_args()
    if not 0 < args.wait <= 30:
        parser.error('--wait must be positive and at most 30 seconds')
    if args.watch is not None:
        if not 0 < args.watch <= 600:
            parser.error('--watch must be positive and at most 600 seconds')
        return watch(args.watch)
    if args.device == 'neo':
        try:
            ids = subprocess.check_output(['xinput', 'list', '--id-only', 'AlphaSmart, Inc. AlphaSmart'],
                                          text=True, stderr=subprocess.PIPE, timeout=5).split()
            if len(ids) != 1:
                raise ValueError('Expected exactly one AlphaSmart XInput keyboard')
            args.device = int(ids[0])
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            log('STOP: Cannot identify the Neo XInput keyboard: '+str(exc))
            log('Connect the Neo in keyboard mode; xinput list shows IDs for --device ID.')
            return 1
    elif args.device == 'core':
        args.device = Xkb.CORE
    else:
        try:
            args.device = int(args.device)
            if not 1 <= args.device < 256:
                raise ValueError()
        except ValueError:
            parser.error('--device must be neo, core or an XInput ID in 1..255')
    xkb = None
    attempted = False
    status = 0
    def interrupted(signum, frame):
        raise KeyboardInterrupt()
    signal.signal(signal.SIGTERM, interrupted)
    try:
        xkb = Xkb(args.device)
        xkb.initialize()
        initial = neos()
        log('Neo identities: '+repr(initial))
        if args.inspect:
            return 0
        if len(initial) != 1 or initial[0][1] != 'bd04':
            raise RuntimeError('Connect exactly one Neo in keyboard mode (bd04) before this test.')
        path = initial[0][0]
        log('Neo kernel LED mask: '+repr(kernel_leds(path)))
        values = (1, 2, 4, 3, 7) if args.sequence == 'led-a' else (7, 3, 1, 4, 2)
        mask = sum(xkb.bits)
        log('Sending '+args.sequence+' through XKB only; no raw USB writes or driver detachment.')
        xkb.explicit_maps()
        for position, value in enumerate(values):
            state = (xkb.original & ~mask) | sum(bit for i, bit in enumerate(xkb.bits) if value & (1 << i))
            attempted = True
            xkb.set_state(state, include_maps=position == 0)
            observed = xkb.hid_state(xkb.state())
            log('Requested HID LED mask {:02x}; XKB reports {:02x}; Neo kernel LED mask {}; Neo {}'.format(value, observed, kernel_leds(path), neos()))
            if observed != value:
                raise RuntimeError('XKB did not apply the requested state. No exact LED sequence established.')
        deadline = time.monotonic() + args.wait
        while neos() != [(path, 'bd01')]:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise RuntimeError('No direct-mode replacement observed. USB reports may have differed from requested LED states; capture needed.')
            time.sleep(min(remaining, 0.05))
        log('PASS: the same USB port changed from bd04 to bd01 during the XKB LED experiment.')
    except KeyboardInterrupt:
        log('STOP: interrupted; restoring indicator state.')
        status = 130
    except (RuntimeError, OSError) as exc:
        log('STOP: '+str(exc))
        status = 1
    finally:
        if xkb:
            try:
                if attempted:
                    if args.device != Xkb.CORE and neos() == [(path, 'bd01')]:
                        log('Neo keyboard removed by re-enumeration; its temporary per-device feedback is discarded. Core keyboard mapping was not changed.')
                    else:
                        xkb.restore()
                        if xkb.state() != xkb.original:
                            raise RuntimeError('Restored LED state does not match original')
                        log('Original XKB indicator maps and LED state restored.')
            except (RuntimeError, OSError) as exc:
                log('RESTORE FAILED: '+str(exc))
                status = 1
            finally:
                xkb.close()
    return status


if __name__ == '__main__':
    sys.exit(main())
