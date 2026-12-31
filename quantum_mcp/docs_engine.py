"""Read exact SDK signatures via Qiskit Docs using an in-memory index."""

from hashlib import sha256
from html import escape
from importlib.metadata import version
import inspect
import os
from pathlib import Path
import sys


def _inspect(symbol):
    from qiskit import QuantumCircuit
    from qiskit.quantum_info import Statevector

    name, method = symbol.split(".")
    cls = {"QuantumCircuit": QuantumCircuit, "Statevector": Statevector}[name]
    fn = getattr(cls, method)
    module = fn.__module__
    binary = Path(inspect.getsourcefile(fn)).read_bytes().replace(b"\r\n", b"\n")
    line = inspect.getsourcelines(fn)[1]
    url = f"https://github.com/Qiskit/qiskit/blob/{version('qiskit')}/{module.replace('.', '/')}.py#L{line}"
    return dict(signature=str(inspect.signature(fn)), module=module, source_url=url,
                source_sha256=sha256(binary).hexdigest(), line=line)


async def lookup(data):
    from .docs_api import CURRENT, SDK, prepare
    data = prepare(data)["request"]
    origin = "https://reference.invalid/"
    os.environ.update(QISKIT_DOCS_BASE=origin+"docs/", QISKIT_SEARCH_BASE_URL=origin,
                      QISKIT_DOCS_SITEMAP_URL=origin+"sitemap.xml", PYTHON_DOTENV_DISABLED="1",
                      FASTMCP_SHOW_SERVER_BANNER="false", OTEL_SDK_DISABLED="true", DO_NOT_TRACK="1")
    if os.name == "nt":
        # The isolated worker skips .pth processing. Add only the installed pywin32 paths.
        from importlib.metadata import distribution
        dist = distribution("pywin32")
        sys.path.extend(str(dist.locate_file(p)) for p in ("win32", "win32/lib", "Pythonwin"))
        dll_dir = os.add_dll_directory(str(dist.locate_file("pywin32_system32")))
    import httpx
    from qiskit_docs_mcp_server import constants, data_fetcher, http

    symbol, sdk = data["symbol"], data["sdk_version"]
    found = sdk == CURRENT
    fields = _inspect(symbol) if found else dict(signature=None, module=None, source_url=None,
                                                source_sha256=None, line=None)
    url = f"{origin}docs/api/qiskit/{sdk}/{symbol}"
    query = f"{origin}{constants.SEARCH_PATH}?query={symbol}&module=api"
    calls = []

    def transport(request):
        if request.method != "GET":
            raise RuntimeError("Expected local GET")
        calls.append(str(request.url))
        if calls == [query]:
            matches = [dict(title=symbol, url=url, text=symbol, module="api")] if found else []
            return httpx.Response(200, json=matches)
        if calls == [query, url]:
            if not found:
                return httpx.Response(404, text="Version unavailable in the local collection")
            content = (f"<main><h1>{symbol}</h1><p>Qiskit {sdk}</p>"
                       f"<pre>{escape(fields['signature'])}</pre><p>{fields['source_sha256']}</p></main>")
            return httpx.Response(200, text=content)
        raise RuntimeError("Unexpected documentation request")

    async with httpx.AsyncClient(transport=httpx.MockTransport(transport), trust_env=False,
                                 follow_redirects=False) as client:
        http.set_http_client(client)
        try:
            results = await data_fetcher.search_qiskit_docs(symbol, scope="api", top_k=1)
            if (results.get("status") != "success" or results["total_results"] != int(found)
                    or (found and results["results"][0]["url"] != url)):
                raise RuntimeError("Unexpected SDK search result")
            page = await data_fetcher.get_page_docs(url, max_length=0)
        finally:
            http.clear_http_client()
    if calls != [query, url] or page["status"] != ("success" if found else "error"):
        raise RuntimeError("Unexpected page retrieval")
    if found and (page["url"] != url or page["has_more"] or fields["source_sha256"] not in page["documentation"]):
        raise RuntimeError("Page provenance mismatch")
    return dict(**fields, status="found" if found else "version_unavailable",
                page_status=200 if found else 404, collection="installed-sdk", transport="in-memory",
                fallback=False, versions={k: version(k) for k in SDK})
