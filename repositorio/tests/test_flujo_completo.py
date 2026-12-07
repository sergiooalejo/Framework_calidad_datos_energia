import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from framework_calidad.flujo_completo import ejecutar


class FlujoCompletoTests(unittest.TestCase):
    def test_error_detiene_flujo_y_conserva_respaldo(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            results = root / 'z_findings/results'
            results.mkdir(parents=True)
            (results / 'original.csv').write_text('original', encoding='utf-8')
            class Resultado:
                returncode = 1
                stdout = ''
                stderr = 'error de prueba'
            with patch('framework_calidad.flujo_completo.subprocess.run', return_value=Resultado()) as run:
                with self.assertRaisesRegex(RuntimeError, 'error de prueba'):
                    ejecutar(root)
            self.assertEqual(run.call_count, 1)
            respaldo = next((root / 'z_findings/respaldos').iterdir())
            self.assertEqual((respaldo / 'results/original.csv').read_text(), 'original')
            self.assertEqual(json.loads((respaldo / 'ejecucion.json').read_text())['estado'], 'error')


if __name__ == '__main__':
    unittest.main()
