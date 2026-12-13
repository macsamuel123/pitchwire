"""Deterministic fakes for every external provider.

Tests always use them, and FAKE_PROVIDERS=true switches the app to them for e2e and local
demos (refused when ENVIRONMENT=prod). No fake touches the network.
"""
