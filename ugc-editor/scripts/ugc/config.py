"""Settings, in layers (each overrides the one before):
  rules.toml                       house rules, in the repo
  ~/.ugc-editor/settings.toml      this computer's / this person's settings (written by /setup)
  <Client>/references/style.toml   the researched creator's style, as settings (written by /research)
  <Client>/client.toml             one client's settings
  <project>/project.toml           one video's settings
plus the safe-zone checker. [folders] root in settings.toml says where client folders live."""
import os
import tomllib
from dataclasses import dataclass

import numpy as np
from PIL import Image

# the skill folder (ugc-editor/): holds rules.toml and assets/; this file is ugc-editor/scripts/ugc/config.py
EDITOR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _merge(base, over):
    out = dict(base)
    for k, v in over.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


USER_DIR = os.path.expanduser("~/.ugc-editor")
SETTINGS = os.path.join(USER_DIR, "settings.toml")
DEFAULT_ROOT = "~/UGC"


def _user():
    if os.path.exists(SETTINGS):
        with open(SETTINGS, "rb") as f:
            return tomllib.load(f)
    return {}


def root():
    """The folder that holds the client folders."""
    return os.path.abspath(os.path.expanduser(_user().get("folders", {}).get("root", DEFAULT_ROOT)))


LOCKED = [("captions", "font"), ("captions", "weight"), ("captions", "stroke")]     # house rules a project can never override


def load(project_dir=None):
    """rules.toml <- settings.toml <- style.toml <- client.toml (project in <Client>/edits/) <- project.toml."""
    with open(os.path.join(EDITOR, "rules.toml"), "rb") as f:
        house = tomllib.load(f)
    cfg = house
    layers = [SETTINGS]
    if project_dir:
        parent = os.path.dirname(os.path.abspath(project_dir))
        if os.path.basename(parent) == "edits":
            camp = os.path.dirname(parent)
            layers.append(os.path.join(camp, "references", "style.toml"))   # written by /research (copy a creator)
            layers.append(os.path.join(camp, "client.toml"))
        layers.append(os.path.join(project_dir, "project.toml"))
    for p in layers:
        if not os.path.exists(p):
            continue
        with open(p, "rb") as f:
            over = tomllib.load(f)
        for sec, key in LOCKED:
            if key in over.get(sec, {}):
                print(f"note: {os.path.basename(p)} sets [{sec}] {key}; ignored (always {house[sec][key]})")
                del over[sec][key]
        cfg = _merge(cfg, over)
    return cfg


def path(p):
    """Paths in rules.toml are relative to the editor folder."""
    p = os.path.expanduser(p)
    return p if os.path.isabs(p) else os.path.join(EDITOR, p)


class SafeZoneError(SystemExit):
    pass


@dataclass
class SafeZone:
    """red[y, x] is True where nothing may be placed. Union of the rectangles and the mask image."""
    red: np.ndarray

    @classmethod
    def from_cfg(cls, cfg):
        W, H = cfg["video"]["width"], cfg["video"]["height"]
        sx, sy = W / 1080, H / 1920
        red = np.zeros((H, W), bool)
        for x0, y0, x1, y1 in cfg["safe_zone"]["red"]:
            red[round(y0 * sy):round(y1 * sy), round(x0 * sx):round(x1 * sx)] = True
        mp = cfg["safe_zone"].get("mask")
        if mp:
            mp = mp if os.path.isabs(mp) else os.path.join(EDITOR, mp)
            red |= np.asarray(Image.open(mp).convert("L").resize((W, H))) <= 200
        return cls(red)

    def hits(self, alpha, x=0, y=0):
        """alpha: 2-D array (>0 = drawn) placed with its top-left at (x, y). Returns red pixels touched."""
        H, W = self.red.shape
        h, w = alpha.shape
        if x < 0 or y < 0 or x + w > W or y + h > H:
            return int((alpha > 0).sum())             # off-frame counts as touching red
        return int(((alpha > 0) & self.red[y:y + h, x:x + w]).sum())

    def check(self, alpha, x, y, what):
        if n := self.hits(alpha, x, y):
            ys, xs = np.nonzero((alpha > 0) & self.red[y:y + alpha.shape[0], x:x + alpha.shape[1]]) \
                if x >= 0 and y >= 0 else (np.array([y]), np.array([x]))
            raise SafeZoneError(f"SAFE ZONE FAIL: {what} touches red ({n} px) at "
                                f"x {x + xs.min()}-{x + xs.max()}, y {y + ys.min()}-{y + ys.max()}")

    def check_box(self, box, what):
        x0, y0, x1, y1 = map(round, box)
        self.check(np.ones((y1 - y0, x1 - x0), np.uint8), x0, y0, what)

    def tint(self, rgb):
        """Return a copy of an HxWx3 uint8 frame with the red zone tinted, for QA sheets."""
        a = rgb.astype(np.float32).copy()
        a[self.red] = a[self.red] * 0.55 + np.array([255, 0, 0]) * 0.45
        return a.astype(np.uint8)
