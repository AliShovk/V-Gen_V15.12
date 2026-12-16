"""Conservative, approximate UI envelopes in normalized video coordinates."""

ZONES = {
    "shorts": (.07, .11, .84, .77),
    "reels": (.07, .13, .86, .74),
}
SAFE = (
    max(box[0] for box in ZONES.values()), max(box[1] for box in ZONES.values()),
    min(box[2] for box in ZONES.values()), min(box[3] for box in ZONES.values()),
)


def caption_width(width, requested):
    return min(requested, width * (SAFE[2] - SAFE[0] - .02))


def caption_center(width, height, y, box_height):
    top = SAFE[1] * height + box_height / 2
    bottom = SAFE[3] * height - box_height / 2
    return width * (SAFE[0] + SAFE[2]) / 2, max(top, min(y, bottom, height * .68))
