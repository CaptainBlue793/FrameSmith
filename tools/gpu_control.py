# ============================================================
#  GPU CONTROL
#  Lets the agent change GPU power limits and clock offsets
#  on the RTX 5070 Ti via pynvml / nvidia-ml-py
# ============================================================

import logging
import pynvml

logger = logging.getLogger(__name__)


class GPUControl:

    def __init__(self, gpu_index: int = 0):
        self.gpu_index = gpu_index
        self.handle    = None
        self._initialized = False

    def initialize(self):
        """Initialize NVML connection."""
        try:
            pynvml.nvmlInit()
            self.handle = pynvml.nvmlDeviceGetHandleByIndex(self.gpu_index)
            self._initialized = True
            logger.info("GPUControl initialized.")
            print("[GPUControl] Ready.")
        except pynvml.NVMLError as e:
            logger.error(f"GPUControl init failed: {e}")
            raise

    def _check_init(self):
        if not self._initialized:
            raise RuntimeError("GPUControl not initialized. Call initialize() first.")

    # ── Power limit ───────────────────────────────────────────

    def set_power_limit(self, watts: int) -> bool:
        """
        Set GPU power limit in Watts.
        RTX 5070 Ti range: ~150W - 285W
        Returns True if successful.
        """
        self._check_init()
        try:
            mw = watts * 1000   # pynvml uses milliwatts
            pynvml.nvmlDeviceSetPowerManagementLimit(self.handle, mw)
            logger.info(f"Power limit set to {watts}W")
            print(f"[GPUControl] Power limit → {watts}W")
            return True
        except pynvml.NVMLError as e:
            logger.warning(f"Could not set power limit: {e}")
            return False

    def get_power_limit(self) -> int:
        """Get current power limit in Watts."""
        self._check_init()
        try:
            mw = pynvml.nvmlDeviceGetPowerManagementLimit(self.handle)
            return mw // 1000
        except pynvml.NVMLError:
            return -1

    def reset_power_limit(self) -> bool:
        """Reset power limit back to GPU default."""
        self._check_init()
        try:
            default_mw = pynvml.nvmlDeviceGetPowerManagementDefaultLimit(self.handle)
            pynvml.nvmlDeviceSetPowerManagementLimit(self.handle, default_mw)
            logger.info(f"Power limit reset to default: {default_mw // 1000}W")
            print(f"[GPUControl] Power limit reset to default: {default_mw // 1000}W")
            return True
        except pynvml.NVMLError as e:
            logger.warning(f"Could not reset power limit: {e}")
            return False

    # ── Performance mode ──────────────────────────────────────

    def set_performance_mode(self, mode: str = "auto") -> bool:
        """
        Set GPU performance state.
        mode: 'max'  → force maximum clocks (P0 state)
              'auto' → let driver decide (default)
        Returns True if successful.
        """
        self._check_init()
        try:
            if mode == "max":
                pynvml.nvmlDeviceSetGpuOperationMode(
                    self.handle, pynvml.NVML_GOM_ALL_ON
                )
                logger.info("GPU set to MAX performance mode.")
                print("[GPUControl] Performance mode → MAX")
            else:
                pynvml.nvmlDeviceSetGpuOperationMode(
                    self.handle, pynvml.NVML_GOM_LOW_DP
                )
                logger.info("GPU set to AUTO performance mode.")
                print("[GPUControl] Performance mode → AUTO")
            return True
        except pynvml.NVMLError as e:
            logger.warning(f"Could not set performance mode: {e}")
            return False

    # ── Info ──────────────────────────────────────────────────

    def get_current_limits(self) -> dict:
        """Return current GPU limits and clocks."""
        self._check_init()

        def safe(fn, default=-1):
            try:
                return fn()
            except pynvml.NVMLError:
                return default

        return {
            "power_limit_w":   safe(lambda: pynvml.nvmlDeviceGetPowerManagementLimit(self.handle) // 1000),
            "max_clock_mhz":   safe(lambda: pynvml.nvmlDeviceGetMaxClockInfo(self.handle, pynvml.NVML_CLOCK_GRAPHICS)),
            "cur_clock_mhz":   safe(lambda: pynvml.nvmlDeviceGetClockInfo(self.handle, pynvml.NVML_CLOCK_GRAPHICS)),
        }

    def shutdown(self):
        """Shutdown NVML."""
        if self._initialized:
            pynvml.nvmlShutdown()
            self._initialized = False
            logger.info("GPUControl shut down.")


# ── Quick test ───────────────────────────────────────────────
if __name__ == "__main__":
    ctrl = GPUControl(gpu_index=0)
    ctrl.initialize()

    print("\n--- Current GPU Limits ---")
    limits = ctrl.get_current_limits()
    for key, value in limits.items():
        print(f"  {key}: {value}")

    ctrl.shutdown()
