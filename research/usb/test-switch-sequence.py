#!/usr/bin/env python3
"""Offline transport/result checks; never accesses USB hardware."""
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

spec = importlib.util.spec_from_file_location('sequence_tool', Path(__file__).with_name('switch-sequence.py'))
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)


class USBError(Exception):
    errno = 19


class Device:
    def __init__(self, product=tool.KEYBOARD, error_at=None, short_at=None):
        self.idProduct = product
        self.error_at, self.short_at = error_at, short_at
        self.reports = []
        self.detached = self.restored = False

    def is_kernel_driver_active(self, interface):
        return True

    def detach_kernel_driver(self, interface):
        self.detached = True

    def attach_kernel_driver(self, interface):
        self.restored = True

    def set_configuration(self):
        pass

    def ctrl_transfer(self, **kwargs):
        self.reports.append(kwargs)
        if len(self.reports) == self.error_at:
            raise USBError('disconnected')
        return 0 if len(self.reports) == self.short_at else 1


def core_for(before, after):
    core = Mock(USBError=USBError)
    core.find.side_effect = [before, after]
    return core


class SequenceTests(unittest.TestCase):
    def run_switch(self, dev, setup='neotools', after=None):
        core = core_for([dev], [Device(tool.DIRECT)] if after is None else after)
        util = Mock()
        output = []
        tool.switch(core, util, tool.SEQUENCES['led-a'], setup, 1, 1000, output.append)
        return core, util, output

    def test_native_request_format_and_cleanup(self):
        dev = Device()
        _, util, output = self.run_switch(dev)
        self.assertEqual([row['data_or_wLength'] for row in dev.reports],
                         [bytes([value]) for value in tool.SEQUENCES['led-a']])
        for row in dev.reports:
            self.assertEqual((row['bmRequestType'], row['bRequest'], row['wValue'], row['wIndex']),
                             (0x20, 9, 0x200, 1))
        self.assertTrue(dev.detached and dev.restored)
        util.dispose_resources.assert_called_once_with(dev)
        self.assertTrue(any(row.startswith('PASS:') for row in output))

    def test_interface_request_format(self):
        dev = Device()
        self.run_switch(dev, 'interface')
        self.assertTrue(all((row['bmRequestType'], row['wIndex']) == (0x21, 0) for row in dev.reports))

    def test_final_disconnect_requires_enumeration(self):
        _, _, output = self.run_switch(Device(error_at=5))
        self.assertTrue(any('4 reports acknowledged' in row for row in output))

    def test_early_error_is_not_pass(self):
        dev = Device(error_at=3)
        with self.assertRaises(USBError):
            self.run_switch(dev)
        self.assertEqual(len(dev.reports), 3)
        self.assertTrue(dev.restored)

    def test_no_switch_is_failure_even_with_five_writes(self):
        for error_at in [None, 5]:
            with self.subTest(error_at=error_at), patch.object(tool.time, 'monotonic', side_effect=[0, 2]):
                with self.assertRaisesRegex(RuntimeError, 'no replacement'):
                    self.run_switch(Device(error_at=error_at), after=[Device()])

    def test_short_transfer_is_failure(self):
        with self.assertRaisesRegex(RuntimeError, 'short write'):
            self.run_switch(Device(short_at=2))

    def test_already_direct_or_multiple_devices_are_not_pass(self):
        for devices in [[Device(tool.DIRECT)], [Device(), Device()], []]:
            core = Mock()
            core.find.return_value = devices
            with self.subTest(count=len(devices)), self.assertRaises(RuntimeError):
                tool.select_keyboard(core)

    def test_bad_input_rejected(self):
        for tokens in [['1', '2'], ['100', '2', '3', '4', '5'], ['-1', '2', '3', '4', '5'], ['unknown']]:
            with self.subTest(tokens=tokens), self.assertRaises(ValueError):
                tool.sequence(tokens)
        self.assertEqual(tool.sequence(['01', '02', '04', '03', '07']), tool.SEQUENCES['led-a'])


if __name__ == '__main__':
    unittest.main()
