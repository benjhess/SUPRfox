"""SUPRfox's own ComfyUI nodes. manage.py copies this folder to ComfyUI/custom_nodes/suprfox.

Every module stands on its own: if one cannot be loaded because a package is missing, the others still work.

Copyright 2026 Benjamin Hesse, AGPL-3.0-only, https://github.com/benjhess/SUPRfox. suprfox_stems/bandit_v2 is by others, see ORIGIN.md there.
"""
import importlib
import logging

NODE_CLASS_MAPPINGS = {}
NODE_DISPLAY_NAME_MAPPINGS = {}

for _name in ("suprfox_env", "suprfox_fill", "suprfox_screen", "suprfox_stems", "suprfox_faster", "suprfox_yue2", "suprfox_mmaudio", "suprfox_talk", "suprfox_glm_image", "suprfox_lora"):
    try:
        _module = importlib.import_module("." + _name, __name__)
    except Exception as e:
        logging.warning("SUPRfox: the nodes in %s are not available: %s: %s", _name, type(e).__name__, e)
        continue
    NODE_CLASS_MAPPINGS.update(getattr(_module, "NODE_CLASS_MAPPINGS", {}))
    NODE_DISPLAY_NAME_MAPPINGS.update(getattr(_module, "NODE_DISPLAY_NAME_MAPPINGS", {}))

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS"]
