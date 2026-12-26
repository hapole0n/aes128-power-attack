from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def root() -> Path:
    return ROOT


@pytest.fixture(scope="session")
def vectors() -> list[tuple[bytes, bytes, bytes]]:
    """Key, plaintext and ciphertext of the FIPS-197 and NIST AESAVS vectors, from the file the testbench reads."""
    lines = (ROOT / "sim" / "kat_vectors.hex").read_text().splitlines()
    return [tuple(bytes.fromhex(x) for x in line.split("_")) for line in lines if line and not line.startswith("//")]


@pytest.fixture
def rng() -> np.random.Generator:
    return np.random.default_rng(2026)
