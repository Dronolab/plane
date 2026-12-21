# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Dronolab: the only password rule is the minimum length.
# Keep in sync with PASSWORD_MIN_LENGTH in packages/constants/src/auth/index.ts
PASSWORD_MIN_LENGTH = 5


def is_password_strong(password):
    return len(password) >= PASSWORD_MIN_LENGTH
