#!/usr/bin/env python3
# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""Drive the Chrome, Edge, Brave or Chromium that is already installed. Standard library only.

No Playwright, no Puppeteer, no download. Talks the Chrome DevTools Protocol over one local
websocket per tab, so tabs can run in parallel from threads.

    from chrome import Browser
    with Browser() as b:
        tab = b.tab(1280, 720)
        tab.goto('page.html')                 # a path or a URL; waits for load and fonts
        n = tab.eval('document.images.length')
        tab.shot('page.png')
        tab.pdf('page.pdf', 13.333, 7.5)

Command line, handy on its own:

    python chrome.py which                    # the browser that will be used
    python chrome.py shot page.html out.png --size 1280x720 [--full] [--dark] [--scale 2]
    python chrome.py pdf page.html out.pdf
    python chrome.py text page.html           # the visible text, for a check without an image

This file is shared. The same copy ships in deck-visuals, animated-readme and ai-prototype-kit.
Fix it in deck-visuals first, then copy it to the others.
"""
import argparse
import base64
import glob
import json
import os
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

__version__ = '1.1.2'


class NoBrowser(RuntimeError):
    """No Chromium-based browser on this machine."""


class PageError(RuntimeError):
    """The page, or a script run in it, failed."""


# ------------------------------------------------------------------ finding a browser

def _candidates():
    env = os.environ.get('CHROME_PATH') or os.environ.get('BROWSER_PATH')
    if env:
        if not os.path.isfile(env):
            raise NoBrowser('CHROME_PATH points to %s, and there is no such file.' % env)
        yield env
    home = Path.home()
    if os.name == 'nt':
        roots = [os.environ.get(k) for k in ('PROGRAMFILES', 'PROGRAMFILES(X86)', 'LOCALAPPDATA')]
        for sub in (r'Google\Chrome\Application\chrome.exe', r'Microsoft\Edge\Application\msedge.exe',
                    r'BraveSoftware\Brave-Browser\Application\brave.exe', r'Chromium\Application\chrome.exe'):
            for root in roots:
                if root:
                    yield os.path.join(root, sub)
        cache = Path(os.environ.get('LOCALAPPDATA') or home) / 'ms-playwright'
        tails = ('chromium-*/chrome-win*/chrome.exe',)
    elif sys.platform == 'darwin':
        for app in ('Google Chrome', 'Microsoft Edge', 'Brave Browser', 'Chromium'):
            for root in ('/Applications', str(home / 'Applications')):
                yield '%s/%s.app/Contents/MacOS/%s' % (root, app, app)
        cache = home / 'Library/Caches/ms-playwright'
        tails = ('chromium-*/chrome-mac*/*.app/Contents/MacOS/*',)
    else:
        for name in ('google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser',
                     'microsoft-edge', 'microsoft-edge-stable', 'brave-browser', 'chrome'):
            hit = shutil.which(name)
            if hit:
                yield hit
        cache = home / '.cache/ms-playwright'
        tails = ('chromium-*/chrome-linux*/chrome',)
    base = os.environ.get('PLAYWRIGHT_BROWSERS_PATH')
    for root in filter(None, (base, str(cache))):
        for tail in tails:
            for hit in sorted(glob.glob(os.path.join(root, tail)), reverse=True):
                yield hit


def find_browser():
    """Path of the browser to use. Raises NoBrowser with the fix in the message."""
    for path in _candidates():
        if path and os.path.isfile(path):
            return path
    raise NoBrowser('No Chrome, Edge, Brave or Chromium found. Install one of them, '
                    'or set CHROME_PATH to its program file.')


# ------------------------------------------------------------------ a small websocket client

class _Socket:
    """Just enough of RFC 6455 to talk to a local DevTools endpoint."""

    def __init__(self, url, timeout):
        u = urllib.parse.urlsplit(url)
        self.s = socket.create_connection((u.hostname, u.port), timeout=timeout)
        self.s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        key = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall(('GET %s HTTP/1.1\r\nHost: %s:%d\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n'
                        'Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n'
                        % (u.path, u.hostname, u.port, key)).encode())
        self.buf = b''
        while b'\r\n\r\n' not in self.buf:
            chunk = self.s.recv(4096)
            if not chunk:
                raise PageError('the browser closed the connection during the handshake')
            self.buf += chunk
        head, self.buf = self.buf.split(b'\r\n\r\n', 1)
        if b' 101 ' not in head.split(b'\r\n', 1)[0]:
            raise PageError('unexpected answer from the browser: %r' % head[:120])

    def _read(self, n):
        parts, have = [self.buf[:n]], min(len(self.buf), n)
        self.buf = self.buf[n:]
        while have < n:
            chunk = self.s.recv(min(1 << 20, n - have))
            if not chunk:
                raise PageError('the browser closed the connection')
            parts.append(chunk)
            have += len(chunk)
        return b''.join(parts)

    def _frame(self, opcode, data):
        mask, n = os.urandom(4), len(data)
        head = bytes([0x80 | opcode])
        if n < 126:
            head += bytes([0x80 | n])
        elif n < 65536:
            head += bytes([0x80 | 126]) + struct.pack('>H', n)
        else:
            head += bytes([0x80 | 127]) + struct.pack('>Q', n)
        if n:
            pad = (mask * (n // 4 + 1))[:n]
            data = (int.from_bytes(data, 'big') ^ int.from_bytes(pad, 'big')).to_bytes(n, 'big')
        self.s.sendall(head + mask + data)

    def send(self, text):
        self._frame(1, text.encode('utf-8'))

    def recv(self, timeout):
        """The next text message. Raises socket.timeout when nothing arrives in time."""
        self.s.settimeout(timeout)
        out = b''
        while True:
            b0, b1 = self._read(2)
            n = b1 & 127
            if n == 126:
                n = struct.unpack('>H', self._read(2))[0]
            elif n == 127:
                n = struct.unpack('>Q', self._read(8))[0]
            data = self._read(n) if n else b''
            op = b0 & 15
            if op == 8:
                raise PageError('the browser closed the tab')
            if op == 9:
                self._frame(10, data)
                continue
            if op == 10:
                continue
            out += data
            if b0 & 0x80:
                return out.decode('utf-8', 'replace')

    def close(self):
        try:
            self._frame(8, b'')
        except OSError:
            pass
        self.s.close()


# ------------------------------------------------------------------ a tab

class Tab:
    def __init__(self, browser, target_id, ws_url, timeout):
        self.browser, self.id, self.timeout = browser, target_id, timeout
        self.ws, self.n, self.events, self.logs = _Socket(ws_url, timeout), 0, [], []
        self.w = self.h = 0
        self.scale = 1
        for domain in ('Page', 'Runtime'):
            self.call(domain + '.enable')

    def call(self, method, _timeout=None, **params):
        """One DevTools command. Returns its result."""
        self.n += 1
        mine = self.n
        self.ws.send(json.dumps({'id': mine, 'method': method, 'params': params}))
        end = time.monotonic() + (_timeout or self.timeout)
        while True:
            msg = self._next(end, method)
            if msg.get('id') == mine:
                if 'error' in msg:
                    raise PageError('%s: %s' % (method, msg['error'].get('message')))
                return msg.get('result', {})
            self._keep(msg)

    def _next(self, end, what):
        left = end - time.monotonic()
        if left <= 0:
            raise PageError('timed out waiting for %s' % what)
        try:
            return json.loads(self.ws.recv(left))
        except socket.timeout:
            raise PageError('timed out waiting for %s' % what)

    def _keep(self, msg):
        name, p = msg.get('method'), msg.get('params', {})
        if name == 'Runtime.exceptionThrown':
            d = p.get('exceptionDetails', {})
            self.logs.append('error: ' + ((d.get('exception') or {}).get('description') or d.get('text') or '?').split('\n')[0])
        elif name == 'Runtime.consoleAPICalled' and p.get('type') in ('error', 'warning', 'assert'):
            self.logs.append('%s: %s' % (p['type'], ' '.join(str(a.get('value', a.get('description', ''))) for a in p.get('args', []))))
        elif name:
            self.events.append(name)

    def _wait_event(self, name, timeout):
        end = time.monotonic() + timeout
        while name not in self.events:
            self._keep(self._next(end, name))

    def size(self, w, h, scale=1, mobile=False):
        self.w, self.h, self.scale = w, h, scale
        self.call('Emulation.setDeviceMetricsOverride', width=w, height=h, deviceScaleFactor=scale, mobile=mobile)

    def media(self, scheme=None, reduced=None, kind=''):
        """scheme 'light' or 'dark', reduced motion True or False, kind '' or 'print'."""
        feats = []
        if scheme:
            feats.append({'name': 'prefers-color-scheme', 'value': scheme})
        if reduced is not None:
            feats.append({'name': 'prefers-reduced-motion', 'value': 'reduce' if reduced else 'no-preference'})
        self.call('Emulation.setEmulatedMedia', media=kind, features=feats)

    def goto(self, where, wait_fonts=True):
        """Open a path or a URL and wait for its load event."""
        s = str(where)
        if '://' not in s.split('?', 1)[0] and not s.startswith(('about:', 'data:')):
            path, sep, rest = s, '', ''
            if not os.path.exists(path):
                for mark in ('?', '#'):
                    if mark in s:
                        path, rest = s.split(mark, 1)
                        sep = mark
                        break
            p = Path(path).resolve()
            if not p.is_file():
                raise PageError('no such file: %s' % path)
            s = p.as_uri() + sep + rest
        self.events.clear()
        r = self.call('Page.navigate', url=s)
        if r.get('errorText'):
            raise PageError('%s: %s' % (s, r['errorText']))
        if r.get('loaderId'):               # absent when only the #fragment changed
            self._wait_event('Page.loadEventFired', self.timeout)
        if wait_fonts:
            self.eval('document.fonts ? document.fonts.ready.then(() => true) : true')
        return self

    def eval(self, js, *args):
        """Run JavaScript and return its JSON value. A promise is awaited.

        With args, `js` is a function: tab.eval('(a, b) => a + b', 1, 2)
        """
        if args:
            js = '(%s)(%s)' % (js, ', '.join(json.dumps(a) for a in args))
        r = self.call('Runtime.evaluate', expression=js, returnByValue=True, awaitPromise=True, userGesture=True)
        if 'exceptionDetails' in r:
            d = r['exceptionDetails']
            raise PageError(((d.get('exception') or {}).get('description') or d.get('text') or 'script failed')[:600])
        return r.get('result', {}).get('value')

    def shot(self, path=None, clip=None, full=False, fmt='png', quality=None, fast=False):
        """Screenshot. clip is (x, y, w, h) in CSS px. Returns the image bytes."""
        p = {'format': fmt, 'optimizeForSpeed': bool(fast)}
        if quality is not None and fmt != 'png':
            p['quality'] = quality
        if full:
            m = self.call('Page.getLayoutMetrics')
            box = m.get('cssContentSize') or m['contentSize']
            clip, p['captureBeyondViewport'] = (0, 0, box['width'], box['height']), True
        if clip:
            p['clip'] = dict(zip(('x', 'y', 'width', 'height'), clip), scale=1)
        data = base64.b64decode(self.call('Page.captureScreenshot', **p)['data'])
        if path:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            Path(path).write_bytes(data)
        return data

    def pdf(self, path, width_in=8.27, height_in=11.69, background=True, margin_in=0):
        r = self.call('Page.printToPDF', printBackground=background, paperWidth=width_in, paperHeight=height_in,
                      marginTop=margin_in, marginBottom=margin_in, marginLeft=margin_in, marginRight=margin_in,
                      preferCSSPageSize=True)
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_bytes(base64.b64decode(r['data']))

    def close(self):
        try:
            self.browser.command('Target.closeTarget', targetId=self.id)
        except Exception:
            pass
        self.ws.close()


# ------------------------------------------------------------------ the browser

PROFILE = 'skill-chrome-'


def _kill(pid):
    try:
        if os.name == 'nt':
            os.kill(pid, signal.SIGTERM)    # on Windows this ends the process, no questions asked
        else:
            os.killpg(os.getpgid(pid), signal.SIGKILL)
    except OSError:
        pass


class _Job:
    """Windows: the browser ends with this script, also when the script is stopped halfway (an agent's
    time limit). Windows ends every process in a job when the last handle to the job closes, and a
    handle closes with the process that holds it, however that process ends."""

    def __init__(self, pid):
        import ctypes
        from ctypes import wintypes as w
        size, k = ctypes.c_size_t, ctypes.WinDLL('kernel32')

        class Limits(ctypes.Structure):     # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
            _fields_ = [('process_time', ctypes.c_int64), ('job_time', ctypes.c_int64), ('flags', w.DWORD),
                        ('min_set', size), ('max_set', size), ('processes', w.DWORD), ('affinity', size),
                        ('priority', w.DWORD), ('scheduling', w.DWORD), ('io', ctypes.c_uint64 * 6),
                        ('memory', size * 4)]
        k.CreateJobObjectW.restype = k.OpenProcess.restype = w.HANDLE
        k.CreateJobObjectW.argtypes = [w.LPVOID, w.LPCWSTR]
        k.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
        k.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD]
        k.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
        k.CloseHandle.argtypes = [w.HANDLE]
        self.k, self.job = k, k.CreateJobObjectW(None, None)
        limits = Limits(flags=0x2000)       # end the processes when the job closes
        proc = k.OpenProcess(0x0101, False, pid)
        ok = (self.job and proc and k.SetInformationJobObject(self.job, 9, ctypes.byref(limits), ctypes.sizeof(limits))
              and k.AssignProcessToJobObject(self.job, proc))
        if proc:
            k.CloseHandle(proc)
        if not ok:
            self.close()

    def close(self):
        """True when there was a job to end."""
        job, self.job = self.job, None
        return bool(job and self.k.CloseHandle(job))


# Mac and Linux: a small shell waits on a pipe from this script. The pipe closes with the script, however
# that ends, and the shell then ends the whole group. It also ends when the browser does.
GUARD = '("$@" </dev/null; kill -9 0) & read -r x; kill -9 0'


def _sweep():
    """Remove profiles that an earlier run could not delete. A browser that still runs keeps its own."""
    for d in glob.glob(os.path.join(tempfile.gettempdir(), PROFILE + '*')):
        try:
            if time.time() - os.path.getmtime(d) < 60:      # may be starting right now
                continue
            try:
                port = int((Path(d) / 'DevToolsActivePort').read_text().split('\n')[0])
                socket.create_connection(('127.0.0.1', port), timeout=0.5).close()
                continue                    # still in use
            except (OSError, ValueError):
                pass
            shutil.rmtree(d, ignore_errors=True)
        except OSError:
            pass


class Browser:
    """One headless browser with a throwaway profile. Use it as a context manager."""

    def __init__(self, path=None, timeout=60, args=()):
        self.path, self.timeout, self.proc = path or find_browser(), timeout, None
        self.port, self.ws, self.n = None, None, 0
        threading.Thread(target=_sweep, daemon=True).start()
        self.profile = tempfile.mkdtemp(prefix=PROFILE)
        cmd = [self.path, '--headless=new', '--remote-debugging-port=0', '--user-data-dir=' + self.profile,
               '--no-first-run', '--no-default-browser-check', '--disable-extensions', '--hide-scrollbars',
               '--mute-audio', '--disable-background-networking', '--disable-component-update', '--disable-sync',
               '--disable-default-apps', '--disable-background-timer-throttling', '--disable-renderer-backgrounding',
               '--disable-backgrounding-occluded-windows', '--force-color-profile=srgb', '--window-size=1280,720',
               '--password-store=basic', '--use-mock-keychain',
               '--disable-gpu']             # a capture takes 0.05 s this way, about 1 s through the GPU
        if hasattr(os, 'geteuid') and os.geteuid() == 0:
            cmd.append('--no-sandbox')      # a root user in a container cannot use the sandbox
        cmd += [*args, 'about:blank']
        if os.name == 'nt':
            stdin, extra = subprocess.DEVNULL, {'creationflags': 0x08000000}
        else:
            stdin, extra = subprocess.PIPE, {'start_new_session': True}
            cmd = ['/bin/sh', '-c', GUARD, 'sh', *cmd]
        self.proc = subprocess.Popen(cmd, stdin=stdin, stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL, **extra)
        try:
            self.job = _Job(self.proc.pid) if os.name == 'nt' else None
        except Exception:                   # no job: close() below still ends the browser
            self.job = None
        self.lock = threading.Lock()
        try:
            self.port = self._port()
        except Exception:
            self.close()
            raise

    def _port(self):
        note, start = Path(self.profile) / 'DevToolsActivePort', time.monotonic()
        while time.monotonic() - start < self.timeout:
            # Edge hands over to a second process and exits with 0, so an early exit is only a
            # failure when no port appears for a while.
            if self.proc.poll() is not None and not note.exists() and time.monotonic() - start > 12:
                raise NoBrowser('%s closed at once (exit %s). Set CHROME_PATH to another browser.'
                                % (self.path, self.proc.returncode))
            try:
                line = note.read_text().split('\n')[0].strip()
                if line:
                    port = int(line)
                    with socket.create_connection(('127.0.0.1', port), timeout=2):
                        return port
            except (OSError, ValueError):
                pass
            time.sleep(0.02)
        raise NoBrowser('%s did not start in %d seconds' % (self.path, self.timeout))

    def _http(self, path, method='GET'):
        req = urllib.request.Request('http://127.0.0.1:%d%s' % (self.port, path), method=method)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))   # never through a system proxy
        with opener.open(req, timeout=self.timeout) as r:
            return r.read()

    def command(self, method, **params):
        """One DevTools command to the browser itself, not to a tab. Safe from several threads."""
        with self.lock:
            if self.ws is None:
                self.ws = _Socket(json.loads(self._http('/json/version'))['webSocketDebuggerUrl'], self.timeout)
            self.n += 1
            self.ws.send(json.dumps({'id': self.n, 'method': method, 'params': params}))
            while True:
                try:
                    msg = json.loads(self.ws.recv(self.timeout))
                except socket.timeout:
                    raise PageError('timed out waiting for %s' % method)
                if msg.get('id') == self.n:
                    if 'error' in msg:
                        raise PageError('%s: %s' % (method, msg['error'].get('message')))
                    return msg.get('result', {})

    def tab(self, w=1280, h=720, scale=1):
        """A new page in its own window. A tab that sits behind another one draws no frames, and
        its screenshot never comes back, so tabs that work in parallel each need a window."""
        target = self.command('Target.createTarget', url='about:blank', newWindow=True)['targetId']
        t = Tab(self, target, 'ws://127.0.0.1:%d/devtools/page/%s' % (self.port, target), self.timeout)
        t.size(w, h, scale)
        return t

    def map(self, fn, items, workers=4, w=1280, h=720, scale=1):
        """fn(tab, item) for every item, spread over `workers` tabs. Results keep the order."""
        items = list(items)
        out, errors, todo = [None] * len(items), [], iter(range(len(items)))
        lock = threading.Lock()

        def run():
            tab = None
            try:
                tab = self.tab(w, h, scale)
                while not errors:
                    with lock:
                        i = next(todo, None)
                    if i is None:
                        return
                    out[i] = fn(tab, items[i])
            except Exception as exc:        # noqa: BLE001  re-raised in the caller
                errors.append(exc)
            finally:
                if tab:
                    tab.close()
        threads = [threading.Thread(target=run, daemon=True) for _ in range(max(1, min(workers, len(items))))]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        if errors:
            raise errors[0]
        return out

    def close(self):
        """End the browser at once. The profile is a throwaway, so there is nothing to save, and a
        polite goodbye takes seconds on a busy machine."""
        if self.job and self.job.close():   # also ends the second process that Edge hands over to
            try:
                self.proc.wait(0.4)         # a busy Windows needs seconds to clear it away; nobody waits for that
            except Exception:
                pass
        elif self.proc and self.proc.poll() is None:
            _kill(self.proc.pid)
            try:
                self.proc.wait(5)
            except Exception:
                pass
        elif self.port:                     # Edge handed over to a second process: end that one
            try:
                for p in self.command('SystemInfo.getProcessInfo')['processInfo']:
                    if p.get('type') == 'browser':
                        _kill(p['id'])
            except Exception:
                try:
                    self.command('Browser.close')
                except Exception:
                    pass
        if self.ws:
            self.ws.s.close()
        end = time.monotonic() + 0.4        # Windows keeps a lock for a moment; _sweep takes what is left
        while True:
            shutil.rmtree(self.profile, ignore_errors=True)
            if not os.path.isdir(self.profile) or time.monotonic() > end:
                break
            time.sleep(0.05)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


# ------------------------------------------------------------------ command line

def main(argv=None):
    ap = argparse.ArgumentParser(description='Use the installed browser from the command line.')
    ap.add_argument('do', choices=['which', 'shot', 'pdf', 'text'])
    ap.add_argument('page', nargs='?', help='a file or a URL')
    ap.add_argument('out', nargs='?')
    ap.add_argument('--size', default='1280x720')
    ap.add_argument('--scale', type=float, default=1)
    ap.add_argument('--full', action='store_true', help='the whole page, not only the first screen')
    ap.add_argument('--dark', action='store_true')
    ap.add_argument('--wait', type=float, default=0, help='extra seconds before the capture')
    a = ap.parse_args(argv)
    try:
        if a.do == 'which':
            print(find_browser())
            return 0
        if not a.page or (a.do != 'text' and not a.out):
            ap.error('%s needs a page%s' % (a.do, '' if a.do == 'text' else ' and an output file'))
        w, h = (int(x) for x in a.size.lower().split('x'))
        with Browser() as b:
            t = b.tab(w, h, a.scale)
            t.media('dark' if a.dark else 'light')
            t.goto(a.page)
            if a.wait:
                time.sleep(a.wait)
            if a.do == 'shot':
                t.shot(a.out, full=a.full)
            elif a.do == 'pdf':
                t.pdf(a.out)
            else:
                print(t.eval('document.body.innerText'))
            for line in t.logs:
                print('page ' + line, file=sys.stderr)
        if a.out:
            print('%s (%.1f KB)' % (a.out, os.path.getsize(a.out) / 1024))
        return 0
    except (NoBrowser, PageError) as exc:
        print('[ERROR] %s' % exc, file=sys.stderr)
        return 1


if __name__ == '__main__':
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main())
