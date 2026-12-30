"""Per-client HTTP/1.1 observations for the two isolated Qdrant probes."""
from contextlib import ExitStack, contextmanager
from contextvars import ContextVar
from functools import partial
import select
import threading
import time
from unittest.mock import patch
from weakref import WeakKeyDictionary, ref


# Warmup requests do not run inside a measured case.
_CASE = ContextVar("retrieval_case", default=(0, None))
_MIXED_CASE = ContextVar("mixed_case", default=(None, None, None))
MAX_CONNECTIONS = 1024  # 480 queries, 157 writes and collection administration.
MAX_MIXED_CONNECTIONS = 4096  # Also count connections closed during the 100k ingest.
PEER_STAGES = ("send", "headers_start", "headers_failed")
PEER_STATES = ("clear", "read_hangup", "hangup", "error")
FAILURE_STATES = (*PEER_STATES, "readable")


def _peer_state(outer, *, failed: bool = False) -> str | None:
    """Sample Linux poll flags without reading, peeking or changing the stream."""
    try:
        sock = outer._connection._network_stream.get_extra_info("socket")
        poll = select.poll()
        poll.register(sock, select.POLLRDHUP | (select.POLLIN if failed else 0))
        events = poll.poll(0)
        # A competing close may have invalidated or recycled the descriptor
        # during poll. Never associate a replacement with the original query.
        flags = events[0][1] if events else 0
        if sock.fileno() < 0 or flags & select.POLLNVAL:
            return None
        if flags & select.POLLERR:
            return "error"
        if flags & select.POLLHUP:
            return "hangup"
        if flags & select.POLLRDHUP:
            return "read_hangup"
        if failed and flags & select.POLLIN:
            return "readable"
        return "clear" if not flags else None
    except (AttributeError, OSError, TypeError, ValueError, OverflowError):
        return None  # No poll support, non-socket stream or concurrent close.


@contextmanager
def measured_case(workers, route):
    token = _CASE.set((workers, route))
    try:
        yield
    finally:
        _CASE.reset(token)


@contextmanager
def mixed_case(cycle, role, index):
    """Bind the actual submitted task to a query, independent of its send order."""
    token = _MIXED_CASE.set((cycle, role, index))
    try:
        yield
    finally:
        _MIXED_CASE.reset(token)


