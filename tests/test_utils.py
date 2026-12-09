# Copyright (c) 2025, Renaud Allard <renaud@allard.it>
# All rights reserved.
#
# Redistribution and use in source and binary forms, with or without
# modification, are permitted provided that the following conditions are met:
#
# 1. Redistributions of source code must retain the above copyright notice,
#    this list of conditions and the following disclaimer.
#
# 2. Redistributions in binary form must reproduce the above copyright notice,
#    this list of conditions and the following disclaimer in the documentation
#    and/or other materials provided with the distribution.
#
# THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
# AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
# IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE
# ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE
# LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR
# CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF
# SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS
# INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN
# CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
# ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE
# POSSIBILITY OF SUCH DAMAGE.

"""Tests for utility functions."""

from types import SimpleNamespace

from custom_components.dnsdist.const import CONF_IS_GROUP, CONF_MEMBERS
from custom_components.dnsdist.utils import (
    build_device_info,
    coerce_int,
    compute_window_total,
    is_group_entry,
    slugify_rule,
)


class TestCoerceInt:
    """Tests for coerce_int function."""

    def test_integer_input(self):
        assert coerce_int(42) == 42
        assert coerce_int(0) == 0
        assert coerce_int(-5) == -5

    def test_float_input(self):
        assert coerce_int(3.14) == 3
        assert coerce_int(9.99) == 9
        assert coerce_int(-2.5) == -2

    def test_string_input(self):
        assert coerce_int("123") == 123
        assert coerce_int("45.67") == 45
        assert coerce_int("-10") == -10

    def test_bool_input(self):
        assert coerce_int(True) == 1
        assert coerce_int(False) == 0

    def test_invalid_input_returns_zero(self):
        assert coerce_int(None) == 0
        assert coerce_int("not a number") == 0
        assert coerce_int("") == 0
        assert coerce_int([]) == 0
        assert coerce_int({}) == 0


class TestIsGroupEntry:
    """Tests for is_group_entry function."""

    def entry(self, **data):
        return SimpleNamespace(data=data)

    def test_flag_marks_a_group(self):
        assert is_group_entry(self.entry(**{CONF_IS_GROUP: True})) is True

    def test_members_alone_mark_a_group(self):
        """Entries predating the flag carry nothing but the member list."""
        assert is_group_entry(self.entry(**{CONF_MEMBERS: ["dns1"]})) is True

    def test_a_host_is_not_a_group(self):
        assert is_group_entry(self.entry(host="10.0.0.1")) is False

    def test_a_host_with_the_flag_off_is_not_a_group(self):
        assert is_group_entry(self.entry(**{CONF_IS_GROUP: False})) is False

    def test_an_empty_member_list_is_not_a_group(self):
        assert is_group_entry(self.entry(**{CONF_MEMBERS: []})) is False


class TestSlugifyRule:
    """Tests for slugify_rule function."""

    def test_basic_rule_names(self):
        assert slugify_rule("Block Ads") == "block-ads"
        assert slugify_rule("allow-list") == "allow-list"

    def test_empty_generates_hash(self):
        result = slugify_rule("")
        assert result.startswith("rule-")
        assert len(result) > 5

    def test_none_generates_hash(self):
        result = slugify_rule(None)
        assert result.startswith("rule-")

    def test_whitespace_only_generates_hash(self):
        result = slugify_rule("   ")
        assert result.startswith("rule-")

    def test_special_characters(self):
        assert slugify_rule("Rule #1 (main)") == "rule-1-main"


class TestComputeWindowTotal:
    """Tests for compute_window_total function."""

    def test_empty_history(self):
        assert compute_window_total([], 1000.0, 3600, 100) == 0

    def test_single_entry_within_window(self):
        history = [(900.0, 50)]
        # now=1000, window=3600, so horizon=1000-3600=-2600
        # Entry at 900 is after horizon, baseline=50
        # delta = 100 - 50 = 50
        assert compute_window_total(history, 1000.0, 3600, 100) == 50

    def test_all_entries_within_window(self):
        history = [
            (100.0, 10),
            (200.0, 20),
            (300.0, 30),
        ]
        # horizon = 1000 - 3600 = -2600, all entries after horizon
        # baseline = first entry = 10
        # delta = 100 - 10 = 90
        assert compute_window_total(history, 1000.0, 3600, 100) == 90

    def test_entries_before_and_after_horizon(self):
        # horizon = 1000 - 100 = 900
        history = [
            (800.0, 40),  # before horizon
            (950.0, 60),  # after horizon
        ]
        # Interpolation between (800, 40) and (950, 60) at t=900
        # span = 950 - 800 = 150
        # fraction = (900 - 800) / 150 = 100/150 = 0.6667
        # baseline = 40 + (60 - 40) * 0.6667 = 40 + 13.33 = 53.33
        # delta = 100 - 53 = 47
        result = compute_window_total(history, 1000.0, 100, 100)
        assert result == 47

    def test_exact_horizon_match(self):
        history = [
            (800.0, 30),
            (900.0, 50),  # exactly at horizon
            (950.0, 70),
        ]
        # horizon = 1000 - 100 = 900
        # Entry at 900 exactly matches horizon, baseline = 50
        # delta = 100 - 50 = 50
        assert compute_window_total(history, 1000.0, 100, 100) == 50

    def test_all_entries_before_horizon(self):
        history = [
            (100.0, 10),
            (200.0, 20),
        ]
        # horizon = 1000 - 100 = 900, all entries before
        # Uses last entry as baseline = 20
        # delta = 100 - 20 = 80
        assert compute_window_total(history, 1000.0, 100, 100) == 80

    def test_negative_delta_returns_zero(self):
        history = [(900.0, 150)]
        # current_total (100) < baseline (150)
        # delta would be negative, should return 0
        assert compute_window_total(history, 1000.0, 3600, 100) == 0

    def test_large_window(self):
        history = [(0.0, 0)]
        # 24 hour window
        assert compute_window_total(history, 86400.0, 86400, 1000) == 1000


class TestBuildDeviceInfo:
    """Tests for build_device_info function."""

    def test_host_http(self):
        coord = SimpleNamespace(_name="dns1", _host="10.0.0.1", _port=8083, _use_https=False)
        info = build_device_info(coord, False)
        assert info.get("identifiers") == {("dnsdist", "host:dns1")}
        assert info.get("model") == "dnsdist Host"
        assert info.get("configuration_url") == "http://10.0.0.1:8083"

    def test_host_https(self):
        coord = SimpleNamespace(_name="dns1", _host="dns.example", _port=443, _use_https=True)
        info = build_device_info(coord, False)
        assert info.get("configuration_url") == "https://dns.example:443"

    def test_group_has_no_url(self):
        coord = SimpleNamespace(_name="all")
        info = build_device_info(coord, True)
        assert info.get("identifiers") == {("dnsdist", "group:all")}
        assert info.get("model") == "dnsdist Group"
        assert info.get("configuration_url") is None
