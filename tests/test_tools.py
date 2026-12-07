"""Tests for the header parser, VDF/JSON converters and input decoding."""

import io
import json
from struct import pack, unpack

import pytest

from steamcontroller import _STRUCT_FORMAT, SCI_NULL, SteamControllerInput
from steamcontroller.cheader import defines, eval_expr
from steamcontroller.cli.json2vdf import json2vdf
from steamcontroller.cli.vdf2json import vdf2json


@pytest.mark.parametrize(
    ('expr', 'expected'),
    [
        ('0x10', 16),
        ('(1 << 4) | 3', 19),
        ('-5', -5),
        ('7 / 2', 3),
        ('1 and 3', 1),
        ('0 or 4', 4),
    ],
)
def test_eval_expr(expr, expected):
    assert eval_expr(expr) == expected


def test_eval_expr_rejects_names():
    with pytest.raises(TypeError):
        eval_expr('FOO + 1')


def test_defines_follows_includes_and_substitutes(tmp_path):
    (tmp_path / 'base.h').write_text('#define BASE 0x10 /* comment */\n')
    (tmp_path / 'main.h').write_text(
        '\n#include "base.h"\n'
        '#define DERIVED (BASE + 1) // comment\n'
        '#define STRING "not a number"\n'
    )

    out = defines(str(tmp_path), 'main.h')

    assert out == {'BASE': 16, 'DERIVED': 17}


VDF = '''"controller_mappings"
{
\t"version" "2"
\t"group"
\t{
\t\t"mode" "dpad"
\t}
}
'''


def test_vdf_json_roundtrip():
    as_json = vdf2json(io.StringIO(VDF))
    assert json.loads(as_json) == {
        'controller_mappings': {'version': '2', 'group': {'mode': 'dpad'}},
    }
    assert json2vdf(io.StringIO(as_json)) == VDF.replace('\t"group"', '\n\t"group"')


def test_input_decoding():
    buf = bytearray(64)
    buf[2] = 0x01  # status
    buf[4:6] = pack('<H', 42)  # seq
    buf[7:11] = pack('<I', 0x8000)  # buttons (A)
    buf[11] = 200  # ltrig
    buf[16:18] = pack('<h', -1234)  # lpad_x

    sci = SteamControllerInput._make(unpack(_STRUCT_FORMAT, bytes(buf)))

    assert (sci.status, sci.seq, sci.buttons, sci.ltrig, sci.lpad_x) == (1, 42, 0x8000, 200, -1234)
    assert SCI_NULL.buttons == 0
