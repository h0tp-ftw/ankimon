"""Build ``addon_files/spinda_spot_map.png`` from Spinda's animated sprites.

DEV-ONLY: needed again only if the 327.gif sprites are replaced. Needs numpy, scipy
and Pillow, and the downloaded sprites:

    python3 harness/build_spinda_spot_map.py [sprites_dir] [--output map.png]

The map says which point of the *static* sprite's head each pixel of the
animation shows, so ``functions/spinda.py`` can put the same spots on both:

1. The head is an ellipsoid. Its position and rotation in every frame are found
   by matching a face texture, itself averaged over all frames, and the outline.
2. A least-cost seam along the chin cuts the head from the body.
3. The ears are ellipsoids too, tracked the same way by the spot and the spiral
   on them, their silhouette, and the place on the head where they grow. The
   spot alone is not enough: it is often half hidden behind the ear's edge.

The output has one cell per frame, 10 in a row: red and green are twice the x
and y on the static sprite, blue is the part * 80 (1 head, 2 left ear, 3 right
ear) or 0 for "never paint". It can be touched up in an image editor.
"""

import argparse
import multiprocessing
import pathlib

import numpy as np
from PIL import Image
from scipy.ndimage import (
    binary_dilation,
    gaussian_filter,
    gaussian_filter1d,
    label,
    map_coordinates,
)
from scipy.optimize import least_squares

ADDON = pathlib.Path(__file__).resolve().parents[1] / "src" / "Ankimon"
OUTPUT = ADDON / "addon_files" / "spinda_spot_map.png"

COLUMNS = 10
CLEAR, DARK, FUR, SPOT = range(4)
HEAD, LEFT, RIGHT = 1, 2, 3
AXES = np.array([17.0, 15.0, 15.0])  # The head's half width, height and depth.
KEY_FRAME = 45  # Looks straight at the camera, head tilted.
KEY_POSE = (27.5, 34, 0, 0, 0.4)  # x, y, pitch, yaw, roll

# The same for the ears. Their y axis points to the root, z out of the spiral.
EAR_AXES = np.array([7.5, 11.0, 6.5])
EAR_KEY_FRAME = {LEFT: 38, RIGHT: 39}
EAR_KEY_POSE = {LEFT: (15, 11, 0, 0, -0.49), RIGHT: (49, 24, 0, 0, 1.19)}
EAR_ROOT = {LEFT: (-0.6, -0.8, 0), RIGHT: (0.6, -0.8, 0)}  # On the unit head.

# On the static sprite: the point between the eyes, pixels per radian around
# it, the centre of each ear's spiral, and the direction from there to its root.
FACE, FACE_SCALE = (43.8, 45.5), 11
FACE_LON, FACE_LAT = 0.02, 0.24
EAR_CENTER = {LEFT: (35.7, 28.7), RIGHT: (57.5, 29)}
EAR_AXIS = {LEFT: (0.32, 0.95), RIGHT: (-0.45, 0.9)}

# Where the spiral's centre is on each animated ear, as longitude and latitude, and
# the static sprite's pixels per radian across and along the ear. The spots of the
# animation are no guide: they are not where the static sprite's spots would be.
EAR_SPIRAL = {LEFT: (-0.1, -0.2), RIGHT: (0, -0.08)}
EAR_SCALE = {LEFT: (5.4, 7.5), RIGHT: (5.1, 7.7)}


def load(path):
    image, frames = Image.open(path), []
    for index in range(image.n_frames):
        image.seek(index)
        frames.append(np.array(image.convert("RGBA")))
    return np.stack(frames)


def classify(frames):
    rgb = frames[..., :3].astype(int)
    high, low = rgb.max(-1), rgb.min(-1)
    kinds = np.full(high.shape, FUR)
    kinds[(high - low) / np.maximum(high, 1) > 0.4] = SPOT
    kinds[high < 112] = DARK
    kinds[frames[..., 3] < 128] = CLEAR
    return kinds


def rotation(pitch, yaw, roll):
    cx, sx, cy, sy = np.cos(pitch), np.sin(pitch), np.cos(yaw), np.sin(yaw)
    cz, sz = np.cos(roll), np.sin(roll)
    return (
        np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
        @ np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
        @ np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    )


