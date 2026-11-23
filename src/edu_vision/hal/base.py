"""One hardware abstraction interface, multiple board backends."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Optional


@dataclass(frozen=True)
class BoardInfo:
    name: str
    backend: str
    detail: str = ""


class Camera(ABC):
    """Frame source. Frames are numpy uint8 HWC arrays when a camera is present."""

    @abstractmethod
    def open(self) -> None: ...

    @abstractmethod
    def read(self) -> Any: ...

    @abstractmethod
    def close(self) -> None: ...

    @property
    @abstractmethod
    def name(self) -> str: ...


class GPIO(ABC):
    """Button input and optional vibration output.

    Pin numbers never live in this interface; they come from config.
    """

    def open(self) -> None:
        """Optional one-time setup. Concrete backends override this."""
        return None

    @abstractmethod
    def button_pressed(self) -> bool: ...

    @abstractmethod
    def set_vibration(self, on: bool) -> None: ...

    @abstractmethod
    def close(self) -> None: ...

    @property
    @abstractmethod
    def name(self) -> str: ...


class Audio(ABC):
    """Playback primitives. Speech synthesis lives in language.tts."""

    def open(self) -> None:
        """Optional one-time setup (e.g. mixer volume). Override if needed."""
        return None

    @abstractmethod
    def play_wav(self, path: str) -> bool: ...

    @abstractmethod
    def beep(self, frequency_hz: int, duration_ms: int) -> bool: ...

    @abstractmethod
    def close(self) -> None: ...

    @property
    @abstractmethod
    def name(self) -> str: ...


class NPU(ABC):
    """Optional accelerator handle. CPU backends report unavailable."""

    @abstractmethod
    def available(self) -> bool: ...

    @abstractmethod
    def info(self) -> str: ...

    @abstractmethod
    def close(self) -> None: ...

    @property
    @abstractmethod
    def name(self) -> str: ...


class HardwareBackend(ABC):
    @abstractmethod
    def board_info(self) -> BoardInfo: ...

    @abstractmethod
    def camera(self) -> Camera: ...

    @abstractmethod
    def gpio(self) -> GPIO: ...

    @abstractmethod
    def audio(self) -> Audio: ...

    @abstractmethod
    def npu(self) -> NPU: ...

    def close(self) -> None:
        for closeable in (self.camera(), self.gpio(), self.audio(), self.npu()):
            try:
                closeable.close()
            except Exception:  # pragma: no cover - best-effort cleanup
                pass


class NullGPIO(GPIO):
    name = "null-gpio"

    def button_pressed(self) -> bool:
        return False

    def set_vibration(self, on: bool) -> None:
        return None

    def close(self) -> None:
        return None


class NullNPU(NPU):
    name = "none"

    def available(self) -> bool:
        return False

    def info(self) -> str:
        return "no NPU backend on this board (CPU inference only)"

    def close(self) -> None:
        return None


class NullAudio(Audio):
    name = "null-audio"

    def __init__(self, logger: Any = None) -> None:
        self._log = logger

    def play_wav(self, path: str) -> bool:
        if self._log:
            self._log.info("audio playback skipped (null backend): %s", path)
        return False

    def beep(self, frequency_hz: int, duration_ms: int) -> bool:
        if self._log:
            self._log.debug("beep skipped (null backend): %s Hz / %s ms", frequency_hz, duration_ms)
        return False

    def close(self) -> None:
        return None


class NullCamera(Camera):
    name = "null-camera"

    def __init__(self, logger: Any = None) -> None:
        self._log = logger

    def open(self) -> None:
        if self._log:
            self._log.warning("No camera backend available; object/text modes cannot capture frames")

    def read(self) -> Optional[Any]:
        return None

    def close(self) -> None:
        return None
