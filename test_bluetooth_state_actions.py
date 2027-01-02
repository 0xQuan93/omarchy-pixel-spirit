"""Bluetooth power sets confirm live adapter power, not the set command alone."""

from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent / 'plugin'))
import brain
from capability_specs import STATE_ACTIONS


class BluetoothStateActionTests(unittest.TestCase):
    def test_bluetooth_controls_are_state_verified(self):
        self.assertTrue({'bluetooth_on', 'bluetooth_off'} <= STATE_ACTIONS)
        registry = brain.controls()
        for action in ('bluetooth_on', 'bluetooth_off'):
            with self.subTest(action=action):
                info = registry.describe(action)
                self.assertEqual(info['verification'], 'state')
                self.assertEqual(info['sourceId'], 'desktop.bluetooth')

    def test_execute_confirms_with_independent_power_readback(self):
        with patch.object(brain.shutil, 'which', return_value='/usr/bin/omarchy'), \
             patch.object(brain, 'run', return_value='') as run_cmd, \
             patch('desktop_verification.verify', return_value=True) as verify:
            receipt = brain.execute('bluetooth_on')
        run_cmd.assert_called_once_with(['omarchy', 'bluetooth', 'power', 'on'])
        verify.assert_called_once_with('bluetooth_on')
        self.assertTrue(receipt['ok'])
        self.assertTrue(receipt['verified'])
        self.assertEqual(receipt['status'], 'verified')
        self.assertEqual(receipt['verification'], 'state')
        self.assertEqual(receipt['evidence']['sourceId'], 'desktop.bluetooth')
        self.assertEqual(receipt['evidence']['status'], 'verified')

    def test_execute_fails_closed_when_readback_disagrees(self):
        with patch.object(brain.shutil, 'which', return_value='/usr/bin/omarchy'), \
             patch.object(brain, 'run', return_value=''), \
             patch('desktop_verification.verify', return_value=False):
            receipt = brain.execute('bluetooth_off')
        self.assertFalse(receipt['ok'])
        self.assertFalse(receipt['verified'])
        self.assertEqual(receipt['status'], 'failed')
        self.assertEqual(receipt['verification'], 'state')
        self.assertIn('could not confirm', receipt['text'].lower())
        self.assertEqual(receipt['evidence']['status'], 'failed')

    def test_set_acknowledgment_alone_is_not_enough(self):
        with patch.object(brain.shutil, 'which', return_value='/usr/bin/omarchy'), \
             patch.object(brain, 'run', return_value=''), \
             patch('desktop_verification.verify', side_effect=FileNotFoundError('omarchy')):
            receipt = brain.execute('bluetooth_on')
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['status'], 'failed')
        self.assertIn('could not confirm', receipt['text'].lower())


if __name__ == '__main__':
    unittest.main()
