"""XLeRobot's two-wheel cart, copied unchanged from https://github.com/Vector-Wangel/XLeRobot
(software/src/robots/xlerobot_2wheels, commit 7af6d56, Apache-2.0, see LICENSE). Do not edit these
files: what we need different is in devices/cart.py, so that a newer version can simply be copied over.
"""
from .config_xlerobot_2wheels import XLerobot2WheelsConfig
from .xlerobot_2wheels import XLerobot2Wheels

__all__ = ["XLerobot2Wheels", "XLerobot2WheelsConfig"]