class HeadTracker:
    """Fits (x, y, pitch, yaw, roll) of the head in every frame."""

    axes, key_frame, key_pose = AXES, KEY_FRAME, KEY_POSE
    smooth = np.array([0.06, 0.06, 1, 1, 1])  # Pull towards the frames around.
    blur = 0  # Frames to blur the first guess over.

    def __init__(self, kinds):
        def blur(sigma, kind):
            return np.stack(
                [gaussian_filter((k == kind).astype(float), sigma) for k in kinds]
            )

        self.count = len(kinds)
        self.spot, self.dark = blur(0.9, SPOT), blur(0.9, DARK)
        self.edge = blur(0.7, DARK)
        angles = np.linspace(-1.25, 1.25, 48)
        lon, lat = np.meshgrid(angles, angles)
        self.points = np.stack(
            [np.sin(lon) * np.cos(lat), np.sin(lat), np.cos(lon) * np.cos(lat)], -1
        ).reshape(-1, 3)
        turn = np.linspace(0, 2 * np.pi, 72, endpoint=False)
        self.circle = np.stack([np.cos(turn), np.sin(turn)])

    @staticmethod
    def sample(image, x, y):
        return map_coordinates(image, [y, x], order=1, mode="constant")

    def look(self, index, pose):
        turned = rotation(*pose[2:5]).T
        place = (self.points * self.axes) @ turned
        normal = (self.points / self.axes) @ turned
        normal /= np.linalg.norm(normal, axis=1, keepdims=True)
        x, y = place[:, 0] + pose[0], place[:, 1] + pose[1]
        return (
            self.sample(self.spot[index], x, y),
            self.sample(self.dark[index], x, y),
            np.clip((normal[:, 2] - 0.2) / 0.3, 0, 1),
        )

    def outline(self, pose):
        turned = rotation(*pose[2:5])
        shape = ((turned * self.axes**2) @ turned.T)[:2, :2]
        return np.linalg.cholesky(shape) @ self.circle + np.array(pose[:2])[:, None]

    def shape_residuals(self, index, pose):
        """How badly the outline fits, whatever is drawn inside it."""
        edge = self.sample(self.edge[index], *self.outline(pose))
        return 0.32 * (1 - np.clip(edge * 1.6, 0, 1))

    def fit(self, index, start, texture, expected, stiffness):
        def residuals(pose):
            spot, dark, weight = self.look(index, pose)
            weight = np.sqrt(weight * texture[2] / 40)
            return np.concatenate(
                [
                    1.3 * weight * (spot - texture[0]),
                    weight * (dark - texture[1]),
                    self.shape_residuals(index, pose),
                    (pose - expected) * stiffness,
                ]
            )

        return least_squares(
            residuals,
            start,
            loss="soft_l1",
            f_scale=0.25,
            diff_step=1e-3,
            x_scale=[1, 1, 0.06, 0.06, 0.06],
            max_nfev=40,
        ).x

    def texture(self, poses, indexes):
        """The weighted median over frames, as an ear may cover the face."""
        looks = [self.look(i, poses[i]) for i in indexes]
        weights = np.stack([look[2] for look in looks])
        total = weights.sum(0) + 1e-6

        def median(channel):
            values = np.stack([look[channel] for look in looks])
            order = np.argsort(values, 0)
            running = np.cumsum(np.take_along_axis(weights, order, 0), 0)
            middle = (running >= total / 2).argmax(0)[None]
            return np.take_along_axis(values, np.take_along_axis(order, middle, 0), 0)[
                0
            ]

        return median(0), median(1), np.minimum(total, 1)

    def track(self):
        loose = np.array([0.05, 0.05, 0.5, 0.5, 0.5])
        key = self.key_frame
        poses = np.zeros((self.count, 5))
        poses[key] = self.key_pose
        for _ in range(2):
            texture = self.texture(poses, [key])
            pose = poses[key]
            poses[key] = self.fit(key, pose, texture, pose, loose)
        for step in (1, -1):
            done, index = [key], key
            while 0 <= index + step < self.count:
                texture = self.texture(poses, done[-14:] + [key])
                guess = poses[index].copy()
                if index != key:
                    guess += 0.6 * (poses[index] - poses[index - step])
                index += step
                poses[index] = self.fit(index, guess, texture, guess, loose)
                done.append(index)
        if self.blur:
            poses = gaussian_filter1d(poses, self.blur, axis=0, mode="wrap")
        for _ in range(4):
            texture = self.texture(poses, range(self.count))
            between = (np.roll(poses, 1, 0) + np.roll(poses, -1, 0)) / 2
            poses = np.stack(
                [
                    self.fit(i, poses[i], texture, between[i], self.smooth)
                    for i in range(self.count)
                ]
            )
        return poses


