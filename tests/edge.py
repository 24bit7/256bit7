"""Headless Edge, run the way WebView2 runs 256bit7's pages (file URLs, file access allowed), for
tests of what the page itself does. No window opens. Every web address is sent to a proxy that
isn't there, so a page that needs the internet fails here as it would offline."""
import json
import shutil
import socket
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

EDGE = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")


def available():
    return EDGE.exists()


class Page:
    def __init__(self, url):
        from websockets.sync.client import connect
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        self._profile = tempfile.mkdtemp(prefix="256bit7-edge-")
        self._proc = subprocess.Popen(
            [str(EDGE), "--headless=new", "--disable-gpu", "--allow-file-access-from-files", "--no-first-run",
             "--proxy-server=127.0.0.1:9", "--proxy-bypass-list=<-loopback>",
             f"--remote-debugging-port={port}", f"--user-data-dir={self._profile}", "about:blank"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        page = None
        for _ in range(150):
            try:
                tabs = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=2))
                page = next(t for t in tabs if t["type"] == "page")
                break
            except Exception:
                time.sleep(0.1)
        if page is None:
            self.close()
            raise RuntimeError("Edge didn't start")
        self._ws = connect(page["webSocketDebuggerUrl"], max_size=2 ** 26)
        self._n = 0
        self._call("Page.navigate", url=url)
        self.wait_for("document.readyState === 'complete'", 20)

    def _call(self, method, **params):
        self._n += 1
        self._ws.send(json.dumps({"id": self._n, "method": method, "params": params}))
        while True:
            m = json.loads(self._ws.recv())
            if m.get("id") == self._n:
                if "error" in m:
                    raise RuntimeError(m["error"])
                return m.get("result", {})

    def eval(self, expression):
        """The value of a JavaScript expression; a promise is waited for."""
        r = self._call("Runtime.evaluate", expression=expression, returnByValue=True, awaitPromise=True)
        if "exceptionDetails" in r:
            raise RuntimeError(r["exceptionDetails"].get("exception", {}).get("description") or r["exceptionDetails"])
        return r.get("result", {}).get("value")

    def wait_for(self, expression, seconds=30):
        end = time.time() + seconds
        while time.time() < end:
            if self.eval(expression):
                return True
            time.sleep(0.2)
        raise TimeoutError(expression)

    def close(self):
        try:
            self._ws.close()
        except Exception:
            pass
        self._proc.kill()
        self._proc.wait(timeout=10)
        shutil.rmtree(self._profile, ignore_errors=True)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
