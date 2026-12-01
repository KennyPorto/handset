import importlib.machinery
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

loader = importlib.machinery.SourceFileLoader('echo_helper', str(Path(__file__).with_name('handset-call-echo')))
spec = importlib.util.spec_from_loader(loader.name, loader)
m = importlib.util.module_from_spec(spec)
loader.exec_module(m)


class TestRouting(unittest.TestCase):
    def setUp(self):
        props = {'api.bluez5.profile': 'headset-audio-gateway', 'api.bluez5.address': 'AA'}
        self.data = {
            'sinks': [{'index': 1, 'name': 'speakers'}, {'index': 2, 'name': m.SINK}],
            'sources': [{'index': 3, 'name': 'microphone'}, {'index': 4, 'name': m.SOURCE}],
            'sink-inputs': [{'index': 10, 'sink': 1, 'properties': props}],
            'source-outputs': [{'index': 11, 'source': 3, 'properties': props}],
        }
        self.moves = []
        self.router = m.Router()

    def pactl(self, command, index, name):
        self.moves.append((command, index, name))
        kind = 'sink-inputs' if command == 'move-sink-input' else 'source-outputs'
        prop = 'sink' if kind == 'sink-inputs' else 'source'
        devs = self.data['sinks' if prop == 'sink' else 'sources']
        self.data[kind][0][prop] = next(d['index'] for d in devs if d['name'] == name)

    def test_move_restore_and_manual_choice(self):
        with patch.object(m, 'listing', side_effect=lambda kind: self.data[kind]), patch.object(m, 'pactl', side_effect=self.pactl):
            self.router.update({'AA'})
            self.assertEqual([x[2] for x in self.moves], [m.SINK, m.SOURCE])
            self.router.update(set())
            self.assertEqual([x[2] for x in self.moves[-2:]], ['speakers', 'microphone'])
            self.router.update({'AA'})
            self.data['sink-inputs'][0]['sink'] = 1
            for _ in range(3):
                self.router.update({'AA'})
            self.assertIn('AA', self.router.blocked)
            self.assertEqual(self.data['sink-inputs'][0]['sink'], 1)
            self.assertEqual(self.data['source-outputs'][0]['source'], 3)
            count = len(self.moves)
            self.router.update({'AA'})
            self.assertEqual(len(self.moves), count)

    def test_waits_for_both_streams(self):
        self.data['source-outputs'].clear()
        with patch.object(m, 'listing', side_effect=lambda kind: self.data[kind]), patch.object(m, 'pactl', side_effect=self.pactl):
            self.router.update({'AA'})
            self.assertEqual(self.moves, [])


if __name__ == '__main__':
    unittest.main()
