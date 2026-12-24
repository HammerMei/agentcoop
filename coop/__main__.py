# SPDX-License-Identifier: Apache-2.0
"""``python -m coop``: the same command as the ``coop`` binary."""

from .entry import main

raise SystemExit(main())
