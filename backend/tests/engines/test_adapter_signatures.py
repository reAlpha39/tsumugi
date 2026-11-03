"""`patching` calls every adapter through the base signature, positionally, so an adapter whose install, uninstall or
export takes fewer parameters fails only at call time with a TypeError (the Yu-ris adapter did, as a 500)."""

import inspect

import pytest

from app.engines import ADAPTERS
from app.engines.base import EngineAdapter


@pytest.mark.parametrize("cls", ADAPTERS, ids=lambda cls: cls.engine_name())
@pytest.mark.parametrize("method", ["install_patch", "uninstall_patch", "export_scripts"])
def test_an_adapter_takes_the_base_parameters(cls, method):
    base = list(inspect.signature(getattr(EngineAdapter, method)).parameters)
    assert list(inspect.signature(getattr(cls, method)).parameters) == base
