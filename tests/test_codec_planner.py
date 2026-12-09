import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / "custom_components" / "koch_rf_cabinet_lights"))
import codec, planner  # noqa: E402

_F = pathlib.Path(__file__).parent / "fixtures" / "verified_codes.txt"
KNOWN = dict(l.split(": ", 1) for l in _F.read_text().splitlines())
KNOWN = {k: v.strip().strip('"') for k, v in KNOWN.items()}

def hx(b): return " ".join(f"{x:02X}" for x in b)

def test_frames_match_all_captures():
    cases = [  # every distinct frame decoded from the three remotes
        (0x872C, 1, 1, "87 2C 09 BC 13 00 CF"), (0x872C, 1, 0, "87 2C 01 B4 13 00 C7"),
        (0x872C, 2, 1, "87 2C 0A BD 13 00 D0"), (0x872C, 2, 0, "87 2C 02 B5 13 00 C8"),
        (0x751C, 1, 0, "75 1C 01 92 13 00 A5"), (0x751C, 1, 1, "75 1C 09 9A 13 00 AD"),
        (0x751C, 2, 0, "75 1C 02 93 13 00 A6"), (0x751C, 2, 1, "75 1C 0A 9B 13 00 AE"),
    ]
    for rid, f, t, exp in cases:
        assert hx(codec.frame_bytes(rid, f, t)) == exp

def test_packets_identical_to_codes_verified_on_hardware():
    assert codec.build_packet(0x872C, codec.FUNC_TAP, 1, 5) == KNOWN["tap_1"]
    assert codec.build_packet(0x872C, codec.FUNC_TAP, 0, 5) == KNOWN["tap_0"]
    assert codec.build_packet(0x872C, codec.FUNC_HOLD, 1, 8) == KNOWN["hold8_1"]

def test_parse_remote_id():
    for s in ("87 2C", "872c", "0x872C", "87:2C"):
        assert codec.parse_remote_id(s) == 0x872C

def test_users_example_100_40_80():
    lvl, d = 4, planner.DOWN
    n, lvl, d = planner.plan_dim(lvl, d, 2, 4)   # 100 -> 50 (40 snaps to 50)
    assert (n, lvl, d) == (2, 2, planner.DOWN)
    n, lvl, d = planner.plan_dim(lvl, d, 3, 4)   # 50 -> 75 needs down to 0 then up 3
    assert (n, lvl, d) == (5, 3, planner.UP)

def test_full_range_is_dim_steps():
    assert planner.plan_dim(4, planner.DOWN, 0, 4)[0] == 4
    assert planner.plan_dim(0, planner.DOWN, 4, 4)[0] == 4   # flips at the bottom
    assert planner.plan_dim(4, planner.UP, 4, 4)[0] == 0

def test_brightness_mapping():
    assert [planner.level_from_brightness(round(p * 2.55), 4) for p in (1, 25, 40, 50, 80, 100)] == [0, 1, 2, 2, 3, 4]
    assert planner.brightness_from_level(0, 4) > 0

def test_packet_sizes_under_rm4_limit():
    import base64
    assert len(base64.b64decode(codec.build_packet(0x751C, 2, 1, 8)[4:])) < 1000