class EarTracker(HeadTracker):
    """The same for an ear, which is always behind the head."""

    axes = EAR_AXES
    # Tilting forwards and backwards look much alike: do not flip between them.
    smooth = np.array([0.25, 0.25, 5, 5, 5])
    blur = 2

    def __init__(self, ear, kinds, heads):
        super().__init__(kinds)
        self.key_frame, self.key_pose = EAR_KEY_FRAME[ear], EAR_KEY_POSE[ear]
        height, width = kinds.shape[1:]
        yy, xx = np.mgrid[:height, :width].astype(float)
        forms = np.stack([unproject(pose, xx, yy)[0] for pose in heads])
        self.unhidden = np.clip((forms - 0.95) / 0.3, 0.05, 1)
        self.roots = np.stack(
            [
                pose[:2] + (rotation(*pose[2:5]) @ (EAR_ROOT[ear] * AXES))[:2]
                for pose in heads
            ]
        )
        # The pixels where only this ear or the background can be.
        self.around = []
        for pose, form, kind in zip(heads, forms, kinds):
            dx, dy = xx - pose[0], yy - pose[1]
            side = np.cos(pose[4]) * dx + np.sin(pose[4]) * dy
            side = side < 2 if ear == LEFT else side > -2
            here = side & (form > 1.15) & (dy < 6)
            opaque = gaussian_filter((kind > CLEAR).astype(float), 0.5)
            self.around.append((np.stack([xx[here], yy[here]], -1), opaque[here]))

    def look(self, index, pose):
        spot, dark, weight = super().look(index, pose)
        x, y = ((self.points * self.axes) @ rotation(*pose[2:5]).T)[:, :2].T
        hidden = self.sample(self.unhidden[index], x + pose[0], y + pose[1])
        return spot, dark, weight * hidden

    def shape_residuals(self, index, pose):
        turned = rotation(*pose[2:5])
        shape = ((turned * self.axes**2) @ turned.T)[:2, :2]
        pixels, opaque = self.around[index]
        offset = pixels - pose[:2]
        radius = np.sqrt(((offset @ np.linalg.inv(shape)) * offset).sum(1))
        covered = 1 / (1 + np.exp(np.clip(14 * (radius - 1), -50, 50)))
        root = pose[:2] + 0.9 * self.axes[1] * turned[:2, 1]
        return np.concatenate(
            [0.25 * (covered - opaque), 0.06 * (root - self.roots[index])]
        )


def track_ear(arguments):
    return EarTracker(*arguments).track()


def unproject(pose, xx, yy, axes=AXES):
    """Per pixel: the outline's quadratic form, and the point on the unit sphere."""
    screen = rotation(*pose[2:5]) * axes
    toward = np.linalg.svd(screen[:2])[2][2]
    if screen[2] @ toward < 0:
        toward = -toward
    flat = np.stack([xx - pose[0], yy - pose[1]], -1) @ np.linalg.pinv(screen[:2]).T
    form = (flat**2).sum(-1)
    point = flat + np.sqrt(np.clip(1 - form, 0, None))[..., None] * toward
    return form, point / np.maximum(np.linalg.norm(point, axis=-1, keepdims=True), 1e-9)


def chin_seam(kinds, brightness, form, pose):
    """The row of the chin in every column: a dark grey line or the outline."""
    height, width = kinds.shape
    inside = form < 1
    columns = np.where(inside.any(0))[0]
    cost = np.ones((height, len(columns)))
    for at, x in enumerate(columns):
        dark = kinds[:, x] == DARK
        cost[dark, at] = np.where(brightness[dark, x] > 45, 0, 0.6)  # Else the mouth.
        bottom = np.where(inside[:, x])[0].max()
        rows = slice(max(0, bottom - 1), bottom + 2)
        cost[rows, at] = np.minimum(cost[rows, at], 0.45)
        cost[bottom + 2 :, at] = 3
        cost[: int(pose[1] + 3), at] = 9
    came_from = np.zeros(cost.shape, int)
    for at in range(1, len(columns)):
        for y in range(height):
            low, high = max(0, y - 3), min(height, y + 4)
            options = cost[low:high, at - 1] + 0.18 * abs(np.arange(low, high) - y)
            came_from[y, at] = low + options.argmin()
            cost[y, at] += options.min()
    seam, y = np.zeros(width, int), cost[:, -1].argmin()
    for at in range(len(columns) - 1, -1, -1):
        seam[columns[at]] = y
        y = came_from[y, at]
    seam[: columns[0]], seam[columns[-1] :] = seam[columns[0]], seam[columns[-1]]
    return seam


