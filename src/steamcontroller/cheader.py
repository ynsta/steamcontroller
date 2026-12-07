# The MIT License (MIT)
#
# Copyright (c) 2015 Stany MARCEL <stanypub@gmail.com>
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in
# all copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
# THE SOFTWARE.

"""Minimal C header parser extracting integer ``#define`` values."""

import ast
import contextlib
import operator as op
import os
import shlex
import sys
from functools import reduce

OPERATORS = {
    ast.Add: op.add,
    ast.Sub: op.sub,
    ast.Mult: op.mul,
    ast.Div: op.floordiv,
    ast.Mod: op.mod,
    ast.LShift: op.lshift,
    ast.RShift: op.rshift,
    ast.BitOr: op.or_,
    ast.BitXor: op.xor,
    ast.BitAnd: op.and_,
    ast.Invert: op.invert,
    ast.Not: op.not_,
    ast.UAdd: op.pos,
    ast.USub: op.neg,
    ast.And: op.and_,
    ast.Or: op.or_,
}


def eval_expr(expr):
    """Evaluate a ``#define`` expression using a safe subset of Python grammar."""

    def _eval(node):
        if isinstance(node, ast.Constant) and type(node.value) is int:
            return node.value
        if isinstance(node, ast.BinOp):
            return OPERATORS[type(node.op)](_eval(node.left), _eval(node.right))
        if isinstance(node, ast.UnaryOp):
            return OPERATORS[type(node.op)](_eval(node.operand))
        if isinstance(node, ast.BoolOp):
            values = [_eval(x) for x in node.values]
            return reduce(OPERATORS[type(node.op)], values)
        raise TypeError(node)

    return _eval(ast.parse(expr, mode='eval').body)


def defines(base, include):
    """Extract ``#define`` values from ``base/include``, following ``#include``s."""
    parsed = set()
    filename = os.path.normpath(os.path.abspath(os.path.join(base, include)))
    parsed.add(filename)

    with contextlib.ExitStack() as sources:
        lexer = shlex.shlex(sources.enter_context(open(filename)), posix=True)

        lexer.whitespace = ' \t\r'
        lexer.commenters = ''
        lexer.quotes = '"'

        out = {}

        def parse_c_comments(lexer, tok, ntok):
            if tok != '/' or ntok != '*':
                return False
            quotes = lexer.quotes
            lexer.quotes = ''
            while True:
                tok = lexer.get_token()
                ntok = lexer.get_token()
                if tok == '*' and ntok == '/':
                    lexer.quotes = quotes
                    break
                lexer.push_token(ntok)
            return True

        def parse_cpp_comments(lexer, tok, ntok):
            if tok != '/' or ntok != '/':
                return False
            quotes = lexer.quotes
            lexer.quotes = ''
            while True:
                tok = lexer.get_token()
                if tok == '\n':
                    lexer.quotes = quotes
                    lexer.push_token(tok)
                    break
            return True

        while True:
            tok = lexer.get_token()
            if not tok:
                break
            ntok = lexer.get_token()

            if parse_c_comments(lexer, tok, ntok):
                continue
            if parse_cpp_comments(lexer, tok, ntok):
                continue

            if tok != '\n' or ntok != '#':
                lexer.push_token(ntok)
                continue

            tok = lexer.get_token()
            if tok == 'define':
                name = lexer.get_token()
                expr = ''
                while True:
                    tok = lexer.get_token()
                    ntok = lexer.get_token()

                    if parse_c_comments(lexer, tok, ntok):
                        continue
                    if parse_cpp_comments(lexer, tok, ntok):
                        continue
                    lexer.push_token(ntok)

                    if not tok:
                        break
                    if tok == '\n':
                        lexer.push_token(tok)
                        break

                    if tok in out:
                        tok = str(out[tok])
                    expr = expr + tok

                try:
                    val = eval_expr(expr)
                    out[name] = val
                except (SyntaxError, TypeError):
                    pass
            elif tok == 'include':
                tok = lexer.get_token()
                if tok == '<':
                    name = ''
                    while True:
                        tok = lexer.get_token()
                        if tok == '>':
                            break
                        name = name + tok
                else:
                    name = tok
                filename = os.path.normpath(os.path.abspath(os.path.join(base, name)))
                if os.path.isfile(filename) and filename not in parsed:
                    parsed.add(filename)
                    lexer.push_source(sources.enter_context(open(filename)))
            else:
                lexer.push_token(tok)

    return out


if __name__ == '__main__':
    for key, value in defines(sys.argv[1], sys.argv[2]).items():
        print(f'{key}:\t{value}')
