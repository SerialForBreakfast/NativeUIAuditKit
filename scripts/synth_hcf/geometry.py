"""Integer pixel rectangles in top-left image coordinates."""
from __future__ import annotations

from dataclasses import dataclass

LETTERBOX_SIDE = 640


@dataclass(frozen=True)
class Rect:
    x: int
    y: int
    width: int
    height: int

    @property
    def right(self) -> int:
        return self.x + self.width

    @property
    def bottom(self) -> int:
        return self.y + self.height

    @property
    def area(self) -> int:
        return max(0, self.width) * max(0, self.height)

    def expanded(self, amount: int) -> "Rect":
        return Rect(self.x - amount, self.y - amount, self.width + 2 * amount, self.height + 2 * amount)

    def scaled_about_center(self, factor: float) -> "Rect":
        if factor == 1.0:
            return self
        width = round(self.width * factor)
        height = round(self.height * factor)
        return Rect(self.x - (width - self.width) // 2, self.y - (height - self.height) // 2, width, height)

    def clipped(self, image_width: int, image_height: int) -> "Rect":
        left, top = max(0, self.x), max(0, self.y)
        right, bottom = min(image_width, self.right), min(image_height, self.bottom)
        return Rect(left, top, max(0, right - left), max(0, bottom - top))

    def contains(self, other: "Rect") -> bool:
        return self.x <= other.x and self.y <= other.y and self.right >= other.right and self.bottom >= other.bottom

    def intersects(self, other: "Rect") -> bool:
        return self.x < other.right and other.x < self.right and self.y < other.bottom and other.y < self.bottom

    def corners(self, supersample: int = 1) -> list[int]:
        """PIL ``[x0, y0, x1, y1]`` with an inclusive far edge."""
        s = supersample
        return [self.x * s, self.y * s, self.right * s - 1, self.bottom * s - 1]

    def as_dict(self) -> dict[str, int]:
        return {"x": self.x, "y": self.y, "width": self.width, "height": self.height}

    def vision_normalized(self, image_width: int, image_height: int) -> dict[str, float]:
        """Vision convention: origin bottom-left, values in [0, 1]."""
        return {
            "x": round(self.x / image_width, 6),
            "y": round(1.0 - self.bottom / image_height, 6),
            "width": round(self.width / image_width, 6),
            "height": round(self.height / image_height, 6),
        }

    def encoded_short_side(self, image_width: int, image_height: int) -> float:
        """Short side after NUIAK's 640 x 640 letterbox (HCF337 section 2)."""
        return round(min(self.width, self.height) * LETTERBOX_SIDE / max(image_width, image_height), 3)


def visible_fraction(full: Rect, image_width: int, image_height: int) -> float:
    if full.area == 0:
        return 0.0
    return full.clipped(image_width, image_height).area / full.area
