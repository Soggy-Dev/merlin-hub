"""No test asks the router that is really running: its answers come from Google and would use up the owner's allowance. A test that needs an answer brings its own."""
from briefing import general


def _none():
    raise ValueError("no router in tests")


general.router = _none
