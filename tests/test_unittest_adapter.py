"""让标准库 unittest 也能跑全套测试（CI 用，零第三方依赖）。

本仓测试是裸 ``test_`` 函数（pytest 风格，个别用 ``tmp_path``
夹具），``python3 -m unittest discover -s tests`` 默认只收集
``TestCase`` 子类，会跑出 0 个测试假绿。本模块用 unittest 的
``load_tests`` 协议把同目录所有 ``test_*.py`` 的裸函数逐个包装成
``FunctionTestCase``，``tmp_path`` 参数注入临时目录 Path。
pytest 收集本文件时没有 ``test_`` 函数，计数不受影响。
"""
import importlib.util
import inspect
import pathlib
import tempfile
import unittest

_HERE = pathlib.Path(__file__).parent


def _load_module(path):
    name = f"_cg_{path.stem}"
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _wrap(func):
    params = list(inspect.signature(func).parameters)
    if not params:
        return unittest.FunctionTestCase(func)
    if params == ["tmp_path"]:
        def run():
            with tempfile.TemporaryDirectory() as tmp:
                func(pathlib.Path(tmp))
        run.__name__ = func.__name__
        return unittest.FunctionTestCase(run)
    raise TypeError(f"不支持的测试参数 {params}：{func.__module__}.{func.__name__}")


def load_tests(loader, tests, pattern):
    suite = unittest.TestSuite()
    for path in sorted(_HERE.glob("test_*.py")):
        if path.name == pathlib.Path(__file__).name:
            continue
        module = _load_module(path)
        for name in sorted(dir(module)):
            if not name.startswith("test_"):
                continue
            func = getattr(module, name)
            if callable(func) and getattr(func, "__module__", None) == module.__name__:
                suite.addTest(_wrap(func))
    return suite
