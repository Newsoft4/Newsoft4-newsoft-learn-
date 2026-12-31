from django.conf import settings
from django.test.runner import DiscoverRunner


class Runner(DiscoverRunner):
    """Sample people in the tests have not read the terms of use, so the gate
    is off here. tests_safety.py switches it on to test it."""

    def setup_test_environment(self, **kwargs):
        super().setup_test_environment(**kwargs)
        settings.TERMS_GATE = False
