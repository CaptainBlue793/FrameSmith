# ============================================================
#  GPU POLLER
#  Talks directly to your RTX 5070 Ti via pynvml
#  Collects: temp, VRAM, clock speed, power draw, GPU load
# ============================================================

import pynvml
import logging

logger = logging.getLogger(__name__)


class GPUPoller:

    def __init__(self, gpu_index: int = 0):
        """
        gpu_index: which GPU to monitor (0 = your primary RTX 5070 Ti)
        """
        self.gpu_index = gpu_index
        self.handle = None
        self._initialized = False

    def initialize(self):
        """Call this once before starting to poll."""
        try:
            pynvml.nvmlInit()
            self.handle = pynvml.nvmlDeviceGetHandleByIndex(self.gpu_index)
            self._initialized = True
            gpu_name = pynvml.nvmlDeviceGetName(self.handle)
            logger.info(f"GPUPoller initialized for: {gpu_name}")
            print(f"[GPU Poller] Connected to: {gpu_name}")
        except pynvml.NVMLError as e:
            logger.error(f"Failed to initialize NVML: {e}")
            raise

    def _safe_get(self, fn, default=-1):
        """
        Safely call a pynvml function.
        If the GPU does not support it, return the default value instead of crashing.
        """
        try:
            return fn()
        except pynvml.NVMLError:
            return default

    def poll(self) -> dict:
        """
        Poll the GPU right now and return all stats as a dictionary.
        Call this every few seconds inside the agent loop.
        """
        if not self._initialized:
            raise RuntimeError("GPUPoller not initialized. Call initialize() first.")

        # Temperature in Celsius
        temp = self._safe_get(
            lambda: pynvml.nvmlDeviceGetTemperature(
                self.handle, pynvml.NVML_TEMPERATURE_GPU
            )
        )

        # VRAM usage
        mem_info = self._safe_get(
            lambda: pynvml.nvmlDeviceGetMemoryInfo(self.handle)
        )
        if mem_info != -1:
            vram_used_mb  = round(mem_info.used  / 1024 / 1024, 1)
            vram_total_mb = round(mem_info.total / 1024 / 1024, 1)
            vram_pct      = round((mem_info.used / mem_info.total) * 100, 1)
        else:
            vram_used_mb = vram_total_mb = vram_pct = -1

        # GPU core utilization %
        utilization = self._safe_get(
            lambda: pynvml.nvmlDeviceGetUtilizationRates(self.handle)
        )
        gpu_load_pct = utilization.gpu if utilization != -1 else -1

        # Clock speeds in MHz
        clock_graphics = self._safe_get(
            lambda: pynvml.nvmlDeviceGetClockInfo(
                self.handle, pynvml.NVML_CLOCK_GRAPHICS
            )
        )
        clock_mem = self._safe_get(
            lambda: pynvml.nvmlDeviceGetClockInfo(
                self.handle, pynvml.NVML_CLOCK_MEM
            )
        )

        # Power draw in Watts
        power_mw = self._safe_get(
            lambda: pynvml.nvmlDeviceGetPowerUsage(self.handle)
        )
        power_w = round(power_mw / 1000, 1) if power_mw != -1 else -1

        # Fan speed %
        fan_speed = self._safe_get(
            lambda: pynvml.nvmlDeviceGetFanSpeed(self.handle)
        )

        stats = {
            "temp_celsius":  temp,
            "vram_used_mb":  vram_used_mb,
            "vram_total_mb": vram_total_mb,
            "vram_used_pct": vram_pct,
            "gpu_load_pct":  gpu_load_pct,
            "clock_mhz":     clock_graphics,
            "mem_clock_mhz": clock_mem,
            "power_watts":   power_w,
            "fan_speed_pct": fan_speed,
        }

        logger.debug(f"GPU poll: {stats}")
        return stats

    def shutdown(self):
        """Call this when the agent loop stops."""
        if self._initialized:
            pynvml.nvmlShutdown()
            self._initialized = False
            logger.info("GPUPoller shut down.")


# ── Quick test — run this file directly to verify it works ──
if __name__ == "__main__":
    poller = GPUPoller(gpu_index=0)
    poller.initialize()

    print("\n--- GPU Stats ---")
    stats = poller.poll()
    for key, value in stats.items():
        print(f"  {key}: {value}")

    poller.shutdown()