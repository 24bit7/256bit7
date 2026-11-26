r"""The settings window: ui\settings.html made live.

Windows calls a screensaver with /c to configure it; this is that window. The
page shows the handful of settings and the state of the library, and calls back
into ConfigApi for everything else: save, Refresh Now, Sign In and Sign Out,
Preview (the show in its own process) and Close. The sign-in window opens as a
second window in the same loop, so the two share the browser profile under
cache\webview; Sign Out clears that profile's cookies and removes the jar.
"""
import json
import subprocess
import threading
from datetime import datetime
from pathlib import Path

import settings as settings_mod
import signin
from photos import MEGABYTE, Library, Rule

import paths

PAGE = paths.UI / "settings.html"


def signed_in(jar_path):
    try:
        return signin.is_signed_in(json.loads(Path(jar_path).read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return False


def when(then, now=None):
    """'today at 18:00', 'yesterday at 09:12', 'on 20 November', 'on 3 March 2025', or 'never'."""
    if then is None:
        return "never"
    now = now or datetime.now()
    days = (now.date() - then.date()).days
    if days == 0:
        return f"today at {then:%H:%M}"
    if days == 1:
        return f"yesterday at {then:%H:%M}"
    if then.year == now.year:
        return f"on {then.day} {then:%B}"
    return f"on {then.day} {then:%B %Y}"


def status(lib, jar_path, cache_dir, now=None):
    """What the Photos box shows."""
    photos = lib.count()
    return {
        "signed_in": signed_in(jar_path),
        "photos": photos,
        "people": len(lib.people()),
        "with_faces": lib.with_faces(),
        "with_scenery": lib.count(Rule(faces=True, scenery=True)),
        "tags": len(lib.tags()),
        "refreshed": when(lib.refreshed(), now),
        "cache_mb": round(lib.cache_bytes() / 1_000_000),
        "cap_mb": round(lib.cap_bytes / MEGABYTE),
    }


def sign_out(jar_path, ua_path):
    for p in (jar_path, ua_path):
        try:
            Path(p).unlink()
        except OSError:
            pass


class ConfigApi:
    """What the settings page can call."""

    def __init__(self, paths, log=None):
        # paths: settings, db, photos, env, jar, ua, profile, signin_log, show_command (see paths.config_paths)
        self.p = paths
        self.log = log or (lambda msg: None)
        self.window = None
        self.signin_window = None

    def _lib(self):
        return Library(self.p["db"], self.p["photos"])

    def load(self):
        lib = self._lib()
        try:
            return {"settings": settings_mod.load(self.p["settings"]),
                    "status": status(lib, self.p["jar"], self.p["photos"])}
        finally:
            lib.close()

    def save(self, values):
        settings_mod.save(values, self.p["settings"])
        return True

    def refresh(self):
        """Refresh Now, on a thread; progress goes to the page as it happens."""
        def work():
            lib = self._lib()
            try:
                from amazon import Amazon
                with Amazon.from_files(self.p["env"], self.p["jar"], ua_path=self.p["ua"]) as am:
                    def progress(done, total):
                        self._js(f"progress('{done} of {total} photos')")

                    def labels(field, label, i, of):
                        self._js(f"progress('tags and people: {i} of {of}')")
                    seen, new, gone = lib.refresh(am, progress=progress, label_progress=labels)
                self._js(f"refreshed({json.dumps(status(lib, self.p['jar'], self.p['photos']))}, "
                         f"'{new} new, {gone} gone.')")
            except Exception as e:
                self.log(f"refresh failed: {e}")
                self._js(f"refreshed(null, {json.dumps(str(e))})")
            finally:
                lib.close()
        threading.Thread(target=work, daemon=True).start()
        return True

    def sign_in(self):
        def done(saved):
            self.signin_window = None
            self._js(f"signedIn({json.dumps(saved)})")
        self.signin_window = signin.open_window(self.p["jar"], self.p["ua"], log_path=self.p["signin_log"], on_done=done)
        return True

    def sign_out(self):
        sign_out(self.p["jar"], self.p["ua"])
        try:
            self.window.clear_cookies()
        except Exception as e:
            self.log(f"clear_cookies: {e}")
        return True

    def preview(self):
        subprocess.Popen(self.p["show_command"])
        return True

    def close(self):
        if self.window:
            self.window.destroy()
        return True

    def _js(self, code):
        if self.window:
            try:
                self.window.evaluate_js(code)
            except Exception as e:
                self.log(f"evaluate_js: {e}")


def run(paths, log=None):
    import webview

    api = ConfigApi(paths, log)
    Path(paths["profile"]).mkdir(parents=True, exist_ok=True)
    Path(paths["settings"]).parent.mkdir(parents=True, exist_ok=True)
    window = webview.create_window("256bit7 Settings", PAGE.resolve().as_uri(), js_api=api,
                                   width=600, height=760, resizable=False, background_color="#1b1d22")
    api.window = window
    webview.start(private_mode=False, storage_path=str(paths["profile"]))
