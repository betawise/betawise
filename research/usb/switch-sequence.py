#!/usr/bin/env python3
"""Standalone Neo HID mode-switch research, using neotools' PyUSB dependency.

No package installation or neotools source checkout is needed. Sends only five
one-byte HID output reports, then checks USB re-enumeration. Never sends file,
applet-installation, erase, updater or firmware commands.
"""
import argparse
import math
import sys
import time

VID, KEYBOARD, DIRECT = 0x081e, 0xbd04, 0xbd01
SEQUENCES = {
    'manager': (0xe0, 0xe1, 0xe2, 0xe3, 0xe4),
    'led-a': (0x01, 0x02, 0x04, 0x03, 0x07),
    'legacy': (0xf0, 0xf1, 0xf2, 0xf3, 0xf4),
    'led-b': (0x07, 0x03, 0x01, 0x04, 0x02),
}
# The default exactly matches the installed/local neotools flip_to_comms_mode.
SETUPS = {'neotools': (0x20, 1), 'interface': (0x21, 0)}


def sequence(tokens):
    if len(tokens) == 1 and tokens[0] in SEQUENCES:
        return SEQUENCES[tokens[0]]
    try:
        values = tuple(int(token, 16) for token in tokens)
    except ValueError:
        raise ValueError('Use a sequence name or five hexadecimal bytes')
    if len(values) != 5 or any(value < 0 or value > 255 for value in values):
        raise ValueError('Exactly five hexadecimal bytes in 00..ff are required')
    return values


def connected(core):
    return [dev for dev in core.find(find_all=True, idVendor=VID)
            if dev.idProduct in (KEYBOARD, DIRECT)]


def select_keyboard(core):
    devices = connected(core)
    if len(devices) != 1:
        raise RuntimeError('Expected one Neo; found {}. Connect only the test Neo.'.format(len(devices)))
    dev = devices[0]
    if dev.idProduct == DIRECT:
        raise RuntimeError('Neo is already in direct mode (081e:bd01). Reconnect in keyboard mode before each trial.')
    return dev


def switch(core, util, values, setup, wait, timeout, emit=print):
    dev = select_keyboard(core)
    request_type, index = SETUPS[setup]
    detached = False
    try:
        # Match neotools' Linux lifecycle. Other platforms may not expose this API.
        try:
            if dev.is_kernel_driver_active(0):
                dev.detach_kernel_driver(0)
                detached = True
        except NotImplementedError:
            pass
        dev.set_configuration()
        emit('Starting 081e:bd04; setup={} requestType={:02x} request=09 value=0200 index={}'.format(
            setup, request_type, index))
        sent = 0
        final_error = None
        for position, value in enumerate(values, 1):
            try:
                written = dev.ctrl_transfer(
                    bmRequestType=request_type, bRequest=9, wValue=0x0200,
                    wIndex=index, data_or_wLength=bytes([value]), timeout=timeout)
            except core.USBError as exc:
                emit('report {}/5 {:02x}: USB error: {}'.format(position, value, exc))
                if position != 5:
                    raise
                # The final report can disconnect the device before completion.
                # This is successful only if direct-mode enumeration is observed.
                final_error = exc
                break
            if written != 1:
                raise RuntimeError('Report {} short write: expected 1 byte, got {}'.format(position, written))
            sent += 1
            emit('report {}/5 {:02x}: wrote 1 byte'.format(position, value))

        # Bound the wait by a state predicate; do not assume that a delay proves a switch.
        deadline = time.monotonic() + wait
        while True:
            devices = connected(core)
            if len(devices) == 1 and devices[0].idProduct == DIRECT:
                emit('PASS: keyboard identity replaced by 081e:bd01; {} reports acknowledged{}'.format(
                    sent, '; final report disconnected before acknowledgement' if final_error else ''))
                emit('Enumeration verified only; no file/protocol commands were sent.')
                return
            if len(devices) > 1:
                raise RuntimeError('Multiple Neo identities/devices appeared; result is ambiguous')
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise RuntimeError('FAIL: no replacement 081e:bd01 within {:g}s{}'.format(
                    wait, '; final report had a USB error' if final_error else ''))
            time.sleep(min(0.05, remaining))
    finally:
        try:
            util.dispose_resources(dev)
        finally:
            if detached:
                try:
                    dev.attach_kernel_driver(0)
                except core.USBError as exc:
                    # The original handle normally vanishes following a successful switch.
                    if getattr(exc, 'errno', None) != 19:
                        emit('Note: could not reattach original keyboard driver: {}'.format(exc))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('sequence', nargs='+', help='manager, led-a, legacy, led-b, or five hex bytes')
    parser.add_argument('--setup', choices=sorted(SETUPS), default='neotools',
                        help='neotools: class/device, index 1 (default); interface: class/interface, index 0')
    parser.add_argument('--wait', type=float, default=5, help='re-enumeration deadline in seconds (default 5)')
    parser.add_argument('--timeout', type=int, default=1000, help='per-report USB timeout in ms (default 1000)')
    parser.add_argument('--dry-run', action='store_true', help='show requests without importing PyUSB or opening USB')
    args = parser.parse_args(argv)
    try:
        values = sequence(args.sequence)
    except ValueError as exc:
        parser.error(str(exc))
    if not math.isfinite(args.wait) or args.wait <= 0 or args.timeout <= 0:
        parser.error('--wait and --timeout must be finite positive values')
    if args.dry_run:
        request_type, index = SETUPS[args.setup]
        print('No USB access. Setup: requestType={:02x} request=09 value=0200 index={}; payloads: {}'.format(
            request_type, index, ' '.join('{:02x}'.format(value) for value in values)))
        return 0
    try:
        import usb.core
        import usb.util
    except ImportError:
        print('PyUSB is missing from this Python interpreter. Use the Python that runs your installed neotools.', file=sys.stderr)
        return 1
    try:
        switch(usb.core, usb.util, values, args.setup, args.wait, args.timeout)
    except usb.core.NoBackendError:
        print('PyUSB could not initialize a USB backend. Run in the same environment where neotools works; libusb and OS USB access are required.', file=sys.stderr)
        return 1
    except (RuntimeError, usb.core.USBError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