def segment(kinds, brightness, form, pose, ear_forms, xx, yy):
    """Which part every pixel belongs to, 0 for the body and background."""
    parts = np.zeros(kinds.shape, int)
    opaque, dx, dy = kinds > CLEAR, xx - pose[0], yy - pose[1]
    above = yy < chin_seam(kinds, brightness, form, pose)[None, :]
    parts[opaque & above & (form < 1)] = HEAD
    # The cheeks bulge out of the ellipsoid.
    cheek = ((dx > 0) & (dy < 14)) | ((dy < 11) & (kinds != SPOT)) | (dy < 7)
    near = (form < 1.15) | ((dy > 4) & (form < 1.4))
    parts[opaque & above & (form >= 1) & near & cheek] = HEAD

    pieces, count = label(opaque & (form >= 1.4), np.ones((3, 3)))
    for number in range(1, count + 1):
        piece = pieces == number
        if (
            piece.sum() < 20
            or yy[piece].max() > 62  # The body.
            or dy[piece].mean() > 6
            or form[piece].max() < 2
        ):
            continue
        left = np.cos(pose[4]) * dx[piece].mean() + np.sin(pose[4]) * dy[piece].mean()
        ear = LEFT if left < 0 else RIGHT
        parts[piece] = ear
        grown = binary_dilation(piece, np.ones((3, 3)), 3)
        parts[grown & opaque & (form >= 1) & (form < 1.4) & (dy < 3)] = ear
    # An ear that hangs beside the face is not a piece of its own.
    for ear, ear_form in ear_forms.items():
        parts[opaque & (form >= 1) & (parts == 0) & (ear_form < 1.25)] = ear
    return parts


def flatten(point, lon, lat):
    """Azimuthal equidistant, so that a spot keeps its size all around.

    Radians right and down from the point at the given longitude and latitude.
    """
    front = np.array(
        [np.sin(lon) * np.cos(lat), np.sin(lat), np.cos(lon) * np.cos(lat)]
    )
    across = np.array([np.cos(lon), 0, -np.sin(lon)])
    x, y = point @ across, point @ np.cross(front, across)
    scale = np.arccos(np.clip(point @ front, -1, 1)) / (np.hypot(x, y) + 1e-9)
    return x * scale, y * scale


def head_coordinates(point):
    x, y = flatten(point, FACE_LON, FACE_LAT)
    x, y = FACE[0] + FACE_SCALE * x, FACE[1] + FACE_SCALE * y
    # The crown goes on behind the static sprite's ears, whose spots do not belong
    # on it: send all above the head's outline there to a corner no spot reaches.
    crown = y < np.minimum(33 + 3.5 * ((x - 46.5) / 10.5) ** 2, 39)
    return np.where(crown, 0, x), np.where(crown, 0, y)


def ear_coordinates(ear, point):
    u, v = flatten(point, *EAR_SPIRAL[ear])
    u, v = u * EAR_SCALE[ear][0], v * EAR_SCALE[ear][1]
    ax, ay = EAR_AXIS[ear]
    return EAR_CENTER[ear][0] + v * ax + u * ay, EAR_CENTER[ear][1] + v * ay - u * ax


def build(sprites):
    folder = pathlib.Path(sprites) / "front_default_gif"
    normal, shiny = load(folder / "327.gif"), load(folder / "shiny" / "327.gif")
    # The shiny animation is the normal one from its second frame on, so only
    # its last frame is new.
    frames = np.concatenate([normal, shiny[-1:]])
    kinds, brightness = classify(frames), frames[..., :3].max(-1).astype(int)
    count, height, width = kinds.shape
    yy, xx = np.mgrid[:height, :width].astype(float)

    poses = HeadTracker(kinds).track()
    views = [unproject(pose, xx, yy) for pose in poses]
    ears = (LEFT, RIGHT)
    with multiprocessing.Pool(len(ears)) as pool:
        tracks = pool.map(track_ear, [(ear, kinds, poses) for ear in ears])
    ear_views = {
        ear: [unproject(pose, xx, yy, EAR_AXES) for pose in track]
        for ear, track in zip(ears, tracks)
    }
    parts = []
    for i in range(count):
        forms = {ear: ear_views[ear][i][0] for ear in ears}
        parts.append(
            segment(kinds[i], brightness[i], views[i][0], poses[i], forms, xx, yy)
        )

    cells = np.zeros((count, height, width, 3), np.uint8)
    for i in range(count):
        x, y = head_coordinates(views[i][1])
        for ear in ears:
            here = parts[i] == ear
            ear_x, ear_y = ear_coordinates(ear, ear_views[ear][i][1])
            x, y = np.where(here, ear_x, x), np.where(here, ear_y, y)
        values = np.stack(
            [
                np.clip(np.round(x * 2), 1, 255),
                np.clip(np.round(y * 2), 1, 255),
                parts[i] * 80,
            ],
            -1,
        )
        cells[i][parts[i] > 0] = values[parts[i] > 0]
    rows = count // COLUMNS
    sheet = cells.reshape(rows, COLUMNS, height, width, 3).transpose(0, 2, 1, 3, 4)
    return sheet.reshape(rows * height, COLUMNS * width, 3)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("sprites", nargs="?", default=ADDON / "user_files" / "sprites")
    parser.add_argument("--output", default=OUTPUT)
    options = parser.parse_args()
    Image.fromarray(build(options.sprites)).save(options.output, optimize=True)
    print(f"Wrote {options.output}")
