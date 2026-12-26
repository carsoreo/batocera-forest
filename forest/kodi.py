"""Questions to Kodi, through its JSON-RPC."""

import codecs
import json
import socket
import threading
import time


class Line:
    """All questions on one line, which is closed when nothing was asked for a while. Kodi 21 has its lines in a list
    without a lock: one that comes or goes while Kodi tells the others something, such as the volume that was set on it,
    can take Kodi with it. keeps: seconds without a question. It listens on the box only"""

    def __init__(self, port=9090, keeps=5):
        self.port, self.keeps, self.lock = port, keeps, threading.RLock()
        self.line, self.number, self.used, self.timer = None, 0, 0, None

    def ask(self, method, params=None, wait=2):
        """the answer, or None. wait: seconds, whether it is silent or its notices go on and on. A question that was not
        answered in time is not asked again: it may have been an order"""
        with self.lock:
            fresh = self.line is None
            try:
                try:
                    return self.send(method, params, wait)
                except ConnectionError:
                    if fresh:
                        raise
                    # Kodi has ended since the last question, and may be there again
                    self.close()
                    return self.send(method, params, wait)
            except (OSError, ValueError):
                self.close()
                return None
            finally:
                self.rest()

    def send(self, method, params, wait):
        if not self.line:
            self.line = socket.create_connection(("127.0.0.1", self.port), 1)
            self.text, self.letters = "", codecs.getincrementaldecoder("utf-8")("ignore")
        self.number += 1
        said = {"jsonrpc": "2.0", "id": self.number, "method": method, "params": params or {}}
        self.line.sendall(json.dumps(said).encode())
        end = time.monotonic() + wait
        while (left := end - time.monotonic()) > 0:
            self.line.settimeout(left)
            data = self.line.recv(65536)
            if not data:
                raise ConnectionError
            self.text = (self.text + self.letters.decode(data)).lstrip()
            while self.text:  # its notices come on the same line, and half of one may stay for the next question
                try:
                    said, used = json.JSONDecoder().raw_decode(self.text)
                except ValueError:
                    break
                self.text = self.text[used:].lstrip()
                if isinstance(said, dict) and said.get("id") == self.number:
                    return said.get("result")
        raise TimeoutError

    def rest(self):
        self.used = time.monotonic()
        if self.timer:
            self.timer.cancel()
        self.timer = None
        if self.line:
            self.timer = threading.Timer(self.keeps, self.hang_up)
            self.timer.daemon = True
            self.timer.start()

    def hang_up(self):
        with self.lock:
            # a question may have come in between
            if time.monotonic() - self.used >= self.keeps - 0.1:
                self.close()

    def close(self):
        if self.line:
            self.line.close()
        self.line = None
