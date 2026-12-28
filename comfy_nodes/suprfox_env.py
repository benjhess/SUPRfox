"""Environment for ComfyUI on the GPU machine (part of the node pack "suprfox", see __init__.py). It has no nodes, it only clears five obstacles away.

cuda_home: on Windows, PyTorch finds no CUDA_HOME without an installed CUDA toolkit. torch.cuda._compile_kernel then aborts with
"CUDA_HOME environment variable is not set", although the runtime compiler NVRTC is in torch/lib. The node pack
ComfyUI-Drama3 silently falls back to its slow path in that case (measured: 115 instead of about 15 ms per frame).
The kernels include no CUDA headers, so any existing folder will do: torch's own.

native_kernels: on Linux with an NVIDIA card, PyTorch 2.14 computes a few operations with kernels that Triton builds while ComfyUI is running. That takes a
C compiler and its headers. A fresh Ubuntu has none, and every picture ended with "Failed to find C compiler". PyTorch's own kernels do the same work, and they
are what runs on Windows anyway.

mps_limits: the graphics chip of a Mac refuses tensors with more than 2^31 elements and buffers above its limit with a plain RuntimeError. ComfyUI
has smaller steps and tiles for such cases, but takes them only for errors it knows as "out of memory". Without this, the attention in the image
decoders ends at about 2.5 megapixels: "MPSGraph does not support tensor dims larger than INT_MAX".

grow_mask: with --gpu-only (what "manage.py start" uses on Macs with enough memory) masks lie on the graphics chip. ComfyUI's node GrowMask
passes them to NumPy as they are and stops with "can't convert mps:0 device type tensor to numpy". They take the way over the CPU instead.

error_report: when a node fails, ComfyUI writes its inputs as text into the error report. For a tensor that takes a little memory itself. When the memory
is full, the report fails too, and the thread that computes ends with it: the web server lives on, but no job is ever finished again.
"""
import inspect
import os
import sys

import torch

MPS_LIMITS = ("INT_MAX", "Invalid buffer size", "MPS backend out of memory")


def cuda_home():
    if sys.platform != "win32" or os.environ.get("CUDA_HOME") or os.environ.get("CUDA_PATH"):
        return
    home = os.path.dirname(torch.__file__)
    os.environ["CUDA_HOME"] = home
    ext = sys.modules.get("torch.utils.cpp_extension")
    if ext is not None and not getattr(ext, "CUDA_HOME", None):
        ext.CUDA_HOME = home          # the module reads the variable only on import


def native_kernels():
    if sys.platform != "linux":
        return
    try:
        from torch.backends import python_native
    except ImportError:                # older PyTorch
        return
    if "triton" in python_native.available_dsls:
        python_native.triton.enabled = False


def mps_limits():
    import comfy.model_management as mm
    known = mm.is_oom
    if sys.platform != "darwin" or getattr(known, "suprfox", False):
        return

    def is_oom(e):
        return known(e) or (isinstance(e, RuntimeError) and any(t in str(e) for t in MPS_LIMITS))
    is_oom.suprfox = True
    mm.is_oom = is_oom


def grow_mask():
    import nodes
    cls = nodes.NODE_CLASS_MAPPINGS.get("GrowMask")
    execute = getattr(getattr(cls, "execute", None), "__func__", None)
    if execute is None or getattr(execute, "suprfox", False) or "cpu()" in inspect.getsource(execute):
        return

    def over_the_cpu(cls, mask, *args, **kwargs):
        out = execute(cls, mask.cpu(), *args, **kwargs)
        return type(out)(*[t.to(mask.device) for t in out.args])
    over_the_cpu.suprfox = True
    cls.execute = classmethod(over_the_cpu)


def error_report():
    import execution
    known = execution.format_value
    if getattr(known, "suprfox", False):
        return

    def format_value(x):
        try:
            return known(x)
        except Exception:
            return "<%s>" % type(x).__name__
    format_value.suprfox = True
    execution.format_value = format_value


for _step in (cuda_home, native_kernels, mps_limits, grow_mask, error_report):
    try:
        _step()
    except Exception as e:              # another version of ComfyUI: everything else still works
        print("SUPRfox: %s is not possible with this ComfyUI: %s: %s" % (_step.__name__, type(e).__name__, e))

NODE_CLASS_MAPPINGS = {}