class ConnectionTrace:
    """Track accepted sends and pool-initiated closes in one disposable sync client.

    httpcore's ordinary close trace has no request ID. Only observe the
    owning pool's close list, so a request's own error cleanup cannot look
    like a competing pool close. Never read a socket or retain a request.
    """

    def __init__(self, *, mixed=False, observe_peer=False):
        if observe_peer and not mixed:
            raise ValueError("Peer observation requires the mixed diagnostic")
        self.mixed = mixed
        self.observe_peer = observe_peer
        self._start = time.perf_counter_ns()
        self._lock = threading.Lock()
        self._ids = WeakKeyDictionary()
        self._count = 0
        self._closes = {}
        self._last_point = {}
        self._pool = None
        self.available = False

    def _now(self):
        return time.perf_counter_ns() - self._start

    def _identity(self, outer):
        # Weak keys distinguish object lifetimes even if a descriptor or
        # Python address is recycled. IDs are local to one collection.
        with self._lock:
            if outer not in self._ids:
                if self._count >= (MAX_MIXED_CONNECTIONS if self.mixed else MAX_CONNECTIONS):
                    self.available = False
                    return None
                self._count += 1
                self._ids[outer] = self._count
            return self._ids[outer]

    @staticmethod
    def observation(*, mixed=False):
        fields = {"id": None, "request_no": None, "send_ns": None,
                  "headers_failed_ns": None, "pool_close": None}
        if mixed:
            cycle, role, index = _MIXED_CASE.get()
            return {**fields, "cycle": cycle, "role": role, "index": index,
                    "headers_start_ns": None, "body_complete_ns": None}
        workers, route = _CASE.get()
        return {**fields, "workers": workers, "route": route}

    def bind(self, row, prefix):
        """Bind callbacks to one request. Keep only the last point response per connection."""
        item = row.get("connection")
        if not self.observe_peer:
            return partial(self.observe, item=item) if item is not None else None
        query = item is not None
        if query:
            item.update(peer=dict.fromkeys(PEER_STAGES), previous_point=None)
        elif prefix in ("rag-upsert", "rag-retrieve", "rag-delete"):
            # Successful point calls only contribute to the bounded predecessor map.
            item = self.observation(mixed=True)
            row["headers_failed_peer"] = None
        else:
            return None
        connection = None

        def capture(event, info):
            nonlocal connection
            outer = self.observe(event, info, item)
            if outer is not None:
                connection = ref(outer)
                if not query or item["request_no"] == 1:
                    return
                item["peer"]["send"] = _peer_state(outer)
                with self._lock:
                    prior = self._last_point.get(item["id"])
                if prior is not None and prior[0] == item["request_no"] - 1:
                    item["previous_point"] = prior[1]
            elif connection is None:
                return
            elif event == "http11.receive_response_headers.failed":
                state = _peer_state(connection(), failed=True)
                if query:
                    item["peer"]["headers_failed"] = state
                else:
                    row["headers_failed_peer"] = state
            elif query and event == "http11.receive_response_headers.started" and item["request_no"] > 1:
                item["peer"]["headers_start"] = _peer_state(connection())
            elif not query and event == "http11.receive_response_body.complete":
                with self._lock:
                    self._last_point[item["id"]] = (item["request_no"], {
                        "operation": prefix[4:], "id": row["id"], "body_complete_ns": item["body_complete_ns"],
                    })

        return capture

    def observe(self, event, info, item):
        if self.mixed:
            if event == "http11.receive_response_headers.started":
                item["headers_start_ns"] = self._now()
            elif event == "http11.receive_response_body.complete":
                item["body_complete_ns"] = self._now()
        if event == "http11.receive_response_headers.failed":
            item["headers_failed_ns"] = self._now()
        if event != "http11.send_request_headers.started" or not self.available:
            return
        # This trace point follows the HTTP/1.1 state lock and request
        # counter increment. A rejected pool assignment never reaches it.
        sent = self._now()
        try:
            outer, = (r.connection for r in tuple(self._pool._requests) if r.request is info["request"])
            number = outer._connection._request_count
            key = self._identity(outer)
            if key is None or item["id"] is not None:
                self.available = False
                return
            item.update(id=key, request_no=number, send_ns=sent)
            return outer
        except (AttributeError, KeyError, TypeError, ValueError):
            self.available = False

    def _close(self, outer, close):
        inner = getattr(outer, "_connection", None)
        if inner is None or not self.available:
            return close()
        try:
            number, state = inner._request_count, inner._state.name
        except AttributeError:
            self.available = False
            return close()
        started = self._now()
        try:
            result = close()
        except BaseException:
            self.available = False
            raise
        ended = self._now()
        key = self._identity(outer)
        if key is not None:
            with self._lock:
                if key in self._closes or number != inner._request_count:
                    self.available = False  # Ambiguous sample.
                else:
                    self._closes[key] = (number, {"state": state, "start_ns": started, "end_ns": ended})
        return result

    @contextmanager
    def watch(self, api, report):
        """Observe the exact pool selected for this URL. Leave other clients alone."""
        import httpcore
        import httpx

        schema = 8 if self.observe_peer else (7 if self.mixed else 6)
        report.update(schema=schema, connection_trace_available=False)
        select_transport = getattr(api._client, "_transport_for_url", None)
        transport = select_transport(httpx.URL(api.host)) if select_transport else None
        pool = getattr(transport, "_pool", None)
        if (getattr(httpcore, "__version__", None) != "1.0.9" or type(pool) is not httpcore.ConnectionPool
                or getattr(pool, "_http2", True)):
            yield
            return
        original = pool._close_connections

        def observe_closes(closing):
            if not closing or not self.available:
                return original(closing)
            # The pool has already selected and removed these connections.
            # Keep its own cancellation handling, call order and exceptions.
            with ExitStack() as stack:
                for outer in closing:
                    wrapper = partial(self._close, outer, outer.close)
                    stack.enter_context(patch.object(outer, "close", wrapper))
                return original(closing)

        self._pool = pool
        self.available = True
        try:
            with patch.object(pool, "_close_connections", observe_closes):
                yield
        finally:
            self._pool = None
            # Workers have joined. A close can precede the send callback,
            # or happen on a different thread after the response returned.
            for row in report["queries"]:
                item = row["connection"]
                event = self._closes.get(item["id"])
                if event is not None and event[0] == item["request_no"]:
                    item["pool_close"] = event[1]
            report["connection_trace_available"] = self.available
            self.available = False
