"""Build the libuinput C helper; all other metadata lives in pyproject.toml."""

from setuptools import Extension, setup

# libuinput is a plain C shared library loaded with ctypes, not a CPython module.
setup(ext_modules=[Extension('steamcontroller.libuinput', ['src/steamcontroller/uinput.c'])])
