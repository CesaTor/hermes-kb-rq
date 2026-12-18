"""IT-tree inspection and temporary-view helpers of the backend plugin."""

import json
import tempfile
import unittest
from pathlib import Path

from knowledge import library as lib


def marker(path, **values):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(values), encoding="utf-8")


class VistaIT(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        library = self.base / "01-Biblioteca"
        marker(library / "00-Sistema" / "reparto.yaml", reparto_id="sistema")
        marker(library / "05-Vendite" / "reparto.yaml", reparto_id="vendite")
        marker(
            self.base / "20-Profili" / "Profilo-martina" / "operatore.yaml",
            schema=1,
            operatore_id="martina",
            revisione=1,
            bots={"vendite": {"reparto": "vendite", "skills": ["listino"]}},
        )
        marker(self.base / "30-Depositi" / "Deposito-martina" / "operatore.yaml", operatore_id="martina")

    def test_legge_la_vista_it_senza_scrivere_nulla(self):
        report = lib.inspect_it_tree(self.base)
        self.assertTrue(report["valid"])
        self.assertEqual(report["mode"], "it")
        self.assertEqual(report["operators"], [
            {"id": "martina", "bots": ["vendite"], "departments": ["vendite"], "deposit": True}
        ])
        self.assertEqual(report["warnings"], [])
        self.assertEqual(report["bots"], ["vendite"])
        self.assertEqual(report["departments"], ["vendite"])

    def test_segnala_il_deposito_mancante(self):
        (self.base / "30-Depositi" / "Deposito-martina" / "operatore.yaml").unlink()
        report = lib.inspect_it_tree(self.base)
        self.assertEqual(report["operators"][0]["deposit"], False)
        self.assertIn("Deposito mancante per martina.", report["warnings"])


if __name__ == "__main__":
    unittest.main()
