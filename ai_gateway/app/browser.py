import asyncio
import base64
import json
import threading
import time
import urllib.parse
import urllib.request
from collections import OrderedDict
from pathlib import Path
from typing import Any, Dict, Optional

from . import config, egress


class BrowserError(Exception):
    pass


def _http_json(url: str, method: str = "GET", timeout: int = 15) -> Any:
    request = urllib.request.Request(url, method=method)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        body = response.read().decode("utf-8", errors="replace")
    return json.loads(body) if body.strip() else {}


class ChromePage:
    def __init__(self, session_key: str):
        self.session_key = session_key
        self.ws = None
        self.target_id: Optional[str] = None
        self.counter = 0
        self.lock = threading.RLock()
        self.created = time.time()

    def _open_target(self) -> None:
        try:
            data = _http_json(f"{config.CHROME_URL}/json/new?about:blank", method="PUT")
        except Exception:
            data = _http_json(f"{config.CHROME_URL}/json/new?about:blank", method="GET")
        ws_url = data.get("webSocketDebuggerUrl")
        if not ws_url:
            raise BrowserError("chrome did not return a debugger websocket")
        import websocket

        self.ws = websocket.create_connection(ws_url, timeout=config.CHROME_TIMEOUT)
        self.target_id = data.get("id")
        self.call("Page.enable", {})
        self.call("Runtime.enable", {})
        self.call("Network.enable", {})
        if config.CHROME_USER_AGENT:
            self.call(
                "Network.setUserAgentOverride",
                {
                    "userAgent": config.CHROME_USER_AGENT,
                    "acceptLanguage": config.CHROME_ACCEPT_LANGUAGE,
                    "platform": "Linux x86_64",
                },
            )
        self.call(
            "Emulation.setDeviceMetricsOverride",
            {
                "width": config.CHROME_VIEWPORT_WIDTH,
                "height": config.CHROME_VIEWPORT_HEIGHT,
                "deviceScaleFactor": 1,
                "mobile": False,
            },
        )

    def _ensure(self) -> None:
        if self.ws is None:
            self._open_target()

    def close(self) -> None:
        with self.lock:
            try:
                if self.ws is not None:
                    self.ws.close()
            except Exception:
                pass
            self.ws = None
            if self.target_id:
                try:
                    urllib.request.urlopen(f"{config.CHROME_URL}/json/close/{self.target_id}", timeout=5).read()
                except Exception:
                    pass

    def call(self, method: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        with self.lock:
            self._ensure()
            self.counter += 1
            call_id = self.counter
            self.ws.send(json.dumps({"id": call_id, "method": method, "params": params or {}}))
            deadline = time.time() + config.CHROME_TIMEOUT
            while time.time() < deadline:
                raw = self.ws.recv()
                if not raw:
                    continue
                message = json.loads(raw)
                if message.get("id") == call_id:
                    if "error" in message:
                        raise BrowserError(str(message["error"]))
                    return message.get("result", {})
            raise BrowserError(f"chrome timed out on {method}")

    def evaluate(self, expression: str) -> Any:
        result = self.call(
            "Runtime.evaluate",
            {
                "expression": expression,
                "returnByValue": True,
                "awaitPromise": True,
                "userGesture": True,
            },
        )
        if result.get("exceptionDetails"):
            raise BrowserError(str(result["exceptionDetails"].get("text", "javascript error")))
        return result.get("result", {}).get("value")

    def _guard_url(self, url: str) -> None:
        if not url:
            return
        try:
            egress.check_url(url)
        except egress.EgressError as exc:
            try:
                self.call("Page.navigate", {"url": "about:blank"})
            except BrowserError:
                pass
            raise BrowserError(str(exc)) from exc

    def navigate(self, url: str, wait_ms: int = 1200) -> Dict[str, Any]:
        if not url.startswith(("http://", "https://")):
            raise BrowserError("only http(s) URLs are allowed")
        self._guard_url(url)
        self.call("Page.navigate", {"url": url})
        deadline = time.time() + config.CHROME_TIMEOUT
        while time.time() < deadline:
            try:
                state = self.evaluate("document.readyState")
            except BrowserError:
                state = None
            if state == "complete":
                break
            time.sleep(0.25)
        time.sleep(max(0, wait_ms) / 1000.0)
        return self.page_info()

    def page_info(self) -> Dict[str, Any]:
        script = """
        (() => {
          const text = (document.body ? document.body.innerText : '') || '';
          return {
            url: location.href,
            title: document.title,
            text: text.slice(0, %d)
          };
        })()
        """ % config.BROWSER_READ_LIMIT
        return self.evaluate(script) or {}

    def read(self, selector: Optional[str] = None) -> Dict[str, Any]:
        if selector:
            selector_json = json.dumps(selector)
            script = """
            (() => {
              const el = document.querySelector(%s);
              if (!el) return {found: false, url: location.href, title: document.title};
              return {found: true, url: location.href, title: document.title, text: (el.innerText || el.textContent || '').slice(0, %d)};
            })()
            """ % (selector_json, config.BROWSER_READ_LIMIT)
            return self.evaluate(script) or {}
        return self.page_info()

    def _wait_after_action(self, before_url: str, wait_ms: int = 2500) -> Dict[str, Any]:
        deadline = time.time() + max(1.0, wait_ms / 1000.0)
        current: Dict[str, Any] = {}
        stable_url = ""
        stable_count = 0
        while time.time() < deadline:
            try:
                current = self.evaluate(
                    "({url: location.href, title: document.title, ready: document.readyState, "
                    "text_len: (document.body ? document.body.innerText.length : 0)})"
                ) or {}
            except BrowserError:
                current = {}
                stable_count = 0
                time.sleep(0.2)
                continue
            url = str(current.get("url") or "")
            self._guard_url(url)
            if current.get("ready") == "complete" and url and (
                url != before_url or int(current.get("text_len") or 0) > 0
            ):
                if url == stable_url:
                    stable_count += 1
                else:
                    stable_url = url
                    stable_count = 1
                if stable_count >= 2:
                    time.sleep(0.2)
                    break
            else:
                stable_count = 0
            time.sleep(0.2)
        if not current:
            try:
                current = self.evaluate("({url: location.href, title: document.title})") or {}
            except BrowserError:
                current = {}
        return current

    def click(
        self,
        selector: Optional[str] = None,
        text: Optional[str] = None,
        index: Optional[int] = None,
        wait_ms: int = 2500,
    ) -> Dict[str, Any]:
        script = """
        (() => {
          const selector = %s;
          const wanted = %s;
          const index = %s;
          const norm = (value) => (value || '').replace(/\\s+/g, ' ').trim().toLowerCase();
          let el = null;
          if (selector) {
            el = document.querySelector(selector);
          } else if (index) {
            el = document.querySelector('[data-hexai-search-result="' + index + '"]');
          } else if (wanted) {
            const candidates = Array.from(document.querySelectorAll('button, a, [role="button"], input[type="submit"], input[type="button"], summary, label'));
            const target = norm(wanted);
            el = candidates.find((node) => norm(node.innerText || node.value || node.getAttribute('aria-label') || node.title) === target)
              || candidates.find((node) => norm(node.innerText || node.value || node.getAttribute('aria-label') || node.title).includes(target));
          }
          if (!el) return {clicked: false, reason: 'element not found'};
          el.scrollIntoView({block: 'center', inline: 'center'});
          if (el.tagName === 'A' && el.getAttribute('target') === '_blank') el.setAttribute('target', '_self');
          const info = {
            tag: el.tagName,
            text: norm(el.innerText || el.value || el.getAttribute('aria-label') || '').slice(0, 120),
            href: el.getAttribute('href') || null,
          };
          const beforeUrl = location.href;
          el.focus();
          el.click();
          return {clicked: true, before_url: beforeUrl, element: info};
        })()
        """ % (json.dumps(selector or ""), json.dumps(text or ""), json.dumps(int(index or 0)))
        result = self.evaluate(script) or {}
        if result.get("clicked"):
            before = str(result.get("before_url") or "")
            page = self._wait_after_action(before, wait_ms)
            result["url"] = page.get("url")
            result["title"] = page.get("title")
            result["navigated"] = bool(page.get("url") and page.get("url") != before)
        return result

    def type_text(self, selector: Optional[str], text: str, label: Optional[str] = None) -> Dict[str, Any]:
        script = """
        (() => {
          const selector = %s;
          const label = %s;
          const value = %s;
          const norm = (v) => (v || '').replace(/\\s+/g, ' ').trim().toLowerCase();
          let el = null;
          if (selector) el = document.querySelector(selector);
          if (!el && label) {
            const fields = Array.from(document.querySelectorAll('input, textarea, [contenteditable="true"]'));
            const target = norm(label);
            el = fields.find((node) => {
              const id = node.getAttribute('id');
              const lab = id ? document.querySelector(`label[for="${id}"]`) : null;
              return norm(node.getAttribute('aria-label') || node.getAttribute('placeholder') || node.getAttribute('name') || (lab && lab.innerText)) === target;
            }) || fields.find((node) => {
              const id = node.getAttribute('id');
              const lab = id ? document.querySelector(`label[for="${id}"]`) : null;
              return norm(node.getAttribute('aria-label') || node.getAttribute('placeholder') || node.getAttribute('name') || (lab && lab.innerText)).includes(target);
            });
          }
          if (!el) return {typed: false, reason: 'field not found'};
          el.scrollIntoView({block: 'center'});
          el.focus();
          if (el.isContentEditable) {
            el.textContent = value;
            el.dispatchEvent(new InputEvent('input', {bubbles: true, data: value, inputType: 'insertText'}));
          } else {
            const proto = el instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
            const setter = Object.getOwnPropertyDescriptor(proto, 'value').set;
            setter.call(el, value);
            el.dispatchEvent(new Event('input', {bubbles: true}));
            el.dispatchEvent(new Event('change', {bubbles: true}));
          }
          return {typed: true, tag: el.tagName};
        })()
        """ % (json.dumps(selector or ""), json.dumps(label or ""), json.dumps(text))
        return self.evaluate(script) or {}

    def screenshot(self, path: Path) -> str:
        data = self.call("Page.captureScreenshot", {"format": "png"})
        raw = data.get("data")
        if not raw:
            raise BrowserError("screenshot failed")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(base64.b64decode(raw))
        return str(path)

    def _extract_search_results(
        self, row_selector: str, link_selector: str, snippet_selector: str
    ) -> Dict[str, Any]:
        script = """
        (() => {
          const rows = Array.from(document.querySelectorAll(%s)).slice(0, 10);
          let index = 0;
          const results = [];
          for (const row of rows) {
            const link = row.querySelector(%s);
            if (!link) continue;
            index += 1;
            link.setAttribute('data-hexai-search-result', String(index));
            const snippet = row.querySelector(%s);
            results.push({
              index: index,
              title: (link.innerText || link.textContent || '').replace(/\\s+/g, ' ').trim(),
              url: link.href || '',
              snippet: snippet ? (snippet.innerText || snippet.textContent || '').replace(/\\s+/g, ' ').trim() : '',
              selector: '[data-hexai-search-result="' + index + '"]'
            });
          }
          return {
            url: location.href,
            title: document.title,
            results: results.filter((row) => row.title && row.url),
            text: (document.body ? document.body.innerText : '').slice(0, 3000)
          };
        })()
        """ % (
            json.dumps(row_selector),
            json.dumps(link_selector),
            json.dumps(snippet_selector),
        )
        return self.evaluate(script) or {}

    def search(self, query: str) -> Dict[str, Any]:
        encoded = urllib.parse.quote_plus(query)
        attempts = [
            (
                "duckduckgo",
                config.CHROME_SEARCH_URL.replace("{query}", encoded),
                ".result",
                ".result__a",
                ".result__snippet",
            ),
            (
                "bing",
                config.CHROME_SEARCH_FALLBACK_URL.replace("{query}", encoded),
                "li.b_algo",
                "h2 a",
                ".b_caption p, .b_snippet",
            ),
        ]
        last: Dict[str, Any] = {}
        seen = set()
        for engine, url, row_selector, link_selector, snippet_selector in attempts:
            if not url or url in seen:
                continue
            seen.add(url)
            try:
                self.navigate(url, wait_ms=1000)
                data = self._extract_search_results(row_selector, link_selector, snippet_selector)
            except BrowserError as exc:
                last = {"url": url, "title": "", "results": [], "error": str(exc)}
                last["engine"] = engine
                continue
            data["engine"] = engine
            data["query"] = query
            if data.get("results"):
                data["note"] = (
                    "The search page is still open in the browser. Click a result with "
                    "web_click using index, selector, or visible text, then web_read."
                )
                return data
            last = data
        last["query"] = query
        last.setdefault("results", [])
        low = str(last.get("text") or "").lower()
        last["blocked"] = any(
            token in low
            for token in (
                "captcha",
                "unusual traffic",
                "complete the following challenge",
                "verification required",
                "not a robot",
            )
        )
        return last


class BrowserPool:
    def __init__(self, max_pages: int = 8):
        self.max_pages = max_pages
        self.pages: "OrderedDict[str, ChromePage]" = OrderedDict()
        self.lock = threading.Lock()

    def get(self, key: str) -> ChromePage:
        with self.lock:
            page = self.pages.get(key)
            if page is None:
                page = ChromePage(key)
                self.pages[key] = page
            self.pages.move_to_end(key)
            while len(self.pages) > self.max_pages:
                _, old = self.pages.popitem(last=False)
                old.close()
            return page

    def close(self, key: str) -> None:
        with self.lock:
            page = self.pages.pop(key, None)
        if page:
            page.close()

    def close_all(self) -> None:
        with self.lock:
            pages = list(self.pages.values())
            self.pages.clear()
        for page in pages:
            page.close()


POOL = BrowserPool()


async def run(key: str, action: str, **kwargs: Any) -> Any:
    if not config.ENABLE_BROWSER:
        raise BrowserError("browser tools are disabled")

    def _run() -> Any:
        page = POOL.get(key)
        if action == "open":
            return page.navigate(kwargs["url"], kwargs.get("wait_ms", 1200))
        if action == "read":
            return page.read(kwargs.get("selector"))
        if action == "click":
            return page.click(
                kwargs.get("selector"),
                kwargs.get("text"),
                kwargs.get("index"),
                kwargs.get("wait_ms", 2500),
            )
        if action == "type":
            return page.type_text(kwargs.get("selector"), kwargs.get("text", ""), kwargs.get("label"))
        if action == "search":
            return page.search(kwargs["query"])
        if action == "screenshot":
            return {"path": page.screenshot(Path(kwargs["path"]))}
        if action == "close":
            POOL.close(key)
            return {"closed": True}
        raise BrowserError(f"unknown browser action: {action}")

    return await asyncio.to_thread(_run)
