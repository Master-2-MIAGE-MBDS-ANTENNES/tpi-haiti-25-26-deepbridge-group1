"""L'écriture du lot de sorties ne doit jamais emporter la mesure.

Les diamètres sont le livrable clinique ; le rapport les accompagne. Faire échouer une
analyse entière parce qu'un PNG n'a pas pu s'écrire retirerait au médecin le chiffre qu'il
attend. L'inverse est vrai aussi : un lot silencieusement absent ressemble à une analyse
réussie, donc l'échec doit être ANNONCÉ. Ces deux règles tiennent en un `try` et une liste
d'avertissements — c'est-à-dire en trois lignes qu'une refactorisation efface sans bruit.
"""

import sys
import types

import pytest

from measurement.ports import OutputRequest
from measurement.totalseg_adapter import TotalSegmentatorMeasurer


class FakeSeries:
    """Le strict nécessaire : `_write_bundle` reconstruit le volume avant d'appeler
    `build`. Sans cette classe, le test échouerait sur l'accès au volume et croirait
    vérifier l'échec du lot."""

    def volume(self, kept):
        return "volume-factice"


@pytest.fixture
def request_(tmp_path):
    return OutputRequest(analysis_id="a-1", patient_id="p-1",
                         dest_root=str(tmp_path), display_name="Patient 1")


class TestDestination:
    def test_hierarchy_matches_the_dotnet_reader(self, request_, tmp_path):
        """`AnalysisOutputEndpoints.OutputDirectory` compose `{racine}/{patient}/analyses/
        {analyse}`. `build()` ajoute lui-même le dernier segment, donc le port s'arrête au
        précédent. Une divergence ici ferait servir un dossier vide, sans rien casser."""
        assert request_.destination == f"{tmp_path}/p-1/analyses"


class TestBundleFailure:
    @staticmethod
    def _measurer():
        return TotalSegmentatorMeasurer(derived_root="/nowhere")

    def test_a_failing_bundle_is_reported_not_raised(self, monkeypatch, request_):
        def explode(*a, **k):
            raise OSError("disque plein")

        monkeypatch.setitem(sys.modules, "analysis_bundle",
                            types.SimpleNamespace(build=explode))
        bundle, echec = self._measurer()._write_bundle(
            request_, series=FakeSeries(), kept=None, spacing=None, seg=None,
            variant="base")
        assert bundle is None
        assert echec is not None and "disque plein" in echec

    def test_an_absent_package_is_named(self, monkeypatch, request_):
        """Le motif nomme ce qui manque. « Lot non écrit » sans raison n'aide personne."""
        def refuse(name, *a, **k):
            if name == "analysis_bundle":
                raise ImportError("No module named 'analysis_bundle'",
                                  name="analysis_bundle")
            return original(name, *a, **k)

        original = __builtins__["__import__"] if isinstance(__builtins__, dict) \
            else __builtins__.__import__
        monkeypatch.delitem(sys.modules, "analysis_bundle", raising=False)
        monkeypatch.setattr("builtins.__import__", refuse)
        bundle, echec = self._measurer()._write_bundle(
            request_, series=FakeSeries(), kept=None, spacing=None, seg=None,
            variant="base")
        assert bundle is None
        assert "analysis_bundle" in echec

    def test_measurement_survives(self, monkeypatch, request_):
        """La preuve directe : `_write_bundle` ne lève pas, donc `measure_sides` rend
        toujours ses diamètres."""
        monkeypatch.setitem(sys.modules, "analysis_bundle",
                            types.SimpleNamespace(
                                build=lambda *a, **k: (_ for _ in ()).throw(RuntimeError("x"))))
        bundle, echec = self._measurer()._write_bundle(
            request_, series=FakeSeries(), kept=None, spacing=None, seg=None,
            variant="base")
        assert (bundle, "RuntimeError" in echec) == (None, True)
