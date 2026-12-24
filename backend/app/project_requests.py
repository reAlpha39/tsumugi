"""Keep deletion exclusive with project requests that may have opened its database."""

import threading

from starlette.responses import JSONResponse


class ProjectRequests:
    def __init__(self, app, changes: set[object] | None = None):
        self.app = app
        self.changes = set() if changes is None else changes  # the open requests that change something
        self.lock = threading.Lock()
        self.active: dict[str, int] = {}
        self.deleting: set[str] = set()

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        if scope['method'] in ('GET', 'HEAD'):
            return await self._guard(scope, receive, send)
        change = object()
        self.changes.add(change)
        try:
            await self._guard(scope, receive, send)
        finally:
            self.changes.discard(change)

    async def _guard(self, scope, receive, send):
        parts = scope['path'].strip('/').split('/')
        all_chats = parts == ['api', 'assistant', 'chats']
        if not all_chats and (len(parts) < 2 or parts[:2] != ['api', 'projects']):
            return await self.app(scope, receive, send)
        key = parts[2] if len(parts) > 2 and not all_chats else '*'
        deleting = not all_chats and scope['method'] == 'DELETE' and len(parts) == 3
        with self.lock:
            busy = (bool(key in self.deleting or self.active.get(key) or self.active.get('*')) if deleting
                    else key in self.deleting or (key == '*' and bool(self.deleting)))
            if not busy:
                if deleting:
                    self.deleting.add(key)
                else:
                    self.active[key] = self.active.get(key, 0) + 1
        if busy:
            return await JSONResponse({'detail': 'project is busy; try again shortly'}, status_code=409)(scope, receive, send)
        try:
            await self.app(scope, receive, send)
        finally:
            with self.lock:
                if deleting:
                    self.deleting.remove(key)
                else:
                    self.active[key] -= 1
                    if not self.active[key]:
                        del self.active[key]
