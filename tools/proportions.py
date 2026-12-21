"""Bounds for the symmetric studio stance, independent of the MHR runtime."""

# Shoulder, arm and leg angles are offsets in radians. Midriff is the
# sagittal offset of the trunk centre as a fraction of stature.
LIMITS = {
    "shoulder_scale": 0.20,
    "neck_scale": 0.16,
    "clavicle": 0.135,
    "arm_spread": 0.08,
    "leg_spread": 0.055,
    "midriff": 0.014,
    "shoulder_drop": 0.018,
    "pelvis_offset": 0.031,
}

# Stature-normalized visual anchors. Includes hair when estimating head length.
HEAD = {
    "head_width": (0.073, 0.132),
    "head_length": (0.108, 0.174),
    "nose_forward": (0.03, 0.115),
    "neck_width": (0.046, 0.095),
    "neck_depth": (0.046, 0.105),
    "neck_sweep": (-0.022, 0.028),
}
