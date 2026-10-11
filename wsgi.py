"""WSGI entry point for hosting (e.g. PythonAnywhere, gunicorn).

`app.py` runs Flask's development server for local use (debug on). A hosting service instead imports
the `application` object below and serves it with a production web server, so debug mode is never on
when the app is reachable from the internet. Settings such as SECRET_KEY come from environment
variables (see docs/deployment.md).
"""
from app_core import create_app

application = create_app()
