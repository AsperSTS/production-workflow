"""Negative and positive checks for the isolated rehearsal rollback policy."""
import unittest

from ensayar_despliegue import validar_rollback


class RollbackPolicy(unittest.TestCase):
    def setUp(self):
        self.actual = {"backend_sha256": "backend", "dependencies_sha256": "deps",
                       "frontend_sha256": "new-ui"}

    def test_previous_ui_is_allowed_without_schema_downgrade(self):
        anterior = dict(self.actual, frontend_sha256="old-ui")
        resultado = validar_rollback(self.actual, anterior)
        self.assertTrue(resultado["frontend_changed"])
        self.assertFalse(resultado["schema_downgrade_permitted"])

    def test_backend_or_dependencies_change_is_rejected(self):
        for clave in ("backend_sha256", "dependencies_sha256"):
            with self.subTest(clave=clave), self.assertRaises(ValueError):
                validar_rollback(self.actual, dict(self.actual, **{clave: "changed"}))

    def test_missing_metadata_on_either_image_is_rejected(self):
        for clave in ("backend_sha256", "dependencies_sha256"):
            incompleto = dict(self.actual)
            del incompleto[clave]
            for actual, anterior in ((self.actual, incompleto), (incompleto, self.actual)):
                with self.subTest(clave=clave), self.assertRaises(ValueError):
                    validar_rollback(actual, anterior)


if __name__ == "__main__":
    unittest.main()
