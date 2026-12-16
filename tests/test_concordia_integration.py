import pytest

from backend.concordia_bridge import (
    execute_batch_mt,
    execute_slot,
    get_manifest_status,
)


def test_manifest_seal_matches_33_files():
    status = get_manifest_status()
    assert status["status"] == "EXACT_ZERO_FLOAT"
    assert status["file_count"] == 33
    assert status["root_sha512"].startswith("800f7713bfe860e4")


def test_execute_slot_returns_bit_exact_concordia_reg64():
    res = execute_slot(0xCAFE_BABE_1337_0001, 0x02, 2, 1, 3)
    assert res["m61_hash"] == 817799572208484660
    assert res["belnap_state"] == 3
    assert res["tau_verdict"] == 2
    assert (res["e_lead"] ^ res["e_trail"]) == 1
    assert res["engine_mode"] in ("cython_nogil", "ctypes_native")


def test_execute_batch_mt_populates_64_unique_slots():
    res = execute_batch_mt(64, 0xCAFE_BABE_1337_0001, 0x02, 3, num_threads=4)
    assert res["ok_count"] == 64
    assert res["unique_slots"] == 64


@pytest.mark.parametrize("bad_count", [0, -1, 1000])
def test_execute_batch_rejects_out_of_bounds_count(bad_count):
    with pytest.raises(ValueError):
        execute_batch_mt(bad_count, 0xCAFE_BABE_1337_0001, 0x02, 3, num_threads=4)
