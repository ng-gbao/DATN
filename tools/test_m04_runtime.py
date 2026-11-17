"""Fail repository CI if packaged artifacts diverge from the approved registry."""

import unittest

from generate_m04_runtime import verify


class RuntimeRegistry(unittest.TestCase):
    def test_generated_modules_schema_and_profiles(self):
        verify()
