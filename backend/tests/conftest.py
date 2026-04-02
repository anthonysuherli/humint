"""Conftest: pre-mock heavy dependencies before test modules are imported."""
import sys
import types

# litellm does a blocking network call (pricing fetch) during import on some
# Windows environments.  Stub it out so the test suite can collect and run
# without hanging.  Tests that need actual LLM behaviour mock ExtractorService
# directly via AsyncMock anyway.
if "litellm" not in sys.modules:
    _stub = types.ModuleType("litellm")
    _stub.acompletion = None  # accessed by extractor.py at call-time, not import
    sys.modules["litellm"] = _stub
