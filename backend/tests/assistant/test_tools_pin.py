from fastapi.routing import APIRoute, iter_route_contexts
from app.assistant.registry import default_registry
from app.core.config import Settings
from app.core.security import require_host, require_host_action
from tests.core.test_security import HOST_ACTION, HOST_ONLY


def test_tools_never_wrap_host_routes(app):
    routes = {(method, route.path): route.original_route for route in iter_route_contexts(app.routes) if isinstance(route.original_route, APIRoute) for method in route.methods}
    for tool in default_registry().offered(Settings()):
        assert tool.needs is None
        if tool.route:
            assert tool.route not in HOST_ONLY | HOST_ACTION
            route = routes[tool.route]
            calls = {d.call for d in route.dependant.dependencies}
            assert require_host not in calls and require_host_action not in calls
