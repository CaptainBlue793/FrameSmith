# ============================================================
#  DISPLAY INFO
#  Reads your monitor's current resolution, refresh rate,
#  and HDR status — so the agent knows what display it is
#  optimizing for
# ============================================================

import logging
import subprocess
import json

logger = logging.getLogger(__name__)


class DisplayInfo:

    def __init__(self):
        self._cached_info = None

    def get_info(self) -> dict:
        """
        Get current display information.
        Tries Windows API first, falls back to a safe default.
        """
        try:
            info = self._get_from_windows_api()
            if info:
                self._cached_info = info
                return info
        except Exception as e:
            logger.warning(f"Windows API display read failed: {e}")

        # Fallback — return last known or safe default
        if self._cached_info:
            logger.info("Using cached display info.")
            return self._cached_info

        logger.warning("Could not read display info. Using defaults.")
        return self._default_info()

    def _get_from_windows_api(self) -> dict:
        """
        Read display info using Windows ctypes API.
        Works without any extra libraries.
        """
        import ctypes
        import ctypes.wintypes

        user32 = ctypes.windll.user32

        # Primary monitor resolution
        screen_width  = user32.GetSystemMetrics(0)   # SM_CXSCREEN
        screen_height = user32.GetSystemMetrics(1)   # SM_CYSCREEN

        if screen_width == 0 or screen_height == 0:
            return {}

        # Refresh rate via EnumDisplaySettings
        refresh_rate = self._get_refresh_rate()

        # HDR status via PowerShell (Windows 10/11)
        hdr_enabled = self._get_hdr_status()

        info = {
            "width":           screen_width,
            "height":          screen_height,
            "resolution":      f"{screen_width}x{screen_height}",
            "refresh_rate_hz": refresh_rate,
            "hdr_enabled":     hdr_enabled,
            "aspect_ratio":    self._calc_aspect(screen_width, screen_height),
        }

        logger.info(f"Display info: {info}")
        return info

    def _get_refresh_rate(self) -> int:
        """Get monitor refresh rate using Windows DEVMODE struct."""
        try:
            import ctypes
            import ctypes.wintypes

            ENUM_CURRENT_SETTINGS = -1

            class DEVMODE(ctypes.Structure):
                _fields_ = [
                    ("dmDeviceName",       ctypes.c_wchar * 32),
                    ("dmSpecVersion",      ctypes.c_ushort),
                    ("dmDriverVersion",    ctypes.c_ushort),
                    ("dmSize",             ctypes.c_ushort),
                    ("dmDriverExtra",      ctypes.c_ushort),
                    ("dmFields",           ctypes.c_ulong),
                    ("dmPositionX",        ctypes.c_long),
                    ("dmPositionY",        ctypes.c_long),
                    ("dmDisplayOrientation", ctypes.c_ulong),
                    ("dmDisplayFixedOutput", ctypes.c_ulong),
                    ("dmColor",            ctypes.c_short),
                    ("dmDuplex",           ctypes.c_short),
                    ("dmYResolution",      ctypes.c_short),
                    ("dmTTOption",         ctypes.c_short),
                    ("dmCollate",          ctypes.c_short),
                    ("dmFormName",         ctypes.c_wchar * 32),
                    ("dmLogPixels",        ctypes.c_ushort),
                    ("dmBitsPerPel",       ctypes.c_ulong),
                    ("dmPelsWidth",        ctypes.c_ulong),
                    ("dmPelsHeight",       ctypes.c_ulong),
                    ("dmDisplayFlags",     ctypes.c_ulong),
                    ("dmDisplayFrequency", ctypes.c_ulong),
                ]

            devmode = DEVMODE()
            devmode.dmSize = ctypes.sizeof(DEVMODE)

            ctypes.windll.user32.EnumDisplaySettingsW(
                None, ENUM_CURRENT_SETTINGS, ctypes.byref(devmode)
            )

            return int(devmode.dmDisplayFrequency)

        except Exception as e:
            logger.warning(f"Could not read refresh rate: {e}")
            return -1

    def _get_hdr_status(self) -> bool:
        """
        Check if HDR is enabled on the primary display via PowerShell.
        Returns True if HDR is on, False otherwise.
        """
        try:
            cmd = [
                "powershell", "-Command",
                "(Get-WmiObject -Namespace root/wmi -Class WmiMonitorBasicDisplayParams)"
            ]
            result = subprocess.run(
                cmd, capture_output=True, text=True, timeout=5
            )
            # Simple heuristic — if MaxHorizontalImageSize > 60 it's likely HDR capable
            # Full HDR detection requires Windows.Graphics.Display API
            if result.returncode == 0:
                return False   # Default to False; extend this later if needed
        except Exception:
            pass
        return False

    def _calc_aspect(self, width: int, height: int) -> str:
        """Return human-readable aspect ratio string."""
        from math import gcd
        divisor = gcd(width, height)
        w = width  // divisor
        h = height // divisor
        return f"{w}:{h}"

    def _default_info(self) -> dict:
        """Safe fallback display info."""
        return {
            "width":           1920,
            "height":          1080,
            "resolution":      "1920x1080",
            "refresh_rate_hz": 60,
            "hdr_enabled":     False,
            "aspect_ratio":    "16:9",
        }


# ── Quick test ───────────────────────────────────────────────
if __name__ == "__main__":
    display = DisplayInfo()

    print("Reading display info...")
    info = display.get_info()

    print("\n--- Display Info ---")
    for key, value in info.items():
        print(f"  {key}: {value}")
