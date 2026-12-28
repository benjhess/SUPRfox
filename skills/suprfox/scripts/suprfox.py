#!/usr/bin/env python3
"""SUPRfox command line: images, video, music and speech with local models through the ComfyUI API. Standard library only.

It talks to ComfyUI at $COMFY_HOST, at "comfy_url" from ~/.suprfox/config.json or at http://127.0.0.1:8188.
Every command has its own help: suprfox.py <command> --help
"""
import argparse, statistics, json, math, mimetypes, os, random, shutil, struct, subprocess, sys, tempfile, time
import re
import urllib.error, urllib.parse, urllib.request, uuid

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import gtconfig

HOST = gtconfig.get("comfy_url").rstrip("/")
gtconfig.find_tools()
WF = os.path.join(os.path.dirname(HERE), "workflows")

ASPECTS = {
    "1:1": "1:1 (Square)", "2:3": "2:3 (Portrait Photo)", "3:2": "3:2 (Photo)",
    "3:4": "3:4 (Portrait Standard)", "4:3": "4:3 (Standard)",
    "9:16": "9:16 (Portrait Widescreen)", "16:9": "16:9 (Widescreen)", "21:9": "21:9 (Ultrawide)",
}
MODELS = {
    "UNETLoader": "ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors",
    "CLIPLoader": "gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors",
    "VAELoader": "ltx-2.5-video-vae-bf16.safetensors",
    "LatentUpscaleModelLoader": "ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors",
}
UNCENSORED = {
    "UNETLoader": "ltx25_uncensored_v1.1-fp8_scaled.safetensors",
    "CLIPLoader": "gemma4_12b_ltx25_uncensored-int8.safetensors",
}
H3_LORA = "minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors"
H3_REF_TURBO = "minimax_h3_ref2v_turbo_8step_v1.1_768p_comfyui_bf16.safetensors"     # 8-step LoRA for the reference model (lightx2v)
# Fun ControlNet Union for MiniMax H3 (control video: depth, edges, pose, from 2.0 also grayscale). The first installed file wins.
H3_CONTROL = {"2": "minimax_h3_fun_controlnet_union_2.0_pruned_int8_convrot.safetensors",
              "1": "minimax_h3_fun_controlnet_union_pruned_int8_convrot.safetensors"}
H3_MAX_FRAMES = 362   # 15 s at 24 fps on the 17k+5 grid
# Which files a model needs: (node, field, file name)
MODEL_FILES = {
    "ltx": [("UNETLoader", "unet_name", MODELS["UNETLoader"]), ("CLIPLoader", "clip_name", MODELS["CLIPLoader"]),
            ("VAELoader", "vae_name", MODELS["VAELoader"]), ("VAELoader", "vae_name", "ltx-2.5-audio-vae-bf16.safetensors"),
            ("LatentUpscaleModelLoader", "model_name", MODELS["LatentUpscaleModelLoader"])],
    "ltx-uncensored": [("UNETLoader", "unet_name", UNCENSORED["UNETLoader"]), ("CLIPLoader", "clip_name", UNCENSORED["CLIPLoader"]),
                       ("VAELoader", "vae_name", MODELS["VAELoader"]), ("VAELoader", "vae_name", "ltx-2.5-audio-vae-bf16.safetensors"),
                       ("LatentUpscaleModelLoader", "model_name", MODELS["LatentUpscaleModelLoader"])],
    "h3": [("UNETLoader", "unet_name", "minimax_h3_fl2va_pruned_int8_convrot.safetensors"),
           ("CLIPLoader", "clip_name", "qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors"),
           ("VAELoader", "vae_name", "minimax_h3_video_vae_int8_convrot.safetensors"),
           ("VAELoader", "vae_name", "minimax_h3_audio_vae_fp32.safetensors"),
           ("LoraLoaderModelOnly", "lora_name", H3_LORA)],
    "h3-ref": [("UNETLoader", "unet_name", "minimax_h3_ref2va_pruned_int8_convrot.safetensors"),
               ("CLIPLoader", "clip_name", "qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors"),
               ("VAELoader", "vae_name", "minimax_h3_video_vae_int8_convrot.safetensors"),
               ("VAELoader", "vae_name", "minimax_h3_audio_vae_fp32.safetensors")],
}
# The same model in another precision. Tables and graphs name the first file of a row; when only another one of the row is installed (small cards
# get smaller files from "manage.py models add"), use_installed() puts that one into the graph right before it is submitted.
VARIANTS = (
    ("ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors", "ltx-2.5-22b-distilled-transformer-bf16.safetensors",
     "ltx-2.5-22b-distilled-transformer-nvfp4.safetensors"),
    ("gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors", "gemma4-12b-with-proj-ltx-2.5-bf16.safetensors"),
    ("minimax_h3_fl2va_pruned_int8_convrot.safetensors", "minimax_h3_fl2va_pruned_fp8_scaled.safetensors", "minimax_h3_fl2va_pruned_bf16.safetensors",
     "minimax_h3_fl2va_pruned_w6a8.safetensors"),
    ("minimax_h3_ref2va_pruned_int8_convrot.safetensors", "minimax_h3_ref2va_pruned_fp8_scaled.safetensors", "minimax_h3_ref2va_pruned_bf16.safetensors",
     "minimax_h3_ref2va_pruned_w6a8.safetensors"),
    ("qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors", "qwen3vl_32b_minimax_h3_int8_convrot.safetensors"),
    ("minimax_h3_video_vae_int8_convrot.safetensors", "minimax_h3_video_vae_fp16.safetensors"),
    ("seedvr2_7b_int8_convrot.safetensors", "seedvr2_7b_fp8_e4m3fn.safetensors", "seedvr2_7b_fp16.safetensors", "seedvr2_7b_nvfp4.safetensors"),
    ("z_image_turbo_bf16.safetensors", "z_image_turbo_int8_convrot.safetensors", "z_image_turbo_nvfp4.safetensors"),
    ("qwen_3_4b.safetensors", "qwen_3_4b_fp8_mixed.safetensors", "qwen_3_4b_fp4_mixed.safetensors"),
)
PRECISION = re.compile(r"[-_.](?:nvfp4|fp4|w4a8|w6a8|mxfp8|int8|fp8|bf16|fp16|fp32|fp8mixed|gptq|awq|convrot|scaled|mixed|comfy|e4m3fn)(?=[-_.]|experts)", re.I)
# Prompt enhancer of the LTX template, only needed for --enhance (--rewrite does the same with the larger Qwen model)
LTX_ENHANCER = "gemma4_e2b_it_int8_convrot.safetensors"
MODEL_NAMES = {"ltx": "LTX-2.5", "ltx-uncensored": "LTX-2.5 Uncensored (Finetune v1.1)", "h3": "MiniMax H3",
               "h3-ref": "MiniMax H3 Reference to Video"}
# Image models: the first installed file of each list is used (bf16 before int8).
IMAGE_MODELS = {
    "klein": {"name": "FLUX.3 Image Klein (distilled)", "steps": 16, "cfg": 1.0,
              "unet": ["flux3-image-klein-bf16.safetensors", "flux3-image-klein-int8-convrot.safetensors", "flux3-image-klein-nvfp4.safetensors"]},
    "klein-base": {"name": "FLUX.3 Image Klein Base", "steps": 50, "cfg": 3.5,
                   "unet": ["flux3-image-klein-base-bf16.safetensors", "flux3-image-klein-base-int8-convrot.safetensors",
                            "flux3-image-klein-base-nvfp4.safetensors"]},
}
# Krea 2, MOSS-Image and Qwen-Image 2.1: the graph is built in the script (family_graph), without a workflow file.
# Settings from the official ComfyUI templates or the model cards of the uncensored versions (as of December 2026).
FAMILIES = {
    "krea": {"clip": ["qwen3vl_4b_fp8_scaled.safetensors", "qwen3vl_4b_int8_convrot.safetensors", "qwen3vl_4b_bf16.safetensors"],
             "clip_type": "krea2", "vae": "qwen_image_vae.safetensors", "latent": "EmptyLatentImage", "multiple": 16},
    "moss": {"clip": ["qwen3.5_9b_int8_convrot.safetensors", "qwen3.5_9b_w4a8_gptq.safetensors", "qwen3.5_9b_bf16.safetensors"],
             "clip_type": "moss_image", "vae": "flux2-vae_small.safetensors", "latent": "EmptyFlux2LatentImage", "multiple": 16},
    "qwen": {"clip": ["qwen3vl_8b_int8_convrot.safetensors", "qwen3vl_8b_w4a8.safetensors", "qwen3vl_8b_nvfp4.safetensors", "qwen3vl_8b_bf16.safetensors"],
             "clip_type": "qwen_image", "vae": "qwen_image_2.1_vae_bf16.safetensors", "latent": "EmptyLatentImage", "multiple": 32},
}
MOSS_EDIT_LORA = "moss_image_edit_lora_rank_64_bf16.safetensors"
KREA_STYLE_LORA = "krea2_style_reference.safetensors"   # ostris, trained on Krea 2 Turbo: reference images set the style
MOSS_EDIT = {"steps": 30, "cfg": 4.0, "sampler": "euler", "scheduler": "normal"}
QWEN_TURBO_SIGMAS = "1.0, 0.978453, 0.95418, 0.926626, 0.89508, 0.845148, 0.704534, 0.414568, 0"
QWEN_OMNI = "qwen_image_2.1_uncensored_omni_step90000_bf16.safetensors"
QWEN_OMNI_SHIFT = (0.6935483870967742, 0.5)
IMAGE_MODELS.update({
    "krea": {"name": "Krea 2 Turbo", "family": "krea", "steps": 8, "cfg": 1.0, "edit": True,
             "unet": ["krea2_turbo_fp8_scaled.safetensors", "krea2_turbo_int8_convrot.safetensors", "krea2_turbo_bf16.safetensors",
                      "krea2_turbo_nvfp4.safetensors"]},
    "krea-raw": {"name": "Krea 2 Raw", "family": "krea", "steps": 52, "cfg": 3.5,
                 "unet": ["krea2_raw_fp8_scaled.safetensors", "krea2_raw_int8_convrot.safetensors", "krea2_raw_bf16.safetensors"]},
    "krea-uncensored": {"name": "Krea 2 Noct Uncensored V4 (merge on Turbo)", "family": "krea", "steps": 8, "cfg": 1.0, "edit": True,
                        "unet": ["krea2_noct_uncensored_v4_int8_convrot.safetensors"]},
    "moss": {"name": "MOSS-Image SFT", "family": "moss", "steps": 25, "cfg": 2.5, "sampler": "er_sde", "edit": True,
             "negative": "nsfw, worst quality, bad anatomy, watermark, jpeg artifact",
             "unet": ["moss_image_sft_bf16.safetensors", "moss_image_sft_int8_convrot.safetensors"]},
    "moss-uncensored": {"name": "MOSS-Image SFT with NSFW uncensored LoRA", "family": "moss", "steps": 30, "cfg": 3.0, "sampler": "er_sde",
                        "edit": True, "negative": "worst quality, bad anatomy, watermark, jpeg artifact",
                        "loras": [("moss_image_nsfw_uncensored_lora.safetensors", 0.8)], "trigger": "moss_xvstyle",
                        "unet": ["moss_image_sft_bf16.safetensors", "moss_image_sft_int8_convrot.safetensors"]},
    "qwen": {"name": "Qwen-Image 2.1", "family": "qwen", "steps": 25, "cfg": 1.0, "edit": True,
             "unet": ["qwen_image_2.1_bf16.safetensors", "qwen_image_2.1_int8_convrot.safetensors"]},
    "qwen-turbo": {"name": "Qwen-Image 2.1 Turbo", "family": "qwen", "steps": 8, "cfg": 1.0, "edit": True, "sigmas": QWEN_TURBO_SIGMAS,
                   "unet": ["qwen_image_2.1_turbo_bf16.safetensors", "qwen_image_2.1_turbo_int8_convrot.safetensors"]},
    "qwen-uncensored": {"name": "Qwen-Image 2.1 Uncensored Omni (chatrlabs, step 90000)", "family": "qwen", "steps": 35, "cfg": 5.0,
                        "edit": True, "negative": " ", "shift": QWEN_OMNI_SHIFT, "unet": [QWEN_OMNI]},
    "qwen-uncensored-turbo": {"name": "Qwen-Image 2.1 Uncensored Omni with 8-step LoRA", "family": "qwen", "steps": 8, "cfg": 1.0,
                              "edit": True, "negative": " ", "shift": QWEN_OMNI_SHIFT,
                              "loras": [("qwen_image_2.1_omni_turbo_8step_fp32.safetensors", 1.0)], "unet": [QWEN_OMNI]},
})
# These families are built in modern_graph. Settings (as of December 2026) from the ComfyUI templates image_flux2_fp8, image_z_image(_turbo),
# image_minimax_h3_image_t2i/_edit/_character_swap, image_ideogram4_t2i, image_ernie_image(_turbo), image_ming_image_01_design_t2i/_image_edit.
H3_TE = ["qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors", "qwen3vl_32b_minimax_h3_int8_convrot.safetensors"]
# uncensored finetune of Qwen 3.5 9B (prithivMLmods/Qwen3.5-9B-Uncensored-ComfyUI), also captions images where the original dodges
QWEN35_UNCENSORED = ["qwen3.5_9b_uncensored_int8_convrot.safetensors", "qwen3.5_9b_uncensored_fp8_e4m3fn.safetensors", "qwen3.5_9b_uncensored_bf16.safetensors"]
QWEN35 = ["qwen3.5_9b_int8_convrot.safetensors", "qwen3.5_9b_w4a8_gptq.safetensors", "qwen3.5_9b_bf16.safetensors"]
FAMILIES.update({
    "zimage": {"clip": ["qwen_3_4b.safetensors", "qwen_3_4b_fp8_mixed.safetensors", "qwen_3_4b_fp4_mixed.safetensors"], "clip_type": "lumina2",
               "vae": "ae.safetensors", "latent": "EmptySD3LatentImage", "multiple": 16},
    "flux2": {"clip": ["mistral_3_small_flux2_fp8.safetensors", "mistral_3_small_flux2_bf16.safetensors", "mistral_3_small_flux2_fp4_mixed.safetensors"],
              "clip_type": "flux2", "vae": "flux2-vae.safetensors", "latent": "EmptyFlux2LatentImage", "multiple": 16},
    "h3image": {"clip": H3_TE, "clip_type": "minimax", "vae": "minimax_h3_image_vae_fp16.safetensors", "latent": None, "multiple": 32,
                "enhance": {"clip": QWEN35, "type": "minimax", "system": "enh_h3image_system.txt", "user": "enh_h3image_t2i_user.txt",
                            "user_edit": "enh_h3image_edit_user.txt", "slot": "{input text}", "json": "expanded_caption", "max_length": 8192,
                            "thinking": True, "sampling": (1.0, 20, 0.95, 0.0, 1.0)}},
    "ideogram4": {"clip": ["qwen3vl_8b_int8_convrot.safetensors", "qwen3vl_8b_fp8_scaled.safetensors", "qwen3vl_8b_bf16.safetensors",
                           "qwen3vl_8b_w4a8.safetensors", "qwen3vl_8b_nvfp4.safetensors"],
                  "clip_type": "ideogram4", "vae": "flux2-vae.safetensors", "latent": "EmptyFlux2LatentImage", "multiple": 16,
                  "enhance": {"clip": QWEN35, "type": "moss_image", "system": "enh_ideogram4_system.txt", "user": "enh_ideogram4_user.txt",
                              "slot": "{{original_prompt}}", "max_length": 4096, "sampling": (0.7, 64, 0.95, 0.05, 1.05),
                              # the 9B model tends to swap the axes in position values (text ends up vertical), without them Ideogram places things itself
                              "strip": r'"bbox"\s*:\s*\[[^\]]*\]\s*,?\s*'}},
    # Ideogram 4.6 dev (ideogram-ai/Ideogram-4.6-dev-Comfy, templates image_ideogram_4_6_text_to_image and _image_edit): a model without CFG
    # that also edits images. magic: LoRA for the text encoder that expands short prompts into the JSON description (node Ideogram46MagicPrompt).
    "ideogram46": {"clip": ["qwen3vl_8b_int8_convrot.safetensors", "qwen3vl_8b_fp8_scaled.safetensors", "qwen3vl_8b_bf16.safetensors",
                           "qwen3vl_8b_w4a8.safetensors", "qwen3vl_8b_nvfp4.safetensors"],
                   "clip_type": "ideogram4", "vae": "flux2-vae.safetensors", "latent": "EmptyFlux2LatentImage", "multiple": 32,
                   "magic": "qwen3vl_8b_ideogram_4.6_magic_prompt_lora_bf16.safetensors"},
    "ernie": {"clip": ["ministral-3-3b.safetensors"], "clip_type": "flux2", "vae": "flux2-vae.safetensors", "latent": "EmptyFlux2LatentImage",
              "multiple": 16,
              "enhance": {"clip": ["ernie-image-prompt-enhancer.safetensors"], "type": "flux2", "user": "enh_ernie_user.txt", "slot": "{prompt}",
                          "max_length": 2048, "sampling": (0.6, 64, 0.8, 0.05, 1.05)}},
    "ming": {"clip": ["ming_image_0.2_ling_mini_2.0_int8_convrot.safetensors", "ming_image_0.2_ling_mini_2.0_w4a8.safetensors"],
             "clip_type": "qwen_image", "vae": "ming_image_vae_bf16.safetensors", "latent": "EmptyLatentImage", "multiple": 16,
             "enhance": {"clip": ["qwen3.8_27b_w4a8.safetensors", "qwen3.8_27b_wxa8_gptq.safetensors"] + QWEN35, "type": "stable_diffusion",
                         "system": "enh_ming_system.txt", "max_length": 4096, "sampling": (0.7, 64, 0.95, 0.05, 1.05)}},
})
MODERN = ("zimage", "flux2", "h3image", "ideogram4", "ideogram46", "ernie", "ming", "glm")
# ERNIE-Image with abliterated text encoder and prompt enhancer (ponpoke/ERNIE-Image-Abliterated). The files there are in transformers format,
# tools/ernie_abliterated.py inserts them into the ComfyUI files (same tensor names, plus tokenizer and vision part from the original).
ERNIE_ABL_TE, ERNIE_ABL_PE = ["ministral-3-3b-abliterated.safetensors"], ["ernie-image-prompt-enhancer-abliterated.safetensors"]
# GLM-Image has no ComfyUI support: our own node SuprfoxGLMImage (comfy_nodes/suprfox_glm_image.py) calls the official
# diffusers pipeline. Weights as a folder models/diffusers/GLM-Image (zai-org/GLM-Image, MIT, 36 GB).
GLM_NODE, GLM_FOLDER = "SuprfoxGLMImage", "GLM-Image"
FAMILIES["glm"] = {"clip": [], "clip_type": None, "vae": None, "latent": None, "multiple": 32}
# The lite file is a third of the size, faster, and in the comparison at least as good: it keeps more of the subject when it follows a pose, areas blend in just as well.
ZIMAGE_CONTROL = ["Z-Image-Turbo-Fun-Controlnet-Union-2.1-lite-2602-8steps.safetensors", "Z-Image-Turbo-Fun-Controlnet-Union-2.1-2602-8steps.safetensors",
                  "Z-Image-Turbo-Fun-Controlnet-Union-2.1-lite-2601-8steps.safetensors", "Z-Image-Turbo-Fun-Controlnet-Union-2.1-2601-8steps.safetensors",
                  "Z-Image-Turbo-Fun-Controlnet-Union-2.1-8steps.safetensors", "Z-Image-Turbo-Fun-Controlnet-Union.safetensors"]
CONTEXT = 0.7       # inpaint: how strongly the ControlNet makes a new area follow what surrounds it. From 0.9 on it paints odd remains
GROUND = 0.89       # inpaint without seeing the picture: the area is filled with the colors around it, and this much of that is drawn anew. Less, and the fill shows
                    # through the new things. More, and bright patches come back. With 8 steps 0.85 and 0.89 are the same, one step is left out
IMAGE_MODELS.update({
    "flux2": {"name": "FLUX.2 dev", "family": "flux2", "steps": 20, "cfg": 4.0, "edit": True, "max_refs": 10,
              "unet": ["flux2_dev_fp8mixed.safetensors"]},
    "flux2-turbo": {"name": "FLUX.2 dev with 8-step LoRA", "family": "flux2", "steps": 8, "cfg": 4.0, "edit": True, "max_refs": 10,
                    "loras": [("Flux2TurboComfyv2.safetensors", 1.0)], "unet": ["flux2_dev_fp8mixed.safetensors"]},
    "h3image": {"name": "MiniMax H3 Image", "family": "h3image", "steps": 6, "cfg": 1.0, "edit": True, "max_refs": 8, "mp": 4.0,
                "unet": ["minimax_h3_image_pruned_int8_convrot.safetensors", "minimax_h3_image_pruned_w4a8.safetensors",
                         "minimax_h3_image_pruned_nvfp4.safetensors", "minimax_h3_image_pruned_bf16.safetensors"]},
    "h3image-swap": {"name": "MiniMax H3 Image Character Swap (LoRA by akatz-ai)", "family": "h3image", "steps": 6, "cfg": 1.0, "edit": True,
                     "edit_only": True, "max_refs": 2, "min_refs": 2, "mp": 1.0, "loras": [("h3_image_character_swap_v1.safetensors", 1.0)],
                     "default_prompt": "Swap the human in <Picture 1> with human <Picture 2>",
                     "unet": ["minimax_h3_image_pruned_int8_convrot.safetensors", "minimax_h3_image_pruned_w4a8.safetensors",
                              "minimax_h3_image_pruned_nvfp4.safetensors", "minimax_h3_image_pruned_bf16.safetensors"]},
    # blind: repaints an area without seeing the picture, only from the prompt and from what surrounds the area (see can_inpaint)
    "zimage": {"name": "Z-Image", "family": "zimage", "steps": 25, "cfg": 4.0, "sampler": "res_multistep", "blind": True,
               "unet": ["z_image_bf16.safetensors", "z_image_int8_convrot.safetensors"]},
    "zimage-turbo": {"name": "Z-Image Turbo", "family": "zimage", "steps": 8, "cfg": 1.0, "sampler": "res_multistep", "control": True, "blind": True,
                     "unet": ["z_image_turbo_bf16.safetensors", "z_image_turbo_int8_convrot.safetensors", "z_image_turbo_nvfp4.safetensors"]},
    "zimage-turbo-uncensored": {"name": "Z-Image Turbo with NSFW Master LoRA and abliterated text encoder", "family": "zimage", "steps": 8,
                                "cfg": 1.0, "sampler": "res_multistep", "control": True, "blind": True, "loras": [("zimage_turbo_nsfw_master.safetensors", 0.8)],
                                "clip": ["qwen_3_4b_abliterated_v1.safetensors"],
                                "unet": ["z_image_turbo_bf16.safetensors", "z_image_turbo_int8_convrot.safetensors", "z_image_turbo_nvfp4.safetensors"]},
    "ideogram4": {"name": "Ideogram 4", "family": "ideogram4", "steps": 20, "cfg": 7.0, "enhance_default": True,
                  "unet": ["ideogram4_fp8_scaled.safetensors", "ideogram4_int8_convrot.safetensors", "ideogram4_nvfp4_mixed.safetensors"],
                  "unet2": ["ideogram4_unconditional_fp8_scaled.safetensors", "ideogram4_unconditional_int8_convrot.safetensors",
                            "ideogram4_unconditional_nvfp4_mixed.safetensors"]},
    "ideogram4-turbo": {"name": "Ideogram 4 Turbo (12 steps)", "family": "ideogram4", "steps": 12, "cfg": 7.0, "enhance_default": True,
                        "unet": ["ideogram4_fp8_scaled.safetensors", "ideogram4_int8_convrot.safetensors", "ideogram4_nvfp4_mixed.safetensors"],
                        "unet2": ["ideogram4_unconditional_fp8_scaled.safetensors", "ideogram4_unconditional_int8_convrot.safetensors",
                            "ideogram4_unconditional_nvfp4_mixed.safetensors"]},
    "ideogram46": {"name": "Ideogram 4.6 dev", "family": "ideogram46", "steps": 12, "cfg": 1.0, "edit": True, "max_refs": 4, "enhance_default": True,
                   "unet": ["ideogram_4.6_int8_convrot.safetensors", "ideogram_4.6_bf16.safetensors"]},
    "ernie": {"name": "ERNIE-Image", "family": "ernie", "steps": 20, "cfg": 4.0, "unet": ["ernie-image.safetensors"]},
    "ernie-turbo": {"name": "ERNIE-Image Turbo", "family": "ernie", "steps": 8, "cfg": 1.0, "unet": ["ernie-image-turbo.safetensors"]},
    "ernie-uncensored": {"name": "ERNIE-Image with abliterated text encoder", "family": "ernie", "steps": 20, "cfg": 4.0, "clip": ERNIE_ABL_TE,
                         "enhance_clip": ERNIE_ABL_PE, "unet": ["ernie-image.safetensors"]},
    "ernie-turbo-uncensored": {"name": "ERNIE-Image Turbo with abliterated text encoder", "family": "ernie", "steps": 8, "cfg": 1.0, "clip": ERNIE_ABL_TE,
                               "enhance_clip": ERNIE_ABL_PE, "unet": ["ernie-image-turbo.safetensors"]},
    "glm": {"name": "GLM-Image", "family": "glm", "steps": 50, "cfg": 1.5, "edit": True, "max_refs": 4, "no_inpaint": True, "unet": [GLM_FOLDER]},
    "ming": {"name": "Ming-Image 0.2 Design", "family": "ming", "steps": 12, "cfg": 1.0, "edit": True, "max_refs": 8,
             "unet": ["ming_image_0.2_design_int8_convrot.safetensors", "ming_image_0.2_design_bf16.safetensors"]},
})
# How models without their own image input still work with reference images (edit --ref-mode):
#   via      an editing model (default qwen) first builds the image from references and prompt, then the target model redraws it in its look (--strength)
#   init     the first image is the direct starting point (image to image), composition and colors are kept depending on --strength
#   describe a language model describes the images, the description is appended to the prompt (no likeness, only the content)
#   control  Z-Image Turbo only: the edges of the image set the composition through the Fun ControlNet
VIA_MODELS = ("qwen", "qwen-turbo", "klein", "moss", "klein-base", "qwen-uncensored", "qwen-uncensored-turbo", "moss-uncensored")
REF_MODES = ("via", "init", "describe", "control")
DESCRIBE_SYSTEM = ("You describe reference images for a text-to-image model. For every attached image write one dense English paragraph that covers the "
                   "subject (for people: apparent age range, build, hair, skin tone, clothing, expression), pose, setting, lighting, colors and the "
                   "visual style or medium. Be concrete and factual, do not guess names. Output only the description, no preface, no lists.")
KLEIN_CLIP = ["qwen3vl_4b_int8_convrot.safetensors", "qwen3vl_4b_bf16.safetensors"]
KLEIN_VAE = "flux2-vae.safetensors"
KLEIN_UPSAMPLER = ["qwen3.5_9b_flux3_prompt_upsampler_w4a8.safetensors", "qwen3.5_9b_flux3_prompt_upsampler_int8_convrot.safetensors",
                   "qwen3.5_9b_flux3_prompt_upsampler_bf16.safetensors"]
DESCRIBERS = KLEIN_UPSAMPLER + QWEN35 + QWEN35_UNCENSORED      # for --ref-mode describe: trained on detailed descriptions first, the general model works as well
LAYOUT_LORA = "ltx-2.5-22b-ic-lora-layout-to-render-1.0.safetensors"
# Largest run in one piece: frames x width x height of the output. Above that it is split into segments.
LAYOUT_BUDGET = 577 * 1280 * 704


PACK_NAMES = None


def pack_of(msg):
    """For a text that names missing models or node packs: the model pack that brings them, from the catalog of the repository. Empty if there is none."""
    global PACK_NAMES
    if PACK_NAMES is None:
        try:
            with open(os.path.join(gtconfig.get("repo") or os.path.join(HERE, "..", "..", ".."), "catalog", "models.json"), encoding="utf-8") as f:
                packs = json.load(f)["packs"]
        except (OSError, ValueError, KeyError):
            packs = {}
        name = lambda f: f.split("/")[1 if f.startswith("diffusers/") else -1]         # a diffusers model is a whole folder
        PACK_NAMES = {k: {name(f) for e in p["files"] for f in ([e] if isinstance(e, str) else e.values())} | set(p.get("nodes", [])) for k, p in packs.items()}
    hits = {k: sum(n in msg for n in v) for k, v in PACK_NAMES.items()}
    best = max(hits, key=hits.get, default="")
    return best if best and hits[best] else ""


PACK_HINT = "Get it on the GPU machine with: manage.py models add %s"
CANCELED = "The job was canceled."
MEMORY_HINT = "The memory is not enough. Choose a smaller size or a shorter length, or unload the other models (suprfox.py free) and try again."
PACKAGE_HINT = "A Python package is missing in ComfyUI's environment. On the GPU machine: manage.py update, then manage.py restart comfyui"
CRASH_HINT = "Restart ComfyUI on the GPU machine: manage.py restart comfyui --force"


def pack_hint(msg):
    pack = pack_of(msg)
    return PACK_HINT % pack if pack else ""


def die(msg, pack=None, hint=""):
    """Ends with an error. If something is missing, a second line says how to get it: pack, or the model pack that fits the names in the message."""
    print("ERROR: " + msg, file=sys.stderr)
    hint = hint or (PACK_HINT % pack if pack else pack_hint(msg) if "missing" in msg.lower() else "")
    if hint:
        print("HINT: " + hint, file=sys.stderr)
    sys.exit(1)


def http(path, data=None, headers=None, timeout=30, raw=False):
    req = urllib.request.Request(HOST + path, data=data, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
    except urllib.error.HTTPError as e:
        if e.code == 500:
            stop_if_crashed()
        die("HTTP %s at %s: %s" % (e.code, path, e.read().decode("utf-8", "replace")[:2000]))
    except (urllib.error.URLError, OSError) as e:
        die("ComfyUI is not reachable at %s (%s). Start it with \"manage.py start\" on the GPU machine, or set another address with "
            "\"manage.py config set comfy_url URL\" or COMFY_HOST. If a job was running, its result is still in ComfyUI's output folder under suprfox/." % (HOST, e))
    return body if raw else json.loads(body or b"{}")


def post_json(path, obj, timeout=30):
    return http(path, json.dumps(obj).encode(), {"Content-Type": "application/json"}, timeout)


class NoNode(KeyError):
    """ComfyUI does not know a node: the node pack is not installed or could not be loaded, or ComfyUI is too old."""


def no_node(name):
    """The error message for it, with the node pack the node comes from."""
    try:
        with open(os.path.join(gtconfig.get("repo") or os.path.join(HERE, "..", "..", ".."), "catalog", "software.json"), encoding="utf-8") as f:
            pack = next((k for k, p in json.load(f)["node_packs"].items() if name in p["provides"]), None)
    except (OSError, ValueError, KeyError):
        pack = None
    if pack:
        return "The node %s is missing in ComfyUI: the node pack %s is not installed or could not be loaded (see \"manage.py doctor\")." % (name, pack)
    return "ComfyUI does not know the node %s. It is probably older than the version SUPRfox needs (see \"manage.py doctor\")." % name


def options(node, field):
    info = http("/object_info/" + node)
    if node not in info:
        raise NoNode(node)
    d = info[node]["input"]["required"][field]
    return d[0] if isinstance(d[0], list) else d[1].get("options", [])


def reachable():
    try:
        return bool(urllib.request.urlopen(HOST + "/system_stats", timeout=5).read())
    except OSError:
        return False


def node_exists(node):
    try:
        return node in http("/object_info/" + node)
    except Exception:
        return False


def own_node(name):
    """Stops if one of SUPRfox's own nodes is not there."""
    if not node_exists(name):
        die("ComfyUI does not know the node %s. \"manage.py update\" on the GPU machine brings SUPRfox's own nodes, then restart ComfyUI. If the node still is not "
            "there, \"manage.py logs comfyui -n 200\" shows why it could not be loaded." % name)


def variants(name):
    """All files that can stand in for this one, itself included."""
    return next((v for v in VARIANTS if name in v), (name,))


def bits(name):
    """Bits per weight, read from the file name. A name without a hint means full precision."""
    return next((b for b, pat in ((4, r"nvfp4|fp4|w4a8|gptq"), (6, r"w6a8"), (8, r"int8|fp8")) if re.search(pat, name, re.I)), 16)


def tier():
    """The memory tier the models were chosen for (setting "tier"): 8, 12, 16, 24 or 32, 0 if nobody set one."""
    try:
        return int(gtconfig.get("tier") or 0)
    except ValueError:
        return 0


def small_card():
    """True for the memory tiers up to 16 GB. There the smallest precision wins, otherwise the order of the list."""
    return 0 < tier() <= 16


def decode_tiles():
    """How much of a clip the LTX decoder takes at once when a video is edited. 128 frames need 7 GB, so clips of five seconds have no seam in time.
    Cards with 8 GB get half of that, as in the workflows that create a clip."""
    small = 0 < tier() < 12 or 0 < machine()[0] < 11 * 2**30
    return {"tile_size": 512, "overlap": 64, "temporal_size": 64 if small else 128, "temporal_overlap": 16 if small else 32}


def first_installed(cands, have):
    """The installed file to use from a list of candidates."""
    got = [c for c in cands if c in have]
    if len(got) > 1 and small_card():
        stem = PRECISION.sub("", got[0])
        return min((c for c in got if PRECISION.sub("", c) == stem), key=bits)
    return got[0] if got else None


def use_installed(wf):
    """Replaces file names in the graph when only another precision of the same model is installed."""
    cache = {}
    for n in wf.values():
        for field, name in n["inputs"].items():
            row = variants(name) if isinstance(name, str) else ()
            if len(row) > 1:
                key = (n["class_type"], field)
                if key not in cache:
                    cache[key] = options(*key)
                n["inputs"][field] = first_installed(row, cache[key]) or name
    return wf


def missing_models(model="ltx"):
    cache, miss = {}, []
    for node, field, name in MODEL_FILES[model]:
        if (node, field) not in cache:
            cache[(node, field)] = options(node, field)
        if not first_installed(variants(name), cache[(node, field)]):
            miss.append(name)
    return miss


DRY = "--dry-run" in sys.argv
LOOP_START = "loop_start.png"      # start image of a loop: comes from a short lead-in, so it does not exist in a dry run


def read_text(path):
    if not os.path.isfile(path):
        die("File not found: " + path)
    with open(path, encoding="utf-8-sig", errors="replace") as fh:
        return fh.read()


def upload(path):
    if not os.path.isfile(path) and not (DRY and path == LOOP_START):
        die("File not found: " + path)
    if DRY:
        return os.path.basename(path)
    b = "----suprfox" + uuid.uuid4().hex
    name = "suprfox_%s_%s" % (uuid.uuid4().hex[:8], os.path.basename(path))
    ctype = mimetypes.guess_type(path)[0] or "application/octet-stream"
    body = (("--%s\r\nContent-Disposition: form-data; name=\"image\"; filename=\"%s\"\r\nContent-Type: %s\r\n\r\n"
             % (b, name, ctype)).encode() + open(path, "rb").read()
            + ("\r\n--%s\r\nContent-Disposition: form-data; name=\"overwrite\"\r\n\r\ntrue\r\n--%s--\r\n" % (b, b)).encode())
    r = http("/upload/image", body, {"Content-Type": "multipart/form-data; boundary=" + b}, 600)
    return r["name"] if not r.get("subfolder") else r["subfolder"] + "/" + r["name"]


def by_title(wf, title):
    hits = [n for n in wf.values() if n.get("_meta", {}).get("title", "").lower() == title.lower()]
    if not hits:
        die("Node '%s' is missing in the workflow" % title)
    return hits[0]


def h3_grid(frames):
    """Largest length on the 17k+5 grid that does not exceed frames (at least 22)."""
    return max(22, (int(frames) - 5) // 17 * 17 + 5)


def h3_control_prep(a, kind):
    """Uses ffmpeg to bring the control video to 24 fps, the target size and the grid length. Returns (file, width, height, frames)."""
    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            die("%s is missing on this computer (%s)" % (tool, gtconfig.ffmpeg_hint()))
    if not os.path.isfile(a.control):
        die("Control video not found: " + a.control)
    sw, sh_, sfps, sframes = probe(a.control)
    if getattr(a, "width", None):
        width, height = snap(a.width, 32), snap(a.height, 32)
    else:
        scale = math.sqrt(getattr(a, "mp", 0.9) * 1e6 / (sw * sh_))
        width, height = snap(sw * scale, 32), snap(sh_ * scale, 32)
    avail = int(sframes / sfps * 24 + 0.5)
    explicit = any(x == "--seconds" or x.startswith("--seconds=") for x in sys.argv)
    frames = h3_grid(min(avail, H3_MAX_FRAMES, a.seconds * 24 + 5 if explicit else H3_MAX_FRAMES))
    if avail < 22:
        die("The control video is too short (%d frames at 24 fps, at least 22)." % avail)
    vf = "fps=24,scale=%d:%d:force_original_aspect_ratio=increase:flags=lanczos,crop=%d:%d,setsar=1" % (width, height, width, height)
    if a.control_type == "gray":
        vf += ",format=gray"
    dst = os.path.join(tempfile.mkdtemp(prefix="h3_control_"), "control.mp4")
    sh(["ffmpeg", "-v", "error", "-y", "-i", a.control, "-an", "-vf", vf, "-frames:v", str(frames), "-c:v", "libx264", "-bf", "0",
        "-crf", "10", "-preset", "fast", "-pix_fmt", "yuv420p", dst])
    have = probe(dst)[3]
    if have < frames:
        frames = h3_grid(have)
    print("Control video: %dx%d, %.2f fps, %d frames  ->  %dx%d, 24 fps, %d frames (%.2f s), type %s" % (
        sw, sh_, sfps, sframes, width, height, frames, frames / 24, a.control_type), flush=True)
    return dst, width, height, frames


def h3_ref_video_prep(path):
    """Bring the reference video to 24 fps and at most 15 s (long side at most 1280). Returns (file, has_audio)."""
    if not shutil.which("ffmpeg"):
        die("ffmpeg is missing on this computer (%s)" % gtconfig.ffmpeg_hint())
    if not os.path.isfile(path):
        die("Reference video not found: " + path)
    sw, sh_, sfps, sframes = probe(path)
    secs = sframes / sfps
    if secs < 2:
        die("Reference video %s is only %.1f s long, H3 needs 2 to 15 s." % (path, secs))
    if secs > 15:
        print("Note: reference video %s is %.1f s long, only the first 15 s are used." % (os.path.basename(path), secs))
    audio = bool(sh(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", path]).strip())
    dst = os.path.join(tempfile.mkdtemp(prefix="h3_refvideo_"), os.path.splitext(os.path.basename(path))[0] + "_ref.mp4")
    vf = "fps=24,scale='if(gt(iw,ih),min(1280,iw),-2)':'if(gt(iw,ih),-2,min(1280,ih))':flags=lanczos,scale=trunc(iw/2)*2:trunc(ih/2)*2,setsar=1"
    sh(["ffmpeg", "-v", "error", "-y", "-i", path, "-t", "15", "-vf", vf, "-c:v", "libx264", "-bf", "0", "-crf", "12", "-preset", "fast",
        "-pix_fmt", "yuv420p"] + (AAC if audio else ["-an"]) + [dst])
    return dst, audio


def build_h3(kind, a):
    """MiniMax H3: one node covers text, start image and start/end image. Always 24 fps, length in 17k+5 frames."""
    wf = json.load(open(os.path.join(WF, "h3.json"), encoding="utf-8"))
    key = {id(n): k for k, n in wf.items()}
    node = by_title(wf, "H3 Video")["inputs"]
    node["prompt"] = a.prompt
    by_title(wf, "Duration")["inputs"]["value"] = float(a.seconds)
    by_title(wf, "Enable Lightning LoRA")["inputs"]["value"] = bool(a.turbo)
    seed = a.seed if a.seed is not None else random.randrange(1, 2**48)
    by_title(wf, "Noise")["inputs"]["noise_seed"] = seed
    by_title(wf, "Save Video")["inputs"]["filename_prefix"] = "suprfox/h3_%s_%s" % (kind, time.strftime("%Y%m%d_%H%M%S"))
    first, scale, size, res = (key[id(by_title(wf, t))] for t in ("Load First Frame", "Scale Image", "Image Size", "Resolution Selector"))
    if kind == "t2v":
        node.pop("first_frame", None)
        for k in (first, scale, size):
            wf.pop(k)
        wf[res]["inputs"].update({"aspect_ratio": ASPECTS[a.aspect], "megapixels": a.mp})
    elif kind == "i2v":
        wf[first]["inputs"]["image"] = upload(a.image)
        wf[scale]["inputs"]["megapixels"] = a.mp
        node["width"], node["height"] = [size, 0], [size, 1]
        wf.pop(res)
    else:
        wf[first]["inputs"]["image"] = upload(a.first)
        wf["last"] = {"class_type": "LoadImage", "inputs": {"image": upload(a.last)}, "_meta": {"title": "Load Last Frame"}}
        node["last_frame"] = ["last", 0]
        if a.width:
            node["width"], node["height"] = max(32, round(a.width / 32) * 32), max(32, round(a.height / 32) * 32)
            for k in (scale, size):
                wf.pop(k)
        else:
            node["width"], node["height"] = [size, 0], [size, 1]
        wf.pop(res)
    h3 = key[id(by_title(wf, "H3 Video"))]
    vae, avae = (next(k for k, n in wf.items() if n["class_type"] == "VAELoader" and tag in n["inputs"]["vae_name"]) for tag in ("video_vae", "audio_vae"))
    if a.model == "h3-ref":
        # Reference variant: different model, reference images as <Picture 1>, <Picture 2> ... in the prompt
        if kind != "t2v":
            die("--model h3-ref is only available with the t2v command (images via --ref and --keyframe)")
        unet = next(k for k, n in wf.items() if n["class_type"] == "UNETLoader")
        wf[unet]["inputs"]["unet_name"] = MODEL_FILES["h3-ref"][0][2]
        wf[h3] = {"class_type": "MiniMaxH3ReferenceToVideo", "_meta": {"title": "H3 Video"}, "inputs": {
            "clip": node["clip"], "vae": [vae, 0], "audio_vae": [avae, 0], "prompt": a.prompt, "width": node["width"],
            "height": node["height"], "length": node["length"], "ref_image_size": a.ref_size}}
        for i, pth in enumerate(a.ref or []):
            wf["refimg%d" % i] = {"class_type": "LoadImage", "inputs": {"image": upload(pth)}, "_meta": {"title": "Reference %d" % (i + 1)}}
            wf[h3]["inputs"]["ref_images.ref_image_%d" % i] = ["refimg%d" % i, 0]
        # Reference videos (<Video 1> ...) and reference audio (<Audio 1> ...): at most three each
        if len(a.ref_video or []) > 3 or len(a.ref_audio or []) > 3:
            die("H3 takes at most three reference videos and three reference audio tracks")
        for i, pth in enumerate(a.ref_video or []):
            clip, has_audio = (pth, True) if DRY else h3_ref_video_prep(pth)
            wf["refvid%d" % i] = {"class_type": "LoadVideo", "inputs": {"file": upload(clip)}, "_meta": {"title": "Reference Video %d" % (i + 1)}}
            wf["refvidc%d" % i] = {"class_type": "GetVideoComponents", "inputs": {"video": ["refvid%d" % i, 0]}}
            wf[h3]["inputs"]["ref_videos.ref_video_%d" % i] = ["refvidc%d" % i, 0]
            if a.ref_video_audio and has_audio:
                wf[h3]["inputs"]["ref_video_audios.ref_video_audio_%d" % i] = ["refvidc%d" % i, 1]
        for i, pth in enumerate(a.ref_audio or []):
            wf["refaud%d" % i] = {"class_type": "LoadAudio", "inputs": {"audio": upload(pth)}, "_meta": {"title": "Reference Audio %d" % (i + 1)}}
            wf[h3]["inputs"]["ref_audios.ref_audio_%d" % i] = ["refaud%d" % i, 0]
        # Turbo LoRA and switch only apply to the fl2va model: wire directly, 20 steps
        for k, n in list(wf.items()):
            if n["class_type"] in ("ComfySwitchNode", "LoraLoaderModelOnly", "PrimitiveBoolean", "PrimitiveInt"):
                wf.pop(k)
        for n in wf.values():
            if n["class_type"] in ("BasicScheduler", "BasicGuider"):
                n["inputs"]["model"] = [unet, 0]
            if n["class_type"] == "BasicScheduler":
                n["inputs"]["steps"] = a.steps or 20
    elif a.ref or a.ref_video or a.ref_audio:
        die("--ref, --ref-video and --ref-audio are only available with --model h3-ref")
    # Control video (Fun ControlNet Union): sets motion, camera and composition, length and size follow the video
    if a.control:
        have = [] if DRY else options("ModelPatchLoader", "name")
        patch = H3_CONTROL[a.control_version] if a.control_version else next((f for f in H3_CONTROL.values() if f in have), H3_CONTROL["2"])
        if not DRY and patch not in have:
            die("The H3 control model is missing in ComfyUI: model_patches/" + patch)
        clip, width, height, frames = (a.control, 1280, 736, 124) if DRY else h3_control_prep(a, kind)
        wf[h3]["inputs"].update({"width": width, "height": height, "length": frames})
        wf["ctlvid"] = {"class_type": "LoadVideo", "inputs": {"file": upload(clip)}, "_meta": {"title": "Control Video"}}
        wf["ctlcomp"] = {"class_type": "GetVideoComponents", "inputs": {"video": ["ctlvid", 0]}}
        frames_ref = ["ctlcomp", 0]
        if a.control_type == "canny":
            lo, _, hi = a.canny.partition(",")
            wf["ctlcanny"] = {"class_type": "Canny", "inputs": {"image": frames_ref, "low_threshold": float(lo), "high_threshold": float(hi or 0.8)}}
            frames_ref = ["ctlcanny", 0]
        guider = next(n for n in wf.values() if n["class_type"] == "BasicGuider")
        wf["ctlpatch"] = {"class_type": "ModelPatchLoader", "inputs": {"name": patch}}
        wf["ctl"] = {"class_type": "MiniMaxH3FunControlNetApply", "_meta": {"title": "Control"}, "inputs": {
            "model": guider["inputs"]["model"], "model_patch": ["ctlpatch", 0], "vae": [vae, 0], "strength": a.control_strength,
            "start_percent": 0.0, "end_percent": a.control_end, "control_video": frames_ref}}
        for n in wf.values():
            if n["class_type"] in ("BasicScheduler", "BasicGuider"):
                n["inputs"]["model"] = ["ctl", 0]
    # Anchor images at fixed points in time
    prev = [h3, 0]
    for i, spec in enumerate(a.keyframe or []):
        t, _, pth = spec.partition(":")
        if not pth:
            die("--keyframe expects SECOND:IMAGE (or end:IMAGE), got: " + spec)
        idx = -1 if t.strip().lower() in ("end", "-1") else int(round(float(t.rstrip("s")) * 24))
        wf["kfimg%d" % i] = {"class_type": "LoadImage", "inputs": {"image": upload(pth)}, "_meta": {"title": "Keyframe %d" % i}}
        wf["kf%d" % i] = {"class_type": "MiniMaxH3AddGuide", "_meta": {"title": "Guide %d" % i}, "inputs": {
            "positive": prev, "latent": [h3, 1], "vae": [vae, 0], "audio_vae": [avae, 0], "image": ["kfimg%d" % i, 0], "frame_idx": idx}}
        prev = ["kf%d" % i, 0]
    for n in wf.values():
        if n["class_type"] == "BasicGuider":
            n["inputs"]["conditioning"] = prev
    return wf, seed


def drop_enhancer(wf):
    """Takes the prompt enhancer out of an LTX graph. ComfyUI checks every node of a graph, so its 5 GB model would have to be installed even
    when the switch is off."""
    switch = next(k for k, n in wf.items() if n["class_type"] == "ComfySwitchNode")
    link, text = wf[switch]["inputs"], wf[switch]["inputs"]["on_false"]
    gone = {switch, link["switch"][0], link["on_true"][0], wf[link["on_true"][0]]["inputs"]["clip"][0]}
    gone |= {k for k, n in wf.items() if n["class_type"] == "PreviewAny"}
    for k in gone:
        wf.pop(k)
    for n in wf.values():
        for field, v in n["inputs"].items():
            if isinstance(v, list) and v and v[0] == switch:
                n["inputs"][field] = text


def shape_of_start(wf, mp, step):
    """Width and height for a video in the shape of its start image, both a multiple of step. ComfyUI measures the picture itself."""
    first = next(k for k, n in wf.items() if n.get("_meta", {}).get("title") == "Load First Frame")
    wf["fit"] = {"class_type": "ImageScaleToTotalPixels", "_meta": {"title": "Scale Image"},
                 "inputs": {"image": [first, 0], "upscale_method": "lanczos", "megapixels": round(mp / 1.048576, 4), "resolution_steps": step}}
    wf["size"] = {"class_type": "GetImageSize", "_meta": {"title": "Image Size"}, "inputs": {"image": ["fit", 0]}}
    return ["size", 0], ["size", 1]


def build(kind, a):
    if a.model.startswith("h3"):
        return build_h3(kind, a)
    wf = json.load(open(os.path.join(WF, kind + ".json"), encoding="utf-8"))
    by_title(wf, "Prompt")["inputs"]["value"] = a.prompt
    by_title(wf, "Duration")["inputs"]["value"] = a.seconds
    fps = [n for n in wf.values() if n.get("_meta", {}).get("title", "").lower().startswith("frame rate")]
    fps[0]["inputs"]["value"] = a.fps
    by_title(wf, "Boolean (Enable Prompt Enhance)")["inputs"]["value"] = bool(a.enhance)
    if not a.enhance:
        drop_enhancer(wf)
    seed = a.seed if a.seed is not None else random.randrange(1, 2**48)
    for n in wf.values():
        if n["class_type"] == "RandomNoise" and n["inputs"].get("noise_seed") != 42:
            n["inputs"]["noise_seed"] = seed
        if n["class_type"] == "SaveVideo":
            n["inputs"]["filename_prefix"] = "suprfox/%s_%s_%s" % (
                "ltx25unc" if a.model == "ltx-uncensored" else "ltx25", kind, time.strftime("%Y%m%d_%H%M%S"))
        if a.model == "ltx-uncensored":
            if n["class_type"] == "UNETLoader":
                n["inputs"]["unet_name"] = UNCENSORED["UNETLoader"]
            if n["class_type"] == "CLIPLoader" and n["inputs"].get("clip_name") == MODELS["CLIPLoader"]:
                n["inputs"]["clip_name"] = UNCENSORED["CLIPLoader"]
        if n["class_type"] == "ResolutionSelector" and a.aspect:
            n["inputs"]["aspect_ratio"] = ASPECTS[a.aspect]
            n["inputs"]["megapixels"] = a.mp
        if a.negative and n["class_type"] == "CLIPTextEncode" and isinstance(n["inputs"].get("text"), str) and n["inputs"]["text"]:
            n["inputs"]["text"] = a.negative
    if kind == "i2v":
        by_title(wf, "Load First Frame")["inputs"]["image"] = upload(a.image)
        if not a.aspect:            # 64, because LTX starts at half the size in blocks of 32 pixels
            by_title(wf, "Width")["inputs"]["value"], by_title(wf, "Height")["inputs"]["value"] = shape_of_start(wf, a.mp, 64)
            wf.pop(next(k for k, n in wf.items() if n["class_type"] == "ResolutionSelector"))
    if kind == "flf2v":
        by_title(wf, "Load First Frame")["inputs"]["image"] = upload(a.first)
        by_title(wf, "Load Last Frame")["inputs"]["image"] = upload(a.last)
        by_title(wf, "Width")["inputs"]["value"], by_title(wf, "height")["inputs"]["value"] = (a.width, a.height) if a.width else shape_of_start(wf, 0.9, 32)
    return wf, seed


META = {}   # Short description of the job, stored in ComfyUI under extra_data.studio (shown in the web UI)


LAST_OUTPUTS = {}   # Node outputs of the last job (texts such as the ABC score from YuE2)


def clear_memory():
    try:
        urllib.request.urlopen(urllib.request.Request(HOST + "/free", b'{"unload_models": true, "free_memory": true}', {"Content-Type": "application/json"}), timeout=10).read()
    except OSError:
        pass


def failed(status):
    """Ends with the reason why ComfyUI stopped a job, in one line. The full traceback is in ComfyUI's log."""
    msgs = status.get("messages") or []
    if any(m[0] == "execution_interrupted" for m in msgs):
        die(CANCELED)
    e = next((m[1] for m in msgs if m[0] == "execution_error"), None)
    if not e:
        die("Execution failed: " + json.dumps(status, ensure_ascii=False)[:1000])
    kind, text = str(e.get("exception_type")), " ".join(str(e.get("exception_message") or "").split())
    memory = "OutOfMemory" in kind or any(t in text.lower() for t in ("out of memory", "not enough memory", "invalid buffer size", "hostbuf"))
    if memory:                                # node packs with a loader of their own keep what they had loaded, and then the next job fails as well
        clear_memory()
    text = re.split(r" ?(?:TIPS:|This error means you ran out of memory|Search for .cudaError)", text)[0][:600]          # ComfyUI's advice is about its own editor
    die("Execution failed: %s: %s (%s)" % (e.get("node_type"), text or "no message", kind), hint=MEMORY_HINT if memory else PACKAGE_HINT if kind == "ModuleNotFoundError"
        else pack_hint(text) if kind == "FileNotFoundError" else "")


def crash():
    """Why the part of ComfyUI that computes has ended, "" as long as it works. The web server lives on without it, reports the job as running
    forever and answers new ones with "500 Internal Server Error". Only the log tells."""
    try:
        with urllib.request.urlopen(HOST + "/internal/logs/raw", timeout=10) as r:
            log = "".join(str(e["m"]) for e in json.loads(r.read())["entries"])
    except Exception:                                  # not every version has this log, and a look at it must never end a job
        return ""
    end = re.search(r"Exception in thread\s+Thread-\d+ \(prompt_worker\)(.*)", log, re.S)
    first = re.search(r"^(?:\w+\.)*(\w*(?:Error|Exception)\b.*)$", end.group(1), re.M) if end else None         # what follows only happened because of it
    return first.group(1).strip()[:300] if first else "unknown error" if end else ""


def stop_if_crashed():
    why = crash()
    if why:
        die("ComfyUI has crashed and computes nothing any more: " + why, hint=CRASH_HINT)


def execute(wf, out, timeout, quiet=False, raw=False, again=False):
    """Submits a workflow, waits and downloads the output files. Returns (files, seconds).
    raw=True: download nothing, return the node outputs instead (for text and training reports). again: the second try after a full memory."""
    # Without a client_id ComfyUI sends the progress to all listeners, so the web UI (studio) sees it too.
    body = {"prompt": use_installed(wf), "extra_data": {"studio": dict(META, again=True) if again else META}}
    if os.environ.get("COMFY_CLIENT_ID"):
        body["client_id"] = os.environ["COMFY_CLIENT_ID"]
    r = post_json("/prompt", body)
    pid = r.get("prompt_id")
    if not pid:
        die("ComfyUI rejected the job: " + json.dumps(r)[:2000])
    if not quiet:
        print("Job %s started" % pid, flush=True)
    t0 = last = time.time()
    end = t0 + timeout
    while True:
        h = http("/history/" + pid).get(pid)
        if h and h.get("status", {}).get("completed"):
            break
        if h and h.get("status", {}).get("status_str") == "error":
            if not again and any(m[0] == "execution_error" and "hostbuf" in str(m[1].get("exception_message")).lower() for m in h["status"].get("messages") or []):
                # ComfyUI's loader found no room in the main memory, because the job before still fills it. Once that is gone, the same job works
                print("The main memory was still full from the job before. It gets cleared, then the job starts again.", flush=True)
                clear_memory()
                time.sleep(5)
                return execute(wf, out, timeout, quiet, raw, again=True)
            failed(h["status"])
        now = time.time()
        if now > end or now - last > 30:
            q = http("/queue")
            if any(pid in item[:2] for item in q.get("queue_pending", [])):
                end = now + timeout                # still in line behind other jobs: the limit is for the computing
            elif now > end:
                die("Time limit of %ss reached, job %s may still be running (suprfox.py interrupt cancels it)" % (timeout, pid))
            print("  ... %3ds, running: %d, waiting: %d" % (now - t0, len(q.get("queue_running", [])), len(q.get("queue_pending", []))), flush=True)
            last = now
            stop_if_crashed()
        time.sleep(2)
    LAST_OUTPUTS.clear()
    LAST_OUTPUTS.update(h.get("outputs", {}))
    if raw:
        return h.get("outputs", {}), time.time() - t0
    os.makedirs(out, exist_ok=True)
    saved = []
    for node_out in h.get("outputs", {}).values():
        for items in node_out.values():
            if not isinstance(items, list):
                continue
            for it in items:
                if isinstance(it, dict) and it.get("filename") and it.get("type") == "output":
                    q = urllib.parse.urlencode({"filename": it["filename"], "subfolder": it.get("subfolder", ""), "type": "output"})
                    dst = os.path.join(out, it["filename"])
                    open(dst, "wb").write(http("/view?" + q, raw=True, timeout=600))
                    saved.append(dst)
    if not saved:
        die("Done, but no output file found: " + json.dumps(h.get("outputs"))[:1500])
    return saved, time.time() - t0


def run(kind, a):
    miss = [] if a.dry_run else missing_models(a.model)
    if a.enhance and a.model.startswith("ltx") and not a.dry_run and LTX_ENHANCER not in options("CLIPLoader", "clip_name"):
        miss.append(LTX_ENHANCER)
    if miss:
        die("Models for %s are missing in ComfyUI: %s" % (MODEL_NAMES[a.model], ", ".join(miss)))
    if a.model.startswith("h3"):
        if a.model == "h3-ref" and a.turbo:
            die("--turbo is not available for h3-ref (the matching LoRA is not installed)")
        if a.fps != 24:
            print("Note: MiniMax H3 always renders at 24 fps, --fps is ignored.")
        if a.negative or a.enhance:
            print("Note: MiniMax H3 has no --negative or --enhance, they are ignored.")
        if a.seconds > 15:
            print("Note: MiniMax H3 is trained up to about 15 seconds, longer is untested.")
    elif a.turbo:
        print("Note: --turbo only applies to MiniMax H3 (LTX-2.5 is already distilled).")
    if (a.keyframe or a.ref or a.control or a.ref_video or a.ref_audio) and not a.model.startswith("h3"):
        die("--keyframe, --ref, --ref-video, --ref-audio and --control are only available with --model h3 or h3-ref (for LTX-2.5 use the layout command)")
    if bool(getattr(a, "width", None)) != bool(getattr(a, "height", None)):
        die("--width and --height must be used together")
    loop = getattr(a, "loop", False)
    if loop:
        kind = loop_prepare(kind, a)
    wf, seed = build(kind, a)
    if a.dry_run:
        print(json.dumps(wf, indent=1, ensure_ascii=False))
        return
    size = "%dx%d" % (a.width, a.height) if getattr(a, "width", None) else "%s, %s MP" % (getattr(a, "aspect", None) or "shape of the start image", getattr(a, "mp", 0.9))
    print("%s, seed %s, %ss, %s" % (MODEL_NAMES[a.model], seed, a.seconds, size), flush=True)
    saved, secs = execute(wf, a.out, a.timeout)
    if loop:
        saved = [loop_finish(s, a.out) if s.lower().endswith(".mp4") else s for s in saved]
    print("Done after %ds:" % secs)
    for s in saved:
        print(os.path.abspath(s))
    if a.free:
        post_json("/free", {"unload_models": True, "free_memory": True})
        print("VRAM on the GPU machine freed again.")


# ---------------------------------------------------------------- Images (FLUX.3 Image Klein)

def image_files(model, enhance=False, edit=False):
    """Returns (files, missing) for an image model."""
    m = IMAGE_MODELS[model]
    if m.get("family") == "glm":
        try:
            have = options(GLM_NODE, "model")
        except (KeyError, TypeError):
            return {"unet": None}, ["the ComfyUI node %s (manage.py update on the GPU machine)" % GLM_NODE]
        return ({"unet": GLM_FOLDER}, []) if GLM_FOLDER in have else ({"unet": None}, ["models/diffusers/%s (36 GB)" % GLM_FOLDER])
    unets, clips, vaes = options("UNETLoader", "unet_name"), options("CLIPLoader", "clip_name"), options("VAELoader", "vae_name")
    if m.get("family"):
        F = FAMILIES[m["family"]]
        cl = m.get("clip") or F["clip"]
        f = {"unet": first_installed(m["unet"], unets), "clip": first_installed(cl, clips), "vae": F["vae"] if F["vae"] in vaes else None}
        miss = [n for k, n in (("unet", m["unet"][0]), ("clip", cl[0]), ("vae", F["vae"])) if not f[k]]
        if m.get("unet2"):
            f["unet2"] = first_installed(m["unet2"], unets)
            if not f["unet2"]:
                miss.append(m["unet2"][0])
        if enhance and F.get("enhance"):
            up = m.get("enhance_clip") or F["enhance"]["clip"]
            f["up"] = first_installed(up, clips)
            if not f["up"]:
                miss.append(up[0])
        if enhance and F.get("magic"):
            f["magic"] = F["magic"] if F["magic"] in options("LoraLoader", "lora_name") else None
            if not f["magic"]:
                miss.append(F["magic"])
        loras = [n for n, _ in m.get("loras", [])] + ([MOSS_EDIT_LORA] if edit and m["family"] == "moss" else []) + (
            [KREA_STYLE_LORA] if edit and m["family"] == "krea" else [])
        if loras:
            have = options("LoraLoaderModelOnly", "lora_name")
            miss += [n for n in loras if n not in have]
        return f, miss
    f = {"unet": first_installed(IMAGE_MODELS[model]["unet"], unets), "clip": first_installed(KLEIN_CLIP, clips),
         "vae": KLEIN_VAE if KLEIN_VAE in vaes else None}
    miss = [n for k, n in (("unet", IMAGE_MODELS[model]["unet"][0]), ("clip", KLEIN_CLIP[0]), ("vae", KLEIN_VAE)) if not f[k]]
    if enhance:
        f["up"] = first_installed(KLEIN_UPSAMPLER, clips)
        if not f["up"]:
            miss.append(KLEIN_UPSAMPLER[0])
    return f, miss


def image_graph(a, files, refs=()):
    """Builds the graph for 'image' (without refs) or 'edit' (with uploaded reference images)."""
    m = IMAGE_MODELS[a.model]
    wf = json.load(open(os.path.join(WF, "klein_edit.json" if refs else "klein_t2i.json"), encoding="utf-8"))
    wf["unet"]["inputs"]["unet_name"] = files["unet"]
    wf["clip"]["inputs"]["clip_name"] = files["clip"]
    wf["vae"]["inputs"]["vae_name"] = files["vae"]
    seed = a.seed if a.seed is not None else random.randrange(1, 2**48)
    wf["sampler"]["inputs"].update({"seed": seed, "steps": a.steps or m["steps"], "cfg": a.cfg if a.cfg is not None else m["cfg"]})
    wf["neg"]["inputs"]["text"] = a.negative or ""
    kind = "edit" if refs else "t2i"
    wf["save"]["inputs"]["filename_prefix"] = "suprfox/%s_%s_%s" % (a.model.replace("-", ""), kind, time.strftime("%Y%m%d_%H%M%S"))
    size = None
    if a.width or a.height:
        if not (a.width and a.height):
            die("--width and --height must be used together")
        size = [max(256, round(a.width / 16) * 16), max(256, round(a.height / 16) * 16)]
    if refs:
        for i, name in enumerate(refs):
            wf["ref%d" % i] = {"class_type": "LoadImage", "inputs": {"image": name}, "_meta": {"title": "Reference %d" % i}}
            wf["refs"]["inputs"]["images.image%d" % i] = ["ref%d" % i, 0]
            wf["up_images"]["inputs"]["images.image%d" % i] = ["ref%d" % i, 0]
        wf["refs"]["inputs"]["resolution.megapixels"] = a.ref_mp
        # distilled: the negative is the zeroed positive; Base: empty or custom negative prompt
        if a.model == "klein-base" or a.negative:
            wf["refs"]["inputs"]["negative"] = ["neg", 0]
            wf.pop("neg_zero")
        else:
            wf.pop("neg")
        if size or a.aspect:
            if size:
                w, h = size
            else:
                wf["res"] = {"class_type": "ResolutionSelector", "inputs": {"aspect_ratio": ASPECTS[a.aspect], "megapixels": a.mp, "multiple": 16}}
                w, h = ["res", 0], ["res", 1]
            wf["latent"] = {"class_type": "EmptyFlux2LatentImage", "inputs": {"width": w, "height": h, "batch_size": a.count}}
            wf["sampler"]["inputs"]["latent_image"] = ["latent", 0]
        elif a.count != 1:
            print("Note: with 'edit', --count only takes effect together with --aspect or --width/--height.")
        if a.enhance:
            wf["up"]["inputs"]["prompt"] = a.prompt
            wf["up_clip"]["inputs"]["clip_name"] = files["up"]
        else:
            wf["pos"]["inputs"]["text"] = a.prompt
            for k in ("up", "up_clip", "up_system", "up_images"):
                wf.pop(k)
    else:
        wf["latent"]["inputs"]["batch_size"] = a.count
        if size:
            wf["latent"]["inputs"].update({"width": size[0], "height": size[1]})
            wf.pop("res")
        else:
            wf["res"]["inputs"].update({"aspect_ratio": ASPECTS[a.aspect or "16:9"], "megapixels": a.mp})
        if a.enhance:
            wf["user"]["inputs"]["value"] = a.prompt
            wf["up_clip"]["inputs"]["clip_name"] = files["up"]
        else:
            wf["pos"]["inputs"]["text"] = a.prompt
            for k in ("up", "up_clip", "up_system", "user"):
                wf.pop(k)
    return wf, seed


def family_graph(a, files, refs=()):
    """Graph for Krea 2, MOSS-Image and Qwen-Image 2.1, 'image' (without refs) or 'edit' (with uploaded reference images)."""
    m = IMAGE_MODELS[a.model]
    fam, F = m["family"], FAMILIES[m["family"]]
    if a.enhance:
        die("--enhance is only available for klein and klein-base")
    if refs and not m.get("edit"):
        die("%s cannot edit images. These work with reference images: %s" % (m["name"], ", ".join(
            sorted(k for k, v in IMAGE_MODELS.items() if v.get("edit") or not v.get("family")))))
    moss_edit = bool(refs) and fam == "moss"
    krea_ref = bool(refs) and fam == "krea"   # Style reference: the images set the style, the prompt sets the subject
    base = dict(m, **MOSS_EDIT) if moss_edit else m
    seed = a.seed if a.seed is not None else random.randrange(1, 2**48)
    steps = a.steps or base["steps"]
    cfg = a.cfg if a.cfg is not None else base["cfg"]
    prompt = a.prompt
    if m.get("trigger") and m["trigger"] not in prompt:
        prompt = m["trigger"] + ", " + prompt
    negative = a.negative if a.negative is not None else m.get("negative", "")
    mult = F["multiple"]
    wf = {"unet": {"class_type": "UNETLoader", "inputs": {"unet_name": files["unet"], "weight_dtype": "default"}},
          "clip": {"class_type": "CLIPLoader", "inputs": {"clip_name": files["clip"], "type": F["clip_type"], "device": "default"}},
          "vae": {"class_type": "VAELoader", "inputs": {"vae_name": files["vae"]}}}
    model = ["unet", 0]
    extra = [(MOSS_EDIT_LORA, 1.0)] if moss_edit else [(KREA_STYLE_LORA, getattr(a, "style_strength", 1.0))] if krea_ref else []
    for i, (name, strength) in enumerate(list(m.get("loras", [])) + extra):
        wf["lora%d" % i] = {"class_type": "LoraLoaderModelOnly", "inputs": {"model": model, "lora_name": name, "strength_model": strength}}
        model = ["lora%d" % i, 0]
    for i, name in enumerate(refs):
        wf["ref%d" % i] = {"class_type": "LoadImage", "inputs": {"image": name}, "_meta": {"title": "Reference %d" % (i + 1)}}
    # Size: fixed, from the aspect ratio, or (edit without either) the aspect ratio of the first image at --mp
    if a.width or a.height:
        if not (a.width and a.height):
            die("--width and --height must be used together")
        w, h = max(256, round(a.width / mult) * mult), max(256, round(a.height / mult) * mult)
    elif a.aspect or not refs or krea_ref:
        wf["res"] = {"class_type": "ResolutionSelector", "inputs": {"aspect_ratio": ASPECTS[a.aspect or "16:9"], "megapixels": a.mp, "multiple": mult}}
        w, h = ["res", 0], ["res", 1]
    else:
        wf["fit"] = {"class_type": "ImageScaleToTotalPixels", "inputs": {"image": ["ref0", 0], "upscale_method": "lanczos",
                                                                          "megapixels": a.mp, "resolution_steps": mult}}
        wf["fitsize"] = {"class_type": "GetImageSize", "inputs": {"image": ["fit", 0]}}
        w, h = ["fitsize", 0], ["fitsize", 1]
    wf["latent"] = {"class_type": F["latent"], "inputs": {"width": w, "height": h, "batch_size": a.count}}
    ref_mp = getattr(a, "ref_mp", 1.0)
    if fam == "qwen":
        enc = {"clip": ["clip", 0], "vae": ["vae", 0], "prompt": prompt, "negative_prompt": negative,
               "resolution": max(256, round(math.sqrt(ref_mp) * 1024 / 32) * 32)}
        if len(refs) > 16:
            die("Qwen-Image 2.1 takes at most 16 reference images")
        for i in range(len(refs)):
            enc["images.image_%d" % (i + 1)] = ["ref%d" % i, 0]
        wf["enc"] = {"class_type": "TextEncodeQwenImage21", "inputs": enc}
        pos, neg = ["enc", 0], ["enc", 1]
        wf["cache"] = {"class_type": "QwenImage21Cache", "inputs": {"model": model, "device": "auto", "dtype": "default"}}
        model = ["cache", 0]
        if m.get("shift"):
            wf["shift"] = {"class_type": "ModelSamplingFlux", "inputs": {"model": model, "max_shift": m["shift"][0], "base_shift": m["shift"][1],
                                                                        "width": w, "height": h}}
            model = ["shift", 0]
    elif moss_edit:
        if len(refs) > 10:
            die("MOSS-Image takes at most 10 reference images")
        imgs = {}
        for i in range(len(refs)):
            wf["scaled%d" % i] = {"class_type": "ImageScaleToTotalPixels", "inputs": {"image": ["ref%d" % i, 0], "upscale_method": "lanczos",
                                                                                      "megapixels": ref_mp, "resolution_steps": 16}}
            imgs["images.image_%d" % i] = ["scaled%d" % i, 0]
        for key, text in (("pos", prompt), ("neg", negative)):
            wf[key] = {"class_type": "TextEncodeMOSSImageEdit", "inputs": dict(imgs, clip=["clip", 0], vae=["vae", 0], prompt=text,
                                                                            edit_format="Moss-Image-Edit", image_strength=1.0)}
        pos, neg = ["pos", 0], ["neg", 0]
        wf["slg"] = {"class_type": "SkipLayerGuidanceDiTSimple", "inputs": {"model": model, "double_layers": "", "single_layers": "22",
                                                                            "start_percent": 0.0, "end_percent": 1.0}}
        model = ["slg", 0]
    elif krea_ref:
        if len(refs) > 3:
            die("Krea 2 takes at most 3 style reference images")
        enc = {"clip": ["clip", 0], "vae": ["vae", 0], "prompt": prompt}
        for i in range(len(refs)):
            enc["image%d" % (i + 1)] = ["ref%d" % i, 0]
        wf["enc"] = {"class_type": "TextEncodeQwenImageEditPlus", "inputs": enc}
        wf["pos"] = {"class_type": "FluxKontextMultiReferenceLatentMethod", "inputs": {"conditioning": ["enc", 0],
                                                                                       "reference_latents_method": "index_timestep_zero"}}
        wf["neg"] = {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["pos", 0]}}
        pos, neg = ["pos", 0], ["neg", 0]
        wf["shift"] = {"class_type": "ModelSamplingFlux", "inputs": {"model": model, "max_shift": 1.15, "base_shift": 0.5, "width": w, "height": h}}
        model = ["shift", 0]
    else:
        wf["pos"] = {"class_type": "CLIPTextEncode", "inputs": {"clip": ["clip", 0], "text": prompt}}
        if fam == "krea" and cfg <= 1 and not negative:
            wf["neg"] = {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["pos", 0]}}
        else:
            wf["neg"] = {"class_type": "CLIPTextEncode", "inputs": {"clip": ["clip", 0], "text": negative}}
        pos, neg = ["pos", 0], ["neg", 0]
    if m.get("sigmas") and not a.steps:
        wf["sigmas"] = {"class_type": "ManualSigmas", "inputs": {"sigmas": m["sigmas"]}}
        wf["noise"] = {"class_type": "RandomNoise", "inputs": {"noise_seed": seed}}
        wf["select"] = {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler"}}
        wf["guider"] = {"class_type": "CFGGuider", "inputs": {"model": model, "positive": pos, "negative": neg, "cfg": cfg}}
        wf["sampler"] = {"class_type": "SamplerCustomAdvanced", "inputs": {"noise": ["noise", 0], "guider": ["guider", 0], "sampler": ["select", 0],
                                                                            "sigmas": ["sigmas", 0], "latent_image": ["latent", 0]}}
    else:
        wf["sampler"] = {"class_type": "KSampler", "inputs": {"seed": seed, "steps": steps, "cfg": cfg, "sampler_name": base.get("sampler", "euler"),
                                                               "scheduler": base.get("scheduler", "simple"), "denoise": 1, "model": model,
                                                               "positive": pos, "negative": neg, "latent_image": ["latent", 0]}}
    wf["decode"] = {"class_type": "VAEDecode", "inputs": {"samples": ["sampler", 0], "vae": ["vae", 0]}}
    out = ["decode", 0]
    if fam == "qwen":   # the VAE of Qwen-Image 2.1 outputs four channels (alpha), RGB is saved
        wf["rgb"] = {"class_type": "SplitImageWithAlpha", "inputs": {"image": out}}
        out = ["rgb", 0]
    wf["save"] = {"class_type": "SaveImage", "inputs": {"images": out, "filename_prefix": "suprfox/%s_%s_%s" % (
        a.model.replace("-", ""), "edit" if refs else "t2i", time.strftime("%Y%m%d_%H%M%S"))}}
    return wf, seed, steps


REFINE_PROMPT = ("Enhance the fine details of this image: natural detailed skin texture with visible pores, fine individual hair strands, "
                 "crisp fabric and material texture, clean sharp edges. Keep the identity, shapes, pose, colors and lighting exactly the same.")


def lies_on_side(path):
    """Phones save many photos lying on their side and note in the EXIF data how to turn them. ComfyUI follows the note, so width and height swap."""
    with open(path, "rb") as f:
        head = f.read(1 << 17)
    at = head.find(b"Exif\0\0") + 6
    tiff, order = head[at:], "<" if head[at:at + 2] == b"II" else ">"
    try:
        first = struct.unpack_from(order + "I", tiff, 4)[0]
        for k in range(struct.unpack_from(order + "H", tiff, first)[0] if at > 5 else 0):
            tag, _, _, value = struct.unpack_from(order + "HHIH", tiff, first + 2 + 12 * k)
            if tag == 0x0112:
                return 5 <= value <= 8
    except struct.error:
        pass
    return False


def image_size(path):
    """Width and height of an image the way it is shown, with Pillow if available, otherwise with ffprobe."""
    try:
        from PIL import Image
        with Image.open(path) as im:
            (w, h), turned = im.size, im.getexif().get(0x0112) in (5, 6, 7, 8)
    except ImportError:
        j = json.loads(sh(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "json", path]))["streams"][0]
        w, h, turned = int(j["width"]), int(j["height"]), lies_on_side(path)
    return (h, w) if turned else (w, h)


def mask_box(path):
    """Bounding box of the white area of a mask as fractions (x0, y0, x1, y1), or None if it is empty."""
    n = 256
    try:
        from PIL import Image
        with Image.open(path) as im:
            raw = im.convert("RGB").getchannel("R").resize((n, n)).tobytes()
    except ImportError:
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vf", "scale=%d:%d,format=gray" % (n, n), "-frames:v", "1", "-f", "rawvideo", "-"],
                             capture_output=True).stdout
    if len(raw) < n * n:
        die("Could not read the mask: " + path)
    rows = [y for y in range(n) if max(raw[y * n:(y + 1) * n]) > 127]
    if not rows:
        return None
    cols = [x for x in range(n) if any(raw[y * n + x] > 127 for y in rows)]
    return cols[0] / n, rows[0] / n, (cols[-1] + 1) / n, (rows[-1] + 1) / n


def crop_rect(a, wide=False):
    """Crop around the mask in image pixels (x, y, width, height) with a margin for context, or None if it would be almost the whole image. wide: a lot more of
    what surrounds the mask."""
    box = mask_box(a.mask)
    if not box:
        die("The mask is empty, there is nothing to edit.")
    W, H = image_size(a.image)
    x0, y0, x1, y1 = box[0] * W, box[1] * H, box[2] * W, box[3] * H
    pad = max(48, 0.3 * max(x1 - x0, y1 - y0))
    px, py = (max(x1 - x0, 0.2 * W), max(y1 - y0, 0.2 * H)) if wide else (pad, pad)
    x0, y0, x1, y1 = max(0, int(x0 - px)), max(0, int(y0 - py)), min(W, int(x1 + px + 1)), min(H, int(y1 + py + 1))
    if (x1 - x0) * (y1 - y0) > 0.8 * W * H:
        return None
    return x0, y0, x1 - x0, y1 - y0


REMOVAL = re.compile(r"\W*(please\s+)?(remove|erase|delete|get rid of|take (away|out|off))\b", re.I)


def inpaint_crop(a):
    """The crop an inpaint job is computed on, or None for the whole picture. --crop and --no-crop decide. Without them it is the crop as long as that is small.
    No model knows which area is marked: in the whole picture they put the new thing somewhere else, or paint only more of the background. In the crop the area
    is in the middle. Klein, MOSS and Qwen hit small areas in 27 of 28 tests that way, in the whole picture in 16. They always hit a large one, so for them the
    limit is a quarter of the picture. For models that cannot see the picture it is half.
    Removing works the other way round: a thing that fills the crop is taken for the subject and stays. In the whole picture it was gone in 21 of 22 tests, in
    the crop in 17."""
    blind = IMAGE_MODELS[a.model].get("blind")
    if a.crop or a.crop is False or not (os.path.isfile(a.image) and os.path.isfile(a.mask)):
        return crop_rect(a) if a.crop else None
    if not blind and REMOVAL.match(a.prompt or ""):
        return None
    try:
        rect, (W, H) = crop_rect(a), image_size(a.image)
    except FileNotFoundError:                          # neither Pillow nor ffmpeg on this computer
        return None
    return rect if rect and rect[2] * rect[3] <= (0.5 if blind else 0.25) * W * H else None


def marked_picture(a, work):
    """A copy of the picture with a red frame around the white area of the mask: it shows the language model which place is meant. In a test, coordinates in
    the text did not get that across. None without ffmpeg."""
    try:
        box, (W, H) = mask_box(a.mask), image_size(a.image)
        if not box:
            return None
        t = max(3, round(min(W, H) / 150))
        x0, y0, x1, y1 = max(0, round(box[0] * W) - t), max(0, round(box[1] * H) - t), min(W, round(box[2] * W) + t), min(H, round(box[3] * H) + t)
        dst = os.path.join(work, "marked.png")
        sh(["ffmpeg", "-v", "error", "-y", "-i", a.image, "-vf", "format=yuv444p,drawbox=x=%d:y=%d:w=%d:h=%d:color=red:t=%d" % (x0, y0, x1 - x0, y1 - y0, t),
            "-frames:v", "1", "-update", "1", dst])
    except FileNotFoundError:
        return None
    return dst


def approx_size(a, mult):
    """Target size in pixels, as far as it is known without the image (for prompt enhancers that want to know the aspect ratio)."""
    if a.width and a.height:
        return max(256, round(a.width / mult) * mult), max(256, round(a.height / mult) * mult)
    try:
        rw, rh = (float(x) for x in ASPECTS[a.aspect or "16:9"].split(" ")[0].split(":"))
    except (ValueError, KeyError):
        rw, rh = 1.0, 1.0
    h = math.sqrt(a.mp * 1024 * 1024 * rh / rw)       # like ResolutionSelector in ComfyUI
    return max(256, round(h * rw / rh / mult) * mult), max(256, round(h / mult) * mult)


def text_generate(clip, prompt, cfg, seed, system=None, images=()):
    t, k, p, mp_, rp = cfg.get("sampling", (0.7, 64, 0.95, 0.05, 1.05))
    n = {"clip": clip, "prompt": prompt, "max_length": cfg.get("max_length", 2048), "sampling_mode": "on", "sampling_mode.temperature": t,
         "sampling_mode.top_k": k, "sampling_mode.top_p": p, "sampling_mode.min_p": mp_, "sampling_mode.repetition_penalty": rp,
         "sampling_mode.presence_penalty": 0, "sampling_mode.seed": seed % (2**32), "thinking": bool(cfg.get("thinking")),
         "use_default_template": True, "mtp": "auto"}
    if system:
        n["system_prompt"] = system
    for i, im in enumerate(images):
        n["images.image%d" % (i + 1)] = im
    return {"class_type": "TextGenerateV2", "inputs": n}


def modern_graph(a, files, refs=(), init=None, control=None, describe=()):
    """Graph for FLUX.2 dev, MiniMax H3 Image, Z-Image, Ideogram 4, ERNIE-Image and Ming-Image: 'image' (without refs) or 'edit' (with refs).
    init: node output with an image that serves as the starting point (image to image with a.strength).
    control: node output with an image whose edges set the composition (Z-Image Turbo only).
    describe: images that a language model describes, the description is appended to the prompt."""
    m = IMAGE_MODELS[a.model]
    fam, F = m["family"], FAMILIES[m["family"]]
    seed = a.seed if a.seed is not None else random.randrange(1, 2**48)
    steps = a.steps or m["steps"]
    cfg = a.cfg if a.cfg is not None else m["cfg"]
    prompt = a.prompt
    negative = a.negative if a.negative is not None else m.get("negative", "")
    mult = F["multiple"]
    if refs and not m.get("edit"):
        die("%s does not accept images itself" % m["name"])
    if len(refs) > m.get("max_refs", 0):
        die("%s takes at most %d reference images" % (m["name"], m.get("max_refs", 0)))
    if fam == "glm":
        return glm_graph(a, files, refs, seed, steps, cfg)
    if m.get("edit_only") and len(refs) < m.get("min_refs", 1):
        die("%s needs %d images (the image to edit and the reference)" % (m["name"], m.get("min_refs", 1)))
    wf = {"unet": {"class_type": "UNETLoader", "inputs": {"unet_name": files["unet"], "weight_dtype": "default"}},
          "clip": {"class_type": "CLIPLoader", "inputs": {"clip_name": files["clip"], "type": F["clip_type"], "device": "default"}},
          "vae": {"class_type": "VAELoader", "inputs": {"vae_name": files["vae"]}}}
    model = ["unet", 0]
    for i, (name, strength) in enumerate(m.get("loras", [])):
        wf["lora%d" % i] = {"class_type": "LoraLoaderModelOnly", "inputs": {"model": model, "lora_name": name, "strength_model": strength}}
        model = ["lora%d" % i, 0]
    for i, name in enumerate(refs):
        wf["ref%d" % i] = {"class_type": "LoadImage", "inputs": {"image": name}, "_meta": {"title": "Reference %d" % (i + 1)}}
    src = ["ref0", 0] if refs else init or control or (describe[0] if describe else None)      # Image that determines the size when no format is given
    if a.width or a.height:
        if not (a.width and a.height):
            die("--width and --height must be used together")
        w, h = max(256, round(a.width / mult) * mult), max(256, round(a.height / mult) * mult)
    elif a.aspect or not src:
        wf["res"] = {"class_type": "ResolutionSelector", "inputs": {"aspect_ratio": ASPECTS[a.aspect or "16:9"], "megapixels": a.mp, "multiple": mult}}
        w, h = ["res", 0], ["res", 1]
    else:
        wf["fit"] = {"class_type": "ImageScaleToTotalPixels", "inputs": {"image": src, "upscale_method": "lanczos",
                                                                          "megapixels": a.mp, "resolution_steps": mult}}
        wf["fitsize"] = {"class_type": "GetImageSize", "inputs": {"image": ["fit", 0]}}
        w, h = ["fitsize", 0], ["fitsize", 1]
    ref_mp = getattr(a, "ref_mp", 1.0)
    scaled = []
    for i in range(len(refs)):
        if i == 0 and "fit" in wf:
            scaled.append(["fit", 0])
            continue
        wf["scaled%d" % i] = {"class_type": "ImageScaleToTotalPixels", "inputs": {"image": ["ref%d" % i, 0], "upscale_method": "lanczos",
                                                                                  "megapixels": ref_mp, "resolution_steps": mult}}
        scaled.append(["scaled%d" % i, 0])
    # ---- Prompt: as entered, expanded by the enhancer, or with the description of the reference images
    ptext = prompt
    if a.enhance and F.get("magic"):
        pass        # Ideogram 4.6 enhances the prompt with its own node (below in the family's branch)
    elif a.enhance:
        E = F.get("enhance")
        if not E:
            die("--enhance is not available for %s" % m["name"])
        aw, ah = approx_size(a, mult)
        read = lambda n: open(os.path.join(WF, n), encoding="utf-8").read()
        user = prompt
        tpl = E.get("user_edit") if refs and E.get("user_edit") else E.get("user")
        if tpl:
            g = math.gcd(aw, ah)
            if a.aspect and not (a.width and a.height):      # clean ratio instead of the rounded pixel counts
                try:
                    aw, ah = (int(x) for x in ASPECTS[a.aspect].split(" ")[0].split(":"))
                    g = 1
                except ValueError:
                    pass
            esc = json.dumps(prompt, ensure_ascii=False)[1:-1] if fam == "ernie" else prompt
            user = read(tpl).replace(E["slot"], esc)
            user = user.replace("{{width}}", str(aw // g)).replace("{{height}}", str(ah // g)).replace("{width}", str(aw)).replace("{height}", str(ah))
        wf["up_clip"] = {"class_type": "CLIPLoader", "inputs": {"clip_name": files["up"], "type": E["type"], "device": "default"}}
        wf["up"] = text_generate(["up_clip", 0], user, E, seed, read(E["system"]) if E.get("system") else None, scaled[:1] if E.get("user_edit") else ())
        ptext = ["up", 0]
        if E.get("strip"):
            wf["up_strip"] = {"class_type": "RegexReplace", "inputs": {"string": ptext, "regex_pattern": E["strip"], "replace": "", "case_insensitive": False,
                                                                       "multiline": False, "dotall": False, "count": 0}}
            ptext = ["up_strip", 0]
        if E.get("json"):
            wf["up_json"] = {"class_type": "JsonExtractString", "inputs": {"json_string": ["up", 0], "key": E["json"]}}
            ptext = ["up_json", 0]
    if describe:
        wf["desc_clip"] = {"class_type": "CLIPLoader", "inputs": {"clip_name": files["describe"], "type": "flux3" if files["describe"] in KLEIN_UPSAMPLER else "minimax", "device": "default"}}
        wf["desc"] = text_generate(["desc_clip", 0], "Describe the attached reference image%s." % ("s" if len(describe) > 1 else ""),
                                   {"max_length": 700, "sampling": (0.4, 40, 0.9, 0.05, 1.05)}, seed, DESCRIBE_SYSTEM, describe)
        wf["ptext"] = {"class_type": "StringConcatenate", "inputs": {"string_a": ptext, "string_b": ["desc", 0],
                                                                    "delimiter": "\n\nDetails taken from the reference image: "}}
        ptext = ["ptext", 0]
    enc = lambda text: {"class_type": "CLIPTextEncode", "inputs": {"clip": ["clip", 0], "text": text}}
    zero = lambda c: {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": c}}
    custom = None        # (guider, sigmas, sampler) for SamplerCustomAdvanced, otherwise KSampler
    sampler_name, scheduler = m.get("sampler", "euler"), m.get("scheduler", "simple")
    latent = None
    if fam == "zimage":
        wf["shift"] = {"class_type": "ModelSamplingAuraFlow", "inputs": {"model": model, "shift": 3.0}}
        model = ["shift", 0]
        wf["pos"] = enc(ptext)
        wf["neg"] = zero(["pos", 0]) if cfg <= 1 and not negative else enc(negative)
        pos, neg = ["pos", 0], ["neg", 0]
        if control:
            wf["ctl_img"] = {"class_type": "ImageScale", "inputs": {"image": control, "upscale_method": "lanczos", "width": w, "height": h, "crop": "center"}}
            wf["ctl_canny"] = {"class_type": "Canny", "inputs": {"image": ["ctl_img", 0], "low_threshold": 0.1, "high_threshold": 0.32}}
            wf["ctl_patch"] = {"class_type": "ModelPatchLoader", "inputs": {"name": files["control"]}}
            wf["ctl"] = {"class_type": "QwenImageDiffsynthControlnet", "inputs": {"model": model, "model_patch": ["ctl_patch", 0], "vae": ["vae", 0],
                                                                                  "image": ["ctl_canny", 0], "strength": a.strength}}
            model = ["ctl", 0]
    elif fam == "flux2":
        wf["pos"] = enc(ptext)
        wf["guide"] = {"class_type": "FluxGuidance", "inputs": {"conditioning": ["pos", 0], "guidance": cfg}}
        cond = ["guide", 0]
        for i, im in enumerate(scaled):
            wf["refenc%d" % i] = {"class_type": "VAEEncode", "inputs": {"pixels": im, "vae": ["vae", 0]}}
            wf["reflat%d" % i] = {"class_type": "ReferenceLatent", "inputs": {"conditioning": cond, "latent": ["refenc%d" % i, 0]}}
            cond = ["reflat%d" % i, 0]
        wf["guider"] = {"class_type": "BasicGuider", "inputs": {"model": model, "conditioning": cond}}
        wf["sigmas"] = {"class_type": "Flux2Scheduler", "inputs": {"steps": steps, "width": w, "height": h}}
        custom = True
    elif fam == "h3image":
        c = {"clip": ["clip", 0], "vae": ["vae", 0], "prompt": ptext, "width": w, "height": h}
        for i, im in enumerate(scaled):
            c["images.image_%d" % (i + 1)] = im
        wf["pos"] = {"class_type": "MiniMaxH3ImageConditioning", "inputs": c}
        wf["neg"] = zero(["pos", 0])
        pos, neg = ["pos", 0], ["neg", 0]
        latent = ["pos", 1]
        if a.count > 1:
            wf["latent"] = {"class_type": "RepeatLatentBatch", "inputs": {"samples": ["pos", 1], "amount": a.count}}
            latent = ["latent", 0]
    elif fam == "ideogram4":
        mu, std = (0.5, 1.75) if steps <= 12 else (0.0, 1.5) if steps >= 40 else (0.0, 1.75)
        wf["unet2"] = {"class_type": "UNETLoader", "inputs": {"unet_name": files["unet2"], "weight_dtype": "default"}}
        wf["pos"] = enc(ptext)
        wf["neg"] = zero(["pos", 0])
        wf["cfgo"] = {"class_type": "CFGOverride", "inputs": {"model": model, "cfg": 3.0, "start_percent": 0.7, "end_percent": 1.0}}
        wf["guider"] = {"class_type": "DualModelGuider", "inputs": {"model": ["cfgo", 0], "positive": ["pos", 0], "cfg": cfg,
                                                                    "model_negative": ["unet2", 0], "negative": ["neg", 0]}}
        wf["sigmas"] = {"class_type": "Ideogram4Scheduler", "inputs": {"steps": steps, "width": w, "height": h, "mu": mu, "std": std}}
        custom = True
    elif fam == "ideogram46":
        if a.enhance:
            wf["magic_lora"] = {"class_type": "LoraLoader", "inputs": {"model": ["unet", 0], "clip": ["clip", 0], "lora_name": files["magic"],
                                                                      "strength_model": 0.0, "strength_clip": 1.0}}
            mp = {"clip": ["magic_lora", 1], "prompt": prompt, "seed": seed, "max_length": 8192, "temperature": 0.7, "top_k": 20, "top_p": 0.8}
            if scaled:      # with images the node writes an editing instruction, the first image is the one being edited
                for i, im in enumerate(scaled):
                    mp["images.image%d" % (i + 1)] = im
            else:
                mp["width"], mp["height"] = w, h
            wf["magic"] = {"class_type": "Ideogram46MagicPrompt", "inputs": mp}
            ptext = ["magic", 0]
        wf["pos"] = enc(ptext)       # encoding uses the text encoder without the LoRA
        cond = ["pos", 0]
        if scaled:
            r = {"positive": cond, "vae": ["vae", 0], "resolution": "keep resolution"}
            for i, im in enumerate(scaled):
                r["images.image%d" % i] = im
            wf["refs"] = {"class_type": "ReferenceMultiLatent", "inputs": r}
            cond = ["refs", 0]
        wf["guider"] = {"class_type": "BasicGuider", "inputs": {"model": model, "conditioning": cond}}
        wf["sigmas"] = {"class_type": "Ideogram4Scheduler", "inputs": {"steps": steps, "width": w, "height": h, "mu": 1.25, "std": 2.25, "alpha": 0.25}}
        custom = True
    elif fam == "ernie":
        wf["pos"] = enc(ptext)
        wf["neg"] = zero(["pos", 0]) if cfg <= 1 and not negative else enc(negative)
        pos, neg = ["pos", 0], ["neg", 0]
    elif fam == "ming":
        wf["attn"] = {"class_type": "ModelAttentionBackend", "inputs": {"model": model, "attention": "comfy kitchen attention"}}
        wf["shift"] = {"class_type": "ModelSamplingFlux", "inputs": {"model": ["attn", 0], "max_shift": 1.15, "base_shift": 0.5, "width": w, "height": h}}
        if scaled:
            c = {"clip": ["clip", 0], "prompt": ptext, "vae": ["vae", 0]}
            for i, im in enumerate(scaled):
                c["images.image_%d" % (i + 1)] = im
            wf["pos"] = {"class_type": "TextEncodeMingImageEdit", "inputs": c}
            wf["select"] = {"class_type": "SamplerLCM", "inputs": {"s_noise": 1.02, "s_noise_end": 1.0, "noise_clip_std": 0.0}}
        else:
            wf["pos"] = enc(ptext)
        wf["guider"] = {"class_type": "BasicGuider", "inputs": {"model": ["shift", 0], "conditioning": ["pos", 0]}}
        wf["sigmas"] = {"class_type": "BasicScheduler", "inputs": {"model": ["shift", 0], "scheduler": "simple", "steps": steps, "denoise": 1.0}}
        custom = True
    if not latent:
        wf["latent"] = {"class_type": F["latent"] or "EmptyLatentImage", "inputs": {"width": w, "height": h, "batch_size": a.count}}
        latent = ["latent", 0]
    denoise = 1.0
    if init:        # Image to image: bring the image to the target size, encode it and redraw it only partially
        wf["init_img"] = {"class_type": "ImageScale", "inputs": {"image": init, "upscale_method": "lanczos", "width": w, "height": h, "crop": "center"}}
        wf["init_lat"] = {"class_type": "VAEEncode", "inputs": {"pixels": ["init_img", 0], "vae": ["vae", 0]}}
        latent = ["init_lat", 0]
        if a.count > 1:
            wf["latent"] = {"class_type": "RepeatLatentBatch", "inputs": {"samples": latent, "amount": a.count}}
            latent = ["latent", 0]
        denoise = min(1.0, max(0.05, a.strength))
    if custom:
        sig = ["sigmas", 0]
        if denoise < 1:
            wf["sigcut"] = {"class_type": "SplitSigmasDenoise", "inputs": {"sigmas": sig, "denoise": denoise}}
            sig = ["sigcut", 1]
        wf["noise"] = {"class_type": "RandomNoise", "inputs": {"noise_seed": seed}}
        if "select" not in wf:
            wf["select"] = {"class_type": "KSamplerSelect", "inputs": {"sampler_name": sampler_name}}
        wf["sampler"] = {"class_type": "SamplerCustomAdvanced", "inputs": {"noise": ["noise", 0], "guider": ["guider", 0], "sampler": ["select", 0],
                                                                            "sigmas": sig, "latent_image": latent}}
    else:
        wf["sampler"] = {"class_type": "KSampler", "inputs": {"seed": seed, "steps": steps, "cfg": cfg, "sampler_name": sampler_name,
                                                               "scheduler": scheduler, "denoise": denoise, "model": model,
                                                               "positive": pos, "negative": neg, "latent_image": latent}}
    wf["decode"] = {"class_type": "VAEDecode", "inputs": {"samples": ["sampler", 0], "vae": ["vae", 0]}}
    out = ["decode", 0]
    if fam == "ideogram46" and "fit" in wf and not init and not getattr(a, "no_snapback", False):
        # The result is as large as the edited image: restore unchanged areas pixel-exactly from the source (source values)
        wf["snap"] = {"class_type": "Ideogram46Snapback", "inputs": {"image": out, "reference": ["fit", 0], "change_threshold": 15.0, "blur": 8.0,
                                                                     "feather": 60.0, "shade_match": True}}
        out = ["snap", 0]
    wf["save"] = {"class_type": "SaveImage", "inputs": {"images": out, "filename_prefix": "suprfox/%s_%s_%s" % (
        a.model.replace("-", ""), "edit" if refs or init or control or describe else "t2i", time.strftime("%Y%m%d_%H%M%S"))}}
    return wf, seed, steps


def glm_graph(a, files, refs, seed, steps, cfg):
    """GLM-Image: a single node computes everything (text to image or with up to 4 images), width and height in steps of 32."""
    wf = {}
    for i, name in enumerate(refs):
        wf["ref%d" % i] = {"class_type": "LoadImage", "inputs": {"image": name}, "_meta": {"title": "Reference %d" % (i + 1)}}
    if a.width or a.height:
        if not (a.width and a.height):
            die("--width and --height must be used together")
        w, h = max(512, round(a.width / 32) * 32), max(512, round(a.height / 32) * 32)
    elif a.aspect or not refs:
        wf["res"] = {"class_type": "ResolutionSelector", "inputs": {"aspect_ratio": ASPECTS[a.aspect or "16:9"], "megapixels": a.mp, "multiple": 32}}
        w, h = ["res", 0], ["res", 1]
    else:
        wf["fit"] = {"class_type": "ImageScaleToTotalPixels", "inputs": {"image": ["ref0", 0], "upscale_method": "lanczos",
                                                                          "megapixels": a.mp, "resolution_steps": 32}}
        wf["fitsize"] = {"class_type": "GetImageSize", "inputs": {"image": ["fit", 0]}}
        w, h = ["fitsize", 0], ["fitsize", 1]
    n = {"model": files["unet"], "prompt": a.prompt, "width": w, "height": h, "steps": steps, "guidance": cfg, "seed": seed % (2 ** 63),
         "batch_size": a.count}
    for i in range(len(refs)):
        n["image_%d" % (i + 1)] = ["fit", 0] if i == 0 and "fit" in wf else ["ref%d" % i, 0]
    wf["sampler"] = {"class_type": GLM_NODE, "inputs": n}
    wf["save"] = {"class_type": "SaveImage", "inputs": {"images": ["sampler", 0], "filename_prefix": "suprfox/glm_%s_%s" % (
        "edit" if refs else "t2i", time.strftime("%Y%m%d_%H%M%S"))}}
    return wf, seed, steps


def prefixed(wf, pre):
    """Prefixes all nodes of a graph (also in the links) so that two graphs can run in one job."""
    fix = lambda v: [pre + v[0], v[1]] if isinstance(v, list) and len(v) == 2 and isinstance(v[0], str) and v[0] in wf else v
    return {pre + k: dict(n, inputs={i: fix(v) for i, v in n["inputs"].items()}) for k, n in wf.items()}


def redraws(model):
    """True for models without an image input that can still work from a picture (edit --ref-mode)."""
    return IMAGE_MODELS[model].get("family") in MODERN and not IMAGE_MODELS[model].get("edit")


def vias():
    """The editing models that are ready to build the first pass for --ref-mode via, the most accurate one first."""
    return [VIA_MODELS[0]] if DRY else [m for m in VIA_MODELS if not image_files(m, edit=True)[1]]


def ref_defaults(a):
    """--ref-mode and --via when they are not given: via comes closest to a true reference, but needs an editing model. Without one, the image is the starting point."""
    if a.ref_mode in (None, "via") and not a.via:
        ready = vias()
        a.via = ready[0] if ready else None
        if not a.ref_mode and not ready:
            a.ref_mode = "init"
            print("Reference image: used as the starting point (--ref-mode init), because no editing model for --ref-mode via is installed.", flush=True)
    a.ref_mode, a.via = a.ref_mode or "via", a.via or VIA_MODELS[0]


def ref_workaround(a, files, refs):
    """Reference images for models without their own image input, see REF_MODES."""
    m = IMAGE_MODELS[a.model]
    mode = a.ref_mode
    if a.strength is None:
        a.strength = {"via": 0.5, "init": 0.6}.get(mode, 1.0)
    if mode == "control" and not m.get("control"):
        die("--ref-mode control only works with zimage-turbo and zimage-turbo-uncensored")
    load = lambda i: {"class_type": "LoadImage", "inputs": {"image": refs[i]}, "_meta": {"title": "Reference %d" % (i + 1)}}
    extra = {}
    if mode == "via":
        import copy
        b = copy.copy(a)
        b.model, b.steps, b.cfg, b.negative, b.enhance, b.count, b.seed = a.via, None, None, None, False, 1, a.seed
        vm = IMAGE_MODELS[a.via]
        if vm.get("family") in MODERN or vm.get("family") == "krea" or not (vm.get("edit") or not vm.get("family")):
            die("--via needs an editing model: %s" % ", ".join(VIA_MODELS))
        vf, miss = image_files(a.via, edit=True)
        if miss and not a.dry_run:
            die("Models for the first pass with %s are missing in ComfyUI: %s" % (vm["name"], ", ".join(miss)))
        if a.dry_run:
            vf = {k: v or "(missing)" for k, v in vf.items()}
        s1 = family_graph(b, vf, refs)[0] if vm.get("family") else image_graph(b, vf, refs)[0]
        out = s1.pop("save")["inputs"]["images"]
        extra = prefixed(s1, "s1_")
        wf, seed, steps = modern_graph(a, files, init=["s1_" + out[0], out[1]])
    elif mode == "init":
        extra = {"ref0": load(0)}
        wf, seed, steps = modern_graph(a, files, init=["ref0", 0])
    elif mode == "control":
        extra = {"ref0": load(0)}
        wf, seed, steps = modern_graph(a, files, control=["ref0", 0])
    else:
        extra = {"ref%d" % i: load(i) for i in range(len(refs))}
        for i in range(len(refs)):
            extra["dsc%d" % i] = {"class_type": "ImageScaleToTotalPixels", "inputs": {"image": ["ref%d" % i, 0], "upscale_method": "lanczos",
                                                                                     "megapixels": 1.0, "resolution_steps": 16}}
        wf, seed, steps = modern_graph(a, files, describe=[["dsc%d" % i, 0] for i in range(len(refs))])
    wf.update(extra)
    return wf, seed, steps


def apply_inpaint(wf, a, mask, mult, rect=None, ground=0, tone=False):
    """Turns an edit graph into an inpaint graph: only the white area of the mask is generated anew.
    ground: start from the area filled with the colors around it instead of from pure noise, with this denoise. Light and colors then fit better.
    tone: afterwards take away what is left of a difference in light and color along the rim.
    Rendering happens on the image scaled down to --mp (the model sees the whole image as a reference, the latent carries a noise mask).
    The result is brought to the original size and set into the original with a soft edge, outside the mask every pixel stays the same."""
    if "snap" in wf:        # Ideogram 4.6: when inpainting, the mask composites the image, so no restoring is needed
        wf["save"]["inputs"]["images"] = wf.pop("snap")["inputs"]["image"]
    out = wf["save"]["inputs"]["images"]
    msrc = ["mimg", 0]
    if rect:
        # Only the crop around the mask is rendered (and enlarged for this), which gives real detail for small areas.
        # ref0 is still the name of the image the model works with, the whole original is now in orig.
        x, y, w, h = rect
        wf["orig"] = wf["ref0"]
        wf["ref0"] = {"class_type": "ImageCrop", "inputs": {"image": ["orig", 0], "width": w, "height": h, "x": x, "y": y}}
        wf["mfull"] = {"class_type": "ResizeImageMaskNode", "inputs": {"input": ["mimg", 0], "resize_type": "match size", "resize_type.match": ["orig", 0],
                                                                         "resize_type.crop": "disabled", "scale_method": "bilinear"}}
        wf["mcrop"] = {"class_type": "ImageCrop", "inputs": {"image": ["mfull", 0], "width": w, "height": h, "x": x, "y": y}}
        msrc = ["mcrop", 0]
        mp = min(2.0, max(a.mp, w * h / 1e6))
        if "fit" in wf:
            wf["fit"]["inputs"]["megapixels"] = mp
        else:
            wf["fit"] = {"class_type": "ImageScaleToTotalPixels", "inputs": {"image": ["ref0", 0], "upscale_method": "lanczos",
                                                                              "megapixels": mp, "resolution_steps": mult}}
    if "fit" not in wf:
        wf["fit"] = {"class_type": "ImageScaleToTotalPixels", "inputs": {"image": ["ref0", 0], "upscale_method": "lanczos",
                                                                          "megapixels": a.mp, "resolution_steps": mult}}
    match = lambda src, ref, how: {"class_type": "ResizeImageMaskNode", "inputs": {"input": src, "resize_type": "match size", "resize_type.match": ref,
                                                                                    "resize_type.crop": "disabled", "scale_method": how}}
    wf.update({
        "mimg": {"class_type": "LoadImage", "inputs": {"image": mask}, "_meta": {"title": "Mask"}},
        "mfit": match(msrc, ["fit", 0], "bilinear"),
        "mask": {"class_type": "ImageToMask", "inputs": {"image": ["mfit", 0], "channel": "red"}},
        "mgrow": {"class_type": "GrowMask", "inputs": {"mask": ["mask", 0], "expand": a.grow, "tapered_corners": True}},
        "enclat": {"class_type": "VAEEncode", "inputs": {"pixels": ["fit", 0], "vae": ["vae", 0]}},
        "nmask": {"class_type": "SetLatentNoiseMask", "inputs": {"samples": ["enclat", 0], "mask": ["mgrow", 0]}},
    })
    if ground:
        wf["ground"] = {"class_type": "SuprfoxFillArea", "inputs": {"image": ["fit", 0], "mask": ["mgrow", 0]}}
        wf["enclat"]["inputs"]["pixels"] = ["ground", 0]
    denoise = ground or a.denoise
    soft = ["mgrow", 0]
    if a.blur > 0:
        wf["mblur"] = {"class_type": "ImageBlur", "inputs": {"image": soft, "blur_radius": min(31, a.blur), "sigma": min(10.0, max(0.1, a.blur / 2.0))}}
        soft = ["mblur", 0]
    wf["msoft"] = match(soft, ["ref0", 0], "bilinear")
    if tone:
        wf["tone"] = {"class_type": "SuprfoxMatchTone", "inputs": {"image": out, "original": ["fit", 0], "mask": ["mgrow", 0]}}
        out = ["tone", 0]
    wf["resfull"] = match(out, ["ref0", 0], "lanczos")
    wf["comp"] = {"class_type": "ImageCompositeMasked", "inputs": {"destination": ["ref0", 0], "source": ["resfull", 0], "x": 0, "y": 0,
                                                                   "resize_source": False, "mask": ["msoft", 0]}}
    wf["sampler"]["inputs"]["latent_image"] = ["nmask", 0]
    if denoise < 1:
        # Refine: the area is not invented anew but reworked from the existing image with this strength
        if wf["sampler"]["class_type"] == "KSampler":
            wf["sampler"]["inputs"]["denoise"] = denoise
        elif "sigmas" in wf and "sigmas" not in wf["sigmas"]["inputs"]:      # The schedule comes from a node (FLUX.2, Ming): cut off the lower part
            wf["sigcut"] = {"class_type": "SplitSigmasDenoise", "inputs": {"sigmas": ["sigmas", 0], "denoise": denoise}}
            wf["sampler"]["inputs"]["sigmas"] = ["sigcut", 1]
        elif "sigmas" in wf:
            sig = [float(v) for v in str(wf["sigmas"]["inputs"]["sigmas"]).replace(",", " ").split()]
            wf["sigmas"]["inputs"]["sigmas"] = ", ".join("%.4f" % (v * denoise) for v in sig)     # same number of steps, only the lower part of the noise
    final = ["comp", 0]
    if rect:
        wf["final"] = {"class_type": "ImageCompositeMasked", "inputs": {"destination": ["orig", 0], "source": ["comp", 0], "x": rect[0], "y": rect[1],
                                                                        "resize_source": False}}
        final = ["final", 0]
    wf["save"]["inputs"]["images"] = final
    wf["save"]["inputs"]["filename_prefix"] = "suprfox/%s_%s_%s" % (a.model.replace("-", ""), "refine" if a.denoise < 1 else "inpaint", time.strftime("%Y%m%d_%H%M%S"))


REF_TAGS = (("qwen", "<image%d>", 1), ("klein", "<ref_image_%d>", 0), ("h3image", "<Picture %d>", 1))
REF_TAG_RE = re.compile(r"<(image|ref_image_|Picture )\d+>")


def ref_tag(model, i):
    """Placeholder an image model uses to address its i-th image (0 = the first), or None if it has no placeholders."""
    for start, fmt, base in REF_TAGS:
        if model.startswith(start):
            return fmt % (i + base)
    return None


def follow_surroundings(wf, name, strength):
    """For models that do not see the picture: the inpaint input of the Fun ControlNet shows them what surrounds the area. Ground, walls and light go on
    in it, without that the new content often looks like a patch."""
    s = wf["sampler"]["inputs"]
    wf["ctl_patch"] = {"class_type": "ModelPatchLoader", "inputs": {"name": name}}
    wf["ctl"] = {"class_type": "ZImageFunControlnet", "inputs": {"model": s["model"], "model_patch": ["ctl_patch", 0], "vae": ["vae", 0], "strength": strength,
                                                                 "inpaint_image": ["fit", 0], "mask": ["mgrow", 0]}}
    s["model"] = ["ctl", 0]


def can_inpaint(model):
    """True for models that can repaint an area of a picture. Not Krea (a picture only sets the style there), GLM-Image and the models that never look at pictures."""
    m = IMAGE_MODELS[model]
    return bool(m.get("blind") or ((m.get("edit") or not m.get("family")) and m.get("family") != "krea" and not m.get("min_refs") and not m.get("no_inpaint")))


def prune(wf, keep="save"):
    """Drops the nodes that the output does not need."""
    need, todo = set(), [keep]
    while todo:
        k = todo.pop()
        if k not in need:
            need.add(k)
            todo += [v[0] for v in wf[k]["inputs"].values() if isinstance(v, list) and len(v) == 2 and isinstance(v[0], str) and v[0] in wf]
    for k in [k for k in wf if k not in need]:
        del wf[k]


def image(a):
    inpaint = a.cmd == "inpaint"
    paths = ([a.image] + (a.ref or [])) if a.cmd in ("edit", "inpaint") else []
    for pth in paths + ([a.mask] if inpaint else []):
        if not os.path.isfile(pth):
            die("File not found: " + pth)
    if inpaint and a.ref and a.denoise >= 1 and (a.prompt or "").strip() and ref_tag(a.model, 1) and not REF_TAG_RE.search(a.prompt):
        # A reference image is attached but the prompt does not mention it: otherwise it would be an image without a purpose for the model
        a.prompt = a.prompt.rstrip().rstrip(".") + ". It looks exactly like the one in %s." % ref_tag(a.model, 1)
        if not a.dry_run:
            print("Prompt: " + a.prompt, flush=True)
    m = IMAGE_MODELS[a.model]
    family = m.get("family")
    if a.mp is None:
        a.mp = 1.0 if inpaint else m.get("mp", 1.0)
    if not (a.prompt or "").strip() and m.get("default_prompt"):
        a.prompt = m["default_prompt"]
    if not (a.prompt or "").strip():
        die("Prompt is missing.")
    blind = inpaint and bool(m.get("blind"))
    workaround = bool(paths) and family in MODERN and not m.get("edit") and not blind
    # Ideogram 4 is trained on detailed JSON descriptions: short prompts often yield only a gray image there
    # ("Image blocked by safety filter"). So enhancing runs automatically, unless the prompt is already JSON or --no-enhance is set.
    if m.get("enhance_default") and not inpaint and not getattr(a, "no_enhance", False) and not (a.prompt or "").lstrip().startswith("{"):
        a.enhance = True
    if m.get("edit_only") and a.cmd == "image":
        die("%s only works with images: edit IMAGE --ref REFERENCE --model %s" % (m["name"], a.model))
    if inpaint:
        if not can_inpaint(a.model):
            die("%s cannot repaint an area. These can: %s" % (a.model, ", ".join(k for k in IMAGE_MODELS if can_inpaint(k) and "uncensored" not in k)))
        if blind and a.ref:
            die("%s cannot look at reference images when it repaints an area. Use qwen, klein or moss for that, or leave out --ref." % m["name"])
        if not 0.05 <= a.denoise <= 1:
            die("--denoise must be between 0.05 and 1")
        if not (a.prompt or "").strip():
            if a.denoise >= 1:
                die("Without a prompt only refining works (--denoise below 1).")
            a.prompt = REFINE_PROMPT
        if a.aspect or a.width or a.height or a.count != 1 or a.enhance:
            die("inpaint keeps the size and aspect ratio of the image: --aspect, --width, --height, --count and --enhance do not work here")
        if a.context and not (blind and m.get("control") and a.denoise >= 1):
            die("--context only works with zimage-turbo and without --denoise. The other models see the picture or take over what is there.")
    files, miss = image_files(a.model, a.enhance, edit=bool(paths))
    context = CONTEXT if inpaint and a.context is None else a.context if inpaint else 0
    if inpaint and blind and m.get("control") and a.denoise >= 1 and context > 0:
        files["control"] = first_installed(ZIMAGE_CONTROL, options("ModelPatchLoader", "name"))
        if not files["control"]:
            if a.context:
                miss.append(ZIMAGE_CONTROL[0])
            elif not a.dry_run:
                print("Note: with the model pack zimage-control the new content also matches what surrounds the area.", flush=True)
    if workaround:
        ref_defaults(a)
        mode = a.ref_mode
        if mode == "control":
            have = [] if a.dry_run else options("ModelPatchLoader", "name")
            files["control"] = first_installed(ZIMAGE_CONTROL, have) or (ZIMAGE_CONTROL[0] if a.dry_run else None)
            if not files["control"]:
                miss.append(ZIMAGE_CONTROL[0])
        if mode == "describe":
            have = [] if a.dry_run else options("CLIPLoader", "clip_name")
            files["describe"] = first_installed(DESCRIBERS, have) or (DESCRIBERS[0] if a.dry_run else None)
            if not files["describe"]:
                miss.append(QWEN35[0])
    if miss and not a.dry_run:
        msg = "Models for %s are missing in ComfyUI: %s" % (m["name"], ", ".join(miss))
        pack, other = pack_of(msg), next((k for k in default_order("image") if a.cmd == "edit" and not a.ref and redraws(k) and not image_files(k)[1]), None)
        die(msg, hint="Get it on the GPU machine with: manage.py models add %s. Without it, --model %s can redraw the whole picture in its own look." % (pack, other) if pack and other else "")
    if a.dry_run:
        files = {k: v or "(missing)" for k, v in files.items()}
        refs = [os.path.basename(x) for x in paths]
    else:
        refs = [upload(x) for x in paths]
    if workaround:
        wf, seed, steps = ref_workaround(a, files, refs)
    elif blind:
        a.strength = 1.0
        wf, seed, steps = modern_graph(a, files, init=["ref0", 0])
        wf["ref0"] = {"class_type": "LoadImage", "inputs": {"image": refs[0]}, "_meta": {"title": "Image to change"}}
    elif family in MODERN:
        wf, seed, steps = modern_graph(a, files, refs)
    elif family:
        wf, seed, steps = family_graph(a, files, refs)
    else:
        wf, seed = image_graph(a, files, refs)
        steps = wf["sampler"]["inputs"]["steps"]
    if inpaint:
        # KSampler rounds: with few steps a denoise close to 1 leaves out nothing at all, so at least one step of the schedule is skipped
        have = lambda node: a.dry_run or node_exists(node)
        ground = min(GROUND, steps / (steps + 1.0) - 0.001) if blind and a.denoise >= 1 and have("SuprfoxFillArea") else 0
        apply_inpaint(wf, a, os.path.basename(a.mask) if a.dry_run else upload(a.mask), FAMILIES[family]["multiple"] if family else 16, inpaint_crop(a), ground,
                      tone=blind and have("SuprfoxMatchTone"))
        if files.get("control"):
            follow_surroundings(wf, files["control"], context)
        prune(wf)
    if getattr(a, "lora", None):
        apply_user_loras(wf, a.lora, a.dry_run)
    if a.dry_run:
        print(json.dumps(wf, indent=1, ensure_ascii=False))
        return
    extra = len(refs) - bool(inpaint)                # when inpainting, the first one is the picture itself
    what = (IMAGE_MODELS[a.model]["name"], files["unet"], seed, steps)
    print("%s (%s), seed %s, %d steps, %d reference image(s)" % (*what, extra) if extra else "%s (%s), seed %s, %d steps" % what, flush=True)
    saved, secs = execute(wf, a.out, a.timeout)
    print("Done after %ds:" % secs)
    for f in saved:
        print(os.path.abspath(f))
    if a.free:
        post_json("/free", {"unload_models": True, "free_memory": True})
        print("VRAM on the GPU machine freed again.")


# ---------- Custom LoRAs: apply, caption training images, train ----------
LORA_FOLDER = "suprfox"   # Subfolder of models/loras that SuprfoxSaveLoRA writes to
# LoRA family -> image model it is trained on. Training uses the base version, the LoRA then runs on all
# versions of the family (also turbo and uncensored). bypass: weights are quantized, the LoRA hangs on the model as a side branch.
LORA_TRAIN = {
    # secs: seconds per step at 1 megapixel on the RTX 5090 (extrapolated from measurements at 0.5 MP). sample: model for the test image in SUPRfox.
    "zimage": {"base": "zimage", "label": "Z-Image", "secs": 1.8},
    "moss": {"base": "moss", "label": "MOSS-Image", "secs": 3.0},
}
# The ComfyUI 0.49 training node feeds the training images into training unscaled (process_latent_in is missing in bucket mode). The LoRA
# then makes images harsh and grainy. The fix is in comfy_nodes/suprfox_lora.py (fix_training_latents, recognizable by the node
# SuprfoxTrainScaleFix). As long as ComfyUI has not loaded it (no restart since deploying), suprfox.py scales by itself instead,
# using the factor of the latent format. This is an approximation: the format's small shift (Z-Image 0.1159) is missing.
# Families without an entry have a format without scaling (MOSS: Flux2).
LORA_LATENT_SCALE = {"zimage": 0.3611}
# Families where training with the ComfyUI 0.49 nodes fails or yields no usable LoRA.
# Caution: all these attempts still used unscaled training images. "Only produces noise" for Krea 2, Ideogram 4 and H3 Image may have been
# caused by that, nobody has tried again with the fix yet.
# The values after "train" are the settings with which the run completes, in case someone retries it after a ComfyUI update.
LORA_BLOCKED = {
    "krea": ("Krea 2", "Training for Krea 2 runs through, but the LoRA does not learn the subject and turns the image into noise (tested with "
                       "learning rates 0.002 and 0.0004). Krea 2 is only available quantized, which the ComfyUI 0.49 training nodes cannot handle."),
    "ideogram4": ("Ideogram 4", "Training for Ideogram 4 runs through, but the LoRA does not learn the subject and destroys the image. Ideogram 4 "
                                "is only available quantized."),
    "h3image": ("MiniMax H3 Image", "Training for H3 Image runs through (slowly), but the LoRA turns the image into pure noise. H3 Image is only "
                                    "available quantized and reads the prompt through its own node, which training does not know."),
    "klein": ("FLUX.3 Klein", "FLUX.3 Klein cannot be trained with the ComfyUI 0.49 training nodes: internally the model uses an operation without "
                              "a backward pass, and ComfyUI crashes on it."),
    "qwen": ("Qwen-Image 2.1", "Qwen-Image 2.1 needs more than 32 GB of VRAM for training, even at low resolution."),
    "ernie": ("ERNIE-Image", "ERNIE-Image uses a compute kernel without a backward pass, so training fails immediately in ComfyUI 0.49."),
    "ming": ("Ming-Image", "Ming-Image is only available quantized, training fails with a data type error."),
    "flux2": ("FLUX.2 dev", "With a 33 GB model file, FLUX.2 dev is too large to train on a graphics card with 32 GB."),
}
CAPTION_KINDS = {
    "person": "The images show one specific person who will be called \"{t}\". Refer to the person only as \"{t}\". Never describe permanent "
              "features of the person (face, age, hair color, hairstyle, eye color, skin tone, body shape), these belong to the name. "
              "Describe what changes from image to image: clothing, pose, expression, framing (close-up, half body, full body), "
              "setting, lighting.",
    "object": "The images show one specific object or character that will be called \"{t}\". Refer to it only as \"{t}\". Never describe "
              "its own permanent look (shape, colors, material, markings), this belongs to the name. Describe what changes from image to "
              "image: position, angle, what it does, what is around it, setting, lighting.",
    "style": "The images share one visual style that will be called \"{t}\". Describe only the content of the image (subject, action, "
             "setting, composition). Never describe the style, medium, colors or rendering, these belong to the name. End the caption "
             "with \", {t}\".",
}
CAPTION_SYSTEM = ("You write training captions for a text-to-image LoRA. {kind} Write exactly one English sentence of 15 to 45 words in "
                  "plain descriptive language, starting with \"{t}\" where that is natural. Output only the caption, no preface, no quotes, no lists.")


def lora_family(model):
    return IMAGE_MODELS[model].get("family") or "klein"


def user_loras():
    """Names of the custom LoRAs (without folder and extension) as ComfyUI currently knows them."""
    out = []
    for n in options("LoraLoaderModelOnly", "lora_name"):
        parts = n.replace("\\", "/").split("/")
        if len(parts) == 2 and parts[0] == LORA_FOLDER and parts[1].endswith(".safetensors"):
            out.append((parts[1][:-len(".safetensors")], n))
    return out


def apply_user_loras(wf, specs, dry=False):
    """Attaches custom LoRAs directly after the main model (node 'unet'), before the LoRAs that belong to the model itself."""
    if "unet" not in wf:
        die("Custom LoRAs do not work with this model (GLM-Image runs through its own pipeline).")
    have = {} if dry else dict(user_loras())
    model = ["unet", 0]
    for i, spec in enumerate(specs):
        name, strength = spec, 1.0
        head, sep, tail = spec.rpartition(":")
        if sep:
            try:
                name, strength = head, float(tail)
            except ValueError:
                pass
        key = name.replace("\\", "/").split("/")[-1]
        key = key[:-len(".safetensors")] if key.endswith(".safetensors") else key
        if not dry and key not in have:
            die("LoRA '%s' not found. Available: %s" % (name, ", ".join(sorted(have)) or "none"))
        wf["ulora%d" % i] = {"class_type": "LoraLoaderModelOnly",
                             "inputs": {"model": model, "lora_name": have.get(key, LORA_FOLDER + "/" + key + ".safetensors"), "strength_model": strength}}
        model = ["ulora%d" % i, 0]
    for nid, node in wf.items():
        if nid.startswith("ulora"):
            continue
        for k, v in node.get("inputs", {}).items():
            if v == ["unet", 0]:
                node["inputs"][k] = model


def texts_from(outputs, node):
    """First text in the output of a preview node."""
    for items in (outputs.get(node) or {}).values():
        if isinstance(items, list):
            for it in items:
                if isinstance(it, str) and it.strip():
                    return it.strip()
    return ""


def caption(a):
    """Captions training images with a language model and prints a JSON list."""
    if a.kind not in CAPTION_KINDS:
        die("--kind must be person, object or style")
    trigger = a.trigger.strip() or {"person": "the person", "object": "the object", "style": "this style"}[a.kind]
    # The general Qwen 3.5 respects length and prohibitions. The Klein upsampler is only a fallback: it is trained on detailed
    # image descriptions and therefore also describes what should be contained in the trigger word.
    # If the uncensored version is installed, it goes first: the original dodges some images or leaves out what can be seen.
    order = {"uncensored": QWEN35_UNCENSORED + QWEN35, "standard": QWEN35 + QWEN35_UNCENSORED}[a.captioner] + KLEIN_UPSAMPLER
    clip = order[0] if a.dry_run else first_installed(order, options("CLIPLoader", "clip_name"))
    if not clip:
        die("Language model for captioning is missing: text_encoders/" + QWEN35[0])
    clip_type = "flux3" if clip in KLEIN_UPSAMPLER else "minimax"
    system = CAPTION_SYSTEM.format(kind=CAPTION_KINDS[a.kind].format(t=trigger), t=trigger)
    seed = a.seed if a.seed is not None else random.randrange(1, 2**31)
    wf = {"cap_clip": {"class_type": "CLIPLoader", "inputs": {"clip_name": clip, "type": clip_type, "device": "default"}}}
    for i, path in enumerate(a.images):
        name = os.path.basename(path) if a.dry_run else upload(path)
        wf["cimg%d" % i] = {"class_type": "LoadImage", "inputs": {"image": name}}
        wf["cfit%d" % i] = {"class_type": "ImageScaleToTotalPixels", "inputs": {"image": ["cimg%d" % i, 0], "upscale_method": "lanczos",
                                                                              "megapixels": 0.6, "resolution_steps": 16}}
        wf["cap%d" % i] = text_generate(["cap_clip", 0], "Write the training caption for the attached image.",
                                        {"max_length": 160, "sampling": (0.3, 40, 0.9, 0.05, 1.05)}, seed + i, system, [["cfit%d" % i, 0]])
        wf["cout%d" % i] = {"class_type": "PreviewAny", "inputs": {"source": ["cap%d" % i, 0]}}
    if a.dry_run:
        print(json.dumps(wf, indent=1, ensure_ascii=False))
        return
    print("Captioning %d image(s) with %s" % (len(a.images), clip), flush=True)
    outputs, secs = execute(wf, a.out, a.timeout, raw=True)
    rows = []
    for i, path in enumerate(a.images):
        text = " ".join(texts_from(outputs, "cout%d" % i).split()).strip("\"' ")
        rows.append({"file": path, "caption": text})
    print("Done after %ds:" % secs)
    print("CAPTIONS " + json.dumps(rows, ensure_ascii=False))


def lora_dataset(path):
    """Reads the training images: a folder with images and .txt files of the same name, or a JSON file [{"file", "caption"}]."""
    rows = []
    if os.path.isdir(path):
        for n in sorted(os.listdir(path)):
            if n.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
                txt = os.path.join(path, os.path.splitext(n)[0] + ".txt")
                rows.append({"file": os.path.join(path, n), "caption": open(txt, encoding="utf-8").read().strip() if os.path.isfile(txt) else ""})
    elif os.path.isfile(path):
        base = os.path.dirname(os.path.abspath(path))
        for r in json.load(open(path, encoding="utf-8")):
            f = r["file"] if os.path.isabs(r["file"]) else os.path.join(base, r["file"])
            rows.append({"file": f, "caption": str(r.get("caption") or "").strip()})
    else:
        die("Training data not found: " + path)
    if not rows:
        die("No training images in " + path)
    return rows


def lora_train(a):
    """Trains a LoRA with the ComfyUI training nodes and saves it as models/loras/suprfox/<name>.safetensors."""
    fam = a.model if a.model in LORA_TRAIN else lora_family(a.model) if a.model in IMAGE_MODELS else None
    if fam not in LORA_TRAIN:
        die("There is no LoRA training for '%s'. Possible: %s" % (a.model, ", ".join(sorted(LORA_TRAIN))))
    T = LORA_TRAIN[fam]
    base = T["base"]
    name = "".join(c if c.isalnum() or c in "_-" else "_" for c in a.name).strip("_")
    if not name:
        die("--name is missing or contains no usable characters")
    rows = lora_dataset(a.dataset)
    trigger = a.trigger.strip()
    for r in rows:
        if trigger and trigger.lower() not in r["caption"].lower():
            r["caption"] = (trigger + ", " + r["caption"]).strip(", ")
    files, miss = ({"unet": "unet.safetensors", "clip": "clip.safetensors", "vae": "vae.safetensors"}, []) if a.dry_run else image_files(base)
    if miss:
        die("%s is not fully installed, missing: %s" % (IMAGE_MODELS[base]["name"], ", ".join(miss)))
    if not a.dry_run:
        own_node("SuprfoxLoraDataset")
    F = FAMILIES[fam] if fam != "klein" else {"clip_type": "flux3", "multiple": 16}
    existing = "[None]"
    if a.resume:
        # the training node reads the previous step count from the file name, SuprfoxSaveLoRA creates a second name for that
        pat = re.compile(r"^%s/_resume/%s_\d+_steps_\.safetensors$" % (re.escape(LORA_FOLDER), re.escape(name)))
        found = [] if a.dry_run else [n for n in options("LoraLoaderModelOnly", "lora_name") if pat.match(n.replace("\\", "/"))]
        if not found and not a.dry_run:
            die("--resume: there is no LoRA named '%s' to continue training" % name)
        existing = found[0] if found else LORA_FOLDER + "/_resume/" + name + "_0_steps_.safetensors"
    seed = a.seed if a.seed is not None else random.randrange(1, 2**31)
    bypass = bool(T.get("bypass")) if a.bypass is None else a.bypass
    items = [{"file": os.path.basename(r["file"]) if a.dry_run else upload(r["file"]), "caption": r["caption"]} for r in rows]
    meta = {"name": name, "family": fam, "base": base, "unet": files["unet"], "trigger": trigger, "images": len(items), "rank": a.rank,
            "learning_rate": a.lr, "batch": a.batch, "megapixels": a.mp, "algorithm": a.algorithm, "trained": time.strftime("%Y-%m-%d %H:%M")}
    wf = {"unet": {"class_type": "UNETLoader", "inputs": {"unet_name": files["unet"], "weight_dtype": "default"}},
          "clip": {"class_type": "CLIPLoader", "inputs": {"clip_name": files["clip"], "type": F["clip_type"], "device": "default"}},
          "vae": {"class_type": "VAELoader", "inputs": {"vae_name": files["vae"]}},
          "data": {"class_type": "SuprfoxLoraDataset", "inputs": {"items": json.dumps(items, ensure_ascii=False), "megapixels": a.mp,
                                                                    "multiple": max(16, F.get("multiple", 16)), "flip": bool(a.flip)}},
          "enc": {"class_type": "MakeTrainingDataset", "inputs": {"images": ["data", 0], "vae": ["vae", 0], "clip": ["clip", 0], "texts": ["data", 1]}},
          "bucket": {"class_type": "ResolutionBucket", "inputs": {"latents": ["enc", 0], "conditioning": ["enc", 1]}},
          "train": {"class_type": "TrainLoraNode", "inputs": {
              "model": ["unet", 0], "latents": ["bucket", 0], "positive": ["bucket", 1], "batch_size": a.batch, "grad_accumulation_steps": a.accumulate,
              "steps": a.steps, "learning_rate": a.lr, "rank": a.rank, "optimizer": a.optimizer, "loss_function": a.loss, "seed": seed,
              "training_dtype": "bf16", "lora_dtype": a.lora_dtype or T.get("dtype", "fp32"), "quantized_backward": bypass, "algorithm": a.algorithm,
              "gradient_checkpointing": a.checkpoint_depth > 0, "checkpoint_depth": max(1, a.checkpoint_depth), "offloading": bool(a.offload), "existing_lora": existing,
              "bucket_mode": True, "bypass_mode": bypass}},
          "save": {"class_type": "SuprfoxSaveLoRA", "inputs": {"lora": ["train", 0], "name": name, "meta": json.dumps(meta, ensure_ascii=False),
                                                                "loss": ["train", 1], "steps": ["train", 2]}}}
    if not a.dry_run and not node_exists("SuprfoxTrainScaleFix") and LORA_LATENT_SCALE.get(fam):
        wf["scale"] = {"class_type": "LatentMultiply", "inputs": {"samples": ["bucket", 0], "multiplier": LORA_LATENT_SCALE[fam]}}
        wf["train"]["inputs"]["latents"] = ["scale", 0]
        meta["latents"] = "approximation"
        wf["save"]["inputs"]["meta"] = json.dumps(meta, ensure_ascii=False)
        print("Note: ComfyUI has not loaded the fix for the training images yet (restart pending), suprfox.py scales them itself instead.", flush=True)
    if T.get("cache_off"):
        # Qwen-Image 2.1 caches text and reference tokens between steps. In training this cache does not fit
        # the changing batch size ("split_with_sizes expects split_sizes to sum exactly to 1"), so it is off.
        wf["nocache"] = {"class_type": "QwenImage21Cache", "inputs": {"model": ["unet", 0], "device": "off", "dtype": "default"}}
        wf["train"]["inputs"]["model"] = ["nocache", 0]
    if a.dry_run:
        print(json.dumps(wf, indent=1, ensure_ascii=False))
        return
    print("LoRA '%s' for %s (%s): %d images, %d steps, rank %d, learning rate %g" % (name, T["label"], files["unet"], len(items), a.steps, a.rank, a.lr), flush=True)
    outputs, secs = execute(wf, a.out, a.timeout, raw=True)
    report = ((outputs.get("save") or {}).get("suprfox_lora") or [{}])[0]
    if not report.get("file"):
        die("Training completed, but no LoRA came back: " + json.dumps(outputs)[:1500])
    report.update(family=fam, base=base, trigger=trigger, name=name, seconds=round(secs))
    print("Done after %ds: %s (%.0f MB, final loss %s)" % (secs, report["file"], report.get("bytes", 0) / 2**20, report.get("final_loss")))
    print("LORA " + json.dumps(report, ensure_ascii=False))
    if a.free:
        post_json("/free", {"unload_models": True, "free_memory": True})


def image_args(p, edit):
    p.add_argument("prompt", nargs="?" if edit else None, default="" if edit else None,
                   help="Text to image: image description in English. edit: describe the finished image with the change built in (may only be "
                        "omitted for models with a fixed default prompt, e.g. h3image-swap); in the prompt, references are called <ref_image_0>, "
                        "<ref_image_1> etc. for klein and <image1>, <image2> etc. for qwen.")
    p.add_argument("--rewrite", action="store_true", help="Have the local language model turn your request (short, in any language) into the model's "
                                                          "English prompt format (adds about 30 seconds)")
    p.add_argument("--lora", action="append", metavar="NAME[:STRENGTH]",
                   help="also load a custom LoRA, can be repeated (name as in 'suprfox.py loras', default strength 1.0). The trigger word "
                        "belongs in the prompt. Only fits the model family it was trained on")
    p.add_argument("--model", choices=sorted(IMAGE_MODELS),
                   help="which model to use, default: the first installed one of %s. 'suprfox.py status' shows which are ready, "
                        "references/images.md what each one is good at" % ", ".join(DEFAULT_MODELS["edit" if edit else "image"][:4]))
    p.add_argument("--aspect", choices=sorted(ASPECTS), default=None if edit else "16:9",
                   help="Aspect ratio" + (" (default: size of the first reference image)" if edit else " (default 16:9)"))
    p.add_argument("--mp", type=float, default=None, help="Output megapixels together with --aspect (default 1.0, for h3image 4.0)")
    p.add_argument("--width", type=int, help="fixed width, rounded to a multiple of 16 (with --height)")
    p.add_argument("--height", type=int)
    if edit:
        p.add_argument("--ref-mp", type=float, default=1.0, help="Size each reference image is processed at (default 1.0 MP, more = more detail)")
    p.add_argument("--count", type=int, default=1, help="Number of images in one run")
    p.add_argument("--steps", type=int, help="Steps (default depends on the model)")
    p.add_argument("--cfg", type=float, help="CFG (default depends on the model)")
    p.add_argument("--seed", type=int)
    p.add_argument("--negative", help="Negative prompt (only takes effect with CFG above 1, so not with klein, krea, qwen, qwen-turbo)")
    if edit:
        p.add_argument("--style-strength", type=float, default=1.0, help="krea only: strength of the style reference (default 1.0)")
        p.add_argument("--ref-mode", choices=REF_MODES, help="only for models without their own image input (zimage, zimage-turbo, ideogram4, "
                                                             "ernie and their variants): via = an editing model first builds the image from the "
                                                             "references, then the target model redraws it in its look (default if one is installed); init = the image "
                                                             "is the starting point (image to image); describe = a language model describes the "
                                                             "images, the text is appended to the prompt; control = the edges of the image set the "
                                                             "composition (zimage-turbo only)")
        p.add_argument("--strength", type=float, default=None, help="for --ref-mode: with via and init, how much the target model redraws (0.05 to "
                                                                    "1, default 0.5 for via, 0.6 for init), with control the strength of the edge "
                                                                    "guidance (default 1.0, below that the pose is only followed loosely)")
        p.add_argument("--via", choices=VIA_MODELS, help="for --ref-mode via: editing model of the first pass (default: the first installed one)")
    p.add_argument("--enhance", action="store_true", help="Have a language model enhance the prompt (klein, h3image, ideogram4, ideogram46, ernie, "
                                                          "ming; on automatically for ideogram4 and ideogram46)")
    p.add_argument("--no-enhance", action="store_true", help="ideogram4 and ideogram46 only: do not enhance the prompt (for your own JSON descriptions)")
    p.add_argument("--no-snapback", action="store_true", help="ideogram46 editing only: do not restore unchanged areas from the source (useful "
                                                              "when the whole image is slightly restyled, e.g. a different style)")
    p.add_argument("--out", default="suprfox-output", help="Destination folder on your computer")
    p.add_argument("--timeout", type=int, default=1800)
    p.add_argument("--free", action="store_true", help="unload the models from VRAM afterwards")
    p.add_argument("--dry-run", action="store_true", help="only print the graph, send nothing to ComfyUI")


# ---------------------------------------------------------------- Upscaling (SeedVR2, Z-Image-Turbo)

UPSCALERS = {
    # faithful to the original: one step, invents nothing (template utility_seedvr2_7b_int8_upscale_image)
    "seedvr2": {"name": "SeedVR2 7B", "files": [("UNETLoader", "unet_name", "seedvr2_7b_int8_convrot.safetensors"),
                                                 ("VAELoader", "vae_name", "seedvr2_ema_vae_fp16.safetensors")]},
    # creative: Real-ESRGAN enlarges, Z-Image-Turbo redraws the image with little noise (template utility_z_image_turbo_2k_upscaler)
    "zimage": {"name": "Z-Image-Turbo 2K", "files": [("UNETLoader", "unet_name", "z_image_turbo_bf16.safetensors"),
                                                      ("CLIPLoader", "clip_name", "qwen_3_4b.safetensors"),
                                                      ("VAELoader", "vae_name", "ae.safetensors"),
                                                      ("UpscaleModelLoader", "model_name", "RealESRGAN_x4plus.safetensors")]},
}
ZIMAGE_PROMPT = "masterpiece, 8k"


def upscale_missing(model):
    return [name for node, field, name in UPSCALERS[model]["files"] if not first_installed(variants(name), options(node, field))]


def upscale_graph(a, img):
    """Builds the graph for 'upscale'. Target size: --scale (factor of the original) or --mp (output megapixels)."""
    f = {field: name for _, field, name in UPSCALERS[a.model]["files"]}
    seed = a.seed if a.seed is not None else random.randrange(1, 2**48)
    wf = {"load": {"class_type": "LoadImage", "inputs": {"image": img}}}
    if a.model == "seedvr2":
        scale = a.scale if a.scale is not None else (None if a.mp else 2.0)
        if scale is not None:
            wf["resize"] = {"class_type": "ResizeImageMaskNode", "inputs": {"input": ["load", 0], "resize_type": "scale by multiplier",
                                                                            "resize_type.multiplier": scale, "scale_method": "lanczos"}}
        else:
            wf["resize"] = {"class_type": "ImageScaleToTotalPixels", "inputs": {"image": ["load", 0], "upscale_method": "lanczos",
                                                                                "megapixels": a.mp, "resolution_steps": 1}}
        wf.update({
            "unet": {"class_type": "UNETLoader", "inputs": {"unet_name": f["unet_name"], "weight_dtype": "default"}},
            "vae": {"class_type": "VAELoader", "inputs": {"vae_name": f["vae_name"]}},
            "pre": {"class_type": "SeedVR2Preprocess", "inputs": {"resized_images": ["resize", 0]}},
            "enc": {"class_type": "VAEEncode", "inputs": {"pixels": ["pre", 0], "vae": ["vae", 0]}},
            "cond": {"class_type": "SeedVR2Conditioning", "inputs": {"model": ["unet", 0], "vae_conditioning": ["enc", 0]}},
            "sampler": {"class_type": "KSampler", "inputs": {"model": ["unet", 0], "positive": ["cond", 0], "negative": ["cond", 1], "latent_image": ["enc", 0],
                                                             "seed": seed, "steps": 1, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0}},
            "dec": {"class_type": "VAEDecode", "inputs": {"samples": ["sampler", 0], "vae": ["vae", 0]}},
            "post": {"class_type": "SeedVR2PostProcessing", "inputs": {"images": ["dec", 0], "original_resized_images": ["resize", 0],
                                                                       "color_correction_method": a.color}},
        })
        last = "post"
    else:
        # Real-ESRGAN always enlarges 4x, then the result is scaled down to the target size.
        if a.scale is not None:
            src, by = ["load", 0], a.scale / 4.0
        else:
            wf["norm"] = {"class_type": "ImageScaleToTotalPixels", "inputs": {"image": ["load", 0], "upscale_method": "lanczos",
                                                                              "megapixels": (a.mp or 4.0) / 4.0, "resolution_steps": 1}}
            src, by = ["norm", 0], 0.5
        wf.update({
            "esrgan": {"class_type": "UpscaleModelLoader", "inputs": {"model_name": f["model_name"]}},
            "up": {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["esrgan", 0], "image": src}},
            "down": {"class_type": "ImageScaleBy", "inputs": {"image": ["up", 0], "upscale_method": "lanczos", "scale_by": by}},
            "unet": {"class_type": "UNETLoader", "inputs": {"unet_name": f["unet_name"], "weight_dtype": "default"}},
            "shift": {"class_type": "ModelSamplingAuraFlow", "inputs": {"model": ["unet", 0], "shift": 3.0}},
            "clip": {"class_type": "CLIPLoader", "inputs": {"clip_name": f["clip_name"], "type": "lumina2", "device": "default"}},
            "vae": {"class_type": "VAELoader", "inputs": {"vae_name": f["vae_name"]}},
            "pos": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["clip", 0], "text": a.prompt or ZIMAGE_PROMPT}},
            "neg": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["clip", 0], "text": ""}},
            "enc": {"class_type": "VAEEncode", "inputs": {"pixels": ["down", 0], "vae": ["vae", 0]}},
            "sampler": {"class_type": "KSampler", "inputs": {"model": ["shift", 0], "positive": ["pos", 0], "negative": ["neg", 0], "latent_image": ["enc", 0],
                                                             "seed": seed, "steps": a.steps or 5, "cfg": 1.0, "sampler_name": "dpmpp_2m_sde", "scheduler": "beta",
                                                             "denoise": a.denoise}},
            "dec": {"class_type": "VAEDecode", "inputs": {"samples": ["sampler", 0], "vae": ["vae", 0]}},
        })
        last = "dec"
        if a.color != "none":
            # Z-Image-Turbo darkens mainly dark images. SeedVR2's color matching works on any image,
            # the reference is the original brought to the output size (Real-ESRGAN already darkens on its own, so it is no good as a reference).
            wf["orig"] = {"class_type": "ResizeImageMaskNode", "inputs": {"input": ["load", 0], "resize_type": "match size", "resize_type.match": ["dec", 0],
                                                                          "resize_type.crop": "disabled", "scale_method": "lanczos"}}
            wf["post"] = {"class_type": "SeedVR2PostProcessing", "inputs": {"images": ["dec", 0], "original_resized_images": ["orig", 0],
                                                                            "color_correction_method": a.color}}
            last = "post"
    wf["save"] = {"class_type": "SaveImage", "inputs": {"images": [last, 0], "filename_prefix": "suprfox/%s_upscale_%s" % (a.model, time.strftime("%Y%m%d_%H%M%S"))}}
    return wf, seed


def upscale(a):
    if not os.path.isfile(a.image):
        die("File not found: " + a.image)
    if a.scale is not None and a.mp:
        die("--scale and --mp are mutually exclusive")
    if a.model == "zimage" and not 0 < a.denoise <= 1:
        die("--denoise must be between 0 and 1 (recommended 0.15 to 0.35)")
    if a.model == "seedvr2" and (a.prompt or a.steps):
        print("Note: --prompt, --denoise and --steps only take effect with --model zimage.")
    miss = [] if a.dry_run else upscale_missing(a.model)
    if miss:
        die("Models for %s are missing in ComfyUI: %s" % (UPSCALERS[a.model]["name"], ", ".join(miss)))
    wf, seed = upscale_graph(a, upload(a.image))
    if a.dry_run:
        print(json.dumps(wf, indent=1, ensure_ascii=False))
        return
    size = "factor %s" % a.scale if a.scale is not None else "%s MP" % a.mp if a.mp else "factor 2.0" if a.model == "seedvr2" else "4.0 MP"
    print("%s, seed %s, %s" % (UPSCALERS[a.model]["name"], seed, size), flush=True)
    saved, secs = execute(wf, a.out, a.timeout)
    print("Done after %ds:" % secs)
    for f in saved:
        print(os.path.abspath(f))
    if a.free:
        post_json("/free", {"unload_models": True, "free_memory": True})
        print("VRAM on the GPU machine freed again.")


# ---------------------------------------------------------------- Selection (mask) via SAM 3.1 or BiRefNet v2

SELECTORS = {
    "sam": ("CheckpointLoaderSimple", "ckpt_name", "sam3.1_multiplex_fp16.safetensors"),              # Object by click or text
    "bg": ("LoadBackgroundRemovalModel", "bg_removal_name", "birefnet_v2_dis5k_bf16.safetensors"),   # Subject and background
}


def select_missing(kind):
    node, field, name = SELECTORS[kind]
    return [] if name in options(node, field) else [name]


def parse_points(text):
    pts = []
    for part in (text or "").replace(";", " ").split():
        try:
            x, y = part.split(",")
            pts.append({"x": int(round(float(x))), "y": int(round(float(y)))})
        except ValueError:
            die("Give points as x,y, several separated by spaces, e.g. --points '640,400 700,420'")
    return pts


def select(a):
    """Creates a mask (PNG, white = selected) at the original size: subject, background or an object by click point or text."""
    if not os.path.isfile(a.image):
        die("File not found: " + a.image)
    pos, neg = parse_points(a.points), parse_points(a.exclude)
    what = "object" if (pos or a.text) and a.what == "subject" else a.what
    if what == "object" and not (pos or a.text):
        die("--what object needs --points or --text")
    kind = "sam" if what == "object" else "bg"
    if not a.dry_run and select_missing(kind):
        die("Missing in ComfyUI for the selection: " + SELECTORS[kind][2])
    wf = {"load": {"class_type": "LoadImage", "inputs": {"image": upload(a.image)}}}
    if kind == "bg":
        wf["model"] = {"class_type": "LoadBackgroundRemovalModel", "inputs": {"bg_removal_name": SELECTORS["bg"][2]}}
        wf["sel"] = {"class_type": "RemoveBackground", "inputs": {"bg_removal_model": ["model", 0], "image": ["load", 0], "resolution": a.resolution}}
        mask = ["sel", 0]
        if what == "background":
            wf["inv"] = {"class_type": "InvertMask", "inputs": {"mask": mask}}
            mask = ["inv", 0]
    else:
        wf["model"] = {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": SELECTORS["sam"][2]}}
        ins = {"model": ["model", 0], "image": ["load", 0], "threshold": a.threshold, "refine_iterations": 2, "individual_masks": False}
        if a.text:
            wf["text"] = {"class_type": "CLIPTextEncode", "inputs": {"clip": ["model", 1], "text": a.text}}
            ins["conditioning"] = ["text", 0]
        if pos:
            ins["positive_coords"] = json.dumps(pos)
        if neg:
            ins["negative_coords"] = json.dumps(neg)
        wf["sel"] = {"class_type": "SAM3_Detect", "inputs": ins}
        mask = ["sel", 0]
    wf["img"] = {"class_type": "MaskToImage", "inputs": {"mask": mask}}
    wf["save"] = {"class_type": "SaveImage", "inputs": {"images": ["img", 0], "filename_prefix": "suprfox/select_%s_%s" % (what, time.strftime("%Y%m%d_%H%M%S"))}}
    if a.dry_run:
        print(json.dumps(wf, indent=1, ensure_ascii=False))
        return
    saved, secs = execute(wf, a.out, a.timeout)
    print("Done after %ds:" % secs)
    for f in saved:
        print(os.path.abspath(f))


# ---------------------------------------------------------------- Layout to Render

TEXT = {"capture_output": True, "encoding": "utf-8", "errors": "replace"}       # ffmpeg writes UTF-8, also on Windows, where Python would expect something else


def sh(cmd):
    r = subprocess.run(cmd, **TEXT)
    if r.returncode != 0:
        die("%s failed: %s" % (cmd[0], r.stderr.strip()[-1500:]))
    return r.stdout


def probe(path):
    """Width and height of a video the way it is shown, frames per second, number of frames. Phones store upright videos lying on their side and note how to
    turn them. ffmpeg follows the note, so width and height swap."""
    j = json.loads(sh(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_streams", "-of", "json", path]))["streams"][0]
    n, d = (j["r_frame_rate"].split("/") + ["1"])[:2]
    w, h = int(j["width"]), int(j["height"])
    turn = (j.get("tags") or {}).get("rotate") or next((s["rotation"] for s in j.get("side_data_list") or [] if "rotation" in s), 0)
    if round(abs(float(turn))) in (90, 270):
        w, h = h, w
    return w, h, float(n) / float(d), int(j["nb_read_packets"])


def snap(v, m):
    return max(m, int(round(v / m)) * m)


def chunk_plan(total, chunk, overlap):
    """Splits total frames (8k+1) into segments of length 8k+1 that overlap by overlap (8k+1) frames."""
    if chunk >= total:
        return [(0, total)]
    count = math.ceil((total - overlap) / (chunk - overlap))
    step = math.ceil((total - overlap) / count / 8) * 8
    plan, start = [], 0
    while start + overlap < total:
        plan.append((start, min(step + overlap, total - start)))
        start += step
    return plan


def layout_graph(a, video, refs, width, height, frames, prefix):
    """LTX-2.5 follows a guide video in two passes: first at half of width x height, then doubled and refined. refs: list of (frame, file name on the GPU
    machine), pictures that give the look, with frame -1 for the whole clip. vedit_ltx_graph finds the nodes it changes by their titles."""
    wf, fps = {}, float(a.fps)

    def node(key, kind, title="", **inputs):
        wf[key] = {"class_type": kind, "inputs": inputs, "_meta": {"title": title or kind}}
    node("unet", "UNETLoader", unet_name=MODELS["UNETLoader"], weight_dtype="default")
    node("text", "CLIPLoader", clip_name=MODELS["CLIPLoader"], type="ltxv", device="default")
    node("vae", "VAELoader", "Load VAE - Video", vae_name=MODELS["VAELoader"])
    node("doubler", "LatentUpscaleModelLoader", model_name=MODELS["LatentUpscaleModelLoader"])
    node("lora", "LTXICLoRALoaderModelOnly", "IC-LoRA", model=["unet", 0], lora_name=LAYOUT_LORA, strength_model=a.lora_strength)
    node("video", "LoadVideo", "Layout Video", file=video)
    node("frames", "GetVideoComponents", video=["video", 0])
    node("guide", "ResizeImageMaskNode", "Resize Layout", input=["frames", 0], scale_method="lanczos", **{
        "resize_type": "scale dimensions", "resize_type.width": width // 2, "resize_type.height": height // 2, "resize_type.crop": "center"})
    node("positive", "CLIPTextEncode", "Prompt", clip=["text", 0], text=a.prompt)
    node("negative", "CLIPTextEncode", "Negative Prompt", clip=["text", 0], text=a.negative or "")
    node("rate", "LTXVConditioning", positive=["positive", 0], negative=["negative", 0], frame_rate=fps)
    for i, (_, name) in enumerate(refs):
        node("ref%d" % (i + 1), "LoadImage", "Reference %d" % (i + 1), image=name)
    node("latent1", "EmptyLTXVLatentVideo", width=width // 2, height=height // 2, length=frames, batch_size=1)
    node("latent2", "LTXVLatentUpsampler", samples=["crop1", 2], upscale_model=["doubler", 0], vae=["vae", 0])
    for n, sigmas in ((1, "1.0, 0.99375, 0.9875, 0.98125, 0.975, 0.909375, 0.725, 0.421875, 0.0"), (2, "0.909375, 0.725, 0.421875, 0.0")):
        # every guide passes conditioning and latent on to the next: first the video, then the pictures
        pos, neg, latent = ["rate", 0], ["rate", 1], ["latent%d" % n, 0]
        guides = [("guide%d" % n, "Layout Guide", "guide", 0, a.layout_strength, "disabled")]
        guides += [("look%d_%d" % (n, i + 1), "Reference %d" % (i + 1), "ref%d" % (i + 1), frame, a.ref_strength, "center") for i, (frame, _) in enumerate(refs)]
        for key, title, image, frame, strength, crop in guides:
            node(key, "LTXAddVideoICLoRAGuide", "Stage%d %s" % (n, title), positive=pos, negative=neg, latent=latent, vae=["vae", 0], image=[image, 0], frame_idx=frame, strength=strength,
                 crop=crop, latent_downscale_factor=["lora", 1] if n == 1 else 1, use_tiled_encode=False, tile_size=256, tile_overlap=64, use_streaming=False, tile_frames=97)
            pos, neg, latent = [key, 0], [key, 1], [key, 2]
        node("noise%d" % n, "RandomNoise", noise_seed=a.seed)
        node("guider%d" % n, "CFGGuider", "Stage%d Guider" % n, model=["lora", 0], positive=pos, negative=neg, cfg=1)
        node("sampler%d" % n, "KSamplerSelect", sampler_name="euler_ancestral")
        node("sigmas%d" % n, "ManualSigmas", sigmas=sigmas)
        node("sample%d" % n, "SamplerCustomAdvanced", "Stage%d Sampler" % n, noise=["noise%d" % n, 0], guider=["guider%d" % n, 0], sampler=["sampler%d" % n, 0],
             sigmas=["sigmas%d" % n, 0], latent_image=latent)
        node("crop%d" % n, "LTXVCropGuides", "Stage%d Crop" % n, positive=pos, negative=neg, latent=["sample%d" % n, 0])
    node("decode", "VAEDecodeTiled", samples=["crop2", 2], vae=["vae", 0], **decode_tiles())
    node("film", "CreateVideo", images=["decode", 0], fps=fps, bit_depth=8, color_space="sRGB", chroma_subsampling="auto", codec="none")
    node("save", "SaveVideo", video=["film", 0], filename_prefix=prefix, format="auto", codec="auto", **{"format.codec": "auto"})
    return wf


def layout(a):
    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            die("%s is missing on this computer (%s)" % (tool, gtconfig.ffmpeg_hint()))
    if not os.path.isfile(a.video):
        die("Layout video not found: " + a.video)
    miss = [m for m in missing_models("ltx") if "audio" not in m]
    info = http("/object_info/LTXICLoRALoaderModelOnly")
    if "LTXICLoRALoaderModelOnly" not in info:
        die("The ComfyUI-LTXVideo nodes are missing on the GPU machine (manage.py nodes add ComfyUI-LTXVideo, then manage.py restart comfyui)")
    if LAYOUT_LORA not in options("LTXICLoRALoaderModelOnly", "lora_name"):
        miss.append("loras/" + LAYOUT_LORA)
    if miss:
        die("Models are missing in ComfyUI: " + ", ".join(miss))

    sw, sh_, sfps, sframes = probe(a.video)
    # Resolution: width and height must be divisible by 64 (stage 1 renders at half of it).
    if a.width and a.height:
        width, height = snap(a.width, 64), snap(a.height, 64)
    else:
        scale = math.sqrt(a.mp * 1e6 / (sw * sh_))
        if a.width:
            scale = a.width / sw
        elif a.height:
            scale = a.height / sh_
        width, height = snap(sw * scale, 64), snap(sh_ * scale, 64)
    if (a.width and a.width != width) or (a.height and a.height != height):
        print("Note: resolution adjusted to %dx%d (divisible by 64)." % (width, height))
    if abs(width / height - sw / sh_) > 0.02 * sw / sh_:
        print("Note: layout %dx%d has a different aspect ratio than %dx%d, it will be center-cropped." % (sw, sh_, width, height))

    tmp = tempfile.mkdtemp(prefix="suprfox_layout_")
    stamp = time.strftime("%Y%m%d_%H%M%S")
    # Bring the layout to the target frame rate and half the output size (stage 1 renders that way, and the GPU machine saves RAM).
    vf = "fps=%s,scale=%d:%d:force_original_aspect_ratio=increase:flags=lanczos,crop=%d:%d,setsar=1" % (
        a.fps, width // 2, height // 2, width // 2, height // 2)
    full = os.path.join(tmp, "layout_full.mp4")
    cut = (["-ss", str(a.start)] if a.start else []) + ["-i", a.video] + (["-t", str(a.seconds)] if a.seconds else [])
    sh(["ffmpeg", "-v", "error", "-y"] + cut + ["-an", "-vf", vf, "-c:v", "libx264", "-bf", "0", "-crf", "10",
        "-preset", "fast", "-pix_fmt", "yuv420p", full])
    have = probe(full)[3]
    want = min(have, a.frames) if a.frames else have
    frames = (want - 1) // 8 * 8 + 1
    if frames < 9:
        die("The layout video is too short (%d frames at %s fps, at least 9)." % (have, a.fps))
    if frames != want:
        print("Note: %d frames trimmed to %d (the model needs 8k+1)." % (want, frames))
    print("Layout: %dx%d, %.2f fps, %d frames  ->  output %dx%d, %s fps, %d frames (%.2f s)" % (
        sw, sh_, sfps, sframes, width, height, a.fps, frames, frames / a.fps), flush=True)

    # Reference images: as in the Lightricks guide, --first sits at position -1 (a pure look anchor).
    refs = []
    if a.first:
        refs.append((-1, a.first))
    for k in a.keyframe or []:
        pos, _, path = k.partition(":")
        if not path:
            die("--keyframe expects FRAME:IMAGE or SECONDSs:IMAGE, got: " + k)
        try:
            idx = int(round(float(pos[:-1]) * a.fps)) if pos.endswith("s") else int(pos)
        except ValueError:
            die("--keyframe: '%s' is not a frame number" % pos)
        if not 0 <= idx < frames:
            die("--keyframe %s is outside the video (0 to %d)" % (pos, frames - 1))
        refs.append((idx, path))
    if a.last:
        refs.append((frames - 1, a.last))
    if not refs:
        die("At least one reference image is required (--first, --keyframe or --last). Without an image the result stays gray.")
    names = {}
    for _, path in refs:
        if path not in names:
            names[path] = upload(path)

    if a.chunk_frames:
        chunk = (a.chunk_frames - 1) // 8 * 8 + 1
    else:
        chunk = max(65, (int(LAYOUT_BUDGET / (width * height)) - 1) // 8 * 8 + 1)
    overlap = max(9, (a.overlap - 1) // 8 * 8 + 1)
    if chunk <= overlap + 8:
        die("--chunk-frames must be clearly larger than --overlap")
    plan = chunk_plan(frames, chunk, overlap)
    if len(plan) > 1:
        print("%d segments of at most %d frames each with %d frames of overlap." % (len(plan), chunk, overlap), flush=True)

    parts, total_secs, prev = [], 0, None
    for i, (start, length) in enumerate(plan):
        if len(plan) == 1:
            clip = full if frames == have else os.path.join(tmp, "layout.mp4")
            if clip != full:
                sh(["ffmpeg", "-v", "error", "-y", "-i", full, "-frames:v", str(frames), "-c:v", "libx264", "-bf", "0",
                    "-crf", "10", "-preset", "fast", "-pix_fmt", "yuv420p", clip])
        else:
            clip = os.path.join(tmp, "layout_%02d.mp4" % i)
            sh(["ffmpeg", "-v", "error", "-y", "-i", full, "-vf",
                "trim=start_frame=%d:end_frame=%d,setpts=PTS-STARTPTS" % (start, start + length),
                "-c:v", "libx264", "-bf", "0", "-crf", "10", "-preset", "fast", "-pix_fmt", "yuv420p", clip])
        part_refs = []
        for idx, path in refs:
            if idx == -1:
                part_refs.append((-1, names[path]))
            elif start <= idx < start + length and not (i > 0 and idx - start < overlap):
                part_refs.append((idx - start, names[path]))
        if i > 0:
            # Seam: the frame of the previous segment at the point where this one starts becomes frame 0.
            seam = os.path.join(tmp, "seam_%02d.png" % i)
            if not DRY:
                sh(["ffmpeg", "-v", "error", "-y", "-i", prev, "-vf", "select=eq(n\\,%d)" % (start - plan[i - 1][0]),
                    "-frames:v", "1", "-update", "1", seam])
            part_refs.append((0, os.path.basename(seam) if DRY else upload(seam)))
        wf = layout_graph(a, upload(clip), part_refs, width, height, length, "suprfox/ltx25_layout_%s%s" % (
            stamp, "" if len(plan) == 1 else "_part%02d" % (i + 1)))
        label = "" if len(plan) == 1 else "Section %d of %d (frames %d to %d): " % (i + 1, len(plan), start, start + length - 1)
        if DRY:
            print(json.dumps(wf, indent=1, ensure_ascii=False))
            continue
        print("%sseed %s, %d reference images" % (label, a.seed, len(part_refs)), flush=True)
        saved, secs = execute(wf, a.out if len(plan) == 1 else os.path.join(a.out, "ltx25_layout_%s_parts" % stamp), a.timeout)
        total_secs += secs
        prev = saved[0]
        parts.append(prev)
        print("  done after %ds: %s" % (secs, os.path.abspath(prev)), flush=True)
    if DRY:
        return

    result = parts[0]
    if len(parts) > 1:
        # Crossfade the segments softly over the overlapping frames.
        result = os.path.join(a.out, "ltx25_layout_%s.mp4" % stamp)
        cmd, graph, cur, done = ["ffmpeg", "-v", "error", "-y"], [], "[0:v]", plan[0][1]
        for part in parts:
            cmd += ["-i", part]
        for i in range(1, len(parts)):
            out = "[x%d]" % i
            graph.append("%s[%d:v]xfade=transition=fade:duration=%.6f:offset=%.6f%s" % (
                cur, i, overlap / a.fps, (done - overlap) / a.fps, out))
            cur, done = out, done + plan[i][1] - overlap
        sh(cmd + ["-filter_complex", ";".join(graph), "-map", cur, "-r", str(a.fps), "-c:v", "libx264", "-crf", "14",
                  "-preset", "slow", "-pix_fmt", "yuv420p", "-movflags", "+faststart", result])
    print("Done after %ds of render time:" % total_secs)
    print(os.path.abspath(result))
    if a.free:
        post_json("/free", {"unload_models": True, "free_memory": True})
        print("VRAM on the GPU machine freed again.")


# ---------------------------------------------------------------- Music (YuE2)

YUE2 = ["yue2_3b_bf16.safetensors", "yue2_3b_int8_convrot.safetensors"]     # models/checkpoints, from Comfy-Org/YuE2 (CC BY-NC 4.0)
SHEETSAGE = ["sheetsage2_bf16.safetensors"]                                  # models/audio_encoders, reads the melody from a song
YUE2_FTW = ["yue2_rs_ftw_4.6b_v2_bf16.safetensors"]                           # models/checkpoints, from goldhub/YuE2-RS-FTW-4.6B_v2 (CC BY-NC-SA 4.0)
# abc = randomness, top_p, top_k when writing the score. The values of the 4.6B version are its makers' recommendation (INFERENCE.md, section 5),
# guidance 1.6 is their value for a single guidance (ComfyUI does not support separate guidance for music and text)
ACE_FLASH = ["ace_music_v1_flash_int8_convrot.safetensors"]                   # models/checkpoints, from Comfy-Org/ACE-Music-V1-Flash (own community license)
# MiniMax Music 3 from Comfy-Org/MiniMax-Music-3 (MiniMax-Music3 Community License): audio model, language model and audio decoder separately
MINIMAX_MUSIC = {"unet": ["minimax_music3_dit_fp16.safetensors", "minimax_music3_dit_fp32.safetensors", "minimax_music3_dit_int8_convrot.safetensors"],
                 "clip": ["minimax_music3_text_encoder_pruned_bf16.safetensors", "minimax_music3_text_encoder_bf16.safetensors", "minimax_music3_text_encoder_pruned_int8_convrot.safetensors"],
                 "vae": ["minimax_music3_dav.safetensors"]}
# What a model family can do. plan: writes a score (ABC) first, which also yields the MIDI. melody: plan the melody only. cover: melody from a song.
# abc: feed in your own score. exclude: exclude styles. influence: Style Influence slider (guidance). variety: repetition penalty.
# pin: how tempo, key and time signature are set: "notes" in the score header (own node), "plan" in ACE's plan, "text" only in the style text
MUSIC_CAPS = {
    "yue2": {"plan": True, "melody": True, "cover": True, "abc": True, "exclude": True, "influence": True, "variety": True, "pin": "notes"},
    "ace": {"plan": True, "melody": False, "cover": True, "abc": True, "exclude": False, "influence": False, "variety": True, "pin": "plan"},
    "minimax": {"plan": False, "melody": False, "cover": False, "abc": False, "exclude": False, "influence": True, "variety": False, "pin": "text"},
}
MUSIC_MODELS = {
    "yue2": {"name": "YuE2 3B", "files": YUE2, "max_seconds": 360, "steps": 32, "sampler": "dpm_2", "temperature": 1.0, "rep": 1.2, "abc": (0.7, 0.9, 30), "guidance": None},
    "yue2-ftw": {"name": "YuE2 FTW 4.6B", "files": YUE2_FTW, "max_seconds": 360, "steps": 64, "sampler": "heun", "temperature": 0.92, "rep": 1.3, "abc": (0.98, 0.95, 50), "guidance": 1.6},
    # Values of the official ComfyUI templates: ACE Music Flash 15 steps "ab3", MiniMax Music 3 30 steps "euler" with guidance 1.7 and top_k 50
    "ace-flash": {"name": "ACE Music V1 Flash", "family": "ace", "files": ACE_FLASH, "max_seconds": 600, "steps": 15, "sampler": "ab3", "temperature": 1.0, "rep": 1.2, "abc": (0.7, 0.9, 30), "guidance": None},
    "minimax-music3": {"name": "MiniMax Music 3", "family": "minimax", "files": MINIMAX_MUSIC["unet"], "max_seconds": 300, "steps": 30, "sampler": "euler", "temperature": None, "rep": None, "abc": None,
                       "guidance": 1.7, "top_k": 50},
}


def music_family(model):
    return MUSIC_MODELS[model].get("family", "yue2")


def music_caps(model):
    return MUSIC_CAPS[music_family(model)]


def music_files(model):
    """The installed files of a music model and what is missing: ({"ckpt": ...} or {"unet", "clip", "vae"}, [missing])."""
    if music_family(model) == "minimax":
        have = {"unet": first_installed(MINIMAX_MUSIC["unet"], options("UNETLoader", "unet_name")), "clip": first_installed(MINIMAX_MUSIC["clip"], options("CLIPLoader", "clip_name")),
                "vae": first_installed(MINIMAX_MUSIC["vae"], options("VAELoader", "vae_name"))}
        return have, [MINIMAX_MUSIC[k][0] for k, v in have.items() if not v]
    files = MUSIC_MODELS[model]["files"]
    ckpt = first_installed(files, options("CheckpointLoaderSimple", "ckpt_name"))
    return {"ckpt": ckpt}, [] if ckpt else [files[0]]


def music_missing(cover=False, model="yue2"):
    miss = music_files(model)[1]
    if cover and not music_caps(model)["cover"]:
        return miss + ["(%s cannot take over a melody from a song)" % MUSIC_MODELS[model]["name"]]
    if cover and not first_installed(SHEETSAGE, options("AudioEncoderLoader", "audio_encoder_name")):
        miss.append(SHEETSAGE[0])
    return miss


# ---------------------------------------------------------------- Score (ABC) as MIDI

CHORD_KINDS = [("maj7", (0, 4, 7, 11)), ("maj9", (0, 4, 7, 11, 14)), ("m7b5", (0, 3, 6, 10)), ("dim7", (0, 3, 6, 9)), ("dim", (0, 3, 6)), ("aug", (0, 4, 8)), ("+", (0, 4, 8)),
               ("sus2", (0, 2, 7)), ("sus4", (0, 5, 7)), ("sus", (0, 5, 7)), ("add9", (0, 4, 7, 14)), ("m9", (0, 3, 7, 10, 14)), ("m7", (0, 3, 7, 10)), ("m6", (0, 3, 7, 9)),
               ("min", (0, 3, 7)), ("m", (0, 3, 7)), ("13", (0, 4, 7, 10, 21)), ("11", (0, 4, 7, 10, 17)), ("9", (0, 4, 7, 10, 14)), ("7", (0, 4, 7, 10)), ("6", (0, 4, 7, 9)), ("5", (0, 7)), ("", (0, 4, 7))]
NOTE_BASE = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def abc_key_sig(key):
    """Key signature of a key: number of sharps (positive) or flats (negative) and the shift for each note letter."""
    m = re.match(r"\s*([A-G])([#b]?)\s*(m(?!aj)|min)?", key or "C")
    root, minor = (NOTE_BASE[m.group(1)] + {"#": 1, "b": -1, "": 0}[m.group(2)]) % 12 if m else 0, bool(m and m.group(3))
    major = (root + 3) % 12 if minor else root
    fifths = {0: 0, 7: 1, 2: 2, 9: 3, 4: 4, 11: 5, 6: 6, 1: 7, 5: -1, 10: -2, 3: -3, 8: -4}[major]
    if m and m.group(2) == "b" and fifths > 0:
        fifths -= 12                                   # write Db, Gb, Cb, Abm, Ebm, Bbm with flats
    if m and m.group(2) == "#" and fifths < 0:
        fifths += 12                                   # A#m, D#m with sharps
    acc = {l: 1 for l in "FCGDAEB"[:max(0, fifths)]}
    acc.update({l: -1 for l in "BEADGCF"[:max(0, -fifths)]})
    return fifths, acc, minor


def abc_chord(name):
    """Chord symbol -> (bass note 0-11, root 0-11, intervals). None if it is not a chord."""
    m = re.match(r"^([A-G])([#b]?)([^/]*)(?:/([A-G])([#b]?))?$", name.strip())
    if not m:
        return None
    root = (NOTE_BASE[m.group(1)] + {"#": 1, "b": -1, "": 0}[m.group(2)]) % 12
    kind = next((iv for k, iv in CHORD_KINDS if m.group(3).replace("M7", "maj7").startswith(k)), (0, 4, 7))
    bass = (NOTE_BASE[m.group(4)] + {"#": 1, "b": -1, "": 0}[m.group(5)]) % 12 if m.group(4) else root
    return bass, root, kind


def abc_to_midi(text, ppq=480):
    """Turns YuE2's score (ABC with the voices Vocal and Ins and chord symbols) into a MIDI file with three tracks:
    vocal melody, instrumental melody, chords. Tempo, time signature and key come from the header. Returns the bytes of the file."""
    num, den, lnum, lden, qn, qd, bpm, key = 4, 4, 1, 8, 1, 4, 100.0, "C"
    body, cur, in_body = {}, None, False
    for line in text.replace("\r", "").split("\n"):
        line = line.strip()
        m = re.match(r"^([A-Za-z]):\s*(.*)$", line)
        if m and m.group(1) == "V":
            cur = m.group(2).split()[0] if m.group(2).split() else "1"
            if in_body:
                body.setdefault(cur, [])
            continue
        if m and not in_body:
            f, v = m.group(1), m.group(2)
            if f == "M" and re.match(r"\d+/\d+", v):
                num, den = map(int, v.split("/")[:2])
            elif f == "L" and re.match(r"\d+/\d+", v):
                lnum, lden = map(int, v.split("/")[:2])
            elif f == "Q":
                q = re.match(r"(?:(\d+)/(\d+)\s*=\s*)?(\d+(?:\.\d+)?)", v)
                if q:
                    qn, qd, bpm = int(q.group(1) or 1), int(q.group(2) or 4), float(q.group(3))
            elif f == "K":
                key, in_body = v.strip() or "C", True
            continue
        if not line or line.startswith("%") or m:
            continue
        in_body = True
        body.setdefault(cur or "Vocal", []).append(line)
    fifths, sig, minor = abc_key_sig(key)
    unit = ppq * 4 * lnum / lden                                   # ticks per note length L
    bar = (num / den) / (lnum / lden)                              # bar in units of L
    notes, chords = {}, []
    for voice, lines in body.items():
        t, acc, out, tie = 0.0, {}, [], None
        for tok in re.finditer(r'"([^"]*)"|(\^\^|\^|__|_|=)?([A-Ga-g])([,\']*)(\d*)(/\d*)?(-?)|(z)(\d*)(/\d*)?|Z(\d*)|(\|)', " ".join(lines)):
            if tok.group(1) is not None:
                ch = abc_chord(tok.group(1))
                if ch:
                    chords.append((t, ch))
            elif tok.group(3):
                a, letter, octs = tok.group(2), tok.group(3), tok.group(4)
                slot = letter + octs
                if a:
                    acc[slot] = {"^^": 2, "^": 1, "__": -2, "_": -1, "=": 0}[a]
                pitch = 60 + NOTE_BASE[letter.upper()] + (12 if letter.islower() else 0) + 12 * octs.count("'") - 12 * octs.count(",") + acc.get(slot, sig.get(letter.upper(), 0))
                d = float(tok.group(5) or 1) / (float(tok.group(6)[1:] or 2) if tok.group(6) else 1)
                if tie and tie[1] == pitch:
                    tie[2] += d                                    # tied note: extend the previous one
                else:
                    tie = [t, pitch, d]
                    out.append(tie)
                if not tok.group(7):
                    tie = None
                t += d
            elif tok.group(8):
                t += float(tok.group(9) or 1) / (float(tok.group(10)[1:] or 2) if tok.group(10) else 1)
                tie = None
            elif tok.group(12):
                acc = {}                                           # accidentals apply until the bar line
            else:
                t += bar * int(tok.group(11) or 1)                 # Z = whole bars of rest
                tie = None
        notes[voice] = (out, t)
    end = max([t for _, t in notes.values()] + [0])

    def vlq(n):
        out = [n & 0x7F]
        while n > 0x7F:
            n >>= 7
            out.insert(0, (n & 0x7F) | 0x80)
        return bytes(out)

    def track(events, name, program=None, channel=0):
        ev = sorted(events, key=lambda e: (e[0], e[1]))            # (tick, rank, bytes): note off before note on
        data, last = b"\x00\xff\x03" + vlq(len(name)) + name.encode("ascii", "replace"), 0
        if program is not None:
            data += b"\x00" + bytes([0xC0 | channel, program])
        for tick, _, b in ev:
            data += vlq(max(0, tick - last)) + b
            last = max(last, tick)
        data += b"\x00\xff\x2f\x00"
        return b"MTrk" + len(data).to_bytes(4, "big") + data

    def melody(voice, channel, velocity):
        ev = []
        for start, pitch, d in notes.get(voice, ([], 0))[0]:
            if 0 <= pitch <= 127 and d > 0:
                ev.append((round(start * unit), 1, bytes([0x90 | channel, pitch, velocity])))
                ev.append((round((start + d) * unit), 0, bytes([0x80 | channel, pitch, 0])))
        return ev

    tempo = round(60000000 / (bpm * (qn / qd) / 0.25))
    meta = [(0, 0, b"\xff\x51\x03" + tempo.to_bytes(3, "big")), (0, 0, b"\xff\x58\x04" + bytes([num, {1: 0, 2: 1, 4: 2, 8: 3, 16: 4}.get(den, 2), 24, 8])),
            (0, 0, b"\xff\x59\x02" + bytes([fifths & 0xFF, 1 if minor else 0]))]
    cev = []
    for i, (start, (bass, root, kind)) in enumerate(chords):
        stop = chords[i + 1][0] if i + 1 < len(chords) else max(end, start + bar)
        if stop <= start:
            continue
        for pitch in [36 + bass] + [48 + root + iv for iv in kind]:
            cev.append((round(start * unit), 1, bytes([0x92, pitch, 62])))
            cev.append((round(stop * unit), 0, bytes([0x82, pitch, 0])))
    voices = list(notes)
    vocal = next((v for v in voices if v.lower().startswith("voc")), voices[0] if voices else "Vocal")
    others = [v for v in voices if v != vocal]
    tracks = [track(meta, "SUPRfox"), track(melody(vocal, 0, 96), "Vocal Melody", 52, 0)]
    tracks += [track(melody(v, 1, 84), "Ins Melody", 24, 1) for v in others[:1]]
    tracks.append(track(cev, "Chords", 0, 2))
    return b"MThd" + (6).to_bytes(4, "big") + (1).to_bytes(2, "big") + len(tracks).to_bytes(2, "big") + ppq.to_bytes(2, "big") + b"".join(tracks)


# own nodes (comfy_nodes/suprfox_yue2.py): guidance away from excluded styles, score with a given tempo, key, time signature
YUE2_EXCLUDE_NODE, YUE2_ABC_NODE = "SuprfoxYuE2Music", "SuprfoxYuE2ABC"
METERS = ["4/4", "3/4", "6/8", "2/4"]


def music_exclude_ok(node=None):
    try:
        return bool(options(node or YUE2_EXCLUDE_NODE, "mode"))
    except Exception:
        return False


def abc_key(text):
    """'A minor', 'Am', 'D major', 'Bb' -> (ABC notation 'Am', 'D', 'Bb', plain text 'A minor'). Empty for nonsense."""
    m = re.fullmatch(r"\s*([A-Ga-g])\s*(#|b|sharp|flat)?\s*(m|min|minor|maj|major)?\s*", text or "")
    if not m:
        return "", ""
    acc = {"sharp": "#", "flat": "b"}.get(m.group(2), m.group(2) or "")
    minor = m.group(3) in ("m", "min", "minor")
    return m.group(1).upper() + acc + ("m" if minor else ""), "%s%s %s" % (m.group(1).upper(), acc, "minor" if minor else "major")


def music_knobs(a, plan):
    """Convert Suno-style sliders (0 to 100, 50 = model default) into YuE2's control values. Explicit values
    (--temperature, --guidance) take precedence. Returns style, score randomness, music randomness, repetition penalty and guidance."""
    mm, caps = MUSIC_MODELS[a.model], music_caps(a.model)

    def scale(pct, lo, mid, hi):
        if pct is None:
            return mid
        pct = max(0.0, min(100.0, float(pct)))
        return mid + (lo - mid) * (50 - pct) / 50 if pct < 50 else mid + (hi - mid) * (pct - 50) / 50

    wild = scale(getattr(a, "weirdness", None), 0.7, 1.0, 1.35)                   # Weirdness: randomness when writing the score and the music
    temp = a.temperature if a.temperature is not None else round((mm["temperature"] or 1.0) * wild, 3)
    base = mm["guidance"] or (1.01 if plan == "off" else 1.0)
    guidance = a.guidance if a.guidance is not None else round(scale(getattr(a, "style_influence", None), max(0.6, base - 0.6), base, base + 1.4), 2)
    exclude = (getattr(a, "exclude", None) or "").strip()
    if not caps["exclude"]:
        exclude = ""
    if exclude and guidance < 1.5 and a.guidance is None:
        guidance = 1.5                                                           # without guidance, excluding would have no effect
    rep = round(scale(getattr(a, "variety", None), 1.0, mm["rep"] or 1.2, (mm["rep"] or 1.2) + 0.3), 3)   # Variety: penalty for repetitions
    style = a.prompt.strip()
    add = []
    vocal = getattr(a, "vocal", None)
    if getattr(a, "instrumental", False):
        add.append("instrumental") if not re.search(r"\binstrumental\b", style, re.I) else None
    elif vocal in ("male", "female") and not re.search(r"\b%s\b[^,]*\bvoc" % vocal, style, re.I):
        add.append("%s vocal" % vocal)
    if getattr(a, "bpm", None) and not re.search(r"\d\s*bpm\b", style, re.I):
        add.append("%d BPM" % round(a.bpm))
    key, key_text = abc_key(getattr(a, "key", None))
    if key and not re.search(r"\b[A-G](#|b| sharp| flat)? (major|minor)\b", style, re.I):
        add.append(key_text)
    meter = getattr(a, "meter", None) or ""
    if meter and caps["pin"] == "text" and not re.search(r"\b\d+/\d+\b", style):
        add.append("%s time" % meter)                                            # without a score only the style text remains
    if add:
        style = ", ".join([style.rstrip(" ,.")] + add) if style else ", ".join(add)
    steps = a.steps or max(4, round(mm["steps"] * {"draft": 0.5, "high": 1.5}.get(getattr(a, "quality", None), 1)))
    return {"style": style, "abc_temp": round((mm["abc"] or (0.7,))[0] * wild, 3), "temp": temp, "wild": wild, "key_text": key_text if key else "",
            "top_k": int(round(scale(getattr(a, "weirdness", None), 15, mm.get("top_k") or 50, 200))),      # MiniMax Music 3 has no randomness value, only top_k
             "rep": rep, "guidance": guidance, "exclude": exclude, "steps": steps,
            "bpm": int(round(a.bpm)) if getattr(a, "bpm", None) else 0, "key": key, "meter": getattr(a, "meter", None) or ""}


def music_graph(a, seed, ckpt, cover=None, encoder=None):
    """YuE2: style and lyrics become music. plan full|melody has the model write a score (ABC) first, off goes straight ahead.
    cover: file name of an uploaded song whose melody SheetSage2 reads as a score. a.abc: your own score."""
    plan = a.plan
    mm = MUSIC_MODELS[a.model]
    kn = music_knobs(a, "off" if plan == "off" and not a.abc_text and not cover else plan)
    fam = music_family(a.model)
    fmt = {"format": "flac"} if a.format == "flac" else {"format": "mp3", "format.quality": "320k"}
    prefix = "suprfox/%s_%s_%s" % (a.model.replace("-", ""), "cover" if cover else "music", time.strftime("%Y%m%d_%H%M%S"))
    if fam == "minimax":
        return minimax_music_graph(a, seed, ckpt, kn, mm, fmt, prefix)
    if fam == "ace":
        return ace_music_graph(a, seed, ckpt, kn, mm, fmt, prefix, cover, encoder)
    wf = {"ckpt": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": ckpt}}}
    abc = ""
    if a.abc_text:
        plan = "full" if '"' in a.abc_text else "melody"       # Chords are in quotation marks in ABC: without them, melody only
        abc = a.abc_text
    elif cover:
        plan = "melody" if plan == "off" else plan
        wf["src"] = {"class_type": "LoadAudio", "inputs": {"audio": cover}}
        wf["enc"] = {"class_type": "AudioEncoderLoader", "inputs": {"audio_encoder_name": encoder}}
        wf["abc"] = {"class_type": "SheetSage2AudioToABC", "inputs": {"audio_encoder": ["enc", 0], "audio": ["src", 0], "mode": plan}}
        abc = ["abc", 0]
    elif plan != "off":
        wf["abc"] = {"class_type": "YuE2GenerateABC", "inputs": {
            "clip": ["ckpt", 1], "style": kn["style"], "lyrics": a.lyrics_text, "seed": seed, "mode": plan, "max_abc_tokens": 8192,
            "temperature": kn["abc_temp"], "top_p": mm["abc"][1], "top_k": mm["abc"][2], "repetition_penalty": 1.005, "penalty_window": 100}}
        mute = bool(getattr(a, "instrumental", False)) and getattr(a, "mute_ok", True)
        if kn["bpm"] or kn["key"] or kn["meter"] or mute:
            # Tempo, key and time signature are in the score header: our own node sets it, in the style text alone this is not reliable.
            # Instrumental: even without lyrics YuE2 often plans a vocal melody that then gets hummed; the node turns it into rests
            wf["abc"]["class_type"] = YUE2_ABC_NODE
            wf["abc"]["inputs"].update({"bpm": kn["bpm"], "key": kn["key"], "meter": kn["meter"], "mute_vocal": mute})
        abc = ["abc", 0]
    if isinstance(abc, list):
        wf["score"] = {"class_type": "PreviewAny", "inputs": {"source": abc}}
    wf["music"] = {"class_type": "YuE2GenerateMusic", "inputs": {
        "clip": ["ckpt", 1], "style": kn["style"], "lyrics": a.lyrics_text, "abc": abc, "seed": seed, "mode": plan if plan != "off" else "full",
        "max_duration": float(a.seconds), "temperature": kn["temp"], "top_p": 0.95, "top_k": 100, "repetition_penalty": kn["rep"],
        # YuE2 3B: without a score, 1.01 matches the guidance of the original, with a score 1.0 is the template's default
        "cfg_scale": kn["guidance"]}}
    if kn["exclude"]:
        wf["music"]["class_type"] = YUE2_EXCLUDE_NODE
        wf["music"]["inputs"]["exclude"] = kn["exclude"]
    wf["neg"] = {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["music", 0]}}
    wf["latent"] = {"class_type": "EmptyYuE2LatentAudio", "inputs": {"seconds": ["music", 1], "batch_size": 1}}
    wf["sample"] = {"class_type": "KSampler", "inputs": {"model": ["ckpt", 0], "positive": ["music", 0], "negative": ["neg", 0], "latent_image": ["latent", 0],
                                                         "seed": seed, "steps": kn["steps"], "cfg": 1.0, "sampler_name": mm["sampler"], "scheduler": "sgm_uniform", "denoise": 1.0}}
    wf["decode"] = {"class_type": "VAEDecodeAudio", "inputs": {"samples": ["sample", 0], "vae": ["ckpt", 2]}}
    wf["save"] = {"class_type": "SaveAudioAdvanced", "inputs": dict({"audio": ["decode", 0], "filename_prefix": prefix}, **fmt)}
    return wf


ABC_MUTE_NODE = "SuprfoxABCMute"


ACE_PLAN_NODE = "SuprfoxAcePlan"


def ace_plan(kn):
    """The fields ACE Music Flash uses in its plan for tempo, key and time signature (bpm, keyscale, timesignature = top number of the time signature)."""
    return {"bpm": kn["bpm"] or 0, "keyscale": kn["key_text"], "timesignature": (kn["meter"] or "").split("/")[0]}


def ace_music_graph(a, seed, files, kn, mm, fmt, prefix, cover=None, encoder=None):
    """ACE Music V1 Flash (structure of the ComfyUI template): a language model writes plan and score, then the music, 15 audio model steps.
    Empty lyrics give an instrumental. The model has no guidance and no excluded styles."""
    clamp = lambda v: max(0.05, min(2.0, v))
    wf = {"ckpt": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": files["ckpt"]}}}
    planning = {"plan_mode": "generate", "plan_mode.plan_temperature": clamp(kn["wild"]), "plan_mode.plan_top_k": 30, "plan_mode.plan_top_p": 0.9,
                "plan_mode.plan_repetition_penalty": 1.0, "plan_mode.plan_penalty_window": 0}
    notes = {"abc_temperature": clamp(kn["abc_temp"]), "abc_top_k": mm["abc"][2], "abc_top_p": mm["abc"][1], "abc_repetition_penalty": 1.005, "abc_penalty_window": 100, "loop_depth": 2}
    pin = ace_plan(kn)
    if any(pin.values()):
        # Tempo, key and time signature: the model first writes only its plan (score limited to 1 token), our own node replaces
        # the three fields in it, description and language stay. Without the node there are only the three fields as the plan (language then English)
        if getattr(a, "plan_ok", True):
            wf["plan0"] = {"class_type": "AceMusicFlashGenerateABC", "inputs": dict({
                "clip": ["ckpt", 1], "caption": kn["style"], "lyrics": a.lyrics_text, "duration": float(a.seconds), "seed": seed, "max_abc_tokens": 1}, **planning, **notes)}
            wf["planfix"] = {"class_type": ACE_PLAN_NODE, "inputs": dict({"plan": ["plan0", 1]}, **pin)}
            planning = {"plan_mode": "use supplied plan", "plan_mode.plan": ["planfix", 0]}
        else:
            planning = {"plan_mode": "use supplied plan", "plan_mode.plan": "\n".join("%s: %s" % (k, v) for k, v in pin.items() if v)}
    abc, plan_in = "", dict(planning)
    if a.abc_text:
        abc = a.abc_text
    elif cover:
        # Cover: SheetSage2 reads melody and chords from the song, in the same notation that ACE Music accepts as input
        wf["src"] = {"class_type": "LoadAudio", "inputs": {"audio": cover}}
        wf["enc"] = {"class_type": "AudioEncoderLoader", "inputs": {"audio_encoder_name": encoder}}
        wf["abc"] = {"class_type": "SheetSage2AudioToABC", "inputs": {"audio_encoder": ["enc", 0], "audio": ["src", 0], "mode": "full"}}
        abc = ["abc", 0]
        wf["score"] = {"class_type": "PreviewAny", "inputs": {"source": abc}}
    elif a.plan != "off":
        wf["abc"] = {"class_type": "AceMusicFlashGenerateABC", "inputs": dict({
            "clip": ["ckpt", 1], "caption": kn["style"], "lyrics": a.lyrics_text, "duration": float(a.seconds), "seed": seed, "max_abc_tokens": 8192}, **planning, **notes)}
        abc, plan_in = ["abc", 0], {"plan_mode": "use supplied plan", "plan_mode.plan": ["abc", 1]}
        if getattr(a, "instrumental", False) and getattr(a, "mute_ok", True):
            wf["mute"] = {"class_type": ABC_MUTE_NODE, "inputs": {"abc": ["abc", 0]}}       # Turn the score's vocal voice into rests, as with YuE2
            abc = ["mute", 0]
        wf["score"] = {"class_type": "PreviewAny", "inputs": {"source": abc}}
        wf["plan"] = {"class_type": "PreviewAny", "inputs": {"source": ["abc", 1]}}
    wf["music"] = {"class_type": "TextEncodeAceMusicFlash", "inputs": dict({
        "clip": ["ckpt", 1], "caption": kn["style"], "lyrics": a.lyrics_text, "duration": float(a.seconds), "seed": seed, "use_abc": False, "abc": abc,
        "music_temperature": clamp(kn["temp"]), "music_top_k": 100, "music_top_p": 0.95, "music_repetition_penalty": min(2.0, max(1.0, kn["rep"])), "music_penalty_window": 50},
        **plan_in, **notes)}
    wf["neg"] = {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["music", 0]}}
    wf["latent"] = {"class_type": "EmptyAceMusicFlashLatentAudio", "inputs": {"seconds": ["music", 1], "batch_size": 1}}
    wf["sample"] = {"class_type": "KSampler", "inputs": {"model": ["ckpt", 0], "positive": ["music", 0], "negative": ["neg", 0], "latent_image": ["latent", 0],
                                                         "seed": seed, "steps": kn["steps"], "cfg": 1.0, "sampler_name": mm["sampler"], "scheduler": "simple", "denoise": 1.0}}
    wf["decode"] = {"class_type": "VAEDecodeAudio", "inputs": {"samples": ["sample", 0], "vae": ["ckpt", 2]}}
    wf["save"] = {"class_type": "SaveAudioAdvanced", "inputs": dict({"audio": ["decode", 0], "filename_prefix": prefix}, **fmt)}
    return wf


def minimax_instrumental(seconds):
    """Lyrics substitute for an instrumental. MiniMax Music 3 bases the length on the structure: a single [Instrumental]
    gave only about 20 s, six sections 38 s. So use about one section per 6 seconds of desired length."""
    n = max(1, int(round(float(seconds) / 6.0)) - 2)
    middle = ["[Solo]" if i % 4 == 2 else "[Bridge]" if i % 8 == 5 else "[Instrumental]" for i in range(n)]
    return "\n\n".join(["[Intro]"] + middle + ["[Outro]"])


def minimax_music_graph(a, seed, files, kn, mm, fmt, prefix):
    """MiniMax Music 3 (structure of the ComfyUI template): language model, audio model and audio decoder loaded separately, 30 steps.
    No score: tempo, key and voice are in the style text (caption). Instrumental via the [Instrumental] tag instead of lyrics."""
    lyrics = a.lyrics_text or minimax_instrumental(a.seconds)
    wf = {"clip": {"class_type": "CLIPLoader", "inputs": {"clip_name": files["clip"], "type": "minimax", "device": "default"}},
          "unet": {"class_type": "UNETLoader", "inputs": {"unet_name": files["unet"], "weight_dtype": "default"}},
          "vae": {"class_type": "VAELoader", "inputs": {"vae_name": files["vae"]}},
          "music": {"class_type": "MiniMaxMusic3TextEncode", "inputs": {"clip": ["clip", 0], "caption": kn["style"], "lyrics": lyrics, "seed": seed, "max_duration": float(a.seconds),
                                                                       "cfg_scale": kn["guidance"], "top_k": kn["top_k"]}}}
    wf["neg"] = {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["music", 0]}}
    wf["latent"] = {"class_type": "EmptyMiniMaxMusic3LatentAudio", "inputs": {"seconds": ["music", 1], "batch_size": 1}}
    wf["sample"] = {"class_type": "KSampler", "inputs": {"model": ["unet", 0], "positive": ["music", 0], "negative": ["neg", 0], "latent_image": ["latent", 0],
                                                         "seed": seed, "steps": kn["steps"], "cfg": 1.7, "sampler_name": mm["sampler"], "scheduler": "simple", "denoise": 1.0}}
    wf["decode"] = {"class_type": "VAEDecodeAudioTiled", "inputs": {"samples": ["sample", 0], "vae": ["vae", 0], "tile_size": 1536, "overlap": 64}}
    wf["save"] = {"class_type": "SaveAudioAdvanced", "inputs": dict({"audio": ["decode", 0], "filename_prefix": prefix}, **fmt)}
    return wf


def music(a):
    """Song from style and lyrics (YuE2). Empty lyrics give an instrumental."""
    a.lyrics_text = read_text(a.lyrics_file).strip() if a.lyrics_file else (a.lyrics or "").replace("\\n", "\n").strip()
    if a.instrumental:
        a.lyrics_text = ""              # the lyrics may stay in the form, nothing gets sung
    a.abc_text = read_text(a.abc).strip() if a.abc else ""
    if a.cover and a.abc:
        die("--cover and --abc are mutually exclusive")
    seed = a.seed if a.seed is not None else random.randrange(1, 2**48)
    ckpt = enc = cover = None
    caps, fam = music_caps(a.model), music_family(a.model)
    if a.seconds > MUSIC_MODELS[a.model]["max_seconds"]:
        die("%s can do at most %d s" % (MUSIC_MODELS[a.model]["name"], MUSIC_MODELS[a.model]["max_seconds"]))
    if a.cover and not caps["cover"]:
        die("%s cannot take over a melody from a song (--cover works with yue2, yue2-ftw and ace-flash)" % MUSIC_MODELS[a.model]["name"])
    if a.abc_text and not caps["abc"]:
        die("%s works without a score (--abc works with yue2, yue2-ftw and ace-flash)" % MUSIC_MODELS[a.model]["name"])
    if not caps["plan"]:
        a.plan = "off"
    elif a.plan == "melody" and not caps["melody"]:
        a.plan = "full"
    if (a.exclude or "").strip() and not caps["exclude"]:
        print("Note: %s cannot exclude styles, --exclude has no effect." % MUSIC_MODELS[a.model]["name"])
    if a.dry_run:
        ckpt = {"unet": MINIMAX_MUSIC["unet"][0], "clip": MINIMAX_MUSIC["clip"][0], "vae": MINIMAX_MUSIC["vae"][0]} if fam == "minimax" else {"ckpt": MUSIC_MODELS[a.model]["files"][0]}
        enc, cover = SHEETSAGE[0], os.path.basename(a.cover) if a.cover else None
        ckpt = ckpt if fam != "yue2" else ckpt["ckpt"]
    else:
        miss = music_missing(bool(a.cover), a.model)
        if miss:
            die("Models for %s are missing in ComfyUI: %s" % (MUSIC_MODELS[a.model]["name"], ", ".join(miss)))
        if (a.exclude or "").strip() and caps["exclude"] and not music_exclude_ok():
            die("--exclude needs the node %s (manage.py update, then manage.py restart comfyui)" % YUE2_EXCLUDE_NODE)
        if a.key and not abc_key(a.key)[0]:
            die("--key understands values like 'A minor', 'Am', 'D major', 'Bb'")
        if fam == "yue2" and (a.bpm or a.key or a.meter) and a.plan != "off" and not a.abc_text and not a.cover and not music_exclude_ok(YUE2_ABC_NODE):
            die("--bpm, --key and --meter need the node %s (manage.py update, then manage.py restart comfyui)" % YUE2_ABC_NODE)
        if fam == "yue2" and (a.bpm or a.key or a.meter) and (a.plan == "off" or a.abc_text or a.cover):
            print("Note: tempo, key and time signature are set through the score. Without a planned score, with your own score and for covers they "
                  "are only a wish in the style.")
        a.plan_ok = node_exists(ACE_PLAN_NODE)
        a.mute_ok = music_exclude_ok(YUE2_ABC_NODE) if fam == "yue2" else node_exists(ABC_MUTE_NODE)   # without the node, instrumental stays on the old path (only without lyrics)
        ckpt = music_files(a.model)[0]
        ckpt = ckpt if fam != "yue2" else ckpt["ckpt"]
        if a.cover:
            enc, cover = first_installed(SHEETSAGE, options("AudioEncoderLoader", "audio_encoder_name")), upload(a.cover)
    wf = music_graph(a, seed, ckpt, cover, enc)
    if a.dry_run:
        print(json.dumps(wf, indent=1, ensure_ascii=False))
        return
    print("%s, seed %s, at most %ss, score: %s%s%s" % (MUSIC_MODELS[a.model]["name"], seed, a.seconds, "from the song" if cover else "custom" if a.abc_text else {"full": "melody and chords", "melody": "melody only", "off": "none"}[a.plan],
                                                           "" if a.lyrics_text else ", no vocals", ", Cover" if cover else ""), flush=True)
    saved, secs = execute(wf, a.out, a.timeout)
    score = texts_from(LAST_OUTPUTS, "score")
    print("Done after %ds:" % secs)
    for i, s in enumerate(saved):
        name = re.sub(r"[^\w \-]+", "", a.title or "", flags=re.U).strip()[:80]
        if name:
            # the song title becomes the file name (YuE2 itself has no notion of a title)
            new = os.path.join(os.path.dirname(s), name + ("" if i == 0 else " %d" % (i + 1)) + os.path.splitext(s)[1])
            if not os.path.exists(new):
                os.rename(s, new)
                s = saved[i] = new
        info = ""
        if shutil.which("ffprobe"):
            d = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", s], **TEXT).stdout.strip()
            if d:
                info = "  (%.0f s)" % float(d)
                print("MUSIC " + json.dumps({"seconds": round(float(d), 2)}))
        print(os.path.abspath(s) + info)
        if score:
            # save the score alongside: it can be edited and fed back in with --abc
            open(os.path.splitext(s)[0] + ".abc", "w", encoding="utf-8").write(score + "\n")
            try:
                open(os.path.splitext(s)[0] + ".mid", "wb").write(abc_to_midi(score))      # the same score as MIDI: vocals, instrument, chords
            except Exception as e:
                print("Note: the MIDI file could not be written (%s)" % e)
    if a.free:
        post_json("/free", {"unload_models": True, "free_memory": True})
        print("VRAM on the GPU machine freed again.")


# ---------------------------------------------------------------- Speech (Fish Audio Drama 3)

# Node pack PedroMarinhoDev/ComfyUI-Drama3 (custom_nodes/ComfyUI-Drama3), NVIDIA cards only. The catalog has the file with 4-bit experts, the only one
# that still works with 32 GB of RAM. The larger ones are taken as well if somebody has them.
SPEECH_MODELS = ["drama3_w4a8experts_bf16.safetensors", "drama3_w6a8experts_bf16.safetensors", "drama3_int8experts_bf16.safetensors", "drama3_fp8experts_bf16.safetensors"]
SPEECH_CODEC = ["drama3_codec.safetensors"]
SPEECH_ASR = ["qwen3_asr_1.7b_bf16.safetensors", "qwen3_asr_0.6b_bf16.safetensors"]
SPEECH_MODES = {"line": "one take per line", "context": "one take per line, hearing the line before", "speaker": "one take per speaker", "together": "together"}
SPEECH_EXPERTS = os.environ.get("SUPRFOX_DRAMA3_EXPERTS", "")      # "in VRAM" or "in RAM", empty: decided by the size of the card (speech_experts)
SPEECH_PIN = os.environ.get("SUPRFOX_DRAMA3_PIN", "")              # only with "in RAM": "1" locks the experts in RAM, "0" does not, empty: decided by the amount of RAM
SPEECH_LENGTHS = ("5 s", "10 s", "15 s", "20 s", "30 s")
SPEAKER_TAG = re.compile(r"<\|speaker:(\d+)\|>")
SPEECH_MAX_SPEAKERS = 16
SPEECH_FASTEST = 2.0          # --speed: beyond this the filter leaves out sound


def machine():
    """(video memory, RAM) in bytes of the computer that ComfyUI runs on, (0, 0) for a dry run."""
    if DRY:
        return 0, 0
    s = http("/system_stats")
    return (s.get("devices") or [{}])[0].get("vram_total") or 0, (s.get("system") or {}).get("ram_total") or 0


def speech_experts():
    """Where the 24 GB of experts go: (place, locked). Completely into VRAM on cards with 30 GB and more, otherwise into RAM with a cache in VRAM.
    Locked RAM is much faster, but the whole file has to fit into it at once. With 32 GB of RAM that fails next to the operating system,
    there the experts are read through the file cache instead."""
    vram, ram = machine()
    place = SPEECH_EXPERTS or ("in VRAM" if DRY or vram >= 30e9 else "in RAM")
    locked = SPEECH_PIN != "0" if SPEECH_PIN else (DRY or place == "in VRAM" or ram >= 40e9)
    return place, locked


def speech_files(asr=False):
    """Installed files for Drama 3: ({model, codec, asr}, [missing])."""
    if not node_exists("Drama3Generate"):
        die("The Drama 3 nodes are missing in ComfyUI (manage.py nodes add ComfyUI-Drama3, then manage.py restart comfyui)")
    got = {"model": first_installed(SPEECH_MODELS, options("Drama3Loader", "model_name")),
           "codec": first_installed(SPEECH_CODEC, options("Drama3CodecLoader", "codec_name")),
           "asr": first_installed(SPEECH_ASR, options("Qwen3ASRLoader", "model_name")) if asr else None}
    miss = [n[0] for k, n in (("model", SPEECH_MODELS), ("codec", SPEECH_CODEC)) + ((("asr", SPEECH_ASR),) if asr else ()) if not got[k]]
    return got, miss


def speech_script(text, names=()):
    """Turns the text into the script for Drama 3. Speakers can be written in three ways:
    '<|speaker:0|> ...' (stays as is), '1: ...' or 'Speaker 2: ...' (speaker 1 is the first voice),
    or the name of a voice before the colon ('Mia: ...'). Without a speaker label, the first voice says everything.
    Returns (script, number of speakers)."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if SPEAKER_TAG.search(text):
        return text, max(int(n) for n in SPEAKER_TAG.findall(text)) + 1
    by_name = {n.strip().lower(): i for i, n in enumerate(names) if n and n.strip()}
    lines, cur, found = [], None, False
    for line in text.split("\n"):
        if not line.strip():
            lines.append((None, ""))
            continue
        m = re.match(r"\s*(?:sprecher(?:in)?|speaker)?\s*(\d{1,2})\s*:\s*(\S.*)$", line, re.I)
        if m and 1 <= int(m.group(1)) <= SPEECH_MAX_SPEAKERS:
            cur, line, found = int(m.group(1)) - 1, m.group(2), True
        else:
            m = re.match(r"\s*([^:\[\]<>]{1,40}?)\s*:\s*(\S.*)$", line)
            if m and m.group(1).strip().lower() in by_name:
                cur, line, found = by_name[m.group(1).strip().lower()], m.group(2), True
        lines.append((cur, line.strip()))
    if not found:
        return text, 1
    out = ["" if not t else "<|speaker:%d|> %s" % (sp or 0, t) for sp, t in lines]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip(), max((sp or 0) for sp, _ in lines) + 1


def speech_language(script, lang):
    """Appends the language hint [language: xx], which is not spoken, to every line. Lines with their own hint keep it."""
    lang = (lang or "").strip().lower()
    if not re.fullmatch(r"[a-z]{2,3}", lang):
        return script
    out = []
    for line in script.split("\n"):
        bare = SPEAKER_TAG.sub("", line).strip()
        out.append(line if not bare or "[language:" in line.lower() else line.rstrip() + " [language: %s]" % lang)
    return "\n".join(out)


def speech_voices(a):
    """Voices from the arguments: list of {file, text, name}. The order is that of the speakers.
    '-' as a clip means this speaker gets no voice sample, the model makes up the voice."""
    files, texts, names = a.voice or [], a.voice_text or [], a.voice_name or []
    if len(files) > SPEECH_MAX_SPEAKERS:
        die("Drama 3 supports at most %d speakers" % SPEECH_MAX_SPEAKERS)
    out = []
    for i, f in enumerate(files):
        t = texts[i] if i < len(texts) else ""
        if t and os.path.isfile(t):
            t = open(t, encoding="utf-8").read()
        none = f.strip() in ("-", "")
        out.append({"file": None if none else f, "text": "" if none else (t or "").strip(), "name": (names[i] if i < len(names) else "").strip()})
    return out


def speech_graph(a, seed, files, script, voices, fmt, prefix):
    """Text to speech. Each voice is a clip with its exact transcript; if the transcript is missing, Qwen3-ASR writes it in the same job
    (the clip is first cut to the maximum length at a pause so that transcript and clip match)."""
    place, locked = speech_experts()
    wf = {"load": {"class_type": "Drama3Loader", "inputs": {"model_name": files["model"], "experts": place, "expert_cache_gb": 0.0, "second_gpu": "none",
                                                            "split_layer": 0, "pin_experts": locked}},
          "codec": {"class_type": "Drama3CodecLoader", "inputs": {"codec_name": files["codec"]}}}
    model = ["load", 0]
    if a.lines_at_once and a.lines_at_once > 1:
        wf["speed"] = {"class_type": "Drama3SpeedOptions", "inputs": {"model": model, "lines_at_once": int(a.lines_at_once), "repeatable_takes": False}}
        model = ["speed", 0]
    gen = {"model": model, "text": script, "seed": seed, "temperature": a.temperature, "top_p": a.top_p, "top_k": 0, "max_frames": 0, "split_long_text": True,
           "speakers": SPEECH_MODES[a.speakers], "voice_guidance": a.voice_guidance}
    for i, v in enumerate(voices):
        if not v["file"]:
            continue
        wf["ref%d" % i] = {"class_type": "Drama3LoadReferenceAudio", "inputs": {"audio": v["upload"], "trim": not v["text"] or a.trim, "length": a.voice_length}}
        text = v["text"]
        if not text:
            wf.setdefault("asr", {"class_type": "Qwen3ASRLoader", "inputs": {"model_name": files["asr"]}})
            wf["tr%d" % i] = {"class_type": "Qwen3ASRTranscribe", "inputs": {"model": ["asr", 0], "audio": ["ref%d" % i, 0], "language": "auto", "context": "", "max_new_tokens": 4096}}
            wf["heard%d" % i] = {"class_type": "PreviewAny", "inputs": {"source": ["tr%d" % i, 0]}}
            text = ["tr%d" % i, 0]
        wf["enc%d" % i] = {"class_type": "Drama3EncodeVoice", "inputs": {"codec": ["codec", 0], "audio": ["ref%d" % i, 0], "transcript": text}}
        gen["voices.voice%d" % i] = ["enc%d" % i, 0]
    wf["gen"] = {"class_type": "Drama3Generate", "inputs": gen}
    wf["decode"] = {"class_type": "Drama3Decode", "inputs": {"codec": ["codec", 0], "codes": ["gen", 0], "shorten_long_pauses": not a.keep_pauses}}
    sound = ["decode", 0]
    if a.speed and a.speed > 1:
        wf["faster"] = {"class_type": "SuprfoxFaster", "inputs": {"audio": sound, "speed": a.speed}}
        sound = ["faster", 0]
    wf["save"] = {"class_type": "SaveAudioAdvanced", "inputs": dict({"audio": sound, "filename_prefix": prefix}, **fmt)}
    return wf


def speech_faster(a):
    """Makes a finished recording faster, the pitch stays. Runs on this computer with ffmpeg, nothing is generated."""
    if not a.speed or a.speed <= 1:
        die("--file makes a finished recording faster and needs --speed, for example --speed 1.2")
    if a.prompt or a.text_file:
        die("Either a text or --file with a finished recording, not both.")
    if not os.path.isfile(a.file):
        die("File not found: " + a.file)
    if not shutil.which("ffmpeg"):
        die("--file needs ffmpeg on this computer.")
    ext = ".mp3" if a.format == "mp3" else ".flac"
    name = re.sub(r"[^\w .\-]+", "", a.title or "", flags=re.U).strip(" .")[:80] or "%s_%gx" % (os.path.splitext(os.path.basename(a.file))[0].rstrip("_"), round(a.speed, 2))
    out, n = os.path.join(a.out, name + ext), 2
    while os.path.exists(out):
        out, n = os.path.join(a.out, "%s %d%s" % (name, n, ext)), n + 1
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", a.file, "-map", "0:a:0", "-vn", "-af", "atempo=%.4f" % a.speed] + (["-c:a", "libmp3lame", "-b:a", "320k"] if ext == ".mp3" else ["-c:a", "flac"]) + [out]
    if a.dry_run:
        print(" ".join(cmd))
        return
    os.makedirs(a.out, exist_ok=True)
    sh(cmd)
    d = audio_seconds(out)
    if d is not None:
        print("SPEECH " + json.dumps({"seconds": round(d, 2)}))
    print(os.path.abspath(out) + ("  (%.1f s)" % d if d is not None else ""))


def audio_seconds(path):
    if not shutil.which("ffprobe"):
        return None
    d = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path], **TEXT).stdout.strip()
    try:
        return float(d)
    except ValueError:
        return None


def speech(a):
    """Text to speech with Fish Audio Drama 3: stage directions in square brackets, voices from short clips, up to 16 speakers."""
    if a.speed is not None and not 1 <= a.speed <= SPEECH_FASTEST:
        die("--speed goes from 1 (as spoken) to %g (twice as fast)" % SPEECH_FASTEST)
    if a.file:
        return speech_faster(a)
    text = read_text(a.text_file) if a.text_file else (a.prompt or "").replace("\\n", "\n")
    if not text.strip():
        die("No text: pass it as an argument or with --text-file")
    voices = speech_voices(a)
    script, n = speech_script(text, [v["name"] for v in voices])
    script = speech_language(script, a.language)
    if n > SPEECH_MAX_SPEAKERS:
        die("Drama 3 supports at most %d speakers" % SPEECH_MAX_SPEAKERS)
    cloned = [v for v in voices if v["file"]]
    if a.voice_guidance and (a.speakers not in ("context", "together") or len(cloned) < n or n < 2):
        print("Note: --voice-guidance only takes effect with --speakers context or together and when every speaker has a voice.")
    seed = a.seed if a.seed is not None else random.randrange(1, 2**48)
    need_asr = any(not v["text"] for v in cloned)
    if a.dry_run:
        files = {"model": SPEECH_MODELS[0], "codec": SPEECH_CODEC[0], "asr": SPEECH_ASR[0]}
    else:
        files, miss = speech_files(need_asr)
        if miss:
            die("Models for Drama 3 are missing in ComfyUI: " + ", ".join(miss))
        if a.speed and a.speed > 1:
            own_node("SuprfoxFaster")
    for v in cloned:
        v["upload"] = upload(v["file"])
    fmt = {"format": "flac"} if a.format == "flac" else {"format": "mp3", "format.quality": "320k"}
    prefix = "suprfox/drama3_speech_%s" % time.strftime("%Y%m%d_%H%M%S")
    wf = speech_graph(a, seed, files, script, voices, fmt, prefix)
    if a.dry_run:
        print(json.dumps(wf, indent=1, ensure_ascii=False))
        return
    print("Drama 3, seed %s, %d characters, %d speakers, %s" % (seed, len(script), n, "%d voice(s) from clips" % len(cloned) if cloned else "voice made up by the model"), flush=True)
    saved, secs = execute(wf, a.out, a.timeout)
    print("Done after %ds:" % secs)
    for i, v in enumerate(voices):
        heard = v["file"] and texts_from(LAST_OUTPUTS, "heard%d" % i)
        if heard:
            print("VOICETEXT " + json.dumps({"voice": i, "text": heard}, ensure_ascii=False))
    for i, s_ in enumerate(saved):
        name = re.sub(r"[^\w \-]+", "", a.title or "", flags=re.U).strip()[:80]
        if name:
            new = os.path.join(os.path.dirname(s_), name + ("" if i == 0 else " %d" % (i + 1)) + os.path.splitext(s_)[1])
            if not os.path.exists(new):
                os.rename(s_, new)
                s_ = saved[i] = new
        d = audio_seconds(s_)
        if d is not None:
            print("SPEECH " + json.dumps({"seconds": round(d, 2), "speakers": n, "chars": len(script)}))
        print(os.path.abspath(s_) + ("  (%.1f s)" % d if d is not None else ""))
    if a.free:
        post_json("/free", {"unload_models": True, "free_memory": True})
        print("VRAM on the GPU machine freed again.")


def voice(a):
    """Prepares a clip as a voice: trims the silent edges, cuts to the maximum length at a pause and writes the transcript.
    Result: the trimmed clip as FLAC and a line VOICE {...} with transcript and language."""
    if a.dry_run:
        files = {"asr": SPEECH_ASR[0]}
        clip = os.path.basename(a.clip)
    else:
        files, miss = speech_files(True)
        if not files["asr"]:
            die("Qwen3-ASR is missing in ComfyUI (models/asr): " + SPEECH_ASR[0])
        clip = upload(a.clip)
    prefix = "suprfox/drama3_voice_%s" % time.strftime("%Y%m%d_%H%M%S")
    wf = {"ref": {"class_type": "Drama3LoadReferenceAudio", "inputs": {"audio": clip, "trim": True, "length": a.voice_length}},
          "asr": {"class_type": "Qwen3ASRLoader", "inputs": {"model_name": files["asr"]}},
          "tr": {"class_type": "Qwen3ASRTranscribe", "inputs": {"model": ["asr", 0], "audio": ["ref", 0], "language": a.language, "context": a.context or "", "max_new_tokens": 4096}},
          "heard": {"class_type": "PreviewAny", "inputs": {"source": ["tr", 0]}},
          "lang": {"class_type": "PreviewAny", "inputs": {"source": ["tr", 1]}},
          "save": {"class_type": "SaveAudioAdvanced", "inputs": {"audio": ["ref", 0], "filename_prefix": prefix, "format": "flac"}}}
    if a.dry_run:
        print(json.dumps(wf, indent=1, ensure_ascii=False))
        return
    saved, secs = execute(wf, a.out, a.timeout)
    info = {"transcript": texts_from(LAST_OUTPUTS, "heard"), "language": texts_from(LAST_OUTPUTS, "lang"), "seconds": None}
    for s_ in saved:
        d = audio_seconds(s_)
        info["seconds"] = round(d, 2) if d is not None else None
        print(os.path.abspath(s_))
    print("VOICE " + json.dumps(info, ensure_ascii=False))


STEMS = {"speech": "Speech", "music": "Music", "effects": "Sound effects"}      # outputs of SuprfoxSplitStems, in this order
STEM_MODELS = {"film": {"name": "Bandit v2", "file": "bandit_v2_multi.ckpt"}}


def stem_list(text, what):
    got = [x.strip().lower() for x in str(text or "").split(",") if x.strip()]
    bad = [x for x in got if x not in STEMS]
    if bad:
        die("%s: unknown stem %s. Allowed are %s." % (what, ", ".join(bad), ", ".join(STEMS)))
    return [k for k in STEMS if k in got]


def grade(a):
    """Applies a look (color mood) to an image or video without ComfyUI: the same math as in the Studio (gst.py), with ffmpeg on this computer."""
    import gst
    if a.list:
        for i, n, h, _ in gst.LOOK_PRESETS:
            print("%-10s %-20s %s" % (i, n, h))
        print("Values for --set: " + ", ".join("%s (%s to %s)" % (k, v[0], v[1]) for k, v in gst.LOOK_RANGE.items()) + ", keep (0/1), target, shine, tint (color as #rrggbb), plus "
                                                                                                                        "the shorthand sh, mid, hi with three numbers R,G,B each")
        return
    if not a.file or not os.path.isfile(a.file):
        die("File not found: %s" % a.file)
    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            die("%s is missing on this computer." % tool)
    if a.look and not any(p[0] == a.look for p in gst.LOOK_PRESETS):
        die("Unknown look: %s (possible: %s)" % (a.look, ", ".join(p[0] for p in gst.LOOK_PRESETS)))
    look = dict(next((p[3] for p in gst.LOOK_PRESETS if p[0] == a.look), {}))
    work = tempfile.mkdtemp(prefix="look_")
    if a.lut:                           # custom LUT: placed in the working folder for this run
        if not os.path.isfile(a.lut):
            die("LUT not found: %s" % a.lut)
        try:
            gst.lut_parse(a.lut)
        except ValueError as e:
            die(str(e))
        shutil.copyfile(a.lut, os.path.join(work, "custom.cube"))
        gst.LUT_HOME, look["lut"] = work, "custom"
    for kv in a.set or []:
        k, _, v = kv.partition("=")
        if k in ("sh", "mid", "hi"):    # split toning in shorthand: three numbers for R, G, B
            try:
                look[k] = [float(x) for x in v.split(",")]
            except ValueError:
                look[k] = []
            if len(look[k]) != 3:
                die("%s needs three numbers for R, G and B, for example %s=-0.075,0.012,0.06" % (k, k))
            continue
        if k not in gst.LOOK or k == "lut":
            die("Unknown value: %s" % k if k != "lut" else "Here you set the LUT with --lut FILE.")
        d = gst.LOOK[k]
        look[k] = v.strip().lower() in ("1", "true", "yes", "on") if isinstance(d, bool) else v.strip() if isinstance(d, str) else float(v)
    try:
        L = dict(gst.LOOK, **gst.look_norm(look))
    except ValueError as e:
        die(str(e))
    if gst.look_neutral(L):
        die("This look changes nothing in the picture. Choose a preset with --look (suprfox.py grade --list) or set values with --set.")
    info = gst.probe(a.file)
    video = bool(info.get("dur"))
    os.makedirs(a.out, exist_ok=True)
    stem, ext = os.path.splitext(os.path.basename(a.file))
    out = os.path.join(a.out, "%s_look%s" % (stem, (ext if ext.lower() in (".mp4", ".mov", ".mkv", ".webm") else ".mp4") if video else ".png"))
    argv = gst.look_argv("ffmpeg", a.file, out, L, work, info, a.max or 0)
    if video:                           # for further use: best quality instead of the preview setting
        argv = [("slow" if x == "veryfast" else "14" if x == "17" and argv[i - 1] == "-crf" else x) for i, x in enumerate(argv)]
    r = subprocess.run(argv, **TEXT)
    if r.returncode != 0 or not os.path.isfile(out):
        die("ffmpeg failed: %s" % (r.stderr or "").strip()[-400:])
    print(out)


def stems(a):
    """Splits the audio of an audio or video file into speech, music and sound effects (Bandit v2 via the SuprfoxSplitStems node).
    --keep selects which stems are saved, --mix mixes selected stems back together (e.g. everything except music);
    for a video, this also creates a copy of the video with that mix as its audio."""
    keep, mix = stem_list(a.keep, "--keep") or list(STEMS), stem_list(a.mix, "--mix")
    if not os.path.isfile(a.file):
        die("File not found: " + a.file)
    if not a.dry_run:
        own_node("SuprfoxSplitStems")
        if a.model not in options("SuprfoxSplitStems", "model"):
            die("The model for splitting stems is missing in ComfyUI: stems/%s" % STEM_MODELS[a.model]["file"])
    ff = shutil.which("ffmpeg") and shutil.which("ffprobe")
    is_video, tmp, src = False, None, a.file
    if ff and not a.dry_run:
        if not has_audio(a.file):
            die("The file has no audio.")
        is_video = bool(sh(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=codec_type", "-of", "csv=p=0", a.file]).strip()) \
            and not a.file.lower().endswith((".mp3", ".flac", ".m4a", ".ogg", ".wav", ".aac"))
        ch = sh(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=channels", "-of", "csv=p=0", a.file]).strip().split("\n")[0]
        # upload only the audio (a video would be needlessly large), at the model's sample rate and with at most two channels
        tmp = os.path.join(tempfile.mkdtemp(prefix="stems_"), "audio.flac")
        sh(["ffmpeg", "-v", "error", "-y", "-i", a.file, "-map", "0:a:0", "-vn", "-ar", "48000", "-ac", "1" if ch.strip() == "1" else "2", "-c:a", "flac", tmp])
        src = tmp
    elif mix and not a.dry_run:
        die("--mix needs ffmpeg on this computer.")
    stamp = time.strftime("%Y%m%d_%H%M%S")
    fmt = {"format": "flac"} if a.format == "flac" else {"format": "mp3", "format.quality": "320k"}
    clip = os.path.basename(a.file) if a.dry_run else upload(src)
    wf = {"src": {"class_type": "LoadAudio", "inputs": {"audio": clip}},
          "split": {"class_type": "SuprfoxSplitStems", "inputs": {"audio": ["src", 0], "model": a.model}}}
    want = [k for k in STEMS if k in keep or k in mix]
    for k in want:
        wf["save_" + k] = {"class_type": "SaveAudioAdvanced", "inputs": dict({"audio": ["split", list(STEMS).index(k)], "filename_prefix": "suprfox/stems_%s_%s" % (stamp, k)}, **fmt)}
    if a.dry_run:
        print(json.dumps(wf, indent=1, ensure_ascii=False))
        return
    print("%s splits %s into %s" % (STEM_MODELS[a.model]["name"], os.path.basename(a.file), ", ".join(STEMS[k] for k in want)), flush=True)
    saved, secs = execute(wf, a.out, a.timeout)
    print("Done after %ds:" % secs)
    base = re.sub(r"[^\w \-]+", "", a.title or os.path.splitext(os.path.basename(a.file))[0], flags=re.U).strip()[:70] or "Audio"
    outdir = os.path.dirname(os.path.abspath(saved[0])) if saved else os.path.abspath(a.out)

    def free(name, ext):
        new, n = os.path.join(outdir, "%s %s%s" % (base, name, ext)), 1
        while os.path.exists(new):
            n += 1
            new = os.path.join(outdir, "%s %s %d%s" % (base, name, n, ext))
        return new
    got = {}
    for k in want:
        s_ = next((f for f in saved if "_%s_" % k in os.path.basename(f)), None)
        if not s_:
            die("The %s stem did not arrive." % STEMS[k])
        new = free(STEMS[k], os.path.splitext(s_)[1])
        os.rename(s_, new)
        got[k] = new
    info = {"model": a.model, "stems": {k: os.path.basename(got[k]) for k in keep}, "seconds": None}
    if mix:
        label = "without " + " and ".join(STEMS[k] for k in STEMS if k not in mix) if len(mix) == 2 else " and ".join(STEMS[k] for k in mix)
        ext = ".flac" if a.format == "flac" else ".mp3"
        out = free(label, ext)
        ins = [x for k in mix for x in ("-i", got[k])]
        cod = ["-c:a", "flac"] if a.format == "flac" else ["-c:a", "libmp3lame", "-b:a", "320k"]
        if len(mix) == 1:
            shutil.copyfile(got[mix[0]], out)
        else:
            sh(["ffmpeg", "-v", "error", "-y"] + ins + ["-filter_complex", "amix=inputs=%d:duration=longest:normalize=0" % len(mix)] + cod + [out])
        info["mix"] = os.path.basename(out)
        if is_video:        # the video itself stays unchanged (the picture is copied), only the audio is the mix
            vout = free(label, ".mp4" if a.file.lower().endswith((".mp4", ".mov", ".m4v")) else ".mkv")
            sh(["ffmpeg", "-v", "error", "-y", "-i", a.file, "-i", out, "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", *AAC, vout])
            info["video"] = os.path.basename(vout)
    for k in want:
        if k not in keep:       # only needed for the mix
            try:
                os.unlink(got[k])
            except OSError:
                pass
    first = next((got[k] for k in keep), None)
    d = audio_seconds(first) if first else None
    info["seconds"] = round(d, 2) if d is not None else None
    print("STEMS " + json.dumps(info, ensure_ascii=False))
    for k in keep:
        print(os.path.abspath(got[k]))
    for k in ("mix", "video"):
        if info.get(k):
            print(os.path.join(outdir, info[k]))
    if tmp:
        shutil.rmtree(os.path.dirname(tmp), ignore_errors=True)


def has_audio(path):
    return bool(sh(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", path]).strip())


def last_frame(video, frames, dst, look="null"):
    """Writes the last frame of a video as PNG. look: filters it goes through."""
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", video, "-vf", "select=eq(n\\,%d),%s" % (frames - 1, look), "-frames:v", "1", dst], **TEXT)
    if r.returncode != 0 or not os.path.isfile(dst):
        # some files count their frames differently: then run through the last second, the frame written last remains
        sh(["ffmpeg", "-v", "error", "-y", "-sseof", "-1", "-i", video, "-vf", look, "-update", "1", dst])
    return dst


def frozen_start(video, limit=8):
    """How many frames at the start are practically frozen although the video moves afterwards (MiniMax H3 holds the start image for two or
    three frames). Measured by the mean brightness difference from frame to frame. 0 for calm videos."""
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", video, "-frames:v", "32", "-vf", "signalstats,metadata=print:key=lavfi.signalstats.YDIF:file=-",
                        "-f", "null", "-"], **TEXT)
    d = [float(x) for x in re.findall(r"YDIF=([0-9.]+)", r.stdout)][1:]       # d[i] = difference from frame i+1 to frame i
    if len(d) < 16:
        return 0
    moving = statistics.median(d[8:])
    if moving < 1.0:
        return 0
    n = 0
    while n < limit and d[n] < moving * 0.25:
        n += 1
    return n


# ---------------------------------------------------------------- Loop (--loop)

def loop_prepare(kind, a):
    """--loop: start and end image are the same picture, so the video runs back into its beginning at the end. Without a start image, a short
    lead-in is first made from the prompt, and its last frame becomes the start image. Returns the mode used to build the loop."""
    if a.control or a.ref_video:
        die("--loop cannot be combined with --control or --ref-video (there the video dictates the motion)")
    if not DRY and not shutil.which("ffmpeg"):
        die("ffmpeg is missing on this computer (%s)" % gtconfig.ffmpeg_hint())
    when = lambda spec: spec.partition(":")[0].strip().lower().rstrip("s")
    is_end = lambda spec: when(spec) in ("end", "-1")
    is_start = lambda spec: re.fullmatch(r"0+(\.0+)?", when(spec)) is not None
    if a.model == "h3-ref":
        start = next((spec.partition(":")[2] for spec in a.keyframe or [] if is_start(spec)), None)
        if not start:
            die("--loop with h3-ref needs a start image (--keyframe 0:IMAGE)")
        a.keyframe = [spec for spec in a.keyframe if not is_end(spec)] + ["end:" + start]
        return kind
    if kind == "flf2v":
        a.last = a.first
        return kind
    if kind == "i2v":
        img = a.image
        w, h = map(int, a.aspect.split(":")) if a.aspect else (1280, 704) if DRY else image_size(img)
        f = math.sqrt(a.mp * 1e6 / (w * h))
        w, h = snap(w * f, 32), snap(h * f, 32)
    elif DRY:
        img, w, h = LOOP_START, 1280, 704
    else:
        # text to video: a short lead-in with the same model provides the frame that becomes start and end
        pre = argparse.Namespace(**vars(a))
        pre.seconds = 2
        wf, _ = build("t2v", pre)
        parts = os.path.join(a.out, "parts")
        print("Loop: short lead-in for the start image ...", flush=True)
        saved, secs = execute(wf, parts, a.timeout, quiet=True)
        vid = next((f for f in saved if f.lower().endswith(".mp4")), None)
        if not vid:
            die("The lead-in for the loop returned no video")
        w, h, _, frames = probe(vid)
        img = last_frame(vid, frames, os.path.join(parts, LOOP_START))
        print("Loop: start image after %ds, %dx%d" % (secs, w, h), flush=True)
    a.first = a.last = img
    a.width, a.height = w, h
    return "flf2v"


def ydifs(video, frames=None, loops=0):
    """Mean brightness difference of each frame to the frame before it (list, entry 0 belongs to frame 1)."""
    cmd = ["ffmpeg", "-v", "error"] + (["-stream_loop", str(loops)] if loops else []) + ["-i", video] + (["-frames:v", str(frames)] if frames else [])
    r = subprocess.run(cmd + ["-vf", "signalstats,metadata=print:key=lavfi.signalstats.YDIF:file=-", "-f", "null", "-"], **TEXT)
    return [float(x) for x in re.findall(r"YDIF=([0-9.]+)", r.stdout)][1:]


def loop_audio(video, start, seconds, dst, fade=0.4):
    """Rebuild the audio of the segment so that its end runs into its beginning without a jump. The length stays the same: only around the seam,
    audio from the middle of the clip is laid underneath for fade seconds while the original fades out and back in there. None if there is no audio."""
    import array, wave
    if not has_audio(video):
        return None
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", "%.5f" % start, "-i", video, "-vn", "-ac", "2", "-ar", "48000", "-f", "s16le", "-"],
                         capture_output=True).stdout
    a = array.array("h")
    a.frombytes(raw[:len(raw) // 4 * 4])
    if sys.byteorder == "big":
        a.byteswap()
    n = int(round(seconds * 48000))
    if len(a) < 2 * n:
        a.extend([0] * (2 * n - len(a)))
    del a[2 * n:]
    d, half = min(int(fade * 48000), n // 4), n // 2
    out = array.array("h", a)
    for i in range(d):
        own, mid = math.sin(i / d * math.pi / 2), math.cos(i / d * math.pi / 2)
        k = n - 1 - i
        for pos in (i, k):
            other = (pos + half) % n
            for c in (0, 1):
                out[2 * pos + c] = max(-32768, min(32767, int(a[2 * pos + c] * own + a[2 * other + c] * mid)))
    if sys.byteorder == "big":
        out.byteswap()
    with wave.open(dst, "wb") as f:
        f.setnchannels(2)
        f.setsampwidth(2)
        f.setframerate(48000)
        f.writeframes(out.tobytes())
    return dst


def loop_finish(path, out):
    """Turns a video with identical start and end image into a clean loop: the duplicated final frame is dropped, as are frozen frames at
    the start and end (MiniMax H3 holds anchored images for a few frames), and the audio is crossfaded at the seam.
    The raw video moves to <out>/parts/, the path of the loop is returned."""
    w, h, fps, frames = probe(path)
    parts = os.path.join(out, "parts")
    os.makedirs(parts, exist_ok=True)
    raw = os.path.join(parts, os.path.basename(path))
    shutil.move(path, raw)
    d = ydifs(raw)
    head = tail = 0
    if len(d) >= 24:
        moving = statistics.median(d)
        if moving >= 1.0:
            while head < 8 and d[head] < moving * 0.25:
                head += 1
            while tail < 8 and d[-1 - tail] < moving * 0.25:
                tail += 1
    keep = frames - 1 - head - tail          # the last frame is the first one, so it is dropped
    if keep < 8:
        head, tail, keep = 0, 0, frames - 1
    work = tempfile.mkdtemp(prefix="loop_")
    wav = loop_audio(raw, head / fps, keep / fps, os.path.join(work, "audio.wav"))
    dst = os.path.join(out, os.path.splitext(os.path.basename(path))[0] + "_loop.mp4")
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", raw] + (["-i", wav] if wav else [])
    cmd += ["-vf", "trim=start_frame=%d:end_frame=%d,setpts=PTS-STARTPTS" % (head, head + keep), "-map", "0:v:0"]
    cmd += (["-map", "1:a:0", *AAC] if wav else ["-an"])
    sh(cmd + ["-crf", "14"] + ENC + ["-movflags", "+faststart", dst])
    shutil.rmtree(work, ignore_errors=True)
    # check the seam: jump from the last frame back to the first, compared with what is usual from frame to frame in the video
    seam = ydifs(dst, frames=keep + 1, loops=1)
    if len(seam) >= keep:
        jump, normal = seam[keep - 1], statistics.median(seam[:keep - 1])
        print("Loop: %d frames (%.2f s), jump at the seam %.1f, usual within the video %.1f" % (keep, keep / fps, jump, normal), flush=True)
        if normal < 0.15:
            print("Note: the video hardly moves. Describe more precisely in the prompt what should move.", flush=True)
        elif jump > normal * 3 + 1.5:
            print("Note: the picture visibly jumps at the seam. Calm subjects with a fixed camera close most cleanly.", flush=True)
    return dst


def match_light(old, new, same):
    """The models give pictures back a little darker, and where a video goes on that shows as a jump. The first frames of new repeat the last ones of
    old (same of them), so the difference can be measured, for every video anew. Returns factor and offset for the brightness, the darkest and the
    brightest value they were measured on, and the change in percent. None when there is nothing to even out or the pictures do not match.
    A factor alone makes the lights of a night scene far too bright."""
    w, h = 96, 54

    def luma(path, first, look):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vf", "trim=start_frame=%d:end_frame=%d,setpts=PTS-STARTPTS,%s,scale=%d:%d:flags=area:out_range=tv,"
                              "format=yuv420p" % (first, first + same, look, w, h), "-f", "rawvideo", "-"], stdout=subprocess.PIPE).stdout
        return b"".join(raw[i:i + w * h] for i in range(0, len(raw), w * h * 3 // 2))
    _, high, _, frames = probe(old)
    a, b = luma(old, frames - same, bt709_vf(old, high)), luma(new, 0, "format=yuv420p")
    pairs = [(x, y) for x, y in zip(a, b) if x > 16]          # black bars say nothing about the picture
    n = len(pairs)
    if len(a) != len(b) or n <= len(a) // 20:
        return None
    ma, mb = sum(x for x, _ in pairs) / n, sum(y for _, y in pairs) / n
    va, vb, both = sum((x - ma) ** 2 for x, _ in pairs), sum((y - mb) ** 2 for _, y in pairs), sum((x - ma) * (y - mb) for x, y in pairs)
    if both <= 0.95 * math.sqrt(va * vb):
        return None
    k, seen = math.sqrt(va / vb), sorted(y for _, y in pairs)
    return None if abs(ma - mb) < 0.5 and abs(k - 1) < 0.005 else (k, ma - mb * k, seen[n // 100], seen[-1 - n // 100], 100 * (ma - mb) / max(1, mb - 16))


def join_videos(old, new, dst, drop=1, light=None):
    """Appends new to old. new loses drop frames at the front (its first frame is the last one of old) and is brought to the size and frame rate
    of old, with light from match_light() also to its brightness. Audio: both tracks one after the other, silence where one is missing."""
    w, h, fps, frames = probe(old)
    look = bt709_vf(old, h)
    w, h = w // 2 * 2, h // 2 * 2
    nw, nh, nfps, nframes = probe(new)
    cut = drop / nfps
    rate = ("%.5f" % fps).rstrip("0").rstrip(".")
    # Black stays black, and brighter than what was measured the difference does not grow any more: after a video that ends in the dark, daylight would glare
    lut = ",lutyuv=y='clip(val+(clip(val,%d,%d)*%.4f%+.2f)*clip((val-16)/8,0,1)+0.5,16,235)'" % (light[2], light[3], light[0] - 1, light[1]) if light else ""
    # older versions of ffmpeg still count the dropped frames and repeat the last one that often, hence the second trim
    fc = ["[0:v]fps=%s,%s[v0]" % (rate, look),
          "[1:v]trim=start_frame=%d,setpts=PTS-STARTPTS,scale=%d:%d:flags=lanczos,fps=%s,trim=end_frame=%d,format=yuv420p%s,setsar=1[v1]"
          % (drop, w, h, rate, max(1, round((nframes - drop) * fps / nfps)), lut),
          "[v0][v1]concat=n=2:v=1:a=0[v]"]
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", old, "-i", new]
    a0, a1 = has_audio(old), has_audio(new)
    amap = []
    if a0 or a1:
        fmt = "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo"
        fc.append(("[0:a]%s,apad=whole_dur=%.5f[a0]" % (fmt, frames / fps)) if a0 else ("anullsrc=r=48000:cl=stereo,atrim=duration=%.5f[a0]" % (frames / fps)))
        # the new audio fades in over 30 ms so that there is no click at the seam
        fc.append(("[1:a]atrim=start=%.5f,asetpts=PTS-STARTPTS,%s,afade=t=in:d=0.03[a1]" % (cut, fmt)) if a1
                  else ("anullsrc=r=48000:cl=stereo,atrim=duration=%.5f[a1]" % ((nframes - drop) / nfps)))
        fc.append("[a0][a1]concat=n=2:v=0:a=1[a]")
        amap = ["-map", "[a]", *AAC]
    # the notes about the colors get lost here in older versions of ffmpeg, and the next extension would take them for other ones
    sh(cmd + ["-filter_complex", ";".join(fc), "-map", "[v]"] + amap + ["-c:v", "libx264", "-crf", "14", "-preset", "medium", "-pix_fmt", "yuv420p", *BT709,
                                                                     "-movflags", "+faststart", dst])
    return dst


def extend(a):
    """Extends a finished video: its last frame becomes the start image of a new segment, which is then appended to the video.
    In the end, the target folder holds only the joined video, with the new segment on its own under <out>/parts/."""
    if not shutil.which("ffmpeg"):
        die("ffmpeg is missing on this computer (%s)" % gtconfig.ffmpeg_hint())
    if not os.path.isfile(a.video):
        die("Video not found: " + a.video)
    if a.ref or a.ref_video or a.ref_audio or a.keyframe or a.control or a.model == "h3-ref":
        die("extend takes only the video and a prompt (models ltx, ltx-uncensored, h3), no references or control videos")
    if getattr(a, "loop", False):
        die("--loop is not available when extending (a loop is made with t2v, i2v or flf2v)")
    w, h, fps, frames = probe(a.video)
    work = tempfile.mkdtemp(prefix="extend_")
    look = bt709_vf(a.video, h, True)
    a.image = last_frame(a.video, frames, os.path.join(work, "last_frame.png"), look + "," + TO_RGB)
    # LTX picks up from the last frames of the video (8k+1 of them) so that the motion carries on. H3 only knows a start image.
    tail = 1 if a.model.startswith("h3") else max(1, (min(a.tail, frames) - 1) // 8 * 8 + 1)
    a.mp, a.aspect = round(w * h / 1e6, 3), min(ASPECTS, key=lambda k: abs(int(k.split(":")[0]) / int(k.split(":")[1]) - w / h))
    if not a.model.startswith("h3"):
        a.fps = min((24, 25, 48, 50), key=lambda f: abs(f - fps))
    miss = [] if a.dry_run else missing_models(a.model)
    if miss:
        die("Models for %s are missing in ComfyUI: %s" % (MODEL_NAMES[a.model], ", ".join(miss)))
    wf, seed = build("i2v", a)
    if a.model.startswith("h3"):
        # H3: set width and height explicitly, otherwise the megapixel path rounds to a different grid (864 instead of 832)
        node = by_title(wf, "H3 Video")["inputs"]
        node["width"], node["height"] = snap(w, 32), snap(h, 32)
    if not a.model.startswith("h3"):
        # LTX: exactly the size of the old video instead of rounding it again from aspect ratio and megapixels
        for n in wf.values():
            title = n.get("_meta", {}).get("title", "").lower()
            if n["class_type"] == "PrimitiveInt" and title in ("width", "height"):
                n["inputs"]["value"] = snap(w if title == "width" else h, 32)
        if tail > 1:
            # the end of the video as a short frame sequence instead of a single frame: the start image node also accepts several frames
            clip = os.path.join(work, "end.mp4")
            sh(["ffmpeg", "-v", "error", "-y", "-i", a.video, "-vf", "trim=start_frame=%d,setpts=PTS-STARTPTS,%s" % (frames - tail, look), "-an", "-crf", "8"] + ENC + BT709 + [clip])
            got = probe(clip)[3]
            if got != tail:
                print("Note: the end of the video could not be cut cleanly (%d instead of %d frames), only the last frame is used." % (got, tail))
                tail = 1
            else:
                first = next(k for k, n in wf.items() if n.get("_meta", {}).get("title") == "Load First Frame")
                wf[first] = {"class_type": "LoadVideo", "inputs": {"file": upload(clip)}, "_meta": {"title": "Load Tail Clip"}}
                wf["tail"] = {"class_type": "GetVideoComponents", "inputs": {"video": [first, 0]}, "_meta": {"title": "Tail Frames"}}
                for n in wf.values():
                    for k, v in n["inputs"].items():
                        if v == [first, 0] and n["class_type"] != "GetVideoComponents":
                            n["inputs"][k] = ["tail", 0]
    if a.dry_run:
        print(json.dumps(wf, indent=1, ensure_ascii=False))
        return
    print("%s extends: %s (%.1f s, %dx%d, %g fps), seed %s, plus %ss" % (MODEL_NAMES[a.model], os.path.basename(a.video), frames / fps, w, h, fps, seed, a.seconds), flush=True)
    parts = os.path.join(a.out, "parts")
    saved, secs = execute(wf, parts, a.timeout)
    new = next((f for f in saved if f.lower().endswith((".mp4", ".webm", ".mov", ".mkv"))), None)
    if not new:
        die("ComfyUI returned no video")
    print("Segment done after %ds, appending ..." % secs, flush=True)
    stem = os.path.splitext(os.path.basename(a.video))[0]
    m = re.search(r"_plus(\d+)(_\d{8}_\d{6})?$", stem)       # each further extension counts up: clip_plus1, clip_plus2 ... The time keeps several tries apart
    base, n = (stem[:m.start()], int(m.group(1)) + 1) if m else (stem, 1)
    hold = frozen_start(new) if tail == 1 else 0
    if hold:
        print("The new segment holds the start image for %d frames, these are dropped at the seam." % hold, flush=True)
    light = match_light(a.video, new, tail)
    if light:
        print("Brightness of the new segment matched to the end of the video: %+.1f %%" % light[4], flush=True)
    dst = join_videos(a.video, new, os.path.join(a.out, "%s_plus%d_%s.mp4" % (base, n, time.strftime("%Y%m%d_%H%M%S"))), drop=tail + hold, light=light)
    tw, th, tfps, tframes = probe(dst)
    print("Done: %.1f s (before %.1f s)" % (tframes / tfps, frames / fps))
    print("EXTEND " + json.dumps({"from_seconds": round(frames / fps, 2), "seconds": round(tframes / tfps, 2)}))
    print(os.path.abspath(dst))
    if a.free:
        post_json("/free", {"unload_models": True, "free_memory": True})
        print("VRAM on the GPU machine freed again.")


# ---------------------------------------------------------------- Edit video: selection across all frames

VSEL_LONG = 1280     # long edge at which SAM 3 tracks. During editing the mask is scaled to the render size anyway.
VSEL_FRAMES = 900    # SAM 3 does not track more frames than this in one piece (memory)
INK_HEX = "0xC8FF3D"


def mask_preview(video, mask, dst):
    """Preview: the video with the selection as a semi-transparent green area (to check before rendering)."""
    w, h, fps, _ = probe(video)
    fc = ("[1:v]scale=%d:%d:flags=bilinear,format=gray,lut=y=val*0.55[m];color=c=%s:s=%dx%d:r=%s[g];[g][m]alphamerge[ga];"
          "[0:v][ga]overlay=shortest=1,format=yuv420p[v]" % (w, h, INK_HEX, w, h, ("%.5f" % fps).rstrip("0").rstrip(".")))
    sh(["ffmpeg", "-v", "error", "-y", "-i", video, "-i", mask, "-filter_complex", fc, "-map", "[v]", "-an", "-c:v", "libx264", "-crf", "20",
        "-preset", "fast", "-pix_fmt", "yuv420p", "-movflags", "+faststart", dst])
    return dst


def mask_coverage(mask):
    """Share of the selected area on average and in the first frame (0 to 1), plus the bounding box of everything selected as (x, y, w, h) in fractions."""
    w, h, _, _ = probe(mask)
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", mask, "-vf", "format=gray,lut=y='if(gt(val,127),255,0)',signalstats,metadata=print:key=lavfi.signalstats.YAVG:file=-", "-f", "null", "-"],
                       **TEXT)
    ys = [float(x) / 255.0 for x in re.findall(r"YAVG=([0-9.]+)", r.stdout)]      # format=gray converts to the full range: black 0, white 255
    r = subprocess.run(["ffmpeg", "-v", "info", "-i", mask, "-vf", "format=gray,bbox=min_val=128", "-f", "null", "-"], **TEXT)
    boxes = [tuple(int(v) for v in m) for m in re.findall(r"x1:(\d+) x2:(\d+) y1:(\d+) y2:(\d+)", r.stderr)]
    box = None
    if boxes:
        x1, x2, y1, y2 = min(b[0] for b in boxes), max(b[1] for b in boxes), min(b[2] for b in boxes), max(b[3] for b in boxes)
        box = (x1 / w, y1 / h, (x2 - x1 + 1) / w, (y2 - y1 + 1) / h)
    return (sum(ys) / len(ys) if ys else 0.0), (ys[0] if ys else 0.0), box, sum(1 for y in ys if y > 0.0005), len(ys)


def vselect_graph(a, video, pos, neg, prefix, init=None):
    """Mask for every frame of a video: SAM 3 tracks what was clicked, described or detected as the main subject in the first frame."""
    wf = {"vid": {"class_type": "LoadVideo", "inputs": {"file": video}},
          "comp": {"class_type": "GetVideoComponents", "inputs": {"video": ["vid", 0]}}}
    what = a.what
    if what in ("subject", "background") and a.per_frame:
        # cut out each frame on its own: also finds a subject that enters the picture later, but the edges may flicker
        wf["bgm"] = {"class_type": "LoadBackgroundRemovalModel", "inputs": {"bg_removal_name": SELECTORS["bg"][2]}}
        wf["msk"] = {"class_type": "RemoveBackground", "inputs": {"bg_removal_model": ["bgm", 0], "image": ["comp", 0], "resolution": a.resolution}}
    else:
        wf["sam"] = {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": SELECTORS["sam"][2]}}
        wf["f0"] = {"class_type": "ImageFromBatch", "inputs": {"image": ["comp", 0], "batch_index": 0, "length": 1}}
        ins = {"images": ["comp", 0], "model": ["sam", 0], "detection_threshold": a.threshold, "max_objects": a.max_objects, "detect_interval": 1}
        if what in ("subject", "background"):
            wf["bgm"] = {"class_type": "LoadBackgroundRemovalModel", "inputs": {"bg_removal_name": SELECTORS["bg"][2]}}
            wf["det"] = {"class_type": "RemoveBackground", "inputs": {"bg_removal_model": ["bgm", 0], "image": ["f0", 0], "resolution": a.resolution}}
            ins["initial_mask"] = ["det", 0]
        elif init:
            wf["init"] = {"class_type": "LoadImage", "inputs": {"image": init}}
            wf["initm"] = {"class_type": "ImageToMask", "inputs": {"image": ["init", 0], "channel": "red"}}
            ins["initial_mask"] = ["initm", 0]
        elif pos:
            det = {"model": ["sam", 0], "image": ["f0", 0], "threshold": a.threshold, "refine_iterations": 2, "individual_masks": False, "positive_coords": json.dumps(pos)}
            if neg:
                det["negative_coords"] = json.dumps(neg)
            wf["det"] = {"class_type": "SAM3_Detect", "inputs": det}
            ins["initial_mask"] = ["det", 0]
        if a.text and what == "object":
            wf["txt"] = {"class_type": "CLIPTextEncode", "inputs": {"clip": ["sam", 1], "text": a.text}}
            ins["conditioning"] = ["txt", 0]
        wf["trk"] = {"class_type": "SAM3_VideoTrack", "inputs": ins}
        wf["msk"] = {"class_type": "SAM3_TrackToMask", "inputs": {"track_data": ["trk", 0], "object_indices": ""}}
    mask = ["msk", 0]
    if getattr(a, "invert", what == "background"):
        wf["inv"] = {"class_type": "InvertMask", "inputs": {"mask": mask}}
        mask = ["inv", 0]
    wf["img"] = {"class_type": "MaskToImage", "inputs": {"mask": mask}}
    wf["cv"] = {"class_type": "CreateVideo", "inputs": {"images": ["img", 0], "fps": ["comp", 2], "bit_depth": 8, "color_space": "sRGB", "chroma_subsampling": "auto", "codec": "none"}}
    wf["save"] = {"class_type": "SaveVideo", "inputs": {"video": ["cv", 0], "filename_prefix": prefix, "format": "auto", "codec": "auto"}}
    return wf


# ---------------------------------------------------------------- Edit video (vedit:begin)

VEDIT_LORAS = {"vfx": "minimax_h3_vfx_edit_v1.0_r128.safetensors", "style": "minimax_h3_style_transfer_v1.0_r64.safetensors",
               "swap": "h3_character_swap_v1.5.safetensors", "ltx": "edit_anything_v2_ltx2.5.safetensors",
               "ltx-angle": "LTX2.3-22B_IC-LoRA-CrossView-Prompt_v0.9_13700.safetensors",
               "warp": "MiniMax-H3_Ref2VA-LoRA-CrossView-Warp_v1_3500.safetensors",
               "ltx-fill": "ltx-2.3-22b-ic-lora-in-outpainting-0.9.safetensors",
               "clean": "ltx-2.5-22b-ic-lora-clean-plate-1.0.safetensors", "night": "ltx-2.5-22b-ic-lora-day-to-night-0.9.safetensors"}
VEDIT_TRIGGER = {"vfx": "vfx_edit:", "style": "style_transfer:", "ltx": "edit_anything:", "ltx-angle": "crossview.", "warp": "crossview"}
VEDIT_LORA_STRENGTH = {"warp": 0.8}       # default per engine, otherwise 1.0
MOGE_MODELS = ("moge_3_vitg_fp16.safetensors", "moge_3_vitl_fp16.safetensors", "moge_2_vitl_normal_fp16.safetensors")
# Engines. inpaint: H3 reference with Fun ControlNet Union (mask and source video), only the marked area is generated anew.
# vfx, style: H3 reference with LoRA, the source video guides frame by frame (MiniMaxH3AddGuide). ref, swap: the source video is <Video 1>.
# ltx: LTX-2.5 with the IC-LoRA Edit Anything v2.
# warp: H3 reference with the CrossView-Warp LoRA. MoGe estimates the geometry, the CrossViewWarp node rotates the video to the new camera
# (unknown spots magenta), the model fills them and renders the picture cleanly. The source video is <Video 1> here.
# clean, night: LTX-2.5 with the IC-LoRAs by Lightricks. Clean Plate clears people, vehicles and everything moving from the picture without a selection,
# day to night relights the scene. Neither has a trigger word: the prompt describes the result.
# matanyone: MatAnyone 2 cuts out the marked content with soft edges (hair, motion blur). mmaudio: MMAudio adds sound to the picture.
# recam: ReCamMaster (Wan 2.1, 1.3B) reshoots the scene with a camera move (pan, tilt, zoom, arc). Small (832x480, 81 frames at
# 16 frames per second), but a real move instead of a fixed new viewpoint.
# infinitetalk: InfiniteTalk (Wan 2.1 I2V 14B) moves mouth and facial expression of an existing video to match a new speech recording.
# void: VOID (CogVideoX) removes an object along with what it causes in the scene (shadows, reflections, what it bumps into). Small render size.
# ltx-fill: LTX with the In-/Outpainting IC-LoRA by Lightricks. The marked area is filled green (#66FF00) in the source video, the model
# paints it anew. The prompt describes only the new content, it also works without one.
VEDIT_ENGINES = {"ltx-foley": "LTX Foley", "ltx-fill": "LTX In-/Outpainting", "void": "VOID", "matanyone": "MatAnyone 2", "mmaudio": "MMAudio", "recam": "ReCamMaster", "infinitetalk": "InfiniteTalk", "warp": "MiniMax H3 CrossView", "clean": "LTX-2.5 Clean Plate", "night": "LTX-2.5 day to night", "inpaint": "MiniMax H3 Inpainting", "vfx": "MiniMax H3 VFX Edit", "ref": "MiniMax H3 reference", "style": "MiniMax H3 style transfer",
                 "swap": "MiniMax H3 character swap", "ltx": "LTX-2.5 Edit Anything", "ltx-angle": "LTX CrossView",
                 "seedvr2": "SeedVR2 7B", "film": "FILM", "rife": "RIFE 4.26", "raft": "Deflicker (RAFT)", "screen": "Greenscreen"}
# engine -> model pack that brings it (catalog/models.json)
VEDIT_PACKS = {"ltx-foley": "foley-ltx", "ltx-fill": "vedit-ltx", "void": "void", "matanyone": "matte", "mmaudio": "foley", "recam": "recam", "infinitetalk": "lipsync", "warp": "vedit-h3",
               "clean": "vedit-ltx", "night": "vedit-ltx", "ltx": "vedit-ltx", "inpaint": "h3-control", "vfx": "vedit-h3", "ref": "h3-ref", "style": "vedit-h3", "swap": "vedit-h3",
               "seedvr2": "upscale", "film": "interpolate", "rife": "interpolate", "raft": "deflicker"}
# type of edit -> (default engine, allowed engines, needs a selection, needs a prompt)
VEDIT_OPS = {
    # ltx-fill is not offered for Replace: it fills the spot cleanly with background but inserts nothing new, not even with CFG 3
    "replace": ("inpaint", ("inpaint", "ref", "ltx", "vfx"), True, True),
    # LTX In-/Outpainting removes as cleanly as H3 reference and three times as fast, Edit Anything needs the thing to be large and clearly visible, VOID leaves
    # traces of thin things. Without a selection, Clean Plate does the work (see vedit)
    "remove": ("ref", ("ref", "ltx-fill", "ltx", "inpaint", "vfx", "void", "clean"), True, False),
    "background": ("inpaint", ("inpaint", "ltx-fill"), False, True),
    "outpaint": ("inpaint", ("inpaint", "ltx-fill"), False, False),
    "edit": ("ltx", ("ltx", "vfx", "ref"), False, True),
    "restyle": ("style", ("style", "ref"), False, False),
    "swap": ("swap", ("swap",), False, False),
    "night": ("night", ("night",), False, False),
    "matte": ("matanyone", ("matanyone",), False, False),
    "screen": ("screen", ("screen",), False, False),      # fill a green area (or a marked one) with an image or video
    "foley": ("mmaudio", ("mmaudio", "ltx-foley"), False, False),
    "lipsync": ("infinitetalk", ("infinitetalk",), False, False),
    # ltx-angle (LTX CrossView) cannot be selected: the LoRA returned the video unchanged in tests. Its graph stays in the code for another attempt.
    "angle": ("warp", ("warp", "ref", "recam"), False, False),
    "upscale": ("seedvr2", ("seedvr2",), False, False),
    "interpolate": ("film", ("film", "rife"), False, False),
    "deflicker": ("raft", ("raft",), False, False),
}
# Without MiniMax H3 the next engine of the list takes over. For Remove that is never Clean Plate, it ignores the selection.
VEDIT_ORDER = {"remove": VEDIT_OPS["remove"][1][:-1]}
VEDIT_REFS = ("inpaint", "vfx", "ref", "style", "swap")         # engines that take reference images
VEDIT_PAINTERS = ("ltx-fill", "inpaint", "void")                # Remove: these paint after a description of the spot (--behind), the others follow an instruction
VEDIT_NAMES = {"replace": "Replace", "remove": "Remove", "background": "Background", "outpaint": "Extend frame", "edit": "Instruction",
               "restyle": "Style", "swap": "Swap character", "angle": "Camera angle", "upscale": "Upscale", "interpolate": "Frame interpolation",
               "deflicker": "Deflicker", "night": "Day to night", "matte": "Cut out", "foley": "Sound effects", "lipsync": "Lip sync",
               "screen": "Fill green screen"}
VEDIT_TOOLS = ("matanyone", "mmaudio", "recam", "infinitetalk", "ltx-foley", "screen")
# LTX Foley (Lightricks, V2A): the video stays frozen, only the audio track is denoised. Trained on LTX-2.3 dev at 960x544, up to 7 s.
LTX_FOLEY_LORA = "ltx-2.3-22b-lora-foley-v2a-1.0.safetensors"
LTX_FOLEY_FRAMES = 169
LTX_FOLEY_NEGATIVE = ("music, melody, song, singing, vocals, score, soundtrack, beat, instrumental backing, speech, dialogue, talking, narration, tinny, thin, "
                      "harsh, clipped, distorted, low bitrate, static, noise, room tone")
LTX_FOLEY_TAIL = " No speech is present. No music is present."
TALK_FILES = {"model": "Wan2_1-I2V-14B-480P_fp8_e4m3fn.safetensors", "talk": "Wan2_1-InfiniTetalk-Single_fp16.safetensors",
              "lora": "lightx2v_I2V_14B_480p_cfg_step_distill_rank64_bf16.safetensors", "wav2vec": "wav2vec2-chinese-base_fp16.safetensors",
              "clip_vision": "clip_vision_h.safetensors"}
TALK_SECONDS = 30
RECAM_MODEL = "Wan2_1_kwai_recammaster_1_3B_step20000_bf16.safetensors"
RECAM_CAMERAS = ("pan_right", "pan_left", "tilt_up", "tilt_down", "zoom_in", "zoom_out", "translate_up", "translate_down", "orbit_left", "orbit_right")
WAN_VAE = "Wan2_1_VAE_bf16.safetensors"
WAN_T5 = ("umt5_xxl_fp8_e4m3fn_scaled.safetensors", "umt5_xxl_fp16.safetensors")
WAN_NEGATIVE = ("色调艳丽，过曝，静态，细节模糊不清，字幕，风格，作品，画作，画面，静止，整体发灰，最差质量，低质量，JPEG压缩残留，丑陋的，残缺的，多余的手指，"
                "画得不好的手部，画得不好的脸部，畸形的，毁容的，形态畸形的肢体，手指融合，静止不动的画面，杂乱的背景，三条腿，背景人很多，倒着走")
MMAUDIO_FILES = {"mmaudio_model": "mmaudio_large_44k_v2_fp16.safetensors", "vae_model": "mmaudio_vae_44k_fp16.safetensors",
                 "synchformer_model": "mmaudio_synchformer_fp16.safetensors", "clip_model": "apple_DFN5B-CLIP-ViT-H-14-384_fp16.safetensors"}
MMAUDIO_NEGATIVE = "music, speech, voices, singing"
MMAUDIO_SECONDS = 30
BACKDROPS = {"green": "0x00b140", "blue": "0x0047bb", "black": "0x000000", "white": "0xffffff", "grey": "0x808080", "gray": "0x808080"}
VEDIT_LTX = ("ltx", "ltx-angle", "clean", "night", "ltx-fill")
VEDIT_NEGATIVE = {
    "clean": "people, person, human, man, woman, child, pedestrian, crowd, figure, silhouette, body parts, arms, hands, legs, car, vehicle, bicycle, "
             "motorcycle, moving objects, ghosting, blurry, distorted, worst quality",
    "night": "daytime, bright sunlight, blue sky, overexposed, worst quality, inconsistent motion, blurry, jittery, distorted",
}
VEDIT_H3 = ("inpaint", "vfx", "ref", "style", "swap", "warp")
VEDIT_UTIL = ("seedvr2", "film", "rife", "raft")
LTX_EDIT_FRAMES = 257
HDR_TRC = ("smpte2084", "arib-std-b67")
ENC = ["-c:v", "libx264", "-bf", "0", "-preset", "fast", "-pix_fmt", "yuv420p"]
AAC = ["-c:a", "aac", "-b:a", "384k", "-aac_pns", "0"]          # with less, or with its noise substitution, the encoder of ffmpeg makes a click now and then
BT709 = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv"]
TO_RGB = "scale=in_color_matrix=bt709:in_range=tv,format=gbrp"


def rate_str(fps):
    """Frame rate as text for ffmpeg, with the odd TV rates as a fraction."""
    for base in (24, 30, 48, 60, 120):
        if abs(fps - base * 1000 / 1001) < 0.005:
            return "%d000/1001" % base
    return ("%.5f" % fps).rstrip("0").rstrip(".")


def ff_has(name, _cache={}):
    if name not in _cache:
        r = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], **TEXT)
        _cache[name] = bool(re.search(r"\s%s\s" % re.escape(name), r.stdout))
    return _cache[name]


def is_still(path):
    return path.lower().endswith((".png", ".jpg", ".jpeg", ".webp"))


def bt709_vf(path, h, tell=False):
    """Filters that bring a video of the height h to 8 bit BT.709, whatever it was recorded in. HDR turns into normal contrast. tell: say so when that does not work."""
    j = json.loads(sh(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=color_transfer,color_space", "-of", "json", path]))["streams"][0]
    vf = []
    if j.get("color_transfer") in HDR_TRC:
        if ff_has("zscale"):
            # white paper has 203 cd/m2 in HDR. Up to faces the brightness stays, only the lights are compressed (hable makes everything darker)
            vf.append("zscale=t=linear:npl=203,format=gbrpf32le,zscale=p=bt709,tonemap=tonemap=mobius:desat=0,zscale=t=bt709:m=bt709:r=tv")
        elif tell:
            print("Note: the video was recorded in HDR. This ffmpeg lacks the zscale filter, so colors may look paler.")
    known = j.get("color_space") not in (None, "", "unknown")
    return ",".join(vf + ["scale=trunc(iw/2)*2:trunc(ih/2)*2:out_color_matrix=bt709:out_range=tv" + ("" if known or h < 720 else ":in_color_matrix=bt709"), "format=yuv420p", "setsar=1"])


def vsegment_cut(path, dst, start=0.0, seconds=None, limit=VSEL_FRAMES, audio=True, crf=10):
    """Cuts out the part of a video that is to be edited and brings it into a fixed form: rotated as displayed, constant frame rate,
    8 bit, BT.709. Above 32 frames per second, every second frame is kept. Returns (file, width, height, frame rate, frames, more_available)."""
    w, h, fps, total = probe(path)
    rate = fps / (2 if fps > 32 else 1)
    start = min(max(0.0, float(start or 0.0)), max(0.0, (total - 1) / fps))
    left = total / fps - start
    want = min(left, float(seconds)) if seconds else left
    dur = min(want, limit / rate)
    cmd = ["ffmpeg", "-v", "error", "-y"] + (["-ss", "%.5f" % start] if start else []) + ["-i", path, "-t", "%.5f" % dur, "-vf", "fps=%s,%s" % (rate_str(rate), bt709_vf(path, h, True)),
           "-frames:v", str(limit), "-crf", str(crf)] + ENC + BT709
    cmd += AAC if audio and has_audio(path) else ["-an"]
    sh(cmd + [dst])
    cw, ch, crate, n = probe(dst)
    if n < 1:
        die("No frame could be read from the video.")
    return dst, cw, ch, crate, n, want > dur + 0.5 / rate


def track_mask(a, seg, work):
    """Mask video (white = selected) for a trimmed video: same number of frames, long edge at most VSEL_LONG.
    a.frame is the frame that was marked. If it is not at the start, tracking runs forward and backward from there."""
    sw, sh_, fps, n = probe(seg)
    k = min(1.0, VSEL_LONG / max(sw, sh_))
    w, h = max(2, int(round(sw * k / 2)) * 2), max(2, int(round(sh_ * k / 2)) * 2)
    rate = rate_str(fps)
    src = os.path.join(work, "select_source.mp4")
    sh(["ffmpeg", "-v", "error", "-y", "-i", seg, "-an", "-vf", "scale=%d:%d:flags=lanczos,setsar=1" % (w, h), "-crf", "12"] + ENC + BT709 + [src])
    pos, neg = ([{"x": int(round(p["x"] * w / sw)), "y": int(round(p["y"] * h / sh_))} for p in parse_points(t)] for t in (a.points, a.exclude))
    what = a.what or "subject"
    if (pos or a.text or a.init) and what == "subject":
        what = "object"
    if what == "object" and not (pos or a.text or a.init):
        die("An object needs --points (click points), --text (description) or --init (mask image)")
    inv = (what == "background") != bool(a.invert)
    frame = min(max(0, int(a.frame or 0)), n - 1)
    init = None
    if a.init:
        if not os.path.isfile(a.init):
            die("Mask image not found: " + a.init)
        init = os.path.join(work, "select_start.png")
        sh(["ffmpeg", "-v", "error", "-y", "-i", a.init, "-vf", "scale=%d:%d:flags=bilinear,format=gray" % (w, h), "-frames:v", "1", "-update", "1", init])
    dst = os.path.join(work, "select_mask.mp4")
    enc = ["-an", "-crf", "12"] + ENC
    if a.static:
        # the marking applies unchanged to every frame (fixed camera, fixed area)
        if not init:
            die("--static needs --init (the mask image)")
        sh(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-framerate", rate, "-i", init, "-vf", "format=gray" + (",negate" if a.invert else ""), "-frames:v", str(n), "-r", rate] + enc + [dst])
        return dst
    b = argparse.Namespace(what=("subject" if what == "background" else what), text=a.text, per_frame=a.per_frame, threshold=a.threshold, max_objects=a.max_objects,
                           resolution=a.resolution, invert=inv)
    for kind in (["bg"] if what != "object" else []) + ([] if what != "object" and a.per_frame else ["sam"]):
        if not DRY and select_missing(kind):
            die("Missing in ComfyUI for the selection: " + SELECTORS[kind][2])
    stamp = time.strftime("%Y%m%d_%H%M%S")

    def run(clip, tag):
        wf = vselect_graph(b, upload(clip), pos, neg, "suprfox/vmask_%s_%s" % (stamp, tag), upload(init) if init else None)
        if DRY:
            print(json.dumps(wf, indent=1, ensure_ascii=False))
            sys.exit(0)
        saved, secs = execute(wf, os.path.join(work, "select_" + tag), a.timeout, quiet=True)
        return saved[0]
    print("Tracking the selection through %d frames ..." % n, flush=True)
    anchored = bool(pos or init) or (what != "object" and not a.per_frame)
    if not anchored or frame == 0:
        shutil.copyfile(run(src, "a"), dst)
        return dst
    parts = []
    back = os.path.join(work, "select_back.mp4")
    sh(["ffmpeg", "-v", "error", "-y", "-i", src, "-vf", "trim=end_frame=%d,reverse,setpts=N/(%s)/TB" % (frame + 1, rate), "-r", rate] + enc + [back])
    parts.append(run(back, "back"))
    if frame < n - 1:
        fwd = os.path.join(work, "select_forward.mp4")
        sh(["ffmpeg", "-v", "error", "-y", "-i", src, "-vf", "trim=start_frame=%d,setpts=N/(%s)/TB" % (frame, rate), "-r", rate] + enc + [fwd])
        parts.append(run(fwd, "forward"))
        # tracked backward, reversed again and without the marked frame, followed by the part tracked forward
        fc = "[0:v]reverse,trim=end_frame=%d,setpts=PTS-STARTPTS[a];[1:v]setpts=PTS-STARTPTS[b];[a][b]concat=n=2:v=1:a=0,setpts=N/(%s)/TB[v]" % (frame, rate)
    else:
        fc = "[0:v]reverse,setpts=N/(%s)/TB[v]" % rate
    cmd = ["ffmpeg", "-v", "error", "-y"]
    for f in parts:
        cmd += ["-i", f]
    sh(cmd + ["-filter_complex", fc, "-map", "[v]", "-r", rate] + enc + [dst])
    return dst


def vselect(a):
    """Creates a mask video for a video (white = selected, same frame rate and frame count as the chosen part): an object by click point,
    description or mask image, the main subject or the background. Plus a preview with a green area."""
    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            die("%s is missing on this computer (%s)" % (tool, gtconfig.ffmpeg_hint()))
    if not os.path.isfile(a.video):
        die("Video not found: " + a.video)
    work = tempfile.mkdtemp(prefix="vselect_")
    t0 = time.time()
    cut, sw, sh_, rate, n, more = vsegment_cut(a.video, os.path.join(work, "part.mp4"), a.start, a.seconds, VSEL_FRAMES, audio=False)
    if more:
        print("Note: only %d frames are tracked (%.1f s). Use --start and --seconds to choose a different part." % (n, n / rate))
    mask_tmp = track_mask(a, cut, work)
    os.makedirs(a.out, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    stem = os.path.splitext(os.path.basename(a.video))[0][:60]
    mask = os.path.join(a.out, "%s_mask_%s.mp4" % (stem, stamp))
    shutil.copyfile(mask_tmp, mask)
    mean, first, box, hit, total = mask_coverage(mask)
    if hit == 0:
        die("Nothing was found. Try a different click point, a different description or a lower threshold (--threshold 0.3).")
    prev = mask_preview(os.path.join(work, "select_source.mp4"), mask, os.path.join(a.out, "%s_mask_%s_preview.mp4" % (stem, stamp)))
    print("Done after %ds: %.1f %% of the picture selected on average, something found in %d of %d frames" % (time.time() - t0, mean * 100, hit, total))
    print("VSELECT " + json.dumps({"frames": total, "hit": hit, "mean": round(mean, 4), "fps": round(rate, 3)}))
    print(os.path.abspath(mask))
    print(os.path.abspath(prev))


def vedit_size(cw, ch, mp, m=32, lo=0.4):
    """Render size for a crop: at most mp megapixels, at least lo, on grid m. The aspect ratio may deviate by the grid."""
    area = min(max(cw * ch, lo * 1e6), mp * 1e6)
    k = math.sqrt(area / float(cw * ch))
    return snap(cw * k, m), snap(ch * k, m)


def vedit_rect(sw, sh_, box, mp, mode):
    """Crop that gets rendered, as (x, y, w, h) in video pixels. If the video is larger than the render size and the selection is
    small, only the area around the selection is rendered: that keeps the full sharpness of the original there."""
    full = (0, 0, sw, sh_)
    if mode == "off" or not box or (mode == "auto" and sw * sh_ <= 1.3 * mp * 1e6):
        return full
    if mode == "zoom" and box[2] * box[3] > 0.3:
        return full
    bx, by, bw, bh = box[0] * sw, box[1] * sh_, box[2] * sw, box[3] * sh_
    w, h = bw + 2 * max(48.0, bw * 0.35), bh + 2 * max(48.0, bh * 0.35)
    w, h = max(w, h / 2.0), max(h, w / 2.0)
    # zoom: the crop may be smaller than the render size and is enlarged to it (at most threefold). Small things then
    # appear large in the picture, which Edit Anything needs to touch them at all.
    k = math.sqrt(max(1.0, mp * 1e6 / (9.0 if mode == "zoom" else 1.0) / (w * h)))
    w, h = min(sw, w * k), min(sh_, h * k)
    if mode != "zoom" and w * h < mp * 1e6:
        if w >= sw:
            h = min(sh_, mp * 1e6 / w)
        elif h >= sh_:
            w = min(sw, mp * 1e6 / h)
    if w * h > 0.8 * sw * sh_:
        return full
    w, h = int(w) // 2 * 2, int(h) // 2 * 2
    x = int(min(max(0, bx + bw / 2 - w / 2), sw - w)) // 2 * 2
    y = int(min(max(0, by + bh / 2 - h / 2), sh_ - h)) // 2 * 2
    return x, y, w, h


def vedit_src_prep(cut, dst, rect, full, W, H, frames, pad=None):
    """Source for the model: crop, render size, padded to the grid length (the last frame is held).
    pad = (width, height, x, y): the source sits scaled down inside a larger canvas (extend frame)."""
    vf = []
    if rect != full:
        vf.append("crop=%d:%d:%d:%d" % (rect[2], rect[3], rect[0], rect[1]))
    if pad:
        vf += ["scale=%d:%d:flags=lanczos" % (pad[0], pad[1]), "pad=%d:%d:%d:%d:color=0x808080" % (W, H, pad[2], pad[3])]
    else:
        vf.append("scale=%d:%d:flags=lanczos" % (W, H))
    vf += ["setsar=1", "tpad=stop_mode=clone:stop=-1"]
    sh(["ffmpeg", "-v", "error", "-y", "-i", cut, "-an", "-vf", ",".join(vf), "-frames:v", str(frames), "-crf", "8"] + ENC + BT709 + [dst])
    return dst


def vedit_mask_prep(mask, dst, size, rect, full, W, H, frames, rate, grow, temporal=True, box=False):
    """Mask for the model: brought to the crop and render size, hard-thresholded, grown by grow pixels (negative: shrunk),
    also merged with the neighboring frames (absorbs tracking flicker) and padded to the grid length."""
    vf = ["scale=%d:%d:flags=bilinear" % size, "format=gray"]
    if rect != full:
        vf.append("crop=%d:%d:%d:%d" % (rect[2], rect[3], rect[0], rect[1]))
    cut = "lut=y='if(gt(val,127),255,0)'"
    grow = int(max(-64, min(96, grow)))
    f = max(1, -(-abs(grow) // 12))          # large radii on a downscaled image: same area, much faster
    vf += ["scale=%d:%d:flags=bilinear" % (max(2, W // f), max(2, H // f)), cut]
    step = "dilation" if grow > 0 else "erosion"
    vf += ["%s=coordinates=%d" % (step, 255 if i % 2 == 0 else 90) for i in range(int(round(abs(grow) / float(f))))]
    if f > 1:
        vf += ["scale=%d:%d:flags=bilinear" % (W, H), cut]
    if box:
        # Box around the selection instead of its outline (per frame): columns and rows that contain any selection, intersected.
        # An outline tells the inpainting what used to be there, and it then paints an object of that shape back in.
        # The strips are scaled down to a sixteenth; dilating twice and shrinking again closes gaps (two wheels, a frame in between).
        hit = "lut=y='if(gt(val,0),255,0)',dilation,dilation,erosion,erosion"
        vf.append("split[bx][by];[bx]scale=%d:4:flags=area,%s,scale=%d:%d:flags=neighbor[cx];[by]scale=4:%d:flags=area,%s,scale=%d:%d:flags=neighbor[cy];"
                  "[cx][cy]blend=all_mode=darken" % (max(4, W // 16), hit, W, H, max(4, H // 16), hit, W, H))
    if temporal and not is_still(mask):
        vf += ["tmix=frames=3:weights='1 1 1'", "lut=y='if(gt(val,40),255,0)'"]
    vf += ["setsar=1", "tpad=stop_mode=clone:stop=-1"]
    cmd = ["ffmpeg", "-v", "error", "-y"] + (["-loop", "1", "-framerate", rate_str(rate)] if is_still(mask) else []) + ["-i", mask]
    sh(cmd + ["-an", "-vf", ",".join(vf), "-frames:v", str(frames), "-r", rate_str(rate), "-crf", "10"] + ENC + [dst])
    return dst


def vedit_border_mask(dst, W, H, inner, frames, rate, overlap):
    """Mask for extend frame: everything outside the source is white, plus a margin of overlap pixels inward (the seam is generated anew there).
    There is no seam where the source touches the edge of the frame."""
    iw, ih, ix, iy = inner
    o = int(max(0, overlap))
    x0, y0 = ix + (o if ix else 0), iy + (o if iy else 0)
    x1, y1 = ix + iw - (o if ix + iw < W else 0), iy + ih - (o if iy + ih < H else 0)
    vf = "drawbox=x=%d:y=%d:w=%d:h=%d:color=black:t=fill,format=gray" % (x0, y0, max(2, x1 - x0), max(2, y1 - y0))
    sh(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=white:s=%dx%d:r=%s" % (W, H, rate_str(rate)), "-vf", vf, "-frames:v", str(frames), "-crf", "10"] + ENC + [dst])
    return dst


def vedit_composite(base, raw, matte, dst, rect, n, rate, blur, audio):
    """Inserts the model's result into the original: only where the mask is white, with a soft edge. Everything else stays the original
    at full resolution. audio: keep (audio of the original), new (audio of the model) or none."""
    x, y, cw, ch = rect
    mw = probe(matte)[0]
    sig = max(0.0, blur * cw / float(mw) / 2.0)
    fc = ("[1:v]scale=%d:%d:flags=lanczos:in_color_matrix=bt709:in_range=tv,format=gbrp[r];[2:v]scale=%d:%d:flags=bilinear,format=gray%s[m];[r][m]alphamerge[ra];"
          "[0:v]%s[b];[b][ra]overlay=%d:%d:format=gbrp:eof_action=repeat[o];[o]scale=out_color_matrix=bt709:out_range=tv,format=yuv420p[v]"
          % (cw, ch, cw, ch, (",gblur=sigma=%.2f" % sig) if sig >= 0.3 else "", TO_RGB, x, y))
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", base, "-i", raw, "-i", matte, "-filter_complex", fc, "-map", "[v]"]
    if audio == "keep" and has_audio(base):
        cmd += ["-map", "0:a:0", "-c:a", "copy"]
    elif audio == "new" and has_audio(raw):
        cmd += ["-map", "1:a:0", *AAC]
    else:
        cmd += ["-an"]
    sh(cmd + ["-frames:v", str(n), "-t", "%.5f" % (n / rate), "-r", rate_str(rate), "-crf", "12", "-movflags", "+faststart"] + ENC + BT709 + [dst])
    return dst


def vedit_finish(base, raw, dst, size, n, rate, audio):
    """Result without a mask: the model's video brought to the aspect ratio and length of the original, with the chosen audio."""
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", raw, "-i", base, "-map", "0:v:0"]
    if audio == "keep" and has_audio(base):
        cmd += ["-map", "1:a:0", "-c:a", "copy"]
    elif audio == "new" and has_audio(raw):
        cmd += ["-map", "0:a:0", *AAC]
    else:
        cmd += ["-an"]
    vf = "scale=%d:%d:flags=lanczos,setsar=1,setpts=N/(%s)/TB" % (size[0], size[1], rate_str(rate))
    sh(cmd + ["-vf", vf, "-frames:v", str(n), "-t", "%.5f" % (n / rate), "-r", rate_str(rate), "-crf", "12", "-movflags", "+faststart"] + ENC + BT709 + [dst])
    return dst


def vedit_h3(prompt, w, h, frames, seed, steps=None, refs=()):
    """Skeleton: MiniMax H3 reference (ref2va) with fixed size and length, reference images as <Picture 1> ..."""
    a = argparse.Namespace(prompt=prompt, seconds=5, turbo=False, seed=seed, aspect="16:9", mp=0.9, model="h3-ref", ref=list(refs), ref_video=None,
                           ref_audio=None, ref_video_audio=False, ref_size="match", steps=steps, control=None, keyframe=None, control_version=None)
    wf, seed = build_h3("t2v", a)
    by_title(wf, "H3 Video")["inputs"].update({"width": w, "height": h, "length": frames})
    for k, n in list(wf.items()):
        if n["class_type"] in ("ResolutionSelector", "ComfyMathExpression", "PrimitiveFloat"):
            wf.pop(k)
    return wf, seed


def vedit_h3_graph(a, eng, prompt, src, mask, w, h, frames, prefix, refs):
    """H3 graph for one engine. src and mask are the names of the uploaded videos (render size, grid length)."""
    wf, seed = vedit_h3(prompt, w, h, frames, a.seed, a.steps, refs)
    key = {id(n): k for k, n in wf.items()}
    h3 = key[id(by_title(wf, "H3 Video"))]
    unet = next(k for k, n in wf.items() if n["class_type"] == "UNETLoader")
    vae = next(k for k, n in wf.items() if n["class_type"] == "VAELoader" and "video_vae" in n["inputs"]["vae_name"])
    model, cond = [unet, 0], [h3, 0]
    wf["src"] = {"class_type": "LoadVideo", "inputs": {"file": src}, "_meta": {"title": "Source Video"}}
    wf["srcc"] = {"class_type": "GetVideoComponents", "inputs": {"video": ["src", 0]}}
    if eng in VEDIT_LORAS:
        wf["elora"] = {"class_type": "LoraLoaderModelOnly", "inputs": {"model": model, "lora_name": VEDIT_LORAS[eng], "strength_model": a.lora_strength}}
        model = ["elora", 0]
    if eng == "inpaint":
        have = [] if DRY else options("ModelPatchLoader", "name")
        patch = next((f for f in H3_CONTROL.values() if f in have), H3_CONTROL["2"])
        if not DRY and patch not in have:
            die("The H3 control model is missing in ComfyUI: model_patches/" + patch)
        wf["mv"] = {"class_type": "LoadVideo", "inputs": {"file": mask}, "_meta": {"title": "Mask Video"}}
        wf["mvc"] = {"class_type": "GetVideoComponents", "inputs": {"video": ["mv", 0]}}
        wf["m0"] = {"class_type": "ImageToMask", "inputs": {"image": ["mvc", 0], "channel": "red"}}
        wf["m1"] = {"class_type": "ThresholdMask", "inputs": {"mask": ["m0", 0], "value": 0.5}}
        wf["ctlpatch"] = {"class_type": "ModelPatchLoader", "inputs": {"name": patch}}
        wf["ctl"] = {"class_type": "MiniMaxH3FunControlNetApply", "_meta": {"title": "Inpaint"}, "inputs": {
            "model": model, "model_patch": ["ctlpatch", 0], "vae": [vae, 0], "strength": a.strength, "start_percent": 0.0, "end_percent": 1.0,
            "mask": ["m1", 0], "source_video": ["srcc", 0]}}
        model = ["ctl", 0]
    elif eng in ("vfx", "style"):
        # the source video guides frame by frame: anchored as a clip from frame 0. Without a reference image the original workflow uses a plain
        # text encoder, an empty latent, a silent audio track on the guide and a sigma shift: in a comparison (same seed) no visible difference.
        lat = [h3, 1]
        wf["guide"] = {"class_type": "MiniMaxH3AddGuide", "_meta": {"title": "Source Guide"}, "inputs": {
            "positive": cond, "latent": lat, "vae": [vae, 0], "image": ["srcc", 0], "frame_idx": 0}}
        cond = ["guide", 0]
    elif eng == "warp":
        # new camera: MoGe measures depth, CrossViewWarp rotates the video there. The warp guides frame by frame, the original is <Video 1>.
        have = [] if DRY else options("LoadMoGeModel", "model_name")
        moge = next((f for f in MOGE_MODELS if f in have), MOGE_MODELS[0])
        if not DRY and moge not in have:
            die("The MoGe depth model is missing in ComfyUI: geometry_estimation/" + MOGE_MODELS[0])
        if not DRY and not node_exists("CrossViewWarp"):
            die("The custom node ComfyUI-CrossViewWarp is missing in ComfyUI.")
        az, el, dist = a.azimuth, a.elevation, a.distance
        az2 = az if a.azimuth_end is None else a.azimuth_end
        el2 = el if a.elevation_end is None else a.elevation_end
        moving = (az2, el2) != (az, el)
        wf["mogem"] = {"class_type": "LoadMoGeModel", "inputs": {"model_name": moge}}
        wf["moge"] = {"class_type": "MoGeInference", "_meta": {"title": "Geometry"}, "inputs": {
            "moge_model": ["mogem", 0], "image": ["srcc", 0], "resolution_level": 9, "fov_x_degrees": 0.0, "batch_size": 4, "force_projection": True,
            "apply_mask": True, "refine_steps": 3}}
        wf["warp"] = {"class_type": "CrossViewWarp", "_meta": {"title": "Camera Warp"}, "inputs": {
            "frames": ["srcc", 0], "moge_geometry": ["moge", 0], "azimuth": az, "elevation": el, "distance": dist, "hfov": 0.0, "vertical_shift": 0.0,
            "depth_ratio": 6.0, "smooth_depth": False, "invert_depth": False, "roll_lock": True, "pivot_override": False, "pivot_x": 0.0, "pivot_y": 0.0,
            "pivot_z": 1.05, "use_keyframes": moving, "frame_count": 0, "interp_motion": "ease_in_out", "interpolation": "linear", "keep_source_aim": True,
            "keyframes": json.dumps([{"f": 1, "az": az, "el": el, "dist": dist}, {"f": frames, "az": az2, "el": el2, "dist": dist}]) if moving else "",
            "preview_size": 512, "frame_index": 1, "scale_smooth": 0}}
        wf["guide"] = {"class_type": "MiniMaxH3AddGuide", "_meta": {"title": "Warp Guide"}, "inputs": {
            "positive": cond, "latent": [h3, 1], "vae": [vae, 0], "image": ["warp", 0], "frame_idx": 0}}
        cond = ["guide", 0]
        wf[h3]["inputs"]["ref_videos.ref_video_0"] = ["srcc", 0]
        # the LoRA's original workflow uses sigma shift 12 (image) and 3 (audio)
        wf["shift"] = {"class_type": "MiniMaxH3SigmaShift", "inputs": {"model": model, "shift_video": 12.0, "shift_audio": 3.0}}
        model = ["shift", 0]
        # With --turbo, the reference model's 8-step LoRA runs as in the original workflow. The default is 20 steps without turbo: equally good in a test
        # (December 2026). Turbo is almost twice as fast (3 s at 0.5 MP: 193 s instead of 350 s), but for H3 video turbo is deliberately not the default.
        if getattr(a, "turbo", False) and (DRY or H3_REF_TURBO in options("LoraLoaderModelOnly", "lora_name")):
            wf["tlora"] = {"class_type": "LoraLoaderModelOnly", "inputs": {"model": [unet, 0], "lora_name": H3_REF_TURBO, "strength_model": 1.0}}
            wf["elora"]["inputs"]["model"] = ["tlora", 0]
            for n in wf.values():
                if n["class_type"] == "BasicScheduler":
                    n["inputs"]["steps"] = a.steps or 8
        if getattr(a, "keep_warp", False):
            wf["warpcv"] = {"class_type": "CreateVideo", "inputs": {"images": ["warp", 0], "fps": 24.0, "bit_depth": 8, "color_space": "sRGB", "chroma_subsampling": "auto", "codec": "none"}}
            wf["warpsave"] = {"class_type": "SaveVideo", "inputs": {"video": ["warpcv", 0], "filename_prefix": prefix + "_warp", "format": "auto", "codec": "auto"}}
    else:
        wf[h3]["inputs"]["ref_videos.ref_video_0"] = ["srcc", 0]         # ref, swap: the source video is <Video 1>
    for n in wf.values():
        if n["class_type"] in ("BasicScheduler", "BasicGuider"):
            n["inputs"]["model"] = model
        if n["class_type"] == "BasicGuider":
            n["inputs"]["conditioning"] = cond
    by_title(wf, "Save Video")["inputs"]["filename_prefix"] = prefix
    return wf, seed


def vedit_ltx_graph(a, eng, prompt, src, w, h, frames, rate, prefix, mask=None):
    """LTX-2.5 with IC-LoRA: the source video acts as a guide, the prompt says what changes. Two stages (half size, then doubled)."""
    seed = a.seed if a.seed is not None else random.randrange(1, 2**48)
    b = argparse.Namespace(prompt=prompt, negative=getattr(a, "negative_used", "") or "", fps=rate, lora_strength=a.lora_strength, seed=seed, layout_strength=1.0, ref_strength=1.0)
    wf = layout_graph(b, src, [], w, h, frames, prefix)
    by_title(wf, "IC-LoRA")["inputs"]["lora_name"] = VEDIT_LORAS[eng]
    if a.cfg and a.cfg != 1:
        by_title(wf, "Stage1 Guider")["inputs"]["cfg"] = a.cfg       # gives the prompt more weight in the first stage when an instruction does not take effect
    # the second stage gets the source video at full render size as a guide (half is enough for the layout, here the details count)
    half = by_title(wf, "Resize Layout")
    wf["resize2"] = {"class_type": "ResizeImageMaskNode", "_meta": {"title": "Resize Source Full"}, "inputs": dict(half["inputs"], **{"resize_type.width": w, "resize_type.height": h})}
    by_title(wf, "Stage2 Layout Guide")["inputs"]["image"] = ["resize2", 0]
    if eng == "night" and not a.cfg:
        by_title(wf, "Stage1 Guider")["inputs"]["cfg"] = 3.0       # the model card uses CFG 3 to 4: only then does it get really dark
    if eng in ("ltx", "night"):
        # Edit Anything: the second stage refines the result of the first and therefore gets that as its guide. With the source video as a
        # guide it paints back everything the first stage changed (measured: the removed bicycle was back).
        key = {id(n): k for k, n in wf.items()}
        vae = key[id(by_title(wf, "Load VAE - Video"))]
        wf["s1dec"] = {"class_type": "VAEDecodeTiled", "_meta": {"title": "Stage1 Result"}, "inputs": {
            "samples": [key[id(by_title(wf, "Stage1 Crop"))], 2], "vae": [vae, 0], **decode_tiles()}}
        wf["resize2"]["inputs"]["input"] = ["s1dec", 0]
        sampler = by_title(wf, "Stage2 Sampler")["inputs"]
        wf[sampler["sigmas"][0]]["inputs"]["sigmas"] = "0.85, 0.7250, 0.4219, 0.0"
    if eng == "ltx-fill":
        # Stage 1 sees the source video with the area filled green. Stage 2 refines: its guide is the result of the first stage, but outside the
        # selection the sharp original (softly blended), so that the edges match the original.
        key = {id(n): k for k, n in wf.items()}
        vae = key[id(by_title(wf, "Load VAE - Video"))]
        halfk = key[id(half)]
        wf["mv"] = {"class_type": "LoadVideo", "inputs": {"file": mask}, "_meta": {"title": "Mask Video"}}
        wf["mvc"] = {"class_type": "GetVideoComponents", "inputs": {"video": ["mv", 0]}}
        wf["mhalf"] = {"class_type": "ResizeImageMaskNode", "inputs": dict(half["inputs"], input=["mvc", 0])}
        wf["m0h"] = {"class_type": "ImageToMask", "inputs": {"image": ["mhalf", 0], "channel": "red"}}
        wf["m1h"] = {"class_type": "ThresholdMask", "inputs": {"mask": ["m0h", 0], "value": 0.5}}
        wf["m0"] = {"class_type": "ImageToMask", "inputs": {"image": ["mvc", 0], "channel": "red"}}
        wf["m1"] = {"class_type": "ThresholdMask", "inputs": {"mask": ["m0", 0], "value": 0.5}}
        wf["fillpre"] = {"class_type": "LTXVInpaintPreprocess", "_meta": {"title": "Green Fill"}, "inputs": {"images": [halfk, 0], "mask": ["m1h", 0]}}
        by_title(wf, "Stage1 Layout Guide")["inputs"]["image"] = ["fillpre", 0]
        wf["s1dec"] = {"class_type": "VAEDecodeTiled", "_meta": {"title": "Stage1 Result"}, "inputs": {
            "samples": [key[id(by_title(wf, "Stage1 Crop"))], 2], "vae": [vae, 0], **decode_tiles()}}
        wf["s1up"] = {"class_type": "ResizeImageMaskNode", "inputs": dict(half["inputs"], **{"input": ["s1dec", 0], "resize_type.width": w, "resize_type.height": h})}
        src_full = dict(wf["resize2"]["inputs"])
        wf["srcfull"] = {"class_type": "ResizeImageMaskNode", "inputs": src_full}
        wf["s1blend"] = {"class_type": "LTXVLaplacianPyramidBlend", "_meta": {"title": "Blend With Source"}, "inputs": {
            "image_a": ["s1up", 0], "image_b": ["srcfull", 0], "mask": ["m1", 0], "trim_to_shortest": True, "mask_low_res_dilation": 3}}
        wf["resize2"]["inputs"]["input"] = ["s1blend", 0]
        sampler = by_title(wf, "Stage2 Sampler")["inputs"]
        wf[sampler["sigmas"][0]]["inputs"]["sigmas"] = "0.7250, 0.4219, 0.0"
    return wf, seed


def vedit_extra_installed():
    """Which engines from the custom nodes are ready to use (nodes loaded, models present). For the web UI."""
    cache = {}

    def has(node, field, *names):
        if (node, field) not in cache:
            try:
                cache[(node, field)] = options(node, field)
            except (SystemExit, Exception):
                cache[(node, field)] = []
        return all(n in cache[(node, field)] for n in names)

    wan = has("WanVideoVAELoader", "model_name", WAN_VAE) and any(has("CLIPLoader", "clip_name", f) for f in WAN_T5)
    return {
        "void": all(has(node, field, name) for node, field, name in VOID_FILES) and node_exists("VOIDInpaintConditioning"),
        "matanyone": node_exists("MatAnyone2"),
        "screen": node_exists("SuprfoxScreenFill"),
        "mmaudio": node_exists("SuprfoxMMAudioSampler") and has("MMAudioModelLoader", "mmaudio_model", MMAUDIO_FILES["mmaudio_model"])
                   and has("MMAudioFeatureUtilsLoader", "vae_model", MMAUDIO_FILES["vae_model"])
                   and has("MMAudioFeatureUtilsLoader", "synchformer_model", MMAUDIO_FILES["synchformer_model"])
                   and has("MMAudioFeatureUtilsLoader", "clip_model", MMAUDIO_FILES["clip_model"]),
        "recam": wan and has("WanVideoModelLoader", "model", RECAM_MODEL) and node_exists("WanVideoReCamMasterCameraEmbed"),
        "infinitetalk": wan and node_exists("SuprfoxWav2VecHidden") and has("WanVideoModelLoader", "model", TALK_FILES["model"]) and has("MultiTalkModelLoader", "model", TALK_FILES["talk"])
                        and has("WanVideoLoraSelect", "lora", TALK_FILES["lora"]) and has("Wav2VecModelLoader", "model", TALK_FILES["wav2vec"])
                        and has("CLIPVisionLoader", "clip_name", TALK_FILES["clip_vision"]),
        "ltx-foley": has("LoraLoaderModelOnly", "lora_name", LTX_FOLEY_LORA) and node_exists("LTXVSetAudioVideoMaskByTime") and node_exists("MultimodalGuider"),
        "warp_nodes": node_exists("CrossViewWarp") and any(has("LoadMoGeModel", "model_name", f) for f in MOGE_MODELS)}


def vedit_installed():
    """All engines for editing videos: {engine: ready to use or not}."""
    def have(node, field):          # a node pack that is not installed must not hide the tools that work without it
        return options(node, field) if node_exists(node) else []
    loras, ic, interp = have("LoraLoaderModelOnly", "lora_name"), have("LTXICLoRALoaderModelOnly", "lora_name"), have("FrameInterpolationModelLoader", "model_name")
    h3ref, ltx = not [m for m in missing_models("h3-ref") if m != H3_LORA], not missing_models("ltx")
    eng = {"inpaint": h3ref and any(f in have("ModelPatchLoader", "name") for f in H3_CONTROL.values()), "ref": h3ref, "seedvr2": not upscale_missing("seedvr2"),
           "raft": any("raft" in f.lower() for f in have("OpticalFlowLoader", "model_name")), "film": "film_net_fp16.safetensors" in interp, "rife": "rife_v4.26.safetensors" in interp}
    for k, f in VEDIT_LORAS.items():
        eng[k] = (ltx and f in ic) if k in VEDIT_LTX else (h3ref and f in loras)
    extra = vedit_extra_installed()
    eng["warp"] = eng.get("warp") and extra.pop("warp_nodes")
    eng.update(extra)
    return {k: bool(v) for k, v in eng.items()}


def vedit_default(op, refs=False, ready=None, painter=False):
    """The engine for a type of edit when none is chosen: the best one that is ready. ready: result of vedit_installed(), None = nothing known (dry run).
    painter: only engines that use --behind."""
    order = list(dict.fromkeys(VEDIT_ORDER.get(op) or VEDIT_OPS[op][:1] + VEDIT_OPS[op][1]))
    if refs and VEDIT_OPS[op][0] in VEDIT_REFS + VEDIT_LTX:
        order = [e for e in order if e in VEDIT_REFS] or order
    if painter:
        order = [e for e in order if e in VEDIT_PAINTERS]
    if ready is None:
        return order[0] if painter else VEDIT_OPS[op][0]
    # nothing there: name an engine without MiniMax H3 if there is one, its pack is much smaller
    return next((e for e in order if ready.get(e)), next((e for e in order if e not in VEDIT_H3), order[0]))


def vedit_void_masks(mask_c, quad, comp, ring):
    """From the mask (white = remove) come the four-level mask for VOID (black = remove, gray = affected by the object, white = stays) and
    the mask for compositing (white = everything VOID was allowed to touch)."""
    sig = max(2.0, ring / 2.5)
    fq = ("[0:v]format=gray,lut=y='if(gt(val,127),255,0)',split[m][n];[n]gblur=sigma=%.1f,lut=y='if(gt(val,12),128,0)'[r];"
          "[m][r]blend=all_mode=lighten,negate[q]" % sig)
    fk = "[0:v]format=gray,lut=y='if(gt(val,127),255,0)',gblur=sigma=%.1f,lut=y='if(gt(val,12),255,0)'[c]" % sig
    sh(["ffmpeg", "-v", "error", "-y", "-i", mask_c, "-filter_complex", fq, "-map", "[q]", "-crf", "4"] + ENC + BT709 + [quad])
    sh(["ffmpeg", "-v", "error", "-y", "-i", mask_c, "-filter_complex", fk, "-map", "[c]", "-crf", "8"] + ENC + BT709 + [comp])
    return quad, comp


def vedit_void_graph(a, prompt, src, quad, w, h, frames, rate, prefix):
    """VOID: the first pass removes, the second works with noise that follows the motion of the first and keeps the result steadier."""
    # The model needs an even number of latents, and then the decoder also makes four frames of the first one, which stands for a single frame.
    # Without cutting three of them off everything comes too late, with a moving camera that shows as a break at the edge.
    on_time = lambda src: {"class_type": "ImageFromBatch", "inputs": {"image": [src, 0], "batch_index": 3, "length": frames}}
    seed = a.seed if a.seed is not None else random.randrange(1, 2**48)
    steps = a.steps or 30
    cfg = a.cfg if a.cfg else 6.0
    wf = {"src": {"class_type": "LoadVideo", "inputs": {"file": src}, "_meta": {"title": "Source Video"}},
          "srcc": {"class_type": "GetVideoComponents", "inputs": {"video": ["src", 0]}},
          "qv": {"class_type": "LoadVideo", "inputs": {"file": quad}, "_meta": {"title": "Quadmask Video"}},
          "qvc": {"class_type": "GetVideoComponents", "inputs": {"video": ["qv", 0]}},
          "q0": {"class_type": "ImageToMask", "inputs": {"image": ["qvc", 0], "channel": "red"}},
          "quad": {"class_type": "VOIDQuadmaskPreprocess", "inputs": {"mask": ["q0", 0], "dilate_width": 0}},
          "clip": {"class_type": "CLIPLoader", "inputs": {"clip_name": "t5xxl_fp16.safetensors", "type": "cogvideox", "device": "default"}},
          "vae": {"class_type": "VAELoader", "inputs": {"vae_name": "cogvideox_vae.safetensors"}},
          "pos": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["clip", 0], "text": prompt}, "_meta": {"title": "Prompt"}},
          "neg": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["clip", 0], "text": getattr(a, "negative", None) or ""}, "_meta": {"title": "Negative Prompt"}},
          "cond": {"class_type": "VOIDInpaintConditioning", "inputs": {"positive": ["pos", 0], "negative": ["neg", 0], "vae": ["vae", 0], "video": ["srcc", 0], "quadmask": ["quad", 0],
                                                                    "width": w, "height": h, "length": frames, "batch_size": 1}},
          "u1": {"class_type": "UNETLoader", "inputs": {"unet_name": "void_pass1.safetensors", "weight_dtype": "default"}},
          "s1": {"class_type": "BasicScheduler", "inputs": {"model": ["u1", 0], "scheduler": "simple", "steps": steps, "denoise": 1.0}},
          "g1": {"class_type": "CFGGuider", "inputs": {"model": ["u1", 0], "positive": ["cond", 0], "negative": ["cond", 1], "cfg": cfg}},
          "vs1": {"class_type": "VOIDSampler", "inputs": {}},
          "n1": {"class_type": "RandomNoise", "inputs": {"noise_seed": seed}},
          "p1": {"class_type": "SamplerCustomAdvanced", "_meta": {"title": "Pass 1"}, "inputs": {"noise": ["n1", 0], "guider": ["g1", 0], "sampler": ["vs1", 0], "sigmas": ["s1", 0],
                                                                                              "latent_image": ["cond", 2]}},
          "d1": {"class_type": "VAEDecode", "inputs": {"samples": ["p1", 0], "vae": ["vae", 0]}},
          "f1": on_time("d1")}
    last = "f1"
    if a.passes >= 2:
        raft = "raft_large_C_T_SKHT_V2-ff5fadd5.safetensors"
        wf.update({
            "of": {"class_type": "OpticalFlowLoader", "inputs": {"model_name": raft}},
            "wn": {"class_type": "VOIDWarpedNoise", "inputs": {"optical_flow": ["of", 0], "video": ["f1", 0], "width": w, "height": h, "length": frames, "batch_size": 1}},
            "n2": {"class_type": "VOIDWarpedNoiseSource", "inputs": {"warped_noise": ["wn", 0]}},
            "u2": {"class_type": "UNETLoader", "inputs": {"unet_name": "void_pass2.safetensors", "weight_dtype": "default"}},
            "s2": {"class_type": "BasicScheduler", "inputs": {"model": ["u2", 0], "scheduler": "simple", "steps": steps, "denoise": 1.0}},
            "g2": {"class_type": "CFGGuider", "inputs": {"model": ["u2", 0], "positive": ["cond", 0], "negative": ["cond", 1], "cfg": cfg}},
            "vs2": {"class_type": "VOIDSampler", "inputs": {}},
            "p2": {"class_type": "SamplerCustomAdvanced", "_meta": {"title": "Pass 2"}, "inputs": {"noise": ["n2", 0], "guider": ["g2", 0], "sampler": ["vs2", 0], "sigmas": ["s2", 0],
                                                                                                "latent_image": ["cond", 2]}},
            "d2": {"class_type": "VAEDecode", "inputs": {"samples": ["p2", 0], "vae": ["vae", 0]}},
            "f2": on_time("d2")})
        last = "f2"
    wf["cv"] = {"class_type": "CreateVideo", "inputs": {"images": [last, 0], "fps": float(rate), "bit_depth": 8, "color_space": "sRGB", "chroma_subsampling": "auto", "codec": "none"}}
    wf["save"] = {"class_type": "SaveVideo", "inputs": {"video": ["cv", 0], "filename_prefix": prefix, "format": "auto", "codec": "auto"}}
    return wf, seed


def vedit_prompt(a, op, eng, has_ref):
    """Builds the prompt for the engine: the LoRA's trigger word, reference to source video and reference image, a sensible default without text."""
    text = re.sub(r"\s+", " ", a.prompt or "").strip()
    thing = (a.text or "").strip()
    trig = VEDIT_TRIGGER.get(eng)
    if trig and text.lower().startswith(trig.rstrip(":.").lower()):
        return text                                   # already written in the LoRA's format
    if eng == "clean":
        # the LoRA takes no instructions: the prompt describes the empty scene, unwanted things are additionally named
        gone = thing or (text if (text and not getattr(a, "rewritten", False) and len(text.split()) <= 6) else "")
        gone = re.sub(r"^(?:(?:remove|delete|erase)\s+)?(?:(?:the|an?)\s+)?", "", gone, flags=re.I).rstrip(".")
        if gone:
            a.negative_used = gone + ", " + VEDIT_NEGATIVE["clean"]
        base = ("An empty clean plate of the exact same location: identical background, environment, structures and lighting as the source video, "
                "with no people, no humans, no figures, and no body parts such as arms, hands or legs anywhere in the frame.")
        if getattr(a, "rewritten", False):
            return text
        if text and not gone:
            base = text.rstrip(".") + "."
        return base + (" No %s anywhere in the frame." % gone if gone else "") + " Static photorealistic footage, natural light, high detail."
    behind = re.sub(r"\s+", " ", getattr(a, "behind", None) or "").strip()
    if eng == "void":
        # VOID reads the prompt as a description of the scene as it looks without the object
        return behind or (text if (text and getattr(a, "rewritten", False)) else "The same scene, empty and clean where the object was, with a natural continuous background.")
    if op == "remove":
        what = text or (thing and "the " + thing) or "the marked object"
        what = re.sub(r"^(remove|delete|erase)\s+", "", what, flags=re.I).rstrip(".")
        if eng == "ltx":
            return "edit_anything: Remove %s." % what
        if eng == "vfx":
            return "vfx_edit: Remove %s from the scene and fill the area with the matching background, while preserving everything else exactly." % what
        if eng == "ref":
            return ("Edit <Video 1>. Remove %s from the scene and show what is behind it. Keep everything else exactly the same: the motion, the timing, "
                    "the camera, the lighting and all other people and objects." % what)
        # inpainting: the text names what should go and therefore must not be the prompt (otherwise the model paints exactly that back in).
        # Only a description of the background gets through, from --behind or written by the language model.
        return behind or (text if (text and getattr(a, "rewritten", False)) else "Clean, empty background that continues the surrounding scene seamlessly. No object, no person, no text.")
    if eng == "ltx":
        if op == "replace" and thing and not re.match(r"(replace|add|remove|restyle)\b", text, re.I):
            return "edit_anything: Replace the %s with %s." % (thing, text.rstrip("."))
        return "edit_anything: " + text
    if eng in ("vfx", "ref") and has_ref and op in ("edit", "replace") and text and "<Picture" not in text and "<Video 1>" not in text:
        text = text.rstrip(".") + ", as shown in <Picture 1>"
    if eng == "vfx":
        if op == "replace" and thing and not re.match(r"(replace|turn|change)\b", text, re.I):
            return "vfx_edit: Replace the %s with %s, while preserving everything else exactly." % (thing, text.rstrip("."))
        if op == "replace" and not re.search(r"preserv|keep", text, re.I):
            text = text.rstrip(".") + ", while preserving the pose, motion, framing, lighting and everything else exactly."
        return "vfx_edit: " + text
    if eng == "style":
        if has_ref:
            if "<Picture 1>" in text:
                return "style_transfer: " + text
            return "style_transfer: Re-render this video in the style of <Picture 1>" + (": " + text.rstrip(".") if text else "") + "."
        return "style_transfer: " + (text if re.match(r"(transform|re-render|transfer|turn)\b", text, re.I) else "Transform this video into %s style." % re.sub(r"\s*style$", "", text.rstrip("."), flags=re.I))
    if eng == "swap":
        return text or "Replace the person in <Video 1> with the person in <Picture 1>. Match the face, hair and clothing of <Picture 1>. Preserve the motion, the timing, the camera, the lighting and the background of <Video 1>."
    if eng == "ref":
        if "<Video 1>" in text:
            return text
        if op == "restyle":
            how = "in the visual style of <Picture 1>" if has_ref else "as " + text.rstrip(".")
            return "Re-render <Video 1> %s. Keep the motion, the timing, the camera and the composition of <Video 1> exactly the same.%s" % (how, (" " + text) if has_ref and text else "")
        if op == "angle":
            return "The same scene as in <Video 1>, the same people, objects, actions and timing, filmed by a second camera: %s. Keep the identity, the clothing, the lighting and the environment of <Video 1>." % text.rstrip(".")
        if op == "replace" and not re.match(r"(replace|swap|turn|change|put|add|place|insert)\b", text, re.I):
            text = "Replace %s with %s" % ("the " + thing if thing else "the marked object", text.rstrip("."))
        return "Edit <Video 1>. %s Keep everything else exactly the same: the motion, the timing, the camera, the lighting and all other people and objects." % (text if text.endswith((".", "!")) else text + ".")
    if eng == "warp":
        return "crossview" + (". " + text if text else "")
    if eng == "night":
        look = text.rstrip(".") if text else "photorealistic moonlight, deep natural shadows, a dark blue night sky"
        return ("A realistic nighttime scene of the same shot: %s. Only the lighting changes from day to night; identical composition, framing, "
                "camera movement and motion." % look)
    if eng == "ltx-angle":
        return text if text.lower().startswith("crossview") else "crossview. new camera angle: %s." % text.rstrip(".")
    # inpaint: the prompt describes what should be seen in the marked area
    if has_ref and "<Picture" not in text:
        text += (" " if text else "") + ("The background is the place shown in <Picture 1>." if op == "background" else "It looks exactly like <Picture 1>." if op == "replace" else "")
    if op == "outpaint" and not text:
        text = "The same scene continues naturally beyond the frame, the same place, light and style."
    return text


# Prompt writer: a local language model looks at three frames of the video (and the selection) and turns the input, even a German
# or terse one, into the format the engine was trained on. The LoRAs' original workflows do the same.
VEDIT_WRITER_HEAD = ("You turn a user's request for a video edit into the prompt of a video editing model. The request may be written in German "
                     "or any other language, your answer is always in English. Images 1 to 3 are the first, a middle and the last frame of the video.%s%s "
                     "Reply with the prompt only: no explanation, no quotes, no line breaks.\n\n")
VEDIT_WRITER_MARK = (" The next image shows the middle frame again with the area the user selected tinted bright green: that is the thing the edit applies to. "
                     "Name it by what it really is in the other frames, never mention the green tint.")
VEDIT_WRITER_REF = " The last image is the reference picture the user supplied, called <Picture 1> in the prompt."
VEDIT_WRITER = {
    "ltx": ("Format: the prompt starts with 'edit_anything: ' followed by one instruction per change. Every instruction is one sentence of 10 to 20 words "
            "that starts with exactly one of these verbs:\nReplace <the existing thing> with <the new thing>.\nAdd a <new object with its attributes> <where in the scene>.\n"
            "Remove <the exactly named thing>.\nRestyle <the region or the whole scene> into <style> style.\n"
            "Name every target so that it cannot be confused with anything else: its colour, who holds or wears it, where it is in the frame. "
            "Describe new things with colour, material and size. Never start with Make, Change or Turn.\n"
            "Example: edit_anything: Replace the green backpack worn by the cyclist with a bright orange backpack with reflective stripes."),
    "vfx": ("Format: the prompt starts with 'vfx_edit: ' followed by one sentence. First state the edit the way the request puts it, without any weather, effect "
            "or thing that it does not ask for. Then write 'while preserving' and list what must stay as it is: name every visible person, every garment and "
            "every prominent object that the edit does not touch, each together with its colour and look exactly as seen in the frames, then the pose, the motion "
            "and the framing. The model recolours or reshapes everything that is not named with its colour, so be complete and literal. Never list the thing "
            "that is being changed. If the edit changes the environment, the weather, the time of day or the lighting, do not preserve the lighting or the "
            "background. The examples only show the form, copy nothing from them.\n"
            "Example 1: vfx_edit: Add fire effects to the man's hands while preserving his face, his short grey hair, his black leather jacket, his pose, motion, "
            "the framing, the lighting and the background.\n"
            "Example 2: vfx_edit: Cover the street and the houses with thick green moss and ferns while preserving the boy's face, his curly blond hair, "
            "his red hoodie, the green bicycle he rides, his pose, motion and the framing."),
    "style": ("Format: the prompt starts with 'style_transfer: ' followed by one sentence of 8 to 24 words. Name the style and three to five of its visual properties "
              "(linework, palette, brushwork, shading, texture). Never use names of artists or franchises.\n"
              "Example: style_transfer: Transform this video into a watercolor painting style with soft washes, visible paper texture and loose outlines."),
    "style-ref": ("Format: 'style_transfer: Re-render this video in the style of <Picture 1>: ' followed by three to five visual properties of the reference picture "
                  "(linework, palette, brushwork, shading, texture), taken from the picture and from the request. Never use names of artists or franchises, "
                  "never describe people or objects of the reference picture.\n"
                  "Example: style_transfer: Re-render this video in the style of <Picture 1>: bold graphic style, vibrant colours, clean lines, flat shading, halftone pattern."),
    "inpaint-replace": ("The model repaints only the selected area and reads the prompt as a description of what is visible there afterwards. Write one or two sentences that "
                        "describe the new thing in that spot: what it is, its colour and material, how it is held or where it stands, in the light and the camera angle of the scene. "
                        "It is a description, not an instruction, and it does not mention the old thing.\n"
                        "Example: A bright orange backpack with reflective stripes on the cyclist's back, slightly dusty, lit by warm afternoon sun."),
    "inpaint-background": ("The model repaints everything behind the subject and reads the prompt as a description of the new surroundings. Write one or two sentences that "
                           "describe the place, the light, the weather, the time of day and the depth of the new background. Do not describe the subject itself.\n"
                           "Example: A wide sandy beach at sunset, gentle waves rolling in, warm golden light, a few palm trees far in the background."),
    "inpaint-outpaint": ("The model paints new picture area around the existing frame and reads the prompt as a description of what lies beyond the edges. Write one or two "
                         "sentences that continue the visible place, light and style outwards.\n"
                         "Example: The sandy beach continues on both sides with low dunes, tufts of grass and a calm sea under a pale blue sky."),
    "inpaint-remove": ("The selected thing gets erased. The model repaints the selected area and reads the prompt as a description of what is visible there afterwards. "
                       "Write one or two sentences that describe only the surfaces behind and under the selected thing as they continue through that spot: the wall, the floor, "
                       "the ground, their material, colour and light. Never mention the selected thing and name no other object.\n"
                       "Take the materials, colours and light from the frames, do not copy the example.\n"
                       "Example: A smooth white plastered wall above a light oak floor, warm evening lamp light, nothing standing there."),
    "name": ("Reply with one noun phrase that names the selected thing so that it cannot be confused with anything else: what it is, its colour, where it is in the frame. "
             "No verb, no full stop.\nExample: the red fire hydrant on the pavement in the lower right corner"),
    "angle": ("Write one or two sentences that describe only the new camera for the same scene: its position, height and distance, and what it frames "
              "(for example the whole person, or the face). Mention a lens or a camera movement only if the request does. If the request gives no framing, "
              "keep the main subject fully in the frame.\n"
              "Example: A high angle from behind the driver's right shoulder, about two meters away, framing his head and the road ahead."),
    "clean": ("The model removes all people, vehicles and moving things from the video and reads the prompt as a description of the empty scene. "
              "Write two sentences. The first starts with 'An empty clean plate of the exact same location:' and describes the place as seen in the frames "
              "without any people or vehicles: the surfaces, structures and the light. The second lists what must not appear, each as 'no <thing>', "
              "taken from the request and from the frames.\n"
              "Example: An empty clean plate of the exact same location: a cobbled alley between old brick houses in soft evening light, a closed wooden door "
              "on the left. No people, no figures, no bicycle and no handlebars anywhere in the frame."),
    "void": ("The selected thing gets erased from the video, together with its shadow and reflections. The model reads the prompt as a description of the "
             "scene as it looks afterwards. Write one sentence that describes the whole scene without the selected thing: the place, the remaining people "
             "and objects and what they do. Never mention the selected thing.\n"
             "Example: A quiet cobbled alley between old brick houses in warm evening light, a woman walking towards the camera."),
    "foley": ("The model listens to nothing and watches the video: it creates sound effects and ambience that fit the picture, steered by a short list of "
              "sounds. Write that list: the sounds the user asks for, in plain lower-case English, separated by commas, at most 20 words. Name only "
              "things one can hear, nothing about how the picture looks. No music and no speech unless the user asks for it.\n"
              "Example: rain pattering on an umbrella, footsteps on wet cobblestones, distant thunder"),
    "foley-ltx": ("The model watches the video and creates its sound effects and ambience. It reads the prompt as a caption of picture and sound. "
                  "Write one or two sentences: first what happens in the video, then after a colon the sounds one hears, with their character "
                  "(loud, soft, close, distant) and in sync with which action. Use what the user asks for. Do not mention music or speech.\n"
                  "Example: A blacksmith hammers glowing steel on an anvil: loud ringing metal hammer impacts, bright spark crackles and the low rumble "
                  "of the forge fire in sync with each strike."),
    "night": ("The model turns a daytime video into night and reads the prompt as a description of the finished picture. What the prompt leaves out can turn "
              "into something else. Write one phrase of 30 to 70 words, without a full stop. First what the frames show: every person, also a driver behind the "
              "windscreen, with hair or hat and clothes, every vehicle and large object with its kind, its shape or era and its colour, and the place. Then the "
              "light: its sources, their colour temperature and the overall brightness, as the request says. Weather and ground stay as they are in the frames: "
              "no rain, fog, snow or wet streets unless the request asks for them.\n"
              "Take the things and their colours from the frames, do not copy the example.\n"
              "Example: a man in a grey coat walks past a cream-coloured 1950s delivery van with round headlights on a dry cobbled street between brick houses, "
              "cool blue moonlight from above, warm orange light from the street lamps, deep shadows, a dark starry sky"),
    "plain": "Write the request as one or two clear English sentences. Keep every detail of the request, add nothing that is not in it.",
    "ref-replace": ("The request describes the NEW thing. What is there now is whatever the last image shows under the green tint: look at it and name it "
                    "yourself, never take its name from the request. Write exactly one sentence.\n"
                    "If a distinct object is tinted: Replace <that object> with <the new thing>. Name the object by what it is, its colour and where it is "
                    "in the frame, so that it cannot be confused with anything else.\n"
                    "If the tinted area is empty (a piece of wall, floor, sky, table): Add <the new thing> <where exactly: on which surface, in which part "
                    "of the frame>.\n"
                    "Describe the new thing with colour, material and size.\n"
                    "Example: Replace the red fire hydrant on the pavement in the lower right corner with a tall blue mailbox made of painted metal.\n"
                    "Example: Add a round brass wall clock on the white brick wall in the upper right corner, above the shelf."),
}
VEDIT_VERBS = re.compile(r"edit_anything:\s*(replace|add|remove|restyle)\b", re.I)


def vedit_looks(cut, mask, work, n, sw, sh_, at=None):
    """Still frames for the prompt writer: start, middle, end, plus the middle with the selection tinted green."""
    k = min(1.0, 896.0 / max(sw, sh_))
    w, h = max(2, int(round(sw * k / 2)) * 2), max(2, int(round(sh_ * k / 2)) * 2)
    mid = min(max(0, n - 1), at if at is not None else n // 2)
    out = []
    for i, f in enumerate((0, mid, max(0, n - 1))):
        dst = os.path.join(work, "blick%d.jpg" % i)
        sh(["ffmpeg", "-v", "error", "-y", "-i", cut, "-vf", "select=eq(n\\,%d),scale=%d:%d" % (f, w, h), "-frames:v", "1", "-q:v", "3", dst])
        out.append(dst)
    marked = None
    if mask:
        still = mask.lower().endswith((".png", ".jpg", ".jpeg", ".webp"))
        fc = ("[0:v]select=eq(n\\,%d),scale=%d:%d,format=gbrp[b];[1:v]%sscale=%d:%d,format=gray,lut=y='if(gt(val,127),150,0)',format=gbrp[m];"
              "color=c=0x00ff00:s=%dx%d,format=gbrp[c];[b][c][m]maskedmerge[v]") % (mid, w, h, "" if still else "select=eq(n\\,%d)," % mid, w, h, w, h)
        dst = os.path.join(work, "look_selection.jpg")
        r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", cut, "-i", mask, "-filter_complex", fc, "-map", "[v]", "-frames:v", "1", "-q:v", "3", dst], **TEXT)
        if r.returncode == 0 and os.path.isfile(dst):
            marked = dst
    return out, marked


def vedit_rewrite(a, op, eng, cut, mask, work, n, sw, sh_, refs):
    """Has a local language model write the prompt in the engine's format. Returns the text, or None if there is nothing to do
    or it fails (then the input applies as it is)."""
    text = re.sub(r"\s+", " ", a.prompt or "").strip()
    thing = (a.text or "").strip()
    trig = VEDIT_TRIGGER.get(eng)
    if trig and text.lower().startswith(trig.rstrip(":.").lower()) or "<Video 1>" in text or "<Picture" in text:
        return None                                    # already written in the model's format
    kind = eng if eng in ("ltx", "vfx") else ("style-ref" if refs else "style") if eng == "style" else "inpaint-" + op if eng in ("inpaint", "ltx-fill") else "angle" if op == "angle" else "plain"
    if op == "remove" and eng == "ref":
        kind = "name"
    if eng in ("clean", "night", "void"):
        kind = eng
    if eng == "warp":
        kind = "plain"
    if eng in ("mmaudio", "ltx-foley"):
        kind = "foley" if eng == "mmaudio" else "foley-ltx"
    if op == "replace" and eng == "ref":
        kind = "ref-replace"
    if kind not in VEDIT_WRITER:
        return None
    if not text and not (op == "remove" and (mask or thing)) and kind not in ("style-ref", "clean", "night"):
        return None
    try:
        clip = first_installed(QWEN35_UNCENSORED + QWEN35, options("CLIPLoader", "clip_name"))
        if not clip:
            print("Note: the language model for rewriting is missing (text_encoders/%s), the prompt stays as it is." % QWEN35[0], flush=True)
            return None
        looks, marked = vedit_looks(cut, mask, work, n, sw, sh_, a.frame if getattr(a, "init", None) else None)
        ref = refs[0] if refs and kind in ("style-ref", "inpaint-replace", "inpaint-background") else None
        files = looks + ([marked] if marked else []) + ([ref] if ref else [])
        wf = {"w_clip": {"class_type": "CLIPLoader", "inputs": {"clip_name": clip, "type": "minimax", "device": "default"}}}
        images = []
        for i, path in enumerate(files):
            wf["w_img%d" % i] = {"class_type": "LoadImage", "inputs": {"image": upload(path)}}
            wf["w_fit%d" % i] = {"class_type": "ImageScaleToTotalPixels", "inputs": {"image": ["w_img%d" % i, 0], "upscale_method": "lanczos", "megapixels": 0.45, "resolution_steps": 16}}
            images.append(["w_fit%d" % i, 0])
        task = {"replace": "Replace the selected thing. The request describes the new thing.", "remove": "Remove the selected thing from the video.",
                "background": "Replace the background behind the subject. The request describes the new background.", "outpaint": "Extend the frame outwards. All new area lies %s." % getattr(a, "beyond", ""),
                "edit": "Change the video as the request says.", "restyle": "Give the video a new visual style.", "swap": "Replace the person with the person of the reference picture.",
                "angle": "Show the same scene from another camera.", "night": "Turn the daytime video into night.",
                "foley": "Create the sound track (sound effects and ambience) for the silent video."}.get(op, "Change the video as the request says.")
        if eng == "clean":
            task = "Remove all people, vehicles and moving things from the video."
        user = "Kind of edit: %s\nUser request: %s" % (task, text or "(none)")
        if thing:
            user += "\nThe user calls the selected thing: " + thing
        user += "\nWrite the prompt."
        system = VEDIT_WRITER_HEAD % (VEDIT_WRITER_MARK if marked else "", VEDIT_WRITER_REF if ref else "") + VEDIT_WRITER[kind]
        if kind == "inpaint-replace" and getattr(a, "shape_used", "") == "box":
            system += ("\nThe repainted area is a box around the selection, larger than the new thing. So add in a few words what surrounds the new thing there, "
                       "taken from the frames: what is behind it and what it stands on.")
        seed = a.seed if a.seed is not None else random.randrange(1, 2**31)
        wf["w_gen"] = text_generate(["w_clip", 0], user, {"max_length": 220, "sampling": (0.3, 40, 0.9, 0.05, 1.05)}, seed, system, images)
        wf["w_out"] = {"class_type": "PreviewAny", "inputs": {"source": ["w_gen", 0]}}
        print("Rewriting the prompt (%s) ..." % clip, flush=True)
        outputs, secs = execute(wf, a.out, min(a.timeout, 600), quiet=True, raw=True)
    except SystemExit:
        print("Note: rewriting failed, the prompt stays as it is.", flush=True)
        return None
    new = " ".join(texts_from(outputs, "w_out").split())
    new = re.sub(r"^(prompt|answer)\s*:\s*", "", new.strip("\"'` "), flags=re.I).strip("\"'` ")
    if trig and trig.endswith(":") and not new.lower().startswith(trig.lower()):
        new = trig + " " + new
    ok = 12 <= len(new) <= 900 and (eng != "ltx" or VEDIT_VERBS.match(new)) and not re.search(r"\b(sorry|cannot|can't|as an ai)\b", new, re.I)
    if not ok:
        print("Note: the rewritten prompt does not fit the format (%s), the prompt stays as it is." % new[:160], flush=True)
        return None
    print("Rewritten after %ds." % secs, flush=True)
    return new


VEDIT_SHAPER = ("Images 1 to 3 are frames of a video. In the last image the thing the user selected is tinted bright green. The user wants to replace it "
                "with something new. Reply with exactly one word, SAME or DIFFERENT.\n"
                "SAME: the new thing has roughly the same outline and size as the selected thing. Examples: an umbrella replaced by another umbrella, "
                "a red car by a blue car, a shirt by a jacket, a cup by a glass.\n"
                "DIFFERENT: the outline differs. Examples: a bicycle replaced by a barrel, a dog by a child, a sign by a tree, a chair by a lamp.")


def vedit_shape(a, cut, mask, work, n, sw, sh_):
    """Replace with a selection: does the new content fit the outline of the old one? A language model looks at the tinted selection and the request.
    Returns 'box' if the shape differs (then a box around the selection is rendered anew, otherwise the model would force the new content into
    the old shape), otherwise 'outline'."""
    text = re.sub(r"\s+", " ", a.prompt or "").strip()
    if not text:
        return "outline"
    try:
        clip = first_installed(QWEN35_UNCENSORED + QWEN35, options("CLIPLoader", "clip_name"))
        if not clip:
            return "outline"
        looks, marked = vedit_looks(cut, mask, work, n, sw, sh_, a.frame if getattr(a, "init", None) else None)
        if not marked:
            return "outline"
        wf = {"w_clip": {"class_type": "CLIPLoader", "inputs": {"clip_name": clip, "type": "minimax", "device": "default"}}}
        images = []
        for i, path in enumerate(looks + [marked]):
            wf["w_img%d" % i] = {"class_type": "LoadImage", "inputs": {"image": upload(path)}}
            wf["w_fit%d" % i] = {"class_type": "ImageScaleToTotalPixels", "inputs": {"image": ["w_img%d" % i, 0], "upscale_method": "lanczos", "megapixels": 0.45, "resolution_steps": 16}}
            images.append(["w_fit%d" % i, 0])
        wf["w_gen"] = text_generate(["w_clip", 0], "The new thing: %s\nOne word:" % text, {"max_length": 8, "sampling": (0.1, 20, 0.9, 0.05, 1.0)}, 1, VEDIT_SHAPER, images)
        wf["w_out"] = {"class_type": "PreviewAny", "inputs": {"source": ["w_gen", 0]}}
        outputs, _ = execute(wf, a.out, min(a.timeout, 300), quiet=True, raw=True)
    except SystemExit:
        return "outline"
    box = "DIFFERENT" in texts_from(outputs, "w_out").upper()
    print("Selection shape: %s" % ("box (the new content has a different shape than what is marked)" if box else "outline (the new content fits the shape of what is marked)"), flush=True)
    return "box" if box else "outline"


VEDIT_ROUTER = ("You sort requests for editing a video. Reply with exactly one word, OBJECT or SCENE.\n"
                "OBJECT: the request changes, replaces, adds, removes or recolours one specific thing, person, animal, piece of clothing or text.\n"
                "SCENE: the request changes the whole picture at once: the weather, the season, the time of day, the lighting, the mood, fire, smoke, fog, "
                "flooding, an effect across the whole frame, or the whole location.\n"
                "Examples: 'make the umbrella red' is OBJECT. 'add a dog' is OBJECT. 'remove the sign' is OBJECT. 'lass es schneien' is SCENE. "
                "'make it night' is SCENE. 'set the house on fire' is SCENE.")
VEDIT_SCENE = "vfx"           # engine for instructions that affect the whole picture (weather, light, effects)


def vedit_route(a):
    """Instruction without a chosen engine: a language model sorts it. If it changes a single object, Edit Anything runs (keeps the rest
    true to the frame); if it affects the whole picture, the H3 engine (stronger with weather, light and effects). Returns the engine or None."""
    text = re.sub(r"\s+", " ", a.prompt or "").strip()
    if not text:
        return None
    low = text.lower()
    for eng, trig in VEDIT_TRIGGER.items():
        if low.startswith(trig.rstrip(":.").lower()):
            return eng if eng in VEDIT_OPS["edit"][1] else None
    if "<Video 1>" in text:
        return "ref"
    try:
        clip = first_installed(QWEN35_UNCENSORED + QWEN35, options("CLIPLoader", "clip_name"))
        if not clip:
            return None
        wf = {"w_clip": {"class_type": "CLIPLoader", "inputs": {"clip_name": clip, "type": "minimax", "device": "default"}}}
        wf["w_gen"] = text_generate(["w_clip", 0], "Request: %s\nOne word:" % text, {"max_length": 8, "sampling": (0.1, 20, 0.9, 0.05, 1.0)}, 1, VEDIT_ROUTER)
        wf["w_out"] = {"class_type": "PreviewAny", "inputs": {"source": ["w_gen", 0]}}
        outputs, _ = execute(wf, a.out, min(a.timeout, 300), quiet=True, raw=True)
    except SystemExit:
        return None
    word = texts_from(outputs, "w_out").upper()
    eng = "ltx" if "OBJECT" in word else VEDIT_SCENE if "SCENE" in word else None
    if eng:
        print("Engine chosen: %s (the instruction affects %s)" % (VEDIT_ENGINES[eng], "a single object" if eng == "ltx" else "the whole picture"), flush=True)
    return eng


# megapixels per engine when nothing is chosen (otherwise 0.9): here the source video runs along as a second clip. With vfx and style, more would
# exceed the VRAM, with ref 0.9 costs around 36 s per step (12 minutes for 5 s), 0.6 about half that.
VEDIT_MP = {"vfx": 0.6, "style": 0.5, "ref": 0.6, "warp": 0.5, "void": 0.26}
VOID_FILES = (("UNETLoader", "unet_name", "void_pass1.safetensors"), ("UNETLoader", "unet_name", "void_pass2.safetensors"),
              ("CLIPLoader", "clip_name", "t5xxl_fp16.safetensors"), ("VAELoader", "vae_name", "cogvideox_vae.safetensors"))
VOID_MAX_FRAMES = 197
VEDIT_UTIL_BUDGET = 300e6     # this many pixels (output, across all frames) is what one segment of the utility tools processes: more would exhaust the RAM


def seedvr2_pieces(mpx):
    """How the split node of SeedVR2 cuts a video with frames of this size (megapixels). Its own estimate reserves room for the whole model, on cards
    below 24 GB that leaves one single frame per piece: slow, and every piece looks a little different. ComfyUI streams the model, so more fits."""
    vram = machine()[0] / 2**30
    if not vram or vram > 23:
        return {"temporal_overlap": 0, "chunking_mode": "auto"}
    n = max(1, int((vram - 4.5) / (0.55 * mpx)))         # latent frames, four pictures each. 0.55 GB per megapixel is ComfyUI's own figure
    return {"temporal_overlap": 1 if n > 2 else 0, "chunking_mode": "manual", "chunking_mode.frames_per_chunk": 4 * (n - 1) + 1}


def vedit_util_graph(a, eng, src, out_rate, prefix, mpx=1.0):
    """Utility tools without a prompt: upscale (SeedVR2), frame interpolation (FILM, RIFE) and deflicker (RAFT)."""
    wf = {"src": {"class_type": "LoadVideo", "inputs": {"file": src}, "_meta": {"title": "Source Video"}}, "srcc": {"class_type": "GetVideoComponents", "inputs": {"video": ["src", 0]}}}
    if eng in ("film", "rife"):
        name = {"film": "film_net_fp16.safetensors", "rife": "rife_v4.26.safetensors"}[eng]
        if not DRY and name not in options("FrameInterpolationModelLoader", "model_name"):
            die("The frame interpolation model is missing in ComfyUI: frame_interpolation/" + name)
        wf["im"] = {"class_type": "FrameInterpolationModelLoader", "inputs": {"model_name": name}}
        wf["fx"] = {"class_type": "FrameInterpolate", "inputs": {"interp_model": ["im", 0], "images": ["srcc", 0], "multiplier": a.factor}}
    elif eng == "raft":
        have = [] if DRY else options("OpticalFlowLoader", "model_name")
        name = next((f for f in have if "raft" in f.lower()), None) if not DRY else "raft_large_C_T_SKHT_V2-ff5fadd5.safetensors"
        if not name:
            die("The deflicker model is missing in ComfyUI: optical_flow/raft_large_C_T_SKHT_V2-ff5fadd5.safetensors")
        wf["of"] = {"class_type": "OpticalFlowLoader", "inputs": {"model_name": name}}
        wf["fx"] = {"class_type": "VideoDeflicker", "inputs": {"optical_flow": ["of", 0], "images": ["srcc", 0], "strength": a.deflicker, "direction": "bidirectional", "threshold": 0.1}}
    else:
        # SeedVR2 as for images, only with all frames at once: the model keeps them stable relative to each other. The node splits long pieces itself.
        f = {field: name for _, field, name in UPSCALERS["seedvr2"]["files"]}
        seed = a.seed if a.seed is not None else random.randrange(1, 2**48)
        wf.update({
            "resize": {"class_type": "ResizeImageMaskNode", "inputs": {"input": ["srcc", 0], "resize_type": "scale by multiplier", "resize_type.multiplier": a.scale, "scale_method": "lanczos"}},
            "unet": {"class_type": "UNETLoader", "inputs": {"unet_name": f["unet_name"], "weight_dtype": "default"}},
            "vae": {"class_type": "VAELoader", "inputs": {"vae_name": f["vae_name"]}},
            "pre": {"class_type": "SeedVR2Preprocess", "inputs": {"resized_images": ["resize", 0]}},
            "enc": {"class_type": "VAEEncode", "inputs": {"pixels": ["pre", 0], "vae": ["vae", 0]}},
            "split": {"class_type": "SeedVR2TemporalChunk", "inputs": dict({"latent": ["enc", 0]}, **seedvr2_pieces(mpx))},
            "cond": {"class_type": "SeedVR2Conditioning", "inputs": {"model": ["unet", 0], "vae_conditioning": ["split", 0]}},
            "sampler": {"class_type": "KSampler", "inputs": {"model": ["unet", 0], "positive": ["cond", 0], "negative": ["cond", 1], "latent_image": ["split", 0],
                                                             "seed": seed, "steps": 1, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0}},
            "merge": {"class_type": "SeedVR2TemporalMerge", "inputs": {"latents": ["sampler", 0], "temporal_overlap": ["split", 1]}},
            # Decoding takes the most memory. In tiles it is just as fast on a large card, a third to twice as fast on a small one, and looks the same.
            "dec": {"class_type": "VAEDecodeTiled", "inputs": {"samples": ["merge", 0], "vae": ["vae", 0], "tile_size": 512, "overlap": 64, "temporal_size": 64, "temporal_overlap": 8}},
            "fx": {"class_type": "SeedVR2PostProcessing", "inputs": {"images": ["dec", 0], "original_resized_images": ["resize", 0], "color_correction_method": a.color}},
        })
    # CreateVideo stops at 120. That is only the rate of the intermediate file, the result gets the real one from ffmpeg
    wf["cv"] = {"class_type": "CreateVideo", "inputs": {"images": ["fx", 0], "fps": min(120.0, float(out_rate)), "bit_depth": 8, "color_space": "sRGB", "chroma_subsampling": "auto", "codec": "none"}}
    wf["save"] = {"class_type": "SaveVideo", "inputs": {"video": ["cv", 0], "filename_prefix": prefix, "format": "auto", "codec": "auto"}}
    return wf


def vedit_util(a, op, eng, cut, sw, sh_, rate, n, parts, work, dst, prefix, audio):
    """Runs a utility tool over the video, in segments for large videos, and joins the segments again."""
    scale = a.scale if eng == "seedvr2" else 1.0
    mult = a.factor if eng in ("film", "rife") else 1
    fw, fh = int(round(sw * scale / 2)) * 2, int(round(sh_ * scale / 2)) * 2
    if eng == "seedvr2":
        miss = [] if a.dry_run else upscale_missing("seedvr2")
        if miss:
            die("Models for SeedVR2 are missing in ComfyUI: " + ", ".join(miss))
        if fw * fh > 3840 * 2176:
            die("The result would be %dx%d pixels. Anything above 4K is not possible, use a smaller factor." % (fw, fh))
    share = 1 if mult > 1 else 0          # frame interpolation: neighboring segments share one frame, otherwise the motion between them would be missing
    per = max(4 + share, int(VEDIT_UTIL_BUDGET / float(fw * fh * mult)))
    spans, s = [], 0
    while True:
        e = min(n, s + per)
        spans.append((s, e))
        if e >= n:
            break
        s = e - share
    out_rate = rate if (op == "interpolate" and a.slowmo) else rate * mult
    if a.dry_run:
        print(json.dumps(vedit_util_graph(a, eng, os.path.basename(cut), out_rate, prefix), indent=1, ensure_ascii=False))
        return
    print("%s, %s: %s (%.1f s, %dx%d, %g frames per second)%s" % (VEDIT_NAMES[op], VEDIT_ENGINES[eng], os.path.basename(a.video), n / rate, sw, sh_, rate,
                                                                  ", in %d sections" % len(spans) if len(spans) > 1 else ""), flush=True)
    t0, outs = time.time(), []
    for i, (s, e) in enumerate(spans):
        clip = cut
        if len(spans) > 1:
            clip = os.path.join(work, "section_%02d.mp4" % i)
            sh(["ffmpeg", "-v", "error", "-y", "-i", cut, "-an", "-vf", "trim=start_frame=%d:end_frame=%d,setpts=N/(%s)/TB" % (s, e, rate_str(rate)), "-r", rate_str(rate), "-crf", "6"] + ENC + BT709 + [clip])
            print("Section %d of %d (frames %d to %d)" % (i + 1, len(spans), s + 1, e), flush=True)
        saved, secs = execute(vedit_util_graph(a, eng, upload(clip), out_rate, "%s_%02d" % (prefix, i), fw * fh / 1e6), os.path.join(parts, "section_%02d" % i) if len(spans) > 1 else parts, a.timeout)
        raw = next((f for f in saved if f.lower().endswith((".mp4", ".webm", ".mov", ".mkv"))), None)
        if not raw:
            die("ComfyUI returned no video")
        outs.append(raw)
    os.makedirs(a.out, exist_ok=True)
    cmd = ["ffmpeg", "-v", "error", "-y"]
    for f in outs:
        cmd += ["-r", rate_str(out_rate), "-i", f]        # read at the final rate: where CreateVideo stopped at 120, ffmpeg would otherwise show the first frame twice
    cmd += ["-i", cut]
    pads = []
    for i in range(len(outs)):
        pads.append("[%d:v]%ssetpts=PTS-STARTPTS[p%d]" % (i, "trim=start_frame=%d," % share if i and share else "", i))
    fc = ";".join(pads) + ";" + "".join("[p%d]" % i for i in range(len(outs))) + "concat=n=%d:v=1:a=0,scale=%d:%d:flags=lanczos,setsar=1,setpts=N/(%s)/TB[v]" % (len(outs), fw, fh, rate_str(out_rate))
    cmd += ["-filter_complex", fc, "-map", "[v]"]
    slow = op == "interpolate" and a.slowmo
    if audio == "keep" and not slow and has_audio(cut):
        cmd += ["-map", "%d:a:0" % len(outs), "-c:a", "copy"]
    else:
        cmd += ["-an"]
    sh(cmd + ["-r", rate_str(out_rate), "-crf", "12", "-movflags", "+faststart"] + ENC + BT709 + [dst])
    rn = probe(dst)[3]
    print("Done after %ds: %dx%d, %d frames at %g frames per second (%.1f s)" % (time.time() - t0, fw, fh, rn, out_rate, rn / out_rate))
    print("VEDIT " + json.dumps({"op": op, "engine": eng, "seconds": round(rn / out_rate, 2), "width": fw, "height": fh}))
    print(os.path.abspath(dst))


def mask_hits(mask):
    """Share of the selected area per frame of a mask video."""
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", mask, "-vf", "format=gray,lut=y='if(gt(val,127),255,0)',signalstats,metadata=print:key=lavfi.signalstats.YAVG:file=-", "-f", "null", "-"],
                       **TEXT)
    return [float(x) / 255.0 for x in re.findall(r"YAVG=([0-9.]+)", r.stdout)]


def vedit_matte(a, cut, sw, sh_, rate, n, parts, work, dst, prefix, audio):
    """Cut out with MatAnyone 2: SAM 3 (or a ready-made mask) says what is meant, MatAnyone 2 computes a soft mask with hair and motion blur
    for every frame from it. Result: the subject in front of a color or a new background, plus the mask video."""
    if not a.dry_run and not node_exists("MatAnyone2"):
        die("The custom node ComfyUI-MatAnyone is missing in ComfyUI.")
    back = (a.backdrop or "green").strip()
    bg_file = None
    if back.lower() in BACKDROPS:
        color = BACKDROPS[back.lower()]
    elif re.fullmatch(r"#?[0-9a-fA-F]{6}", back):
        color = "0x" + back.lstrip("#").lower()
    elif back.lower() == "matte":
        color = None
    elif os.path.isfile(back):
        color, bg_file = None, back
    else:
        die("Background not understood: %s. Possible: green, blue, black, white, grey, a color like #1a2b3c, matte (mask only) or an image or video file." % back)
    still = bool(a.mask) and a.mask.lower().endswith((".png", ".jpg", ".jpeg", ".webp"))
    if a.dry_run:
        mask, hits = cut, [1.0] * n
    else:
        if a.mask:
            if not os.path.isfile(a.mask):
                die("Mask not found: " + a.mask)
            mask = a.mask
        else:
            mask = track_mask(a, cut, work)
        hits = [1.0] * n if still else mask_hits(mask)
        if not any(h > 0.0005 for h in hits):
            die("The selection is empty. Mark the area again or describe it differently.")
    per = max(8, int(VEDIT_UTIL_BUDGET / float(sw * sh_)))
    spans = [(s, min(n, s + per)) for s in range(0, n, per)]
    if len(spans) > 1 and still:
        die("The video is too large for a single pass (%d frames at %dx%d). Use a mask video or a selection instead of a mask image, or a shorter part with --seconds." % (n, sw, sh_))
    inner = -1 if min(sw, sh_) <= 1088 else 1088

    def graph(clip, mask_png, at, pre):
        return {"src": {"class_type": "LoadVideo", "inputs": {"file": clip}, "_meta": {"title": "Source Video"}},
                "srcc": {"class_type": "GetVideoComponents", "inputs": {"video": ["src", 0]}},
                "mi": {"class_type": "LoadImage", "inputs": {"image": mask_png}, "_meta": {"title": "Start Mask"}},
                "m0": {"class_type": "ImageToMask", "inputs": {"image": ["mi", 0], "channel": "red"}},
                "mat": {"class_type": "MatAnyone2", "_meta": {"title": "Matting"}, "inputs": {
                    "src_video": ["srcc", 0], "mask_frame": at, "n_warmup": 10, "foreground_MASK": ["m0", 0], "r_erode": 0, "r_dilate": 0,
                    "max_internal_size": inner, "max_mem_frames": 5, "use_long_term": False}},
                "cv": {"class_type": "CreateVideo", "inputs": {"images": ["mat", 0], "fps": float(rate), "bit_depth": 8, "color_space": "sRGB", "chroma_subsampling": "auto", "codec": "none"}},
                "save": {"class_type": "SaveVideo", "inputs": {"video": ["cv", 0], "filename_prefix": pre, "format": "auto", "codec": "auto"}}}

    if a.dry_run:
        print(json.dumps(graph(os.path.basename(cut), "mask.png", 0, prefix), indent=1, ensure_ascii=False))
        return
    print("%s, %s: %s (%.1f s, %dx%d)%s" % (VEDIT_NAMES["matte"], VEDIT_ENGINES["matanyone"], os.path.basename(a.video), n / rate, sw, sh_,
                                            ", in %d sections" % len(spans) if len(spans) > 1 else ""), flush=True)
    t0, outs = time.time(), []
    for i, (s, e) in enumerate(spans):
        at = next((f for f in range(s, e) if hits[f] > 0.0005), None) if not still else 0
        clip = cut
        if len(spans) > 1:
            clip = os.path.join(work, "section_%02d.mp4" % i)
            sh(["ffmpeg", "-v", "error", "-y", "-i", cut, "-an", "-vf", "trim=start_frame=%d:end_frame=%d,setpts=N/(%s)/TB" % (s, e, rate_str(rate)), "-r", rate_str(rate), "-crf", "6"] + ENC + BT709 + [clip])
            print("Section %d of %d (frames %d to %d)" % (i + 1, len(spans), s + 1, e), flush=True)
        if at is None:
            # the subject is not visible in this segment: black mask
            raw = os.path.join(work, "empty_%02d.mp4" % i)
            sh(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=black:s=%dx%d:r=%s" % (sw, sh_, rate_str(rate)), "-frames:v", str(e - s), "-crf", "12"] + ENC + BT709 + [raw])
            outs.append(raw)
            continue
        png = os.path.join(work, "start_%02d.png" % i)
        pick = "" if still else "select=eq(n\\,%d)," % at
        sh(["ffmpeg", "-v", "error", "-y", "-i", mask, "-vf", "%sscale=%d:%d:flags=bilinear,format=gray,lut=y='if(gt(val,127),255,0)'" % (pick, sw, sh_), "-frames:v", "1", png])
        saved, secs = execute(graph(upload(clip), upload(png), at - s, "%s_%02d" % (prefix, i)), os.path.join(parts, "section_%02d" % i) if len(spans) > 1 else parts, a.timeout)
        raw = next((f for f in saved if f.lower().endswith((".mp4", ".webm", ".mov", ".mkv"))), None)
        if not raw:
            die("ComfyUI returned no video")
        outs.append(raw)
    os.makedirs(a.out, exist_ok=True)
    matte = dst[:-4].replace("_cutout_", "_mask_") + ".mp4"
    cmd = ["ffmpeg", "-v", "error", "-y"]
    for f in outs:
        cmd += ["-i", f]
    fc = "".join("[%d:v]" % i for i in range(len(outs))) + "concat=n=%d:v=1:a=0,scale=%d:%d:flags=bilinear,format=gray,setsar=1,setpts=N/(%s)/TB[v]" % (len(outs), sw, sh_, rate_str(rate))
    sh(cmd + ["-filter_complex", fc, "-map", "[v]", "-frames:v", str(n), "-r", rate_str(rate), "-crf", "10", "-movflags", "+faststart"] + ENC + BT709 + [matte])
    if color is None and not bg_file:
        final = matte
    else:
        cmd = ["ffmpeg", "-v", "error", "-y", "-i", cut, "-i", matte]
        if bg_file:
            if bg_file.lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".bmp")):
                cmd += ["-loop", "1", "-i", bg_file]
            else:
                cmd += ["-stream_loop", "-1", "-i", bg_file]
            bg = "[2:v]fps=%s,scale=%d:%d:force_original_aspect_ratio=increase:flags=lanczos,crop=%d:%d,setsar=1,format=gbrp[b]" % (rate_str(rate), sw, sh_, sw, sh_)
        else:
            bg = "color=c=%s:s=%dx%d:r=%s,format=gbrp[b]" % (color, sw, sh_, rate_str(rate))
        fc = ("[0:v]%s[s];[1:v]format=gray[m];[s][m]alphamerge[fa];%s;[b][fa]overlay=format=gbrp:shortest=1[o];"
              "[o]scale=out_color_matrix=bt709:out_range=tv,format=yuv420p[v]" % (TO_RGB, bg))
        cmd += ["-filter_complex", fc, "-map", "[v]"]
        cmd += ["-map", "0:a:0", "-c:a", "copy"] if (audio == "keep" and has_audio(cut)) else ["-an"]
        sh(cmd + ["-frames:v", str(n), "-t", "%.5f" % (n / rate), "-r", rate_str(rate), "-crf", "12", "-movflags", "+faststart"] + ENC + BT709 + [dst])
        final = dst
    print("Done after %ds: %.1f s, %dx%d. Mask video: %s" % (time.time() - t0, n / rate, sw, sh_, os.path.abspath(matte)))
    print("VEDIT " + json.dumps({"op": "matte", "engine": "matanyone", "seconds": round(n / rate, 2), "width": sw, "height": sh_, "matte": os.path.abspath(matte)}))
    print(os.path.abspath(final))


def vedit_screen(a, cut, sw, sh_, rate, n, parts, work, dst, prefix, audio):
    """Fill green screen: the green area in the video (or a marked area) gets a different image or video, fitted in perspective.
    The SuprfoxScreenFill node finds the area in every frame and computes on the CPU, without VRAM."""
    if not a.dry_run:
        own_node("SuprfoxScreenFill")
    ins = a.insert
    if not ins:
        die("Filling needs an image or video (--insert FILE).")
    if not os.path.isfile(ins):
        die("Insert not found: " + ins)
    still = is_still(ins)
    key = (a.key_color or "auto").strip()
    if key.lower() in BACKDROPS:
        key = "#" + BACKDROPS[key.lower()][2:]
    if key != "auto" and not re.fullmatch(r"#?[0-9a-fA-F]{6}", key):
        die("Key color not understood: %s. Possible: auto, green, blue or a color like #0047bb." % key)
    if key.lower().lstrip("#") in ("00b140", "00ff00"):
        key = "auto"
    mask = None
    if a.mask or a.what or a.points or a.text or a.init:
        if a.mask and not os.path.isfile(a.mask):
            die("Mask not found: " + a.mask)
        mask = cut if a.dry_run else (a.mask or track_mask(a, cut, work))
    mask_still = bool(mask) and is_still(mask)
    rs = rate_str(rate)
    if still or a.dry_run:
        clip = ins
    else:
        # bring the insert to the frame rate and length of the segment, then it runs along frame by frame
        iw, ih, irate, iframes = probe(ins)
        clip = os.path.join(work, "einsatz.mp4")
        pre, vf = [], "fps=%s" % rs
        if a.insert_timing == "stretch":
            vf = "setpts=PTS*%.6f,fps=%s" % ((n / rate) / max(0.04, iframes / irate), rs)
        elif a.insert_timing == "hold":
            vf += ",tpad=stop_mode=clone:stop_duration=%.3f" % (n / rate)
        else:
            pre = ["-stream_loop", "-1"]
        vf += ",scale=w='if(gt(iw,ih),min(1280,iw),-2)':h='if(gt(iw,ih),-2,min(1280,ih))':flags=lanczos,setsar=1"
        sh(["ffmpeg", "-v", "error", "-y"] + pre + ["-i", ins, "-an", "-vf", vf, "-frames:v", str(n), "-r", rs, "-crf", "8"] + ENC + BT709 + [clip])
    per = max(8, int(VEDIT_UTIL_BUDGET / float(sw * sh_)))
    spans = [(s, min(n, s + per)) for s in range(0, n, per)]

    def graph(src, insert, mask_name, pre, aspect):
        wf = {"src": {"class_type": "LoadVideo", "inputs": {"file": src}, "_meta": {"title": "Source Video"}},
              "srcc": {"class_type": "GetVideoComponents", "inputs": {"video": ["src", 0]}},
              "fill": {"class_type": "SuprfoxScreenFill", "_meta": {"title": "Screen Fill"}, "inputs": {
                  "images": ["srcc", 0], "insert": ["ins", 0] if still else ["insc", 0], "fit": a.insert_fit, "rotate": a.insert_rotate, "timing": "hold",
                  "key_color": key, "tolerance": max(0.0, min(1.0, a.key_tolerance)), "gloss": max(0.0, min(1.0, a.gloss)),
                  "brightness": max(0.2, min(2.0, a.insert_brightness)), "smooth": 0.8, "aspect": aspect}},
              "cv": {"class_type": "CreateVideo", "inputs": {"images": ["fill", 0], "fps": float(rate), "bit_depth": 8, "color_space": "sRGB", "chroma_subsampling": "auto", "codec": "none"}},
              "save": {"class_type": "SaveVideo", "inputs": {"video": ["cv", 0], "filename_prefix": pre, "format": "auto", "codec": "auto"}}}
        if still:
            wf["ins"] = {"class_type": "LoadImage", "inputs": {"image": insert}, "_meta": {"title": "Insert Image"}}
        else:
            wf["ins"] = {"class_type": "LoadVideo", "inputs": {"file": insert}, "_meta": {"title": "Insert Video"}}
            wf["insc"] = {"class_type": "GetVideoComponents", "inputs": {"video": ["ins", 0]}}
        if mask_name:
            if mask_still:
                wf["mi"] = {"class_type": "LoadImage", "inputs": {"image": mask_name}, "_meta": {"title": "Mask"}}
                wf["m0"] = {"class_type": "ImageToMask", "inputs": {"image": ["mi", 0], "channel": "red"}}
            else:
                wf["mv"] = {"class_type": "LoadVideo", "inputs": {"file": mask_name}, "_meta": {"title": "Mask Video"}}
                wf["mvc"] = {"class_type": "GetVideoComponents", "inputs": {"video": ["mv", 0]}}
                wf["m0"] = {"class_type": "ImageToMask", "inputs": {"image": ["mvc", 0], "channel": "red"}}
            wf["fill"]["inputs"]["mask"] = ["m0", 0]
        return wf

    if a.dry_run:
        print(json.dumps(graph(os.path.basename(cut), os.path.basename(ins), "mask.mp4" if mask else None, prefix, 0.0), indent=1, ensure_ascii=False))
        return
    print("%s: %s with %s (%.1f s, %dx%d)%s" % (VEDIT_NAMES["screen"], os.path.basename(a.video), os.path.basename(ins), n / rate, sw, sh_,
                                              ", in %d sections" % len(spans) if len(spans) > 1 else ""), flush=True)

    def piece(path, s, e, name, crf="8"):
        if len(spans) == 1 or is_still(path):
            return path
        out = os.path.join(work, name)
        sh(["ffmpeg", "-v", "error", "-y", "-i", path, "-an", "-vf", "trim=start_frame=%d:end_frame=%d,setpts=N/(%s)/TB" % (s, e, rs), "-r", rs, "-crf", crf] + ENC + BT709 + [out])
        return out

    t0, outs, found, aspect = time.time(), [], 0, 0.0
    for i, (s, e) in enumerate(spans):
        if len(spans) > 1:
            print("Section %d of %d (frames %d to %d)" % (i + 1, len(spans), s + 1, e), flush=True)
        wf = graph(upload(piece(cut, s, e, "section_%02d.mp4" % i, "6")), upload(piece(clip, s, e, "insert_%02d.mp4" % i)),
                   upload(piece(mask, s, e, "mask_%02d.mp4" % i)) if mask else None, "%s_%02d" % (prefix, i), aspect)
        saved, secs = execute(wf, os.path.join(parts, "section_%02d" % i) if len(spans) > 1 else parts, a.timeout)
        raw = next((f for f in saved if f.lower().endswith((".mp4", ".webm", ".mov", ".mkv"))), None)
        if not raw:
            die("ComfyUI returned no video")
        outs.append(raw)
        for node_out in LAST_OUTPUTS.values():
            for text in node_out.get("text") or []:
                try:
                    rep = json.loads(text)
                except (TypeError, ValueError):
                    continue
                found += int(rep.get("filled") or 0)
                if not aspect and rep.get("filled"):
                    aspect = float(rep.get("aspect") or 0.0)      # all segments crop the insert the same way
    if not found:
        die("No %s was found in the video. %s" % ("green area" if key == "auto" and not mask else "matching area",
            "Mark the area in the video or raise the tolerance." if not mask else "Mark the area again."))
    print("Area filled in %d of %d frames" % (found, n), flush=True)
    os.makedirs(a.out, exist_ok=True)
    cmd = ["ffmpeg", "-v", "error", "-y"]
    for f in outs:
        cmd += ["-i", f]
    fc = ["".join("[%d:v]" % i for i in range(len(outs))) + "concat=n=%d:v=1:a=0,scale=%d:%d:flags=bilinear,setsar=1,setpts=N/(%s)/TB,format=yuv420p[v]" % (len(outs), sw, sh_, rs)]
    k, amap = len(outs), ["-an"]
    own = audio == "keep" and has_audio(cut)
    extra = a.insert_audio if (not still and a.insert_audio != "none" and has_audio(ins)) else "none"
    if a.insert_audio != "none" and extra == "none":
        print("Note: the insert has no audio, the video's audio is kept.", flush=True)
    if extra != "none" and a.insert_timing == "stretch":
        print("Note: with a stretched insert its audio is left out (it would otherwise play too fast or too slow).", flush=True)
        extra = "none"
    fmt = "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo"
    if own:
        cmd += ["-i", cut]
        own_at, k = k, k + 1
    if extra != "none":
        cmd += (["-stream_loop", "-1"] if a.insert_timing == "loop" else []) + ["-i", ins]
        fc.append("[%d:a]%s,apad,atrim=duration=%.5f[ai]" % (k, fmt, n / rate))
        if extra == "mix" and own:
            fc.append("[%d:a]%s[ao];[ao][ai]amix=inputs=2:normalize=0:duration=first[a]" % (own_at, fmt))
            amap = ["-map", "[a]", *AAC]
        else:
            amap = ["-map", "[ai]", *AAC]
    elif own:
        amap = ["-map", "%d:a:0" % own_at, *AAC]
    sh(cmd + ["-filter_complex", ";".join(fc), "-map", "[v]"] + amap + ["-frames:v", str(n), "-t", "%.5f" % (n / rate), "-r", rs, "-crf", "12",
                                                                     "-movflags", "+faststart"] + ENC + BT709 + [dst])
    print("Done after %ds: %.1f s, %dx%d" % (time.time() - t0, n / rate, sw, sh_))
    print("VEDIT " + json.dumps({"op": "screen", "engine": "screen", "seconds": round(n / rate, 2), "width": sw, "height": sh_, "filled": found, "frames": n}))
    print(os.path.abspath(dst))


def vedit_foley(a, cut, sw, sh_, rate, n, parts, work, dst, prefix, audio):
    """Sound effects for the picture with MMAudio: the model watches the video and creates a matching audio track in sync with the picture.
    The prompt steers it (for example "footsteps on gravel, wind"), without a prompt the picture decides."""
    if not a.dry_run:
        if not node_exists("MMAudioSampler"):
            die("The custom node ComfyUI-MMAudio is missing in ComfyUI.")
        own_node("SuprfoxMMAudioSampler")
        have = options("MMAudioModelLoader", "mmaudio_model")
        miss = [f for f in MMAUDIO_FILES.values() if f not in have]
        if miss:
            die("Models for MMAudio are missing in ComfyUI: " + ", ".join("mmaudio/" + f for f in miss))
    seed = a.seed if a.seed is not None else random.randrange(1, 2**48)
    k = 384.0 / min(sw, sh_)
    w, h = max(2, int(round(sw * k / 2)) * 2), max(2, int(round(sh_ * k / 2)) * 2)
    small = os.path.join(work, "small.mp4")
    if not a.dry_run:
        sh(["ffmpeg", "-v", "error", "-y", "-i", cut, "-an", "-vf", "scale=%d:%d:flags=lanczos,setsar=1" % (w, h), "-crf", "14"] + ENC + BT709 + [small])
    text = re.sub(r"\s+", " ", a.prompt or "").strip()
    negative = getattr(a, "negative", None) or MMAUDIO_NEGATIVE
    wf = {"src": {"class_type": "LoadVideo", "inputs": {"file": os.path.basename(small) if a.dry_run else upload(small)}, "_meta": {"title": "Source Video"}},
          "srcc": {"class_type": "GetVideoComponents", "inputs": {"video": ["src", 0]}},
          "mm": {"class_type": "MMAudioModelLoader", "inputs": {"mmaudio_model": MMAUDIO_FILES["mmaudio_model"], "base_precision": "fp16"}},
          "fu": {"class_type": "MMAudioFeatureUtilsLoader", "inputs": {"vae_model": MMAUDIO_FILES["vae_model"], "synchformer_model": MMAUDIO_FILES["synchformer_model"],
                                                                       "clip_model": MMAUDIO_FILES["clip_model"], "mode": "44k", "precision": "fp16"}},
          "gen": {"class_type": "SuprfoxMMAudioSampler", "_meta": {"title": "Foley"}, "inputs": {
              "mmaudio_model": ["mm", 0], "feature_utils": ["fu", 0], "images": ["srcc", 0], "fps": float(rate), "duration": round(n / rate, 3),
              "steps": a.steps or 25, "cfg": a.cfg if a.cfg else 4.5, "seed": seed, "prompt": text, "negative_prompt": negative,
              "mask_away_clip": False, "force_offload": True}},
          "save": {"class_type": "SaveAudioAdvanced", "inputs": {"audio": ["gen", 0], "filename_prefix": prefix, "format": "flac"}}}
    if a.dry_run:
        print(json.dumps(wf, indent=1, ensure_ascii=False))
        return
    print("%s, %s: %s (%.1f s), seed %s" % (VEDIT_NAMES["foley"], VEDIT_ENGINES["mmaudio"], os.path.basename(a.video), n / rate, seed), flush=True)
    print("Prompt: " + (text or "(none, the picture decides)"), flush=True)
    saved, secs = execute(wf, parts, a.timeout)
    foley_finish(a, "mmaudio", saved, secs, cut, sw, sh_, rate, n, dst, audio)


def foley_gain(snd, target=-3.0):
    """Gain in dB that brings a too quiet audio track to a peak level of target (at most 24 dB, never make it quieter).
    In tests LTX Foley delivers a peak level of -13 dB, MMAudio of -1 dB: without compensation one engine would be barely audible."""
    try:
        r = subprocess.run(["ffmpeg", "-hide_banner", "-i", snd, "-af", "volumedetect", "-vn", "-f", "null", "-"], **TEXT)
        m = re.search(r"max_volume:\s*(-?[0-9.]+) dB", r.stderr)
        return min(24.0, max(0.0, target - float(m.group(1)))) if m else 0.0
    except Exception:
        return 0.0


def foley_finish(a, eng, saved, secs, cut, sw, sh_, rate, n, dst, audio):
    """Puts the generated audio track under the video: as new audio or mixed into the original audio."""
    snd = next((f for f in saved if f.lower().endswith((".flac", ".wav", ".mp3", ".opus"))), None)
    if not snd:
        die("ComfyUI returned no audio")
    os.makedirs(a.out, exist_ok=True)
    dur = n / rate
    mix = audio == "mix" and has_audio(cut)
    vol = max(0.0, float(a.volume if a.volume is not None else 1.0)) * 10 ** (foley_gain(snd) / 20.0)
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", cut, "-i", snd, "-map", "0:v:0", "-c:v", "copy"]
    if mix:
        cmd += ["-filter_complex", "[1:a]aresample=48000,volume=%.3f,apad[f];[0:a]aresample=48000[o];[o][f]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.89:level=0[a]" % vol, "-map", "[a]"]
    else:
        cmd += ["-filter_complex", "[1:a]aresample=48000,volume=%.3f,alimiter=limit=0.89:level=0,apad[a]" % vol, "-map", "[a]"]
    sh(cmd + [*AAC, "-t", "%.5f" % dur, "-movflags", "+faststart", dst])
    print("Done after %ds: %.1f s, %s. Separate audio track: %s" % (secs, dur, "sound effects mixed into the original audio" if mix else "new audio track", os.path.abspath(snd)))
    print("VEDIT " + json.dumps({"op": "foley", "engine": eng, "seconds": round(dur, 2), "width": sw, "height": sh_, "sound": os.path.abspath(snd), "mixed": mix}))
    print(os.path.abspath(dst))


def vedit_ltx_foley(a, cut, sw, sh_, rate, n, parts, work, dst, prefix, audio):
    """Sound effects with the Foley LoRA by Lightricks: LTX watches the (frozen) video and denoises only the audio track. The prompt describes
    what can be seen and heard. At most 7 seconds."""
    if n / rate > LTX_FOLEY_FRAMES / 24.0 + 0.05:
        die("LTX Foley scores at most 7 seconds in one go. Choose the part with --start and --seconds, or use --engine mmaudio (up to 30 s).")
    if not a.dry_run:
        if LTX_FOLEY_LORA not in options("LoraLoaderModelOnly", "lora_name"):
            die("The Foley LoRA is missing in ComfyUI: loras/" + LTX_FOLEY_LORA)
        for node in ("LTXVSetAudioVideoMaskByTime", "MultimodalGuider", "GuiderParameters"):
            if not node_exists(node):
                die("LTX Foley needs the node %s (ComfyUI-LTXVideo), which is missing in ComfyUI." % node)
    seed = a.seed if a.seed is not None else random.randrange(1, 2**48)
    k = (0.52e6 / (sw * sh_)) ** 0.5
    w, h = max(64, int(round(sw * k / 32)) * 32), max(64, int(round(sh_ * k / 32)) * 32)
    frames = max(9, min(LTX_FOLEY_FRAMES, int(round(n / rate * 24)) // 8 * 8 + 1))
    small = os.path.join(work, "foley_24.mp4")
    if not a.dry_run:
        sh(["ffmpeg", "-v", "error", "-y", "-i", cut, "-an", "-vf", "fps=24,scale=%d:%d:flags=lanczos,setsar=1" % (w, h), "-frames:v", str(frames), "-crf", "12"] + ENC + BT709 + [small])
    text = re.sub(r"\s+", " ", a.prompt or "").strip().rstrip(".")
    text = (text + "." if text else "Natural sound effects and ambience that match what happens in the video, in sync with the picture.")
    if "no speech" not in text.lower():
        text += LTX_FOLEY_TAIL
    cfg = a.cfg if a.cfg else 6.0
    wf = {"src": {"class_type": "LoadVideo", "inputs": {"file": os.path.basename(small) if a.dry_run else upload(small)}, "_meta": {"title": "Source Video"}},
          "srcc": {"class_type": "GetVideoComponents", "inputs": {"video": ["src", 0]}},
          "unet": {"class_type": "UNETLoader", "inputs": {"unet_name": MODELS["UNETLoader"], "weight_dtype": "default"}},
          "lora": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["unet", 0], "lora_name": LTX_FOLEY_LORA, "strength_model": a.lora_strength if a.lora_strength is not None else 1.0}},
          "clip": {"class_type": "CLIPLoader", "inputs": {"clip_name": MODELS["CLIPLoader"], "type": "ltxv", "device": "default"}},
          "vae": {"class_type": "VAELoader", "inputs": {"vae_name": MODELS["VAELoader"]}},
          "avae": {"class_type": "VAELoader", "inputs": {"vae_name": "ltx-2.5-audio-vae-bf16.safetensors"}},
          "pos": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["clip", 0], "text": text}, "_meta": {"title": "Prompt"}},
          "neg": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["clip", 0], "text": getattr(a, "negative", None) or LTX_FOLEY_NEGATIVE}},
          "cfps": {"class_type": "LTXVConditioning", "inputs": {"positive": ["pos", 0], "negative": ["neg", 0], "frame_rate": 24.0}},
          "enc": {"class_type": "VAEEncode", "inputs": {"pixels": ["srcc", 0], "vae": ["vae", 0]}},
          "alat": {"class_type": "LTXVEmptyLatentAudio", "inputs": {"frames_number": frames, "frame_rate": 24, "batch_size": 1, "audio_vae": ["avae", 0]}},
          "av": {"class_type": "LTXVConcatAVLatent", "inputs": {"video_latent": ["enc", 0], "audio_latent": ["alat", 0]}},
          "maskt": {"class_type": "LTXVSetAudioVideoMaskByTime", "_meta": {"title": "Freeze Video"}, "inputs": {
              "av_latent": ["av", 0], "positive": ["cfps", 0], "negative": ["cfps", 1], "model": ["lora", 0], "vae": ["vae", 0], "audio_vae": ["avae", 0],
              "start_time": 0.0, "end_time": 30.0, "video_fps": 24.0, "mask_video": False, "mask_audio": True, "mask_init_value_video": 0.0,
              "mask_init_value_audio": 0.0, "slope_len": 1}},
          "gpa": {"class_type": "GuiderParameters", "inputs": {"modality": "AUDIO", "cfg": cfg, "stg": 1.0 if cfg > 1 else 0.0, "perturb_attn": True, "rescale": 0.0, "modality_scale": 3.0 if cfg > 1 else 1.0,
                                                               "skip_step": 0, "cross_attn": True}},
          "gpv": {"class_type": "GuiderParameters", "inputs": {"modality": "VIDEO", "cfg": 1.0, "stg": 1.0 if cfg > 1 else 0.0, "perturb_attn": True, "rescale": 0.0, "modality_scale": 3.0 if cfg > 1 else 1.0,
                                                               "skip_step": 0, "cross_attn": True, "parameters": ["gpa", 0]}},
          "guider": {"class_type": "MultimodalGuider", "inputs": {"model": ["lora", 0], "positive": ["maskt", 0], "negative": ["maskt", 1], "parameters": ["gpv", 0], "skip_blocks": "29"}},
          "sig": {"class_type": "LTXVScheduler", "inputs": {"steps": a.steps or 30, "max_shift": 2.05, "base_shift": 0.95, "stretch": True, "terminal": 0.1, "latent": ["maskt", 2]}},
          "samp": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler"}},
          "noise": {"class_type": "RandomNoise", "inputs": {"noise_seed": seed}},
          "run": {"class_type": "SamplerCustomAdvanced", "inputs": {"noise": ["noise", 0], "guider": ["guider", 0], "sampler": ["samp", 0], "sigmas": ["sig", 0], "latent_image": ["maskt", 2]}},
          "sep": {"class_type": "LTXVSeparateAVLatent", "inputs": {"av_latent": ["run", 0]}},
          "dec": {"class_type": "LTXVAudioVAEDecode", "inputs": {"samples": ["sep", 1], "audio_vae": ["avae", 0]}},
          "save": {"class_type": "SaveAudioAdvanced", "inputs": {"audio": ["dec", 0], "filename_prefix": prefix, "format": "flac"}}}
    if a.dry_run:
        print(json.dumps(wf, indent=1, ensure_ascii=False))
        return
    print("%s, %s: %s (%.1f s), rendering %dx%d with %d frames, seed %s" % (VEDIT_NAMES["foley"], VEDIT_ENGINES["ltx-foley"], os.path.basename(a.video), n / rate, w, h, frames, seed), flush=True)
    print("Prompt: " + text, flush=True)
    saved, secs = execute(wf, parts, a.timeout)
    foley_finish(a, "ltx-foley", saved, secs, cut, sw, sh_, rate, n, dst, audio)


def wan_text(wf, positive, negative):
    """Text for the WanVideoWrapper through ComfyUI's own UMT5 encoder. Returns the node with the text embeds."""
    have = [] if DRY else options("CLIPLoader", "clip_name")
    t5 = next((f for f in WAN_T5 if f in have), WAN_T5[0])
    if not DRY and t5 not in have:
        die("The text encoder for Wan is missing in ComfyUI: text_encoders/" + WAN_T5[0])
    wf["wt5"] = {"class_type": "CLIPLoader", "inputs": {"clip_name": t5, "type": "wan", "device": "default"}}
    wf["wpos"] = {"class_type": "CLIPTextEncode", "inputs": {"clip": ["wt5", 0], "text": positive}, "_meta": {"title": "Prompt"}}
    wf["wneg"] = {"class_type": "CLIPTextEncode", "inputs": {"clip": ["wt5", 0], "text": negative}, "_meta": {"title": "Negative Prompt"}}
    wf["wtxt"] = {"class_type": "WanVideoTextEmbedBridge", "inputs": {"positive": ["wpos", 0], "negative": ["wneg", 0]}}
    return ["wtxt", 0]


def vedit_recam(a, cut, sw, sh_, rate, n, parts, work, dst, prefix, audio):
    """Camera move with ReCamMaster: the same scene, reshot with a camera that pans, tilts, zooms or moves in an arc."""
    if not a.dry_run:
        if not node_exists("WanVideoReCamMasterCameraEmbed"):
            die("The custom node ComfyUI-WanVideoWrapper is missing in ComfyUI.")
        if RECAM_MODEL not in options("WanVideoModelLoader", "model"):
            die("The model for ReCamMaster is missing in ComfyUI: diffusion_models/" + RECAM_MODEL)
    cam = a.camera or "orbit_right"
    W, H = (832, 480) if sw >= sh_ else (480, 832)
    frames, fps = 81, 16.0
    seed = a.seed if a.seed is not None else random.randrange(1, 2**48)
    text = re.sub(r"\s+", " ", a.prompt or "").strip() or "A high quality, realistic video with natural motion and consistent details."
    small = os.path.join(work, "recam_source.mp4")
    if not a.dry_run:
        # Wan works at 16 frames per second: 81 frames are a good 5 seconds. A shorter clip holds its last frame.
        sh(["ffmpeg", "-v", "error", "-y", "-i", cut, "-an", "-vf", "fps=16,scale=%d:%d:force_original_aspect_ratio=increase:flags=lanczos,crop=%d:%d,setsar=1,tpad=stop_mode=clone:stop=-1" % (W, H, W, H),
            "-frames:v", str(frames), "-crf", "8"] + ENC + BT709 + [small])
    wf = {"src": {"class_type": "LoadVideo", "inputs": {"file": os.path.basename(small) if a.dry_run else upload(small)}, "_meta": {"title": "Source Video"}},
          "srcc": {"class_type": "GetVideoComponents", "inputs": {"video": ["src", 0]}},
          "wmodel": {"class_type": "WanVideoModelLoader", "inputs": {"model": RECAM_MODEL, "base_precision": "bf16", "quantization": "disabled", "load_device": "offload_device",
                                                                    "attention_mode": "sdpa"}},
          "wvae": {"class_type": "WanVideoVAELoader", "inputs": {"model_name": WAN_VAE, "precision": "bf16"}},
          "enc": {"class_type": "WanVideoEncode", "inputs": {"vae": ["wvae", 0], "image": ["srcc", 0], "enable_vae_tiling": False, "tile_x": 272, "tile_y": 272, "tile_stride_x": 144,
                                                            "tile_stride_y": 128, "noise_aug_strength": 0.0, "latent_strength": 1.0}}}
    if cam.startswith("orbit"):
        deg = int(round(abs(a.azimuth) or 30)) * (1 if cam == "orbit_right" else -1)
        wf["cam"] = {"class_type": "WanVideoReCamMasterGenerateOrbitCamera", "_meta": {"title": "Camera"}, "inputs": {"num_frames": frames, "degrees": deg}}
    else:
        wf["cam"] = {"class_type": "WanVideoReCamMasterDefaultCamera", "_meta": {"title": "Camera"}, "inputs": {"camera_type": cam, "latents": ["enc", 0]}}
    wf["emb"] = {"class_type": "WanVideoReCamMasterCameraEmbed", "inputs": {"camera_poses": ["cam", 0], "latents": ["enc", 0]}}
    txt = wan_text(wf, text, WAN_NEGATIVE)
    wf["smp"] = {"class_type": "WanVideoSampler", "_meta": {"title": "Sampler"}, "inputs": {
        "model": ["wmodel", 0], "image_embeds": ["emb", 0], "text_embeds": txt, "steps": a.steps or 30, "cfg": a.cfg if a.cfg else 6.0, "shift": 5.0, "seed": seed,
        "force_offload": True, "scheduler": "unipc", "riflex_freq_index": 0, "rope_function": "comfy"}}
    wf["dec"] = {"class_type": "WanVideoDecode", "inputs": {"vae": ["wvae", 0], "samples": ["smp", 0], "enable_vae_tiling": False, "tile_x": 272, "tile_y": 272,
                                                           "tile_stride_x": 144, "tile_stride_y": 128}}
    wf["cv"] = {"class_type": "CreateVideo", "inputs": {"images": ["dec", 0], "fps": fps, "bit_depth": 8, "color_space": "sRGB", "chroma_subsampling": "auto", "codec": "none"}}
    wf["save"] = {"class_type": "SaveVideo", "inputs": {"video": ["cv", 0], "filename_prefix": prefix, "format": "auto", "codec": "auto"}}
    if a.dry_run:
        print(json.dumps(wf, indent=1, ensure_ascii=False))
        return
    print("%s, %s: %s (%.1f s, %dx%d), camera %s, rendering %dx%d with %d frames at 16 frames per second, seed %s" % (
        VEDIT_NAMES["angle"], VEDIT_ENGINES["recam"], os.path.basename(a.video), n / rate, sw, sh_, cam, W, H, frames, seed), flush=True)
    print("Prompt: " + text, flush=True)
    saved, secs = execute(wf, parts, a.timeout)
    raw = next((f for f in saved if f.lower().endswith((".mp4", ".webm", ".mov", ".mkv"))), None)
    if not raw:
        die("ComfyUI returned no video")
    os.makedirs(a.out, exist_ok=True)
    dur = min(n / rate, frames / fps)
    keep = int(round(dur * fps))
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", raw, "-i", cut, "-map", "0:v:0"]
    cmd += ["-map", "1:a:0", *AAC] if (audio == "keep" and has_audio(cut)) else ["-an"]
    sh(cmd + ["-vf", "setsar=1,setpts=N/16/TB", "-frames:v", str(keep), "-t", "%.5f" % dur, "-r", "16", "-crf", "12", "-movflags", "+faststart"] + ENC + BT709 + [dst])
    print("Done after %ds: %.1f s, %dx%d at 16 frames per second" % (secs, dur, W, H))
    print("VEDIT " + json.dumps({"op": "angle", "engine": "recam", "seconds": round(dur, 2), "width": W, "height": H}))
    print(os.path.abspath(dst))


def vedit_lipsync(a, cut, sw, sh_, rate, n, parts, work, dst, prefix, audio):
    """Lip sync with InfiniteTalk: the video stays, mouth and facial expression follow a new speech recording (--sound). Rendering is at
    832x480 and 25 frames per second, in windows of 81 frames that the model chains together itself."""
    snd = a.sound
    if not snd or not os.path.isfile(snd):
        die("Lip sync needs the speech recording: --sound FILE (audio or video with audio).")
    if not a.dry_run:
        if not node_exists("WanVideoImageToVideoMultiTalk"):
            die("The custom node ComfyUI-WanVideoWrapper is missing in ComfyUI.")
        own_node("SuprfoxWav2VecHidden")
        miss = []
        if TALK_FILES["model"] not in options("WanVideoModelLoader", "model"):
            miss.append("diffusion_models/" + TALK_FILES["model"])
        if TALK_FILES["talk"] not in options("MultiTalkModelLoader", "model"):
            miss.append("diffusion_models/" + TALK_FILES["talk"])
        if TALK_FILES["lora"] not in options("WanVideoLoraSelect", "lora"):
            miss.append("loras/" + TALK_FILES["lora"])
        if TALK_FILES["wav2vec"] not in options("Wav2VecModelLoader", "model"):
            miss.append("wav2vec2/" + TALK_FILES["wav2vec"])
        if TALK_FILES["clip_vision"] not in options("CLIPVisionLoader", "clip_name"):
            miss.append("clip_vision/" + TALK_FILES["clip_vision"])
        if miss:
            die("Models for InfiniteTalk are missing in ComfyUI: " + ", ".join(miss))
    fps = 25.0
    W, H = (832, 480) if sw >= sh_ else (480, 832)
    if abs(sw / float(sh_) - 1.0) < 0.12:
        W, H = 640, 640
    sdur = 0.0 if a.dry_run else float(sh(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", snd]).strip() or 0)
    if not a.dry_run and sdur < 0.4:
        die("The speech recording is too short or has no audio: " + snd)
    dur = min(n / rate, sdur or n / rate, TALK_SECONDS)
    frames = max(81, int(dur * fps) // 4 * 4 + 1)
    seed = a.seed if a.seed is not None else random.randrange(1, 2**48)
    vram, ram = machine()
    swap = a.block_swap if a.block_swap is not None else 40 if small_card() or 0 < vram < 20 * 2**30 else 20
    text = re.sub(r"\s+", " ", a.prompt or "").strip() or "A person is talking to the camera, natural facial expressions, realistic lip movement."
    small, voice = os.path.join(work, "talk_source.mp4"), os.path.join(work, "talk_audio.wav")
    if not a.dry_run:
        sh(["ffmpeg", "-v", "error", "-y", "-i", cut, "-an", "-vf", "fps=25,scale=%d:%d:force_original_aspect_ratio=increase:flags=lanczos,crop=%d:%d,setsar=1,tpad=stop_mode=clone:stop=-1" % (W, H, W, H),
            "-frames:v", str(frames), "-crf", "8"] + ENC + BT709 + [small])
        sh(["ffmpeg", "-v", "error", "-y", "-i", snd, "-vn", "-ac", "1", "-ar", "16000", "-af", "apad", "-t", "%.3f" % (frames / fps), voice])
    up = (lambda p: os.path.basename(p)) if a.dry_run else upload
    wf = {"src": {"class_type": "LoadVideo", "inputs": {"file": up(small)}, "_meta": {"title": "Source Video"}},
          "srcc": {"class_type": "GetVideoComponents", "inputs": {"video": ["src", 0]}},
          "first": {"class_type": "ImageFromBatch", "inputs": {"image": ["srcc", 0], "batch_index": 0, "length": 1}},
          "aud": {"class_type": "LoadAudio", "inputs": {"audio": up(voice)}, "_meta": {"title": "Speech"}},
          "talk": {"class_type": "MultiTalkModelLoader", "inputs": {"model": TALK_FILES["talk"]}},
          "swap": {"class_type": "WanVideoBlockSwap", "inputs": {"blocks_to_swap": swap, "offload_img_emb": False, "offload_txt_emb": False,
                                                                "use_non_blocking": ram >= 40e9,       # faster, but it locks the RAM, and Windows allows that for half of it only
                                                                "vace_blocks_to_swap": 0, "prefetch_blocks": 1, "block_swap_debug": False}},
          "wlora": {"class_type": "WanVideoLoraSelect", "inputs": {"lora": TALK_FILES["lora"], "strength": 1.0, "low_mem_load": False, "merge_loras": False}},
          "wmodel": {"class_type": "WanVideoModelLoader", "inputs": {"model": TALK_FILES["model"], "base_precision": "fp16", "quantization": "fp8_e4m3fn", "load_device": "offload_device",
                                                                    "attention_mode": "sdpa", "block_swap_args": ["swap", 0], "lora": ["wlora", 0], "multitalk_model": ["talk", 0]}},
          "wvae": {"class_type": "WanVideoVAELoader", "inputs": {"model_name": WAN_VAE, "precision": "bf16"}},
          "w2v": {"class_type": "Wav2VecModelLoader", "inputs": {"model": TALK_FILES["wav2vec"], "base_precision": "fp16", "load_device": "main_device"}},
          # transformers 5 no longer gives the package the intermediate layer outputs: our own node supplies them
          "w2vfix": {"class_type": "SuprfoxWav2VecHidden", "inputs": {"wav2vec_model": ["w2v", 0]}},
          "aemb": {"class_type": "MultiTalkWav2VecEmbeds", "_meta": {"title": "Speech Embeds"}, "inputs": {
              "wav2vec_model": ["w2vfix", 0], "audio_1": ["aud", 0], "normalize_loudness": True, "num_frames": frames, "fps": fps, "audio_scale": a.strength if a.strength != 1.0 else 1.5,
              "audio_cfg_scale": 1.0, "multi_audio_type": "para"}},
          "cvl": {"class_type": "CLIPVisionLoader", "inputs": {"clip_name": TALK_FILES["clip_vision"]}},
          "cve": {"class_type": "WanVideoClipVisionEncode", "inputs": {"clip_vision": ["cvl", 0], "image_1": ["first", 0], "strength_1": 1.0, "strength_2": 1.0, "crop": "center",
                                                                      "combine_embeds": "average", "force_offload": True, "tiles": 0, "ratio": 0.5}},
          "iemb": {"class_type": "WanVideoImageToVideoMultiTalk", "inputs": {"vae": ["wvae", 0], "width": W, "height": H, "frame_window_size": 81, "motion_frame": 9, "force_offload": False,
                                                                            "colormatch": "disabled", "start_image": ["first", 0], "tiled_vae": False, "clip_embeds": ["cve", 0],
                                                                            "mode": "infinitetalk", "output_path": ""}},
          "enc": {"class_type": "WanVideoEncode", "inputs": {"vae": ["wvae", 0], "image": ["srcc", 0], "enable_vae_tiling": False, "tile_x": 272, "tile_y": 272, "tile_stride_x": 144,
                                                            "tile_stride_y": 128, "noise_aug_strength": 0.0, "latent_strength": 1.0}}}
    txt = wan_text(wf, text, WAN_NEGATIVE)
    wf["smp"] = {"class_type": "WanVideoSampler", "_meta": {"title": "Sampler"}, "inputs": {
        "model": ["wmodel", 0], "image_embeds": ["iemb", 0], "text_embeds": txt, "samples": ["enc", 0], "multitalk_embeds": ["aemb", 0], "steps": a.steps or 4,
        "cfg": 1.0, "shift": 11.0, "seed": seed, "force_offload": True, "scheduler": "dpm++_sde", "riflex_freq_index": 0, "denoise_strength": 1.0, "batched_cfg": False,
        "rope_function": "comfy", "start_step": a.start_step, "end_step": -1, "add_noise_to_samples": True}}
    wf["dec"] = {"class_type": "WanVideoDecode", "inputs": {"vae": ["wvae", 0], "samples": ["smp", 0], "enable_vae_tiling": False, "tile_x": 272, "tile_y": 272,
                                                           "tile_stride_x": 144, "tile_stride_y": 128}}
    wf["cv"] = {"class_type": "CreateVideo", "inputs": {"images": ["dec", 0], "fps": fps, "bit_depth": 8, "color_space": "sRGB", "chroma_subsampling": "auto", "codec": "none"}}
    wf["save"] = {"class_type": "SaveVideo", "inputs": {"video": ["cv", 0], "filename_prefix": prefix, "format": "auto", "codec": "auto"}}
    if a.dry_run:
        print(json.dumps(wf, indent=1, ensure_ascii=False))
        return
    print("%s, %s: %s (%.1f s, %dx%d) to %s (%.1f s), rendering %dx%d with %d frames at 25 frames per second, seed %s" % (
        VEDIT_NAMES["lipsync"], VEDIT_ENGINES["infinitetalk"], os.path.basename(a.video), n / rate, sw, sh_, os.path.basename(snd), sdur, W, H, frames, seed), flush=True)
    saved, secs = execute(wf, parts, a.timeout)
    raw = next((f for f in saved if f.lower().endswith((".mp4", ".webm", ".mov", ".mkv"))), None)
    if not raw:
        die("ComfyUI returned no video")
    os.makedirs(a.out, exist_ok=True)
    out_dur = min(dur, probe(raw)[3] / fps)
    sh(["ffmpeg", "-v", "error", "-y", "-i", raw, "-i", snd, "-map", "0:v:0", "-map", "1:a:0", "-vf", "setsar=1,setpts=N/25/TB", "-r", "25", "-t", "%.5f" % out_dur,
        *AAC, "-crf", "12", "-movflags", "+faststart"] + ENC + BT709 + [dst])
    print("Done after %ds: %.1f s, %dx%d at 25 frames per second" % (secs, out_dur, W, H))
    print("VEDIT " + json.dumps({"op": "lipsync", "engine": "infinitetalk", "seconds": round(out_dur, 2), "width": W, "height": H}))
    print(os.path.abspath(dst))


def vedit(a):
    """Edits an existing video: replace or remove things, swap the background, change by instruction, style, character, frame,
    camera angle, plus frame interpolation and deflicker. In the end the target folder holds one video, intermediate results under <out>/parts/."""
    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            die("%s is missing on this computer (%s)" % (tool, gtconfig.ffmpeg_hint()))
    if not os.path.isfile(a.video):
        die("Video not found: " + a.video)
    op = a.op
    allowed, need_sel, need_prompt = VEDIT_OPS[op][1:]
    ready = None if a.engine or a.dry_run else vedit_installed()
    if a.behind and op != "remove":
        die("--behind belongs to --op remove.")
    eng = a.engine or vedit_default(op, bool(a.ref), ready, bool(a.behind))
    if op == "edit" and not a.engine:
        if a.ref and (ready is None or ready.get(VEDIT_SCENE)):
            eng = VEDIT_SCENE                 # Edit Anything takes no reference images
        elif getattr(a, "rewrite", False) and not a.dry_run:
            routed = vedit_route(a)
            eng = routed if routed and ready.get(routed) else eng
            print("ENGINE " + eng, flush=True)            # for SUPRfox: this engine is running
    if eng not in allowed:
        die("Available engines for '%s': %s" % (VEDIT_NAMES[op], ", ".join(allowed)))
    META["model"] = eng
    mp_auto = not a.mp
    if mp_auto:
        a.mp = round(VEDIT_MP.get(eng, 0.9) * max(0.3, min(2.0, getattr(a, "mp_scale", None) or 1.0)), 2)
    refs = [r for r in (a.ref or [])]
    for r in refs:
        if not os.path.isfile(r):
            die("Reference image not found: " + r)
    if eng in VEDIT_LTX and refs:
        die("The %s engine takes no reference images." % VEDIT_ENGINES[eng])
    if op == "swap" and not refs:
        die("Swapping the character needs an image of the new character (--ref).")
    selecting = bool(a.mask or a.what or a.points or a.text or a.init)
    if op == "remove" and not a.engine and not selecting:
        eng = "clean"          # nothing marked: Clean Plate removes people, vehicles and everything moving
    if eng == "clean":
        selecting = False
    if a.behind and eng not in VEDIT_PAINTERS:
        die("--behind needs a selection and one of the engines %s." % ", ".join(VEDIT_PAINTERS))
    if not a.dry_run and not (vedit_installed() if ready is None else ready).get(eng):
        die("%s is not ready, models or nodes are missing in ComfyUI." % VEDIT_ENGINES[eng], VEDIT_PACKS.get(eng))
    a.negative_used = getattr(a, "negative", None) or VEDIT_NEGATIVE.get(eng, "")
    if op == "background" and not selecting:
        a.what, selecting = "background", True
    if op == "remove" and eng != "clean" and not (a.mask or a.what or a.points or a.init) and a.text:
        a.what = "object"
    if need_sel and not selecting and eng != "clean":
        die("'%s' needs a selection: --mask (mask video or image) or --select, --text, --points, --init." % VEDIT_NAMES[op])
    if eng in ("inpaint", "ltx-fill") and op != "outpaint" and not selecting:
        die("The engine %s needs a selection." % VEDIT_ENGINES[eng])
    if need_prompt and not (a.prompt or "").strip() and not (refs and op in ("replace", "background")):
        die("The description (prompt) is missing.")
    if op == "restyle" and not (a.prompt or "").strip() and not refs:
        die("A new style needs a description or a style image (--ref).")
    work = tempfile.mkdtemp(prefix="vedit_")
    parts = os.path.join(a.out, "parts")
    stamp = time.strftime("%Y%m%d_%H%M%S")
    stem = re.sub(r"_(replaced|removed|background|outpainted|edited|restyled|swapped|angle|night|cutout|mask|screen|foley|lipsync|upscaled|interpolated|slowmo|deflickered)_\d{8}_\d{6}$", "", os.path.splitext(os.path.basename(a.video))[0])[:50]
    limit = {True: H3_MAX_FRAMES, False: LTX_EDIT_FRAMES}[eng in VEDIT_H3] if eng not in VEDIT_UTIL + VEDIT_TOOLS else a.max_frames
    if eng == "mmaudio":
        limit = int(MMAUDIO_SECONDS * 32)
    if eng == "recam":
        limit = 164
    if eng == "infinitetalk":
        limit = int(TALK_SECONDS * 32)
    if eng == "void":
        limit = VOID_MAX_FRAMES
    cut, sw, sh_, rate, n, more = vsegment_cut(a.video, os.path.join(work, "part.mp4"), a.start, a.seconds, limit)
    if more:
        print("Note: only %d frames will be edited (%.1f s), a single pass cannot take more. Choose the part with --start and --seconds." % (n, n / rate), flush=True)
    full = (0, 0, sw, sh_)
    audio = a.audio or "keep"
    tag = {"replace": "replaced", "remove": "removed", "background": "background", "outpaint": "outpainted", "edit": "edited", "restyle": "restyled",
           "swap": "swapped", "angle": "angle", "night": "night", "matte": "cutout", "screen": "screen", "foley": "foley", "lipsync": "lipsync", "upscale": "upscaled", "interpolate": "slowmo" if a.slowmo else "interpolated",
           "deflicker": "deflickered"}[op]
    dst = os.path.join(a.out, "%s_%s_%s.mp4" % (stem, tag, stamp))
    prefix = "suprfox/vedit_%s_%s" % (op, stamp)

    if eng in VEDIT_UTIL:
        vedit_util(a, op, eng, cut, sw, sh_, rate, n, parts, work, dst, prefix, audio)
        if a.free and not a.dry_run:
            post_json("/free", {"unload_models": True, "free_memory": True})
            print("VRAM on the GPU machine freed again.")
        return
    if eng in VEDIT_TOOLS:
        if eng == "mmaudio" and n / rate > MMAUDIO_SECONDS:
            die("MMAudio adds sound to at most %d seconds in one go. Choose the part with --start and --seconds." % MMAUDIO_SECONDS)
        if eng in ("mmaudio", "ltx-foley") and a.rewrite and (a.prompt or "").strip() and not a.dry_run:
            better = vedit_rewrite(a, op, eng, cut, None, work, n, sw, sh_, [])
            if better:
                a.prompt, a.rewritten = better, True
                print("Prompt: " + better, flush=True)
        {"matanyone": vedit_matte, "screen": vedit_screen, "mmaudio": vedit_foley, "ltx-foley": vedit_ltx_foley, "recam": vedit_recam, "infinitetalk": vedit_lipsync}[eng](
            a, cut, sw, sh_, rate, n, parts, work, dst, prefix, a.audio or ("new" if op == "foley" else "keep"))
        if a.free and not a.dry_run:
            post_json("/free", {"unload_models": True, "free_memory": True})
            print("VRAM on the GPU machine freed again.")
        return

    # selection: a finished mask, or track it now
    mask = None
    if a.mask:
        if not os.path.isfile(a.mask):
            die("Mask not found: " + a.mask)
        mask = a.mask
    elif selecting:
        if a.dry_run:
            mask = cut
        else:
            mask = track_mask(a, cut, work)
    box = None
    if mask and not a.dry_run:
        mean, first, box, hit, total = mask_coverage(mask)
        if hit == 0:
            die("The selection is empty. Mark the area again or describe it differently.")
        print("Selection: %.1f %% of the image on average, in %d of %d frames" % (mean * 100, hit, total), flush=True)

    # Shape of the selection: outline (the new thing fills exactly the old shape) or box (room for a different shape, needed for removal by inpainting)
    shape = getattr(a, "shape", None) or "auto"
    if shape == "auto":
        if op == "remove" and eng == "inpaint":
            shape = "box"
        elif op == "replace" and mask and getattr(a, "rewrite", False) and not a.dry_run:
            shape = vedit_shape(a, cut, mask, work, n, sw, sh_)
        else:
            shape = "outline"
    a.shape_used = shape
    if op == "replace" and shape == "box" and not a.engine and not refs and (ready is None or ready.get("ref")):
        # A different thing with a different shape: H3 reference understands "replace A with B" on the whole image and fits the new thing into the scene
        # (test: large wine barrel instead of a bicycle), H3 inpainting tends to paint something small with extras into the box. The selection is only
        # used here to composite the result into the original.
        eng = "ref"
        if mp_auto:
            a.mp = round(VEDIT_MP.get(eng, 0.9) * max(0.3, min(2.0, getattr(a, "mp_scale", None) or 1.0)), 2)
        print("Engine chosen: %s (the new thing has a different shape than what is marked)" % VEDIT_ENGINES[eng], flush=True)
        print("ENGINE " + eng, flush=True)
    if a.lora_strength is None:
        a.lora_strength = VEDIT_LORA_STRENGTH.get(eng, 1.0)
    if op == "angle" and eng == "ref" and not (a.prompt or "").strip():
        die("Changing the camera angle with MiniMax H3 reference needs a description of the new camera (prompt).")
    META["model"] = eng                # the engine may have changed above: this way the right one shows up in the queue and history

    # render size and length
    h3 = eng in VEDIT_H3
    grid = 32 if h3 else 16 if eng == "void" else 64
    pad = canvas = inner = None
    if op == "outpaint":
        aw, ah = (float(x) for x in a.aspect.split(":"))
        ar = aw / ah
        cw_, ch_ = max(sw, sh_ * ar), max(sh_, sw / ar)            # area at the scale of the original
        if cw_ < sw * 1.02 and ch_ < sh_ * 1.02:
            die("The video already has the aspect ratio %s." % a.aspect)
        beside = ar > sw / sh_                      # new area left and right, otherwise above and below
        if beside and a.position in ("top", "bottom"):
            die("In %s the new area lies left and right of the video, so --position can only be left, center or right." % a.aspect)
        if not beside and a.position in ("left", "right"):
            die("In %s the new area lies above and below the video, so --position can only be top, center or bottom." % a.aspect)
        a.beyond = {"left": "on the right", "right": "on the left", "top": "below", "bottom": "above"}.get(a.position, "on the left and on the right" if beside else "above and below")
        W, H = vedit_size(int(cw_), int(ch_), a.mp, grid)
        fk = min(1.0, 2560.0 / max(cw_, ch_))                        # output: the original stays as large as possible
        even = lambda *v: tuple(int(round(x / 2.0)) * 2 for x in v)
        canvas, inner = even(cw_ * fk, ch_ * fk), even(sw * fk, sh_ * fk)
        room = canvas[0] - inner[0], canvas[1] - inner[1]
        inner += ({"left": 0, "right": room[0]}.get(a.position, room[0] // 4 * 2), {"top": 0, "bottom": room[1]}.get(a.position, room[1] // 4 * 2))
        rect = full
    else:
        # Small selection: render only its surroundings, enlarged to the render size (up to 3x). In the full frame a small thing is only a few latent
        # points in size: H3 inpainting then paints nothing or flat shapes there (test: barrel instead of bicycle only appeared in the crop),
        # Edit Anything even renders the first stage at half size. Large selections (over 30 % of the image) run on the full frame.
        mode = "off" if not mask else "zoom" if (eng in ("ltx", "inpaint", "void", "ltx-fill") and a.crop == "auto") else a.crop
        rect = vedit_rect(sw, sh_, box, a.mp, mode)
        W, H = vedit_size(rect[2], rect[3], a.mp, grid, lo=a.mp if (mode == "zoom" and rect != full) else 0.4)
        if rect != full:
            print("Crop: %dx%d at %d,%d, rendered as %dx%d" % (rect[2], rect[3], rect[0], rect[1], W, H), flush=True)
    if h3:
        frames = min(H3_MAX_FRAMES, max(22, -(-(n - 5) // 17) * 17 + 5))
    elif eng == "void":
        frames = min(VOID_MAX_FRAMES, max(13, -(-(n + 3) // 8) * 8 - 3))          # 8k-3: only then is the latent length even
    else:
        frames = -(-(n - 1) // 8) * 8 + 1
        while frames * W * H > LAYOUT_BUDGET and W > 512:          # too many pixels for a single pass: render smaller
            W, H = snap(W * 0.9, 64), snap(H * 0.9, 64)
    if op == "outpaint":        # the same rectangle at the render size. That one is on the grid and may have a slightly different shape: source and result are squeezed alike
        pad = even(inner[0] * W / canvas[0], inner[1] * H / canvas[1], inner[2] * W / canvas[0], inner[3] * H / canvas[1])
    masked = bool(mask) or op == "outpaint"
    if getattr(a, "rewrite", False) and not a.dry_run and not a.behind:
        better = vedit_rewrite(a, op, eng, cut, mask, work, n, sw, sh_, refs)
        if better:
            a.prompt, a.rewritten = better, True
    prompt = vedit_prompt(a, op, eng, bool(refs))

    src_c = vedit_src_prep(cut, os.path.join(work, "source.mp4"), rect, full, W, H, frames, pad)
    mask_c = None
    if op == "outpaint":
        mask_c = vedit_border_mask(os.path.join(work, "mask.mp4"), W, H, pad, frames, rate, a.grow if a.grow is not None else 16)
    elif mask:
        # shape box: the mask is a box around the selection (see vedit_mask_prep), with a little margin
        grow = a.grow if a.grow is not None else 24 if shape == "box" else {"replace": 10, "remove": 18, "background": 4}.get(op, 10)
        mask_c = vedit_mask_prep(mask, os.path.join(work, "mask.mp4"), (sw, sh_), rect, full, W, H, frames, rate, grow, temporal=not a.static,
                                 box=(shape == "box"))
    if a.dry_run:
        up = lambda p: os.path.basename(p)
    else:
        up = upload
    comp_mask = mask_c
    if h3:
        wf, seed = vedit_h3_graph(a, eng, prompt, up(src_c), up(mask_c) if (mask_c and eng == "inpaint") else None, W, H, frames, prefix, refs)
    elif eng == "void":
        if not a.dry_run:
            miss = [name for node, field, name in VOID_FILES if name not in options(node, field)]
            if miss:
                die("Models for VOID are missing in ComfyUI: " + ", ".join(miss))
            quad, comp_mask = vedit_void_masks(mask_c, os.path.join(work, "quad.mp4"), os.path.join(work, "composite.mp4"), a.ring)
        else:
            quad = mask_c
        wf, seed = vedit_void_graph(a, prompt, up(src_c), up(quad), W, H, frames, rate, prefix)
    else:
        wf, seed = vedit_ltx_graph(a, eng, prompt, up(src_c), W, H, frames, rate, prefix, mask=up(mask_c) if (eng == "ltx-fill" and mask_c) else None)
    if a.dry_run:
        print(json.dumps(wf, indent=1, ensure_ascii=False))
        return
    for name in ([VEDIT_LORAS[eng]] if eng in VEDIT_LORAS else []):
        loader = "LTXICLoRALoaderModelOnly" if eng in VEDIT_LTX else "LoraLoaderModelOnly"
        if name not in options(loader, "lora_name"):
            die("For %s, ComfyUI is missing: loras/%s" % (VEDIT_ENGINES[eng], name))
    print("%s, %s: %s (%.1f s, %dx%d), rendering at %dx%d%s with %d frames, seed %s" % (
        VEDIT_NAMES[op], VEDIT_ENGINES[eng], os.path.basename(a.video), n / rate, sw, sh_, W, H,
        " in crop %dx%d" % (rect[2], rect[3]) if rect != full else "", frames, seed), flush=True)
    print("Prompt: " + prompt, flush=True)
    saved, secs = execute(wf, parts, a.timeout)
    # with --keep-warp the pre-warped input (..._warp_...) sits next to it: that is not the result
    raw = next((f for f in saved if "_warp_" not in os.path.basename(f) and f.lower().endswith((".mp4", ".webm", ".mov", ".mkv"))), None)
    if not raw:
        die("ComfyUI did not return a video")
    print("Rendered after %ds, compositing into the original ..." % secs, flush=True)
    os.makedirs(a.out, exist_ok=True)
    blur = a.blur if a.blur is not None else {"background": 4, "outpaint": 12}.get(op, 8)
    if op == "outpaint":
        # the original stays sharp, the border comes from the model
        base = os.path.join(work, "plate.mp4")
        sh(["ffmpeg", "-v", "error", "-y", "-i", cut, "-vf", "scale=%d:%d:flags=lanczos,pad=%d:%d:%d:%d:color=black,setsar=1" % (inner[:2] + canvas + inner[2:]),
            "-crf", "8", "-c:a", "copy"] + ENC + BT709 + [base])
        vedit_composite(base, raw, mask_c, dst, (0, 0, canvas[0], canvas[1]), n, rate, blur, audio)
        fw, fh = canvas
    elif masked:
        vedit_composite(cut, raw, comp_mask, dst, rect, n, rate, blur, audio)
        fw, fh = sw, sh_
    else:
        # Without a selection the whole frame comes from the model. If the render size is close to the original (up to 1.4x per edge), the result gets
        # the original size, so it replaces the clip one to one in an edit. Below that it stays at the render size, then --op upscale is worthwhile.
        k = math.sqrt(W * H / float(sw * sh_))
        fw, fh = (sw, sh_) if k >= 0.7 else (int(round(sw * k / 2)) * 2, int(round(sh_ * k / 2)) * 2)
        vedit_finish(cut, raw, dst, (fw, fh), n, rate, audio)
    print("Done: %.1f s, %dx%d%s" % (n / rate, fw, fh, "" if masked or op == "outpaint" or k >= 1 else " (rendered at %dx%d)" % (W, H)))
    print("VEDIT " + json.dumps({"op": op, "engine": eng, "seconds": round(n / rate, 2), "width": fw, "height": fh, "masked": masked}))
    print(os.path.abspath(dst))
    if a.free:
        post_json("/free", {"unload_models": True, "free_memory": True})
        print("VRAM on the GPU machine freed again.")


def select_args(p):
    p.add_argument("--text", help="description of the object in English, e.g. \"red car\"")
    p.add_argument("--points", help="click points on the object in video pixels: \"640,360 700,400\"")
    p.add_argument("--exclude", help="click points that do not belong to it")
    p.add_argument("--init", metavar="IMAGE", help="mask image for the marked frame (white = selected), e.g. painted with the brush")
    p.add_argument("--frame", type=int, default=0, help="number of the frame (from 0, within the chosen part) that --points and --init apply to. "
                                                        "Tracking runs forward and backward from there")
    p.add_argument("--static", action="store_true", help="--init applies unchanged to all frames (no tracking)")
    p.add_argument("--invert", action="store_true", help="invert the selection")
    p.add_argument("--start", type=float, default=0.0, help="from this second of the video")
    p.add_argument("--seconds", type=float, help="only this many seconds")
    p.add_argument("--per-frame", action="store_true", help="subject/background only: cut out each frame separately instead of tracking the subject of the first frame")
    p.add_argument("--max-objects", type=int, default=6, help="maximum number of objects SAM 3 tracks (default 6)")
    p.add_argument("--threshold", type=float, default=0.5, help="detection threshold (lower = more generous)")
    p.add_argument("--resolution", type=int, default=1024, help="render resolution of BiRefNet")

# ---------------------------------------------------------------- (vedit:end)


# Without --model a command takes the first model of its list whose files are there. A dry run shows the first one, and if none is installed, the message about the
# missing files names it. The other models of the kind follow at the end (default_order): whoever has only installed one of those gets it.
DEFAULT_MODELS = {"image": ("klein", "zimage-turbo", "moss", "qwen-turbo", "qwen", "krea", "flux2-turbo", "ernie-turbo", "ming", "ideogram4-turbo", "zimage", "ernie"),
                  "edit": ("klein", "qwen-turbo", "qwen", "moss", "flux2-turbo", "ideogram46", "ming"),
                  "inpaint": ("qwen", "qwen-turbo", "klein", "moss", "ideogram46", "flux2-turbo", "ming"),
                  "video": ("ltx",), "music": ("yue2", "ace-flash")}
DEFAULT_ENV = {"image": "COMFY_IMAGE_MODEL", "edit": "COMFY_IMAGE_MODEL", "inpaint": "COMFY_INPAINT_MODEL", "video": "COMFY_MODEL"}


def default_order(kind):
    """All models that can do this kind of job (image, edit, inpaint, video, music), the preferred ones first."""
    if kind == "video":
        rest = [m for m in MODEL_FILES if m != "h3-ref"]          # H3 reference is only right for jobs with reference images
    elif kind == "music":
        rest = list(MUSIC_MODELS)
    else:
        fits = {"image": lambda k, m: True, "inpaint": lambda k, m: can_inpaint(k),
                "edit": lambda k, m: (m.get("edit") or not m.get("family")) and m.get("family") != "krea"}[kind]       # Krea takes an image only as a style
        rest = [k for k, m in IMAGE_MODELS.items() if not m.get("min_refs") and fits(k, m)]
    return tuple(dict.fromkeys(DEFAULT_MODELS[kind] + tuple(rest)))


def default_model(kind):
    """The model when none is given: from the environment, otherwise the first one that is installed."""
    order, env = default_order(kind), os.environ.get(DEFAULT_ENV.get(kind, ""))
    if env:
        if env not in (MODEL_FILES if kind == "video" else IMAGE_MODELS):
            die("%s names an unknown model: %s" % (DEFAULT_ENV[kind], env))
        return env
    if DRY and not reachable():
        return order[0]
    missing = {"video": lambda m: [x for x in missing_models(m) if x != H3_LORA], "music": lambda m: music_missing(False, m), "image": lambda m: image_files(m)[1]}.get(
        kind, lambda m: image_files(m, edit=True)[1])
    got = next((m for m in order if not missing(m)), None)
    if got and got != order[0]:
        print("Model: %s (%s is not installed)" % (got, order[0]), file=sys.stderr if DRY else sys.stdout, flush=True)
    return got or order[0]


def common(p, res=True, shape="16:9"):
    p.add_argument("prompt", help="description in English, feel free to be detailed (camera, light, sound, dialog)")
    p.add_argument("--model", choices=sorted(MODEL_FILES),
                   help="ltx = LTX-2.5 (default if installed), ltx-uncensored = finetune, h3 = MiniMax H3, h3-ref = MiniMax H3 with reference images")
    p.add_argument("--keyframe", action="append", metavar="SEC:IMAGE",
                   help="h3 and h3-ref only: anchor an image at a point in time, repeatable, e.g. 0:start.png 4.5:middle.png end:final.png")
    p.add_argument("--ref", action="append", metavar="IMAGE",
                   help="h3-ref only: reference image for a character or style, in the prompt <Picture 1>, <Picture 2> and so on (at most 9)")
    p.add_argument("--ref-video", action="append", metavar="VIDEO",
                   help="h3-ref only: reference video (2 to 15 s) for motion, camera move, character or style, in the prompt <Video 1> and so on (at most 3)")
    p.add_argument("--ref-video-audio", action="store_true", help="h3-ref only: also pass the audio track of the reference videos")
    p.add_argument("--ref-audio", action="append", metavar="AUDIO", help="h3-ref only: reference audio track (voice, music), in the prompt <Audio 1> "
                                                                       "and so on (at most 3)")
    p.add_argument("--control", metavar="VIDEO",
                   help="h3 and h3-ref only: control video (depth, edges, pose or grayscale), sets motion, camera and composition frame by frame. "
                        "Size (aspect ratio of the video at --mp) and length follow the video, --seconds shortens it")
    p.add_argument("--control-type", default="raw", choices=["raw", "canny", "gray"],
                   help="raw = the video already is the control signal (default, e.g. a depth pass from Blender), canny = have the GPU machine "
                        "compute edges, gray = convert to grayscale (control model 2.0 only)")
    p.add_argument("--canny", default="0.4,0.8", metavar="LOW,HIGH", help="thresholds for --control-type canny (default 0.4,0.8, lower = more edges)")
    p.add_argument("--control-strength", type=float, default=1.0, help="how strongly the control video guides (default 1.0)")
    p.add_argument("--control-end", type=float, default=1.0, help="share of the steps in which the control video takes effect (default 1.0)")
    p.add_argument("--control-version", choices=sorted(H3_CONTROL), help="force control model 2 or 1 (default: 2 if installed)")
    p.add_argument("--ref-size", default="match", choices=["match", "max"], help="h3-ref only: max = factor in references at a larger size (more "
                                                                                 "accurate, much slower)")
    p.add_argument("--steps", type=int, help="h3-ref only: steps (default 20)")
    p.add_argument("--dry-run", action="store_true", help="only print the graph, send nothing to ComfyUI")
    p.add_argument("--turbo", action="store_true", help="h3 only: 8 instead of 20 steps with the Lightning LoRA (faster, slightly weaker)")
    p.add_argument("--loop", action="store_true",
                   help="seamless loop: start and end image are the same, the duplicate final frame is dropped, the sound is crossfaded at the "
                        "seam. With t2v the start image is made in a short preliminary run, with i2v it is the image, with h3-ref use --keyframe "
                        "0:IMAGE")
    p.add_argument("--seconds", type=int, default=5, help="length in seconds (default 5)")
    p.add_argument("--fps", type=int, default=24, choices=[24, 25, 48, 50])
    if res:
        p.add_argument("--aspect", default=shape, choices=sorted(ASPECTS), help="aspect ratio (default: %s)" % (shape or "the shape of the image. Any other "
                       "one crops it, H3 always takes the shape of the image"))
        p.add_argument("--mp", type=float, default=0.9, help="output megapixels (0.9 = 1280x704, 0.4 = 832x448 for quick tests)")
    p.add_argument("--seed", type=int)
    p.add_argument("--negative", help="your own negative prompt")
    p.add_argument("--enhance", action="store_true", help="have the small Gemma model enhance the prompt (adds 1 to 2 minutes)")
    p.add_argument("--rewrite", action="store_true", help="have the local language model turn your request (short, in any language) into the model's "
                                                          "English format (adds about 30 seconds)")
    p.add_argument("--out", default="suprfox-output", help="target folder on this computer")
    p.add_argument("--timeout", type=int, default=3600)
    p.add_argument("--free", action="store_true", help="unload models from VRAM afterwards (e.g. before gaming)")


# ---------------------------------------------------------------- (rewrite:begin) rewrite prompts for image, video and music

REWRITE_CMDS = ("t2v", "i2v", "flf2v", "extend", "image", "edit", "inpaint", "music")
REWRITE_HEAD = ("You turn a user's wish into a prompt for a generative AI model. The wish may be written in German or any other language and may be "
                "very short. Write the prompt in English: translate every word of the wish, no word of another language remains outside quotation "
                "marks. Keep every concrete detail the user gives. Add only what the prompt format asks for, and "
                "never add people, things or events the user did not ask for. Words that are to be spoken, sung or shown as written text stay "
                "exactly as the user wrote them, in their original language, inside double quotes. Tags in angle brackets such as <Picture 1>, "
                "<Video 1>, <Audio 1>, <ref_image_0> or <image1> stay unchanged. %s"
                "Reply with the prompt only: no explanation, no heading, no quotes around it.\n")
REWRITE_MUSIC = ("The language of the wish says nothing about the language of the song. Name a singing language only if the wish names one or the "
                 "user message states it. If the song is an instrumental, do not mention any voice, singer, choir, singing or language at all. ")
REWRITE_LANGS = ("English", "German", "Spanish", "French", "Italian", "Portuguese", "Japanese", "Korean", "Chinese", "Mandarin", "Cantonese", "Russian", "Turkish", "Dutch")
REWRITE_STOP = {"German": "der die das und ich nicht ist ein eine du mir mich dich wir auf mit von zu den dem im für so wie war hab bin sind kein nur noch",
                "English": "the and you is my me your of to in on it we are was be not for with this that all so no just when what love"}


REWRITE_LANG_WORDS = {"deutsch": "German", "german": "German", "englisch": "English", "english": "English", "spanisch": "Spanish", "spanish": "Spanish",
                      "französisch": "French", "franzoesisch": "French", "french": "French", "italienisch": "Italian", "italian": "Italian",
                      "portugiesisch": "Portuguese", "portuguese": "Portuguese", "japanisch": "Japanese", "japanese": "Japanese", "koreanisch": "Korean",
                      "korean": "Korean", "chinesisch": "Chinese", "chinese": "Chinese", "russisch": "Russian", "russian": "Russian",
                      "türkisch": "Turkish", "tuerkisch": "Turkish", "turkish": "Turkish"}


def wish_language(text):
    """The vocal language, if the request names one ('deutsches Lied', 'englisch gesungen', 'auf Spanisch')."""
    low = (text or "").lower()
    for word, lang in REWRITE_LANG_WORDS.items():
        if re.search(r"(?<![a-zäöüß])%s(e|er|es|en|em)?(?![a-zäöüß])" % word, low):
            return lang
    return None


def music_tags_fix(line, lang, inst):
    """YuE2 style line: the code sets the vocal language (in front, only if known), an instrumental gets neither language nor voice."""
    tags = [t.strip() for t in line.split(",") if t.strip()]
    tags = [t for t in tags if t.lower() not in [l.lower() for l in REWRITE_LANGS]]
    if inst:
        tags = [t for t in tags if not re.search(r"\b(vocals?|voices?|singer|singing|sung|choir|rapper|rap vocals?)\b", t, re.I)]
    return ", ".join(([lang] if lang and not inst else []) + tags)


def music_text_fix(new, lang, inst, minimax):
    """ACE and MiniMax Music: no invented vocal language, and an instrumental gets no voice, even if the language model writes one."""
    langs = "|".join(REWRITE_LANGS)
    if not lang or inst:
        new = re.sub(r",?\s*(and\s+)?((singing|sung|sings|delivered|performed)\s+)?in (%s)\b" % langs, "", new)
        new = re.sub(r"\b(%s)(-language)? (vocals?|voice|lyrics|singing|singer)" % langs, r"\3", new)
    voice = re.compile(r"\b(vocals?|voices?|singers?|singing|sings|sung|choir|chorus of voices|rapper)\b", re.I)
    if inst and minimax:
        new = re.sub(r"Vocal Details:.*?(?=Arrangement:|$)", "Vocal Details: instrumental, no vocals. ", new, flags=re.S)
    elif inst:
        # "without any vocals" is correct and harmless: remove only the phrase, not the whole clause
        new = re.sub(r",?\s*(and\s+)?(with no|without(\s+any)?|free of|no)\s+(lead\s+)?(vocals?|voices?|singing|singers?|lyrics)\b", "", new, flags=re.I)
    if inst and not minimax and voice.search(new):
        keep = []
        for sent in re.split(r"(?<=[.!?])\s+", new):
            parts = [c for c in sent.split(", ") if not voice.search(c)]
            if parts:
                keep.append(", ".join(parts))
        new = " ".join(keep)
    new = re.sub(r"\s{2,}", " ", new).strip()
    return new if not new or new[-1] in ".!?" else new + "."


def lyrics_language(words):
    """Rough detection of the song language (German or English) by common words. For anything else or in doubt: None."""
    toks = re.findall(r"[a-zA-ZäöüÄÖÜß']+", (words or "").lower())
    if len(toks) < 6:
        return None
    hits = {k: sum(t in set(v.split()) for t in toks) for k, v in REWRITE_STOP.items()}
    best = max(hits, key=hits.get)
    other = min(hits, key=hits.get)
    return best if hits[best] >= 3 and hits[best] >= 2 * max(1, hits[other]) else None


REWRITE_SPEECH = ("\nThe wish contains words in quotation marks. If someone speaks them, write them into the prompt as: <the speaker, named by what "
                  "is seen, for example The old man> says in <the language the words are written in>: \"<the words exactly as given>\". If they "
                  "are written text in the scene (a sign, a label), keep them in double quotes as that text. Add no other speech.")
REWRITE_SILENT = "\nNobody speaks in this clip: write no dialogue, no narration and no sentence with says."
REWRITE_QUOTED = re.compile(r"\"[^\"]{2,}\"|\u201e[^\u201c\u201d]{2,}[\u201c\u201d]|\u201c[^\u201d]{2,}\u201d|\u00bb[^\u00ab]{2,}\u00ab|\u00ab[^\u00bb]{2,}\u00bb")
# "... continues where the sign was", "... in place of the sign": a model that cannot see the picture would paint the sign again
REWRITE_GONE = re.compile(r",?\s*(?:right\s+|exactly\s+)?(?:where\s+(?:the|a|an|it|they|there)\b[^,.;]{0,40}?\b(?:was|were|used to be|had been|once stood)"
                          r"|in(?:stead|\s+(?:the\s+)?place) of (?:the|a|an)\s[^,.;]{1,40})(?=[,.;]|\s*$)", re.I)
REWRITE_FRAME = {
    "inpaint": ("\nIn the picture to change, a red frame marks the area. The frame is only for you: the model does not see it and would choose a place by "
                "itself. So look at what is inside the frame and next to it. A wish that only names a thing wants this thing added: nothing is replaced, the "
                "prompt starts with Add and names the place by what is inside the frame or next to it. If the wish asks to change or remove something, "
                "name the thing inside the frame. Never mention the frame."),
    "inpaint-blind": ("\nIn the picture to change, a red frame marks the area. The frame is only for you, never mention it. Take the ground, the "
                      "surfaces, the colors and the light from what is inside the frame and right next to it."),
}
REWRITE_PICS = "The attached images are what the user gives to the model, in this order: %s. Look at them and write so that the prompt fits them. "
REWRITE_KINDS = {
    "image": ("The model creates one still image from a description. Write one flowing paragraph of 40 to 90 words that describes what is seen: "
              "the subject and what it does, its look, the setting, composition and camera angle, the light and the mood, and the visual style if "
              "the user names one (photo, illustration, 3D render ...). Without a named style write it as a photograph. Describe, do not command.\n"
              "Example wish: ein alter Fischer flickt sein Netz im Hafen, Morgenlicht\n"
              "Example prompt: A weathered old fisherman sits on a wooden crate at a small harbor and mends a green fishing net with rough, practiced "
              "hands. He wears a dark wool cap and a faded blue sweater. Behind him small boats rock at the quay. Soft golden morning light falls "
              "from the side and catches the mist over the water. Medium shot at eye level, shallow depth of field, natural color photograph."),
    "image-edit": ("The model gets the attached pictures as references and creates one new image from an instruction. Write the instruction in "
                   "one to three sentences, 15 to 70 words. Change only what the wish asks for and never add a new place, light or setting the "
                   "wish does not name. For a small change (a color, a piece of clothing, an accessory, an expression, one object) name only "
                   "that change and say that everything else stays exactly the same. Only if the wish names a new place or scene, describe it "
                   "concretely (the place, the light, the time of day), then say what stays exactly the same and name it by what is seen in the "
                   "first picture (the person, the face, hair, each piece of clothing with its color, objects held). What the change replaces "
                   "is gone: never describe the old background, the old object or the old color as still there.\n"
                   "Example wish: mach das Auto blau\n"
                   "Example prompt: Change the color of the car to a deep glossy blue. Keep everything else exactly the same: the street, the "
                   "light, the people and the framing.\n"
                   "Example wish: que lleve un sombrero y salude con la mano\n"
                   "Example prompt: Add a wide-brimmed straw hat to the man and make him wave with his right hand. Keep everything else exactly "
                   "the same: his face, his clothes, the background and the light.\n"
                   "Example wish: l'homme est maintenant assis dans un café\n"
                   "Example prompt: Put the man from the first picture at a small round table in a cozy cafe, with a cup of coffee in front of "
                   "him and warm light from a large window behind him. Keep his face, gray beard, glasses and dark green jacket exactly the "
                   "same. Replace the entire background with the cafe interior."),
    "inpaint": ("The model repaints one marked area of the attached picture and leaves the rest untouched. Its prompt is one short instruction of 6 "
                "to 30 words that starts with a verb: Add ..., Replace ... with ..., Remove ... and fill in the background, Change ... to ... "
                "Name the new thing with its color, material and position. One sentence only.\n"
                "Example wish: turn the dog into a tabby cat\nExample prompt: Replace the dog with a tabby cat sitting in the same spot.\n"
                "Example wish: a red ball\nExample prompt: Add a shiny red ball on the grass to the left of the wooden bench."),
    "inpaint-blind": ("The model repaints one marked area of the attached picture. It cannot see the picture and paints everything the prompt "
                      "names into that area. So the prompt describes the area alone, the way it looks afterwards. Write one or two sentences of 15 to 45 "
                      "words: first the new thing with its color, material and position, then the ground it stands on or the surface around it as seen in "
                      "the attached picture, then the light and the style. Colors and brightness are those of this very spot, not the mood of the whole "
                      "picture: a red wall in the shade is dark red. If something is to be removed, describe only the surface that comes to light: the "
                      "ground, the wall, the plants behind it. Leave out things that are elsewhere in the picture, give no instructions such as add "
                      "or replace, and say nothing about what was there before: the model paints every thing it reads, also in 'where the sign was'. "
                      "Take material, colors and light from the picture, not from the examples.\n"
                      "Example wish: turn the dog into a tabby cat\n"
                      "Example prompt: A gray tabby cat sits upright on worn wooden porch boards and looks into the camera, soft morning light from the "
                      "right, shallow depth of field, photograph.\n"
                      "Example wish: remove the sticker from the car door\n"
                      "Example prompt: Smooth dark blue car paint, clean and even, with a soft reflection of the cloudy sky, daylight, photograph."),
    "video-ltx": ("The model (LTX) creates a short video clip with sound from a description. Write one flowing paragraph of 80 to 140 words in "
                  "present tense and in the order things happen: the main action, movements and gestures, how people and things look, the "
                  "setting, camera angle and camera movement, light and colors. End with the sound: ambience and noises. No list, no headings.\n"
                  "Example wish: woman walks across a rainy market at night, camera follows her\n"
                  "Example prompt: A young woman in a dark raincoat walks through a night market in steady rain. She passes stalls with steaming "
                  "pots and glances to the side, a faint smile on her face. The handheld camera follows her from behind at shoulder height, then "
                  "moves beside her. Neon signs in red and blue reflect in the puddles on the ground, the light is soft and hazy. Shallow depth "
                  "of field, cinematic, natural colors. Rain patters on tarpaulins, voices murmur in the distance, her steps splash softly."),
    "video-h3": ("The model (MiniMax H3) creates a video clip with sound from a description. Write one flowing paragraph of 60 to 120 words in "
                 "present tense: who or what is seen, what happens step by step, the camera angle and camera movement, the setting, light and "
                 "style. End with the sound: ambience and noises. When pictures, videos or sounds are given as references, refer to them with their tags (<Picture 1>, <Video 1>, "
                 "<Audio 1>) exactly as the user did, or name the first picture <Picture 1> if the user gave pictures and no tags."),
    "video-next": ("The model continues an existing video. The attached image is its last frame. The prompt describes only what happens next, "
                   "starting from this frame. Write one paragraph of 50 to 110 words in present tense: the next actions in order, camera "
                   "movement, and at the end the sound (ambience and noises). Do not describe again what is already "
                   "there, and keep people, clothes and place as they are."),
    "music-yue2": ("The model creates a song from a style line. Write one line of 8 to 14 English style tags separated by commas, in this order: "
                   "language of the singing if it is known (leave it out if it is not known or for an instrumental), genre and subgenre, mood, kind of "
                   "voice (for example warm female vocal, raspy male vocal), tempo as BPM, main instruments, production or era. No sentences, no "
                   "artist names, no song titles, no lyrics.\n"
                   "Example wish: sad song with piano, female voice, slow, in Italian\n"
                   "Example prompt: Italian, melancholic piano ballad, sad and intimate, soft female vocal, 68 BPM, piano, warm strings, "
                   "subtle double bass, sparse brushed drums, close and dry modern production\n"
                   "Example wish: schneller harter Techno ohne Gesang\n"
                   "Example prompt: hard techno, driving and hypnotic, 140 BPM, pounding kick drum, acid bassline, metallic percussion, "
                   "dark warehouse atmosphere, raw analog production"),
    "music-ace": ("The model creates a song from a style description. Write two or three full English sentences: the genre and mood, the voice "
                  "and how it sings (name the language if it is not English, leave the voice out for an instrumental), the instruments, the tempo, "
                  "and how the song develops from start to end. No artist names, no song titles, no lyrics."),
    "music-yue2-inst": ("The model creates an instrumental piece (no vocals) from a style line. Write one line of 7 to 12 English style tags separated by "
                        "commas, in this order: genre and subgenre, mood, tempo as BPM, main instruments, production or era. No voice, no "
                        "language, no sentences, no artist names, no titles.\n"
                        "Example wish: schneller harter Techno\n"
                        "Example prompt: hard techno, driving and hypnotic, 140 BPM, pounding kick drum, acid bassline, metallic percussion, "
                        "dark warehouse atmosphere, raw analog production"),
    "music-ace-inst": ("The model creates an instrumental piece (no vocals) from a style description. Write two or three full English sentences: the "
                       "genre and mood, the instruments, the tempo, and how the piece develops from start to end. Nobody sings: do not mention "
                       "a voice, a singer or a language. No artist names, no titles.\n"
                       "Example wish: relaxed jazz for the evening\n"
                       "Example prompt: A relaxed late-night jazz instrumental with a warm, smoky mood. A mellow tenor saxophone carries the "
                       "melody over brushed drums, upright bass and soft electric piano at a slow tempo. It opens with solo piano, settles "
                       "into a gentle groove and fades out on a held chord."),
    "music-minimax-inst": ("The model creates an instrumental piece from a detailed style description in three labeled parts. Write exactly this "
                           "structure in English:\nGlobal Metadata: genre, tempo in BPM, key if the user names one, mood. Vocal Details: "
                           "instrumental, no vocals. Arrangement: the instruments and how the piece develops from intro to end.\n"
                           "No artist names, no titles."),
    "music-minimax": ("The model creates a song from a detailed style description in three labeled parts. Write exactly this structure in English:\n"
                      "Global Metadata: genre, tempo in BPM, key if the user names one, mood. Vocal Details: the voice, its character, the language "
                      "and the way of singing (or: instrumental, no vocals). Arrangement: the instruments and how the piece develops from intro "
                      "to end.\nNo artist names, no song titles, no lyrics."),
}


def prompt_rewrite(a):
    """Image, video, music: the local language model (Qwen 3.5) turns a short or German request into the model's English format.
    Returns the new prompt, or None if there is nothing to do or it fails (then the input is used as it is)."""
    text = re.sub(r"[ \t]+", " ", a.prompt or "").strip()
    if not text or text.lstrip().startswith("{"):
        return None                                    # empty, or already a finished JSON description (Ideogram)
    pics, names, extra, marked = [], [], "", None
    if a.cmd == "music":
        fam = music_family(a.model)
        inst = getattr(a, "instrumental", False) or not (getattr(a, "lyrics", None) or getattr(a, "lyrics_file", None))
        kind = "music-" + (fam if fam in ("yue2", "ace", "minimax") else "yue2") + ("-inst" if inst else "")
    elif a.cmd == "image":
        kind = "image"
    elif a.cmd == "edit":
        kind, pics = "image-edit", [a.image] + list(a.ref or [])
        names = ["Picture %d" % (i + 1) for i in range(len(pics))]
    elif a.cmd == "inpaint":
        refs = list(a.ref or [])
        kind, pics = "inpaint-blind" if IMAGE_MODELS[a.model].get("blind") else "inpaint", [a.image] + refs
        tags = [ref_tag(a.model, i + 1) for i in range(len(refs))]
        names = ["the picture to change"] + [("reference picture %d, called %s in the prompt" % (i + 1, t)) if t else "reference picture %d" % (i + 1)
                                              for i, t in enumerate(tags)]
        if refs:
            extra = (" The reference pictures show what goes into the marked area. " + (
                "Refer to each one by its tag exactly as given and do not describe it, for example: Replace the jacket with the jacket from %s." % tags[0]
                if tags[0] else "The model has no tags for pictures: write 'from the second picture' and name the thing by kind, color and material."))
    elif a.cmd == "extend":
        kind = "video-next"
    else:
        kind = "video-h3" if a.model.startswith("h3") else "video-ltx"
        if a.cmd == "i2v":
            pics, names = [a.image], ["the first frame of the video"]
        elif a.cmd == "flf2v":
            pics, names = [a.first, a.last], ["the first frame of the video", "the last frame of the video"]
        elif getattr(a, "ref", None):
            pics = list(a.ref)
            names = ["<Picture %d>" % (i + 1) for i in range(len(pics))]
    pics, names = pics[:4], names[:4]
    try:
        clip = first_installed(QWEN35_UNCENSORED + QWEN35, options("CLIPLoader", "clip_name"))
        if not clip:
            print("Note: the language model for rewriting is missing (text_encoders/%s), the prompt stays as it is." % QWEN35[0], flush=True)
            return None
        work = tempfile.mkdtemp(prefix="rewrite_")
        if a.cmd == "extend" and os.path.isfile(a.video):
            last = os.path.join(work, "last.jpg")
            sh(["ffmpeg", "-v", "error", "-y", "-sseof", "-0.2", "-i", a.video, "-update", "1", "-q:v", "3", last])
            if os.path.isfile(last):
                pics, names = [last], ["the last frame of the video so far"]
        if a.cmd == "inpaint" and os.path.isfile(a.image) and os.path.isfile(a.mask):
            marked = marked_picture(a, work)
            pics[0] = marked or pics[0]
        wf = {"w_clip": {"class_type": "CLIPLoader", "inputs": {"clip_name": clip, "type": "minimax", "device": "default"}}}
        images = []
        for i, path in enumerate(pics):
            if not os.path.isfile(path):
                continue
            wf["w_img%d" % i] = {"class_type": "LoadImage", "inputs": {"image": upload(path)}}
            # A model that cannot see the picture computes only the crop, so the description has to fit that. For the others it is a wider part: in the crop alone
            # a boat could not be recognized any more, and in the whole picture a small area is easily misjudged
            rect = None if i or not marked else inpaint_crop(a) if kind == "inpaint-blind" else crop_rect(a, wide=True)
            if rect:
                wf["w_crop"] = {"class_type": "ImageCrop", "inputs": {"image": ["w_img0", 0], "x": rect[0], "y": rect[1], "width": rect[2], "height": rect[3]}}
            wf["w_fit%d" % i] = {"class_type": "ImageScaleToTotalPixels", "inputs": {"image": ["w_crop" if rect else "w_img%d" % i, 0], "upscale_method": "lanczos", "megapixels": 0.45, "resolution_steps": 16}}
            images.append(["w_fit%d" % i, 0])
        system = REWRITE_HEAD % (REWRITE_PICS % ", ".join(names[:len(images)]) if images else "") + (REWRITE_MUSIC if a.cmd == "music" else "") + REWRITE_KINDS[kind] + extra
        if marked:
            system = system.replace("\nExample wish", REWRITE_FRAME[kind] + "\nExample wish", 1)
        user = "User wish: %s" % text
        if a.cmd == "music":
            user += "\nThe song is %s." % ("an instrumental: no voice, no singing, instruments only" if inst else "sung, the lyrics are given separately")
            words = getattr(a, "lyrics", None) or ""
            if not inst and not words and getattr(a, "lyrics_file", None) and os.path.isfile(a.lyrics_file):
                words = read_text(a.lyrics_file)
            lang = None if inst else (wish_language(text) or lyrics_language(re.sub(r"\[[^\]]*\]", " ", words.replace("\\n", "\n"))))
            if lang:
                user += "\nThe song is sung in %s." % lang
        elif kind.startswith("video"):
            if getattr(a, "seconds", None):
                user += "\nThe clip is %s seconds long, so plan only as much action as fits. Do not mention the length in the prompt." % a.seconds
            user += REWRITE_SPEECH if REWRITE_QUOTED.search(text) else REWRITE_SILENT
        user += "\nWrite the prompt."
        seed = a.seed if getattr(a, "seed", None) is not None else random.randrange(1, 2**31)
        wf["w_out"] = {"class_type": "PreviewAny", "inputs": {"source": ["w_gen", 0]}}
        print("Rewriting prompt (%s) ..." % clip, flush=True)
        for attempt in range(3):
            wf["w_gen"] = text_generate(["w_clip", 0], user, {"max_length": 320, "sampling": (0.4, 40, 0.9, 0.05, 1.05)}, seed + attempt, system, images)
            outputs, secs = execute(wf, a.out, min(a.timeout, 600), quiet=True, raw=True)
            if not marked or re.search("frame|rahmen", text, re.I) or not re.search(r"\bframed?\b", texts_from(outputs, "w_out"), re.I):
                break                                  # now and then it mentions the red frame that only it can see
        else:
            print("Note: rewriting failed, the prompt stays as it is.", flush=True)
            return None
    except SystemExit:
        print("Note: rewriting failed, the prompt stays as it is.", flush=True)
        return None
    new = texts_from(outputs, "w_out").strip()
    new = " ".join(new.split())
    new = re.sub(r"^(prompt|answer|example prompt)\s*:\s*", "", new.strip("` "), flags=re.I).strip("` ")
    if len(new) > 1 and new[0] == new[-1] and new[0] in "\"'" and new.count(new[0]) == 2:
        new = new[1:-1].strip()                        # remove only a pair of quotation marks around the whole text, never the end of a line of direct speech
    if kind == "inpaint-blind":
        new = REWRITE_GONE.sub("", new)
    if kind.startswith("video") and not REWRITE_QUOTED.search(text):
        new = re.sub(r"\s*[^.!?]*\b(says|whispers|shouts|calls out|asks|replies)\b[^.!?\"]*:\s*\"[^\"]*\"?[.!?]?", "", new).strip()
    if a.cmd == "music":
        new = re.sub(r",?\s*(and\s+)?(singing|sung|sings)?\s*in an? (unknown|unspecified|undetermined) language", "", new, flags=re.I)
        new = re.sub(r"\s*<[^<>]{1,30}>", "", new)                     # image and video tags have no place in a music prompt
        if kind.startswith("music-yue2"):
            new = music_tags_fix(new, lang, inst)
        else:
            new = music_text_fix(new, lang, inst, kind.startswith("music-minimax"))
    low, high = (6, 400) if kind in ("inpaint",) or kind.startswith("music-yue2") else (20, 1600)
    if not low <= len(new) <= high or re.search(r"\b(sorry|i cannot|i can't|as an ai)\b", new, re.I):
        print("Note: the rewritten prompt does not fit the format (%s), the prompt stays as it is." % new[:160], flush=True)
        return None
    print("Rewritten after %ds." % secs, flush=True)
    return new

# ---------------------------------------------------------------- (rewrite:end)


# model or tool -> pack in catalog/models.json, where the names differ
MODEL_PACKS = {"flux2-turbo": "flux2", "ideogram4-turbo": "ideogram4", "qwen-uncensored-turbo": "qwen-uncensored", "zimage-turbo-uncensored": "zimage-uncensored",
               "ernie-turbo-uncensored": "ernie-uncensored", "h3image-swap": "h3image", "drama3": "speech", "layout": "ltx-layout"}


def status(a):
    """What is reachable, how much memory is free, what waits in the queue and what is ready to use. Everything missing comes with the pack that brings it."""
    s, q = http("/system_stats", timeout=8), http("/queue")
    d = s["devices"][0]

    def have(node, field):              # a node pack that is not installed must not end the overview
        return options(node, field) if node_exists(node) else []

    def pick(names, node, field):
        return [] if first_installed(names, have(node, field)) else [names[0]]
    rows = {"image": {m: image_files(m)[1] for m in IMAGE_MODELS if not IMAGE_MODELS[m].get("edit_only")},
            "edit": {m: image_files(m, edit=True)[1] for m in IMAGE_MODELS if IMAGE_MODELS[m].get("edit") or not IMAGE_MODELS[m].get("family")},
            "inpaint": {m: image_files(m, edit=True)[1] for m in IMAGE_MODELS if can_inpaint(m)},
            "video": {m: [x for x in missing_models(m) if x != H3_LORA] for m in MODEL_FILES},
            "music": {m: music_missing(False, m) for m in MUSIC_MODELS},
            "speech": {"drama3": speech_files(True)[1] if node_exists("Drama3Generate") else ["Drama3Loader"]},
            "upscale": {m: upscale_missing(m) for m in UPSCALERS},
            "tools": {"select": select_missing("sam") + select_missing("bg"), "stems": [] if set(STEM_MODELS) & set(have("SuprfoxSplitStems", "model")) else [STEM_MODELS["film"]["file"]],
                      "rewrite": pick(QWEN35 + QWEN35_UNCENSORED, "CLIPLoader", "clip_name"), "layout": pick([LAYOUT_LORA], "LTXICLoRALoaderModelOnly", "lora_name"),
                      "h3-control": pick([H3_CONTROL[v] for v in sorted(H3_CONTROL, reverse=True)], "ModelPatchLoader", "name")}}
    engines, why = vedit_installed(), crash()
    ops = {op: [e for e in dict.fromkeys(VEDIT_ORDER.get(op, ()) + VEDIT_OPS[op][1]) if engines.get(e)] for op in VEDIT_OPS}
    out = {"comfyui": s["system"]["comfyui_version"], **({"crashed": why, "fix": CRASH_HINT} if why else {}), "url": HOST, "gpu": {"name": d["name"], "vram_free_gb": round(d["vram_free"] / 2**30, 1), "vram_total_gb": round(d["vram_total"] / 2**30, 1)},
           "ram_free_gb": round(s["system"]["ram_free"] / 2**30, 1), "ram_total_gb": round(s["system"]["ram_total"] / 2**30, 1),
           "queue": {"running": len(q.get("queue_running", [])), "waiting": len(q.get("queue_pending", []))},
           "ready": {k: [m for m, miss in v.items() if not miss] for k, v in rows.items()},
           "missing": {k: {m: {"pack": pack_of(", ".join(miss)) if k == "upscale" else MODEL_PACKS.get(m, m), "files": miss} for m, miss in v.items() if miss} for k, v in rows.items()},
           "edit_video": ops}
    for v in out["missing"].values():               # community versions without a content filter are only mentioned once they are installed
        for m in [m for m in v if "uncensored" in m]:
            del v[m]
    out["defaults"] = {k: next((m for m in default_order(k) if m in out["ready"][k]), None) for k in ("image", "edit", "inpaint", "video", "music")}
    out["redraw"] = [m for m in out["ready"]["image"] if redraws(m)]        # edit --ref-mode: not a real edit, but it needs no editing model
    for op, e in ops.items():
        if not e:
            out["missing"].setdefault("edit_video", {})[op] = {"pack": VEDIT_PACKS.get(vedit_default(op, ready=engines), ""), "files": []}
    if a.json:
        return print(json.dumps(out, indent=1, ensure_ascii=False))
    print("ComfyUI %s on %s" % (out["comfyui"], HOST))
    print("GPU: %s, VRAM free %.1f of %.1f GB" % (d["name"], out["gpu"]["vram_free_gb"], out["gpu"]["vram_total_gb"]))
    print("RAM free %.1f of %.1f GB" % (out["ram_free_gb"], out["ram_total_gb"]))
    print("Queue: %d running, %d waiting" % (out["queue"]["running"], out["queue"]["waiting"]))
    if why:
        print("ComfyUI has crashed and computes nothing any more: %s\n%s" % (why, CRASH_HINT))
    label = {"image": "text to image", "edit": "edit images", "inpaint": "change an area", "video": "video", "music": "music", "speech": "speech", "upscale": "upscale images", "tools": "tools", "edit_video": "edit videos"}
    print("\nReady (* = used when no --model is given)")
    for k, got in out["ready"].items():
        first = out["defaults"].get(k)
        got = [first + "*"] + [m for m in got if m != first] if first else got
        if k == "upscale":
            got = [{"seedvr2": "seedvr2* (faithful)", "zimage": "zimage (adds detail)"}[m] for m in got]
        if k == "edit" and not got and out["redraw"]:
            got = ["no editing model, but edit PICTURE PROMPT --model %s redraws the whole picture" % out["redraw"][0]]
        print("  %-15s %s" % (label[k], ", ".join(got) or "nothing"))
    print("  %-15s %s" % (label["edit_video"], ", ".join("%s (%s)" % (op, " ".join(e)) if e != [op] else op for op, e in ops.items() if e) or "nothing"))
    if any(out["missing"].values()):
        print("\nNot installed (get it on the GPU machine with: manage.py models add PACK. The pack has the same name unless one is given in brackets)")
    for k, v in out["missing"].items():
        v = {m: x for m, x in v.items() if k not in ("edit", "inpaint") or m not in dict(out["missing"]["image"], **out["missing"]["edit"] if k == "inpaint" else {})}
        if v and not a.files:
            print("  %-15s %s" % (label[k], ", ".join(m if m == x["pack"] else "%s (%s)" % (m, x["pack"]) for m, x in v.items())))
        for m, x in v.items() if a.files else ():
            print("  %-15s %s (%s): %s" % (label[k], m, x["pack"], ", ".join(x["files"]) or "see catalog/models.json"))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("status", help="reachability, VRAM, queue, which models are ready and which pack brings the others")
    p.add_argument("--files", action="store_true", help="also name the missing files")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    sp.add_parser("free", help="unload models from VRAM")
    sp.add_parser("interrupt", help="cancel the running job")
    common(sp.add_parser("t2v", help="text to video"))
    p = sp.add_parser("i2v", help="image to video (the image is the first frame)")
    p.add_argument("image")
    common(p, shape=None)
    p = sp.add_parser("music", help="music (YuE2, ACE Music, MiniMax Music 3): song from style and lyrics, instrumental or cover of an existing song",
                      description="The style (language, genre, voice, tempo, instruments) is the first argument, the lyrics come from --lyrics or "
                                  "--lyrics-file with sections such as [Verse] and [Chorus]. Without lyrics you get an instrumental. "
                                  "ACE Music: https://acemusic.ai")
    p.add_argument("prompt", help="style, e.g. 'English, warm female vocal, contemporary pop, 96 BPM, piano, electric bass, restrained drums'")
    p.add_argument("--lyrics", help="lyrics, line breaks as real breaks or \\n")
    p.add_argument("--rewrite", action="store_true", help="have the local language model turn your request (short, in any language) into the model's "
                                                          "English format (adds about 30 seconds)")
    p.add_argument("--lyrics-file", help="lyrics from a text file")
    p.add_argument("--seconds", type=float, default=120, help="maximum length in seconds (default 120, up to 360). The song may end earlier")
    p.add_argument("--plan", default="full", choices=["full", "melody", "off"],
                   help="full = first plan melody and chords as a score (default), melody = melody only, off = generate directly without a score")
    p.add_argument("--cover", metavar="SONG", help="existing song: its melody is kept, style and lyrics are new")
    p.add_argument("--abc", metavar="FILE", help="your own score in ABC format (e.g. the .abc file of an earlier run, edited by hand)")
    p.add_argument("--steps", type=int, help="steps of the audio model (default 32, with yue2-ftw 64)")
    p.add_argument("--temperature", type=float, help="randomness when generating the music (default 1.0, with yue2-ftw 0.92)")
    p.add_argument("--guidance", type=float, help="how strictly style and lyrics are followed (default 1.0 with a score and 1.01 without, with yue2-ftw 1.6)")
    p.add_argument("--format", default="flac", choices=["flac", "mp3"], help="file format (flac is lossless, mp3 at 320 kbit/s)")
    p.add_argument("--model", choices=sorted(MUSIC_MODELS), help="yue2 = YuE2 3B (default if installed), yue2-ftw = variant by Ruach Studio expanded to 4.6B, "
                                                                 "ace-flash = ACE Music V1 Flash (up to 10 min), minimax-music3 = MiniMax Music 3 (no score)")
    p.add_argument("--title", help="song title: becomes the file name")
    p.add_argument("--exclude", metavar="STYLES", help="styles that should not appear, e.g. 'drums, electric guitar' (raises guidance to at least 1.5)")
    p.add_argument("--vocal", choices=["male", "female"], help="voice: appends 'male vocal' or 'female vocal' to the style")
    p.add_argument("--instrumental", action="store_true", help="no vocals: leaves out the lyrics and appends 'instrumental' to the style")
    p.add_argument("--bpm", type=float, help="tempo in beats per minute: set in the score header (needs --plan full or melody)")
    p.add_argument("--key", help="key, e.g. 'A minor', 'Am', 'D major', 'Bb': set in the score header")
    p.add_argument("--meter", choices=METERS, help="time signature, e.g. 3/4 for a waltz: set in the score header")
    p.add_argument("--quality", choices=["draft", "standard", "high"], help="steps of the audio model: draft = half as many, high = one and a half "
                                                                            "times as many as the default")
    p.add_argument("--weirdness", type=float, metavar="0-100", help="50 = default, lower is tamer, higher is wilder (randomness of score and music)")
    p.add_argument("--style-influence", type=float, metavar="0-100", help="50 = default, higher keeps the song closer to style and lyrics (guidance)")
    p.add_argument("--variety", type=float, metavar="0-100", help="50 = default, higher makes the song repeat itself less (repetition penalty)")
    p.add_argument("--seed", type=int)
    p.add_argument("--out", default="suprfox-output")
    p.add_argument("--timeout", type=int, default=3600)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--free", action="store_true")
    p = sp.add_parser("speech", help="text to speech with Fish Audio Drama 3: stage directions, voices from clips, dialog with up to 16 speakers",
                      description="The text is the first argument (or --text-file). Stage directions go in square brackets, e.g. '[sighs]', "
                                  "'[laughs]', '[whispering]' or freely worded '[with bright eager excitement]' at the start of a line; "
                                  "'<whisper>...</whisper>' shapes only the words in between. Speakers: '1: text', '2: text' or the name of a "
                                  "voice before the colon. Without --voice the model makes up a voice (a different one per seed).")
    p.add_argument("prompt", nargs="?", help="the text to speak")
    p.add_argument("--text-file", help="text from a file")
    p.add_argument("--voice", action="append", metavar="CLIP", help="voice sample (10 to 30 s of clean speech). Repeatable: the first voice is "
                                                                    "speaker 1. '-' leaves a speaker without a sample")
    p.add_argument("--voice-text", action="append", metavar="TEXT", help="what the clip says, word for word (text or text file), in the order "
                                                                             "of the --voice options. Empty: Qwen3-ASR transcribes it")
    p.add_argument("--voice-name", action="append", metavar="NAME", help="name of the voice, in the order of the --voice options: 'NAME: text' in "
                                                                         "the script then selects it")
    p.add_argument("--voice-length", default="20 s", choices=SPEECH_LENGTHS, help="maximum length of a clip when it is trimmed (default 20 s)")
    p.add_argument("--trim", action="store_true", help="trim clips even when their transcript is given (the transcript then has to match the trimmed clip)")
    p.add_argument("--language", help="language hint for every line, e.g. de or en (not spoken). Without it the model detects the language from the text")
    p.add_argument("--speakers", default="line", choices=sorted(SPEECH_MODES),
                   help="dialog: line = each line on its own (default, voices stay separate), context = each line hears the one before, speaker = "
                        "all lines of a speaker in one go, together = everything in one go")
    p.add_argument("--voice-guidance", type=float, default=0.0, help="keeps the voices apart with context and together (1.0 is a good value, doubles the render time)")
    p.add_argument("--temperature", type=float, default=1.0, help="liveliness (default 1.0). Lower gets flatter and falls silent more often")
    p.add_argument("--top-p", type=float, default=0.9)
    p.add_argument("--lines-at-once", type=int, default=1, help="render several lines at once for long scripts (4 is a good value, changes the takes of a seed)")
    p.add_argument("--keep-pauses", action="store_true", help="do not shorten long pauses to 0.75 s")
    p.add_argument("--speed", type=float, metavar="FACTOR", help="faster speech with the same pitch: 1 (as spoken, default) to 2 (twice as fast). Clean up to about 1.5")
    p.add_argument("--file", metavar="RECORDING", help="instead of a text: make this finished recording faster with --speed. Takes a second, generates nothing")
    p.add_argument("--format", default="flac", choices=["flac", "mp3"])
    p.add_argument("--title", help="title: becomes the file name")
    p.add_argument("--seed", type=int)
    p.add_argument("--out", default="suprfox-output")
    p.add_argument("--timeout", type=int, default=3600)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--free", action="store_true")
    p = sp.add_parser("grade", help="apply a look (color mood) to an image or video, locally with ffmpeg, without ComfyUI",
                      description="Examples: suprfox.py grade scene.mp4 --look noirred   |   suprfox.py grade image.png --look bwhard --set "
                                  "grain=0.1   |   suprfox.py grade --list")
    p.add_argument("file", nargs="?", help="image or video")
    p.add_argument("--look", help="preset, see --list")
    p.add_argument("--set", action="append", metavar="NAME=VALUE", help="individual values, repeatable, e.g. --set hard=0.2 --set target=#e02145")
    p.add_argument("--lut", metavar="FILE", help="your own LUT (.cube, 3D LUT), applied before all other values; strength with --set lutAmt=0.5")
    p.add_argument("--max", type=int, help="shrink the long edge to this many pixels (default: original size)")
    p.add_argument("--list", action="store_true", help="show presets and values")
    p.add_argument("--out", default="suprfox-output")
    p = sp.add_parser("stems", help="split the sound of an audio or video file into speech, music and sound effects (Bandit v2)",
                      description="Example: suprfox.py stems clip.mp4 --mix speech,effects  (three tracks, plus audio and video without music)")
    p.add_argument("file", help="audio file or video with sound")
    p.add_argument("--model", default="film", choices=list(STEM_MODELS))
    p.add_argument("--keep", help="save only these tracks, comma separated: speech, music, effects (default: all)")
    p.add_argument("--mix", help="mix these tracks back together, e.g. speech,effects for everything except music; for a video, a video with this sound is created too")
    p.add_argument("--title", help="name of the result files (default: name of the source file)")
    p.add_argument("--format", default="flac", choices=["flac", "mp3"])
    p.add_argument("--out", default="suprfox-output")
    p.add_argument("--timeout", type=int, default=3600)
    p.add_argument("--dry-run", action="store_true")
    p = sp.add_parser("voice", help="prepare a clip as a voice for Drama 3: trim at a pause and transcribe it (Qwen3-ASR)")
    p.add_argument("clip")
    p.add_argument("--voice-length", default="20 s", choices=SPEECH_LENGTHS)
    p.add_argument("--language", default="auto", help="language of the clip, e.g. German or English (default: detect)")
    p.add_argument("--context", help="names and terms that help with recognition")
    p.add_argument("--out", default="suprfox-output")
    p.add_argument("--timeout", type=int, default=1200)
    p.add_argument("--dry-run", action="store_true")
    p = sp.add_parser("extend", help="extend a finished video: the last frame becomes the start image, the new section is appended",
                      description="Size and frame rate follow the video, --seconds is the length of the new section. The prompt describes what happens next.")
    p.add_argument("video")
    common(p, res=False)
    p.add_argument("--tail", type=int, default=9, help="LTX only: continue from this many final frames of the video (8k+1, default 9, 1 = last frame only)")
    p = sp.add_parser("flf2v", help="start and end image to video")
    p.add_argument("first")
    p.add_argument("last")
    common(p, res=False)
    p.add_argument("--width", type=int, help="width and height in pixels (default: the shape of the first image with 0.9 megapixels)")
    p.add_argument("--height", type=int)
    p = sp.add_parser("layout", help="Layout to Render: a Blender animation sets camera and geometry, reference images set the look",
                      description="Layout to Render (official IC-LoRA by Lightricks). The layout video (clay render or playblast) determines "
                                  "camera move, geometry and motion. The reference images determine material, light and look. Output has no sound.")
    p.add_argument("video", help="layout video, e.g. a viewport render from Blender")
    p.add_argument("prompt", help="one or two English sentences describing the finished image (do not write 'clay' or '3D')")
    p.add_argument("--first", help="reference image for the look, ideally a photorealistic version of the first frame")
    p.add_argument("--keyframe", action="append", metavar="FRAME:IMAGE",
                   help="additional reference image at a frame number of the output, repeatable; '5s:image.png' counts in seconds")
    p.add_argument("--last", help="reference image for the last frame")
    p.add_argument("--width", type=int, help="output width, rounded to a multiple of 64")
    p.add_argument("--height", type=int, help="output height, rounded to a multiple of 64")
    p.add_argument("--mp", type=float, default=0.9, help="megapixels if neither width nor height is given (default 0.9)")
    p.add_argument("--fps", type=float, default=24, help="output frame rate, the layout is converted to it (default 24)")
    p.add_argument("--start", type=float, default=0, help="start at this second of the layout video")
    p.add_argument("--seconds", type=float, help="use at most this many seconds of the layout video")
    p.add_argument("--frames", type=int, help="output at most this many frames (trimmed to 8k+1)")
    p.add_argument("--chunk-frames", type=int, help="force the section length in frames (default: automatic by resolution)")
    p.add_argument("--overlap", type=int, default=9, help="overlap of the sections in frames (default 9)")
    p.add_argument("--seed", type=int, default=42, help="default 42 as in the Lightricks examples")
    p.add_argument("--negative", help="negative prompt (default empty)")
    p.add_argument("--lora-strength", type=float, default=1.0)
    p.add_argument("--layout-strength", type=float, default=1.0, help="how strictly the layout applies (default 1.0)")
    p.add_argument("--ref-strength", type=float, default=1.0, help="how strongly the reference images take effect (default 1.0)")
    p.add_argument("--out", default="suprfox-output", help="target folder on this computer")
    p.add_argument("--timeout", type=int, default=3600, help="time limit per section in seconds")
    p.add_argument("--dry-run", action="store_true", help="only print the graph, send nothing to ComfyUI")
    p.add_argument("--free", action="store_true", help="unload models from VRAM afterwards")
    image_args(sp.add_parser("image", help="text to image (12 model families, see references/images.md)"), edit=False)
    p = sp.add_parser("edit", help="edit an image or compose a new one from reference images")
    p.add_argument("image", help="first reference image, in the prompt <ref_image_0>")
    p.add_argument("--ref", action="append", help="additional reference image, repeatable (<ref_image_1> and so on)")
    image_args(p, edit=True)
    p = sp.add_parser("inpaint", help="regenerate part of an image: only the white area of the mask changes",
                      description="Regenerates the masked area of an image, the rest stays pixel for pixel the same. The prompt describes the "
                                  "change as an instruction (e.g. 'Add a small brown dog sitting on the cobblestones' or 'Remove the person'). "
                                  "qwen, klein, moss, flux2, h3image, ideogram46, ming and their variants look at the picture. zimage and zimage-turbo "
                                  "only continue its surroundings: describe for them how the area and what is around it look afterwards. krea and glm cannot do it.")
    p.add_argument("image", help="the image to edit (in the prompt <image1> with qwen, <ref_image_0> with klein)")
    p.add_argument("mask", help="mask as an image of any size: white = regenerate, black = keep (the red channel is evaluated)")
    p.add_argument("--ref", action="append", help="extra reference image, repeatable (e.g. an object to be inserted)")
    p.add_argument("--grow", type=int, default=12, help="expand the mask by this many pixels, measured on the working image (default 12)")
    p.add_argument("--blur", type=int, default=12, help="feather the mask edge by this many pixels, 0 = hard edge (default 12, at most 31)")
    p.add_argument("--denoise", type=float, default=1.0, help="strength: 1 = regenerate the area (default), lower = refine the existing content "
                                                              "(0.2 to 0.35 sharpens details, 0.4 to 0.6 visibly reworks it). Below 1 the prompt "
                                                              "may be empty.")
    p.add_argument("--crop", action=argparse.BooleanOptionalAction, default=None,
                   help="render only the crop around the mask, enlarged: more detail, and the new thing lands inside the area. Default when the crop is "
                        "smaller than a quarter of the picture (half with zimage and zimage-turbo) and the prompt does not start with \"Remove\", --no-crop "
                        "prevents it.")
    p.add_argument("--context", type=float, default=None,
                   help="zimage-turbo with the pack zimage-control: how strongly the new content follows what surrounds the area, 0 to 1 (default %s, 0 turns it off)" % CONTEXT)
    image_args(p, edit=True)
    p = sp.add_parser("select", help="create a mask automatically: subject, background or an object by point or text",
                      description="Writes a mask as a PNG at original size (white = selected), ready for 'inpaint'. BiRefNet v2 detects subject "
                                  "and background, SAM 3.1 detects single objects from click points (--points) or a description (--text).")
    p.add_argument("image")
    p.add_argument("--what", default="subject", choices=["subject", "background", "object"],
                   help="subject = main subject (default), background = everything but the main subject, object = one object (with --points or --text)")
    p.add_argument("--points", help="points on the object in image pixels, 'x,y x,y'")
    p.add_argument("--exclude", help="points that do not belong to the object, 'x,y x,y'")
    p.add_argument("--text", help="describe the object in words, in English, e.g. 'dog' or 'red car'")
    p.add_argument("--threshold", type=float, default=0.5, help="object only: detection threshold (default 0.5)")
    p.add_argument("--resolution", type=int, default=1024, help="subject and background only: render resolution (default 1024, 2048 for large photos)")
    p.add_argument("--out", default="suprfox-output", help="target folder on this computer")
    p.add_argument("--timeout", type=int, default=600)
    p.add_argument("--dry-run", action="store_true", help="only print the graph, send nothing to ComfyUI")
    p = sp.add_parser("vselect", help="create a mask video: track an object, the subject or the background across all frames of a video (SAM 3)",
                      description="Examples: suprfox.py vselect video.mp4 --text umbrella   |   suprfox.py vselect video.mp4 --points "
                                  "'640,300'   |   suprfox.py vselect video.mp4 --what background. Result: <name>_mask_<time>.mp4 (white = "
                                  "selected) and a preview.")
    p.add_argument("video")
    p.add_argument("--what", default="subject", choices=["subject", "background", "object"], help="subject = main subject (default), background = everything "
                                                                                                  "but the subject, object = via --points, --text or --init")
    p.add_argument("--text", help="object by description, short and in English, e.g. 'umbrella' or 'person in blue jacket'. Separate several with "
                                  "commas, 'eye:2' limits the count")
    p.add_argument("--points", help="click points in the first frame as 'x,y x,y' in video pixels")
    p.add_argument("--exclude", help="points in the first frame that do not belong to it")
    p.add_argument("--init", help="your own mask image for the first frame (white = object), SAM 3 tracks it from there")
    p.add_argument("--frame", type=int, default=0, help="number of the frame (from 0, within the chosen part) that --points and --init apply to. "
                                                        "Tracking runs forward and backward from there")
    p.add_argument("--static", action="store_true", help="--init applies unchanged to all frames (no tracking)")
    p.add_argument("--invert", action="store_true", help="invert the selection")
    p.add_argument("--start", type=float, default=0.0, help="from this second of the video")
    p.add_argument("--seconds", type=float, help="only this many seconds")
    p.add_argument("--per-frame", action="store_true", help="subject/background only: cut out each frame separately instead of tracking the subject of the first frame")
    p.add_argument("--max-objects", type=int, default=6, help="maximum number of objects SAM 3 tracks (default 6)")
    p.add_argument("--threshold", type=float, default=0.5, help="threshold for SAM 3 (lower = finds more)")
    p.add_argument("--resolution", type=int, default=1024, help="render size for subject/background")
    p.add_argument("--out", default="suprfox-output")
    p.add_argument("--timeout", type=int, default=1800)
    p.add_argument("--dry-run", action="store_true")
    p = sp.add_parser("vedit", help="edit an existing video: replace, remove, background, instruction, style, character, extend frame, camera "
                                    "angle, upscale, frame interpolation",
                      description="Examples: suprfox.py vedit clip.mp4 \"a red umbrella with white dots\" --op replace --text umbrella   |   "
                                  "suprfox.py vedit clip.mp4 --op remove --text bicycle   |   suprfox.py vedit clip.mp4 \"a beach at sunset\" --op background   |   "
                                  "suprfox.py vedit clip.mp4 \"Make it snow heavily\" --op edit   |   suprfox.py vedit clip.mp4 --op upscale --scale 2")
    p.add_argument("video")
    p.add_argument("prompt", nargs="?", default="", help="description in English: what should appear in the marked area, the instruction or the style")
    p.add_argument("--op", required=True, choices=sorted(VEDIT_OPS), help="type of edit")
    p.add_argument("--engine", choices=sorted(VEDIT_ENGINES), help="force an engine (default: the best installed one for the type of edit, see references/video-editing.md)")
    p.add_argument("--mask", metavar="FILE", help="finished mask: a mask video from vselect or an image (white = edit), instead of a selection")
    p.add_argument("--select", dest="what", choices=["subject", "background", "object"], help="have a selection tracked: main subject, background or an "
                                                                                              "object (--text, --points, --init)")
    select_args(p)
    p.add_argument("--ref", action="append", metavar="IMAGE", help="reference image: the new object, the new background, the new character or the "
                                                                  "style image (in the prompt <Picture 1> ...)")
    p.add_argument("--behind", metavar="TEXT", help="remove: what can be seen there afterwards, e.g. \"calm open sea with small waves\" (engines ltx-fill, "
                                                    "inpaint and void, --rewrite writes it by itself)")
    p.add_argument("--grow", type=int, help="expand the selection by this many pixels (negative: shrink), relative to the render size. Default "
                                            "depends on the type of edit")
    p.add_argument("--blur", type=int, help="feathered edge when compositing, in pixels of the render size (default 8)")
    p.add_argument("--crop", default="auto", choices=["auto", "on", "zoom", "off"], help="render only the surroundings of the selection (auto: for "
                                                                                         "videos larger than the render size, and always with Edit "
                                                                                         "Anything; zoom: render a small crop enlarged)")
    p.add_argument("--strength", type=float, default=1.0, help="inpainting: how strongly mask and source video guide (default 1.0)")
    p.add_argument("--lora-strength", type=float, help="strength of the LoRA for the respective engine (default 1.0, with CrossView 0.8)")
    p.add_argument("--azimuth", type=float, default=30.0, help="camera angle: the camera moves this many degrees around the subject (positive = to "
                                                               "the right, negative = to the left, works well up to 45)")
    p.add_argument("--elevation", type=float, default=0.0, help="camera angle: camera higher (positive, works well up to 30) or lower (negative, "
                                                                "works well down to -20), in degrees")
    p.add_argument("--distance", type=float, default=1.0, help="camera angle: camera distance (1 = as in the original, lower = closer)")
    p.add_argument("--azimuth-end", type=float, help="camera angle as a camera move: azimuth at the end of the clip (the camera moves there from --azimuth)")
    p.add_argument("--elevation-end", type=float, help="camera angle as a camera move: elevation at the end of the clip")
    p.add_argument("--camera", choices=RECAM_CAMERAS, help="camera angle with ReCamMaster: camera move (pan, tilt, zoom, offset or arc; for an "
                                                           "arc, --azimuth gives the degrees)")
    p.add_argument("--turbo", action="store_true", help="camera angle (H3 CrossView): render with the 8-step LoRA (8 instead of 20 steps)")
    p.add_argument("--keep-warp", action="store_true", help="camera angle: also save the pre-warped video (warp) under parts/")
    p.add_argument("--mp", type=float, help="megapixels to render with (default 0.9, with VFX Edit 0.6 and style transfer 0.5)")
    p.add_argument("--shape", default="auto", choices=["auto", "outline", "box"], help="shape of the selection: outline = its contour (the new "
                                                                                       "thing fills exactly the old shape), box = a box around it "
                                                                                       "(room for a different shape). auto: box when removing by "
                                                                                       "inpainting, when replacing with --rewrite a language model "
                                                                                       "decides")
    p.add_argument("--mp-scale", type=float, help="instead of --mp: factor on the engine's default size (0.7 = faster, 1.4 = finer)")
    p.add_argument("--rewrite", action="store_true", help="have a local language model turn the prompt into the engine's format (sees three frames "
                                                          "of the video and the selection, understands any language)")
    p.add_argument("--passes", type=int, default=2, choices=[1, 2], help="VOID: 1 = first pass only (faster), 2 = with the second pass, which "
                                                                         "steadies the result (default)")
    p.add_argument("--ring", type=int, default=28, help="VOID: how many pixels (render size) around the selection the model may also touch (shadows, reflections)")
    p.add_argument("--negative", help="LTX engines: what should not be in the image (only takes effect with --cfg above 1)")
    p.add_argument("--cfg", type=float, help="LTX engines: weight of the prompt in the first stage (default 1.0, up to 2.0 if the instruction does "
                                             "not take, renders longer then). MMAudio: default 4.5")
    p.add_argument("--backdrop", default="green", help="cut out: what the subject stands in front of. green, blue, black, white, grey, a color "
                                                       "like #1a2b3c, matte (mask video only) or an image or video file as the new background")
    p.add_argument("--insert", metavar="FILE", help="fill green screen: the image or video that goes into the green area")
    p.add_argument("--insert-fit", default="cover", choices=["cover", "contain", "stretch"],
                   help="fill green screen: cover = fill the whole area and crop the overflow (default), contain = show all of it with black bars, stretch = distort")
    p.add_argument("--insert-rotate", type=int, default=0, choices=[0, 90, 180, 270], help="fill green screen: rotate the insert clockwise")
    p.add_argument("--insert-timing", default="loop", choices=["loop", "hold", "stretch"],
                   help="fill green screen, insert is a video: loop = repeat (default), hold = freeze the last frame, stretch = stretch or squeeze to the length")
    p.add_argument("--insert-audio", default="none", choices=["none", "mix", "replace"],
                   help="fill green screen: drop the sound of the inserted video (default), mix it in or use it instead of the original sound")
    p.add_argument("--insert-brightness", type=float, default=1.0, help="fill green screen: brightness of the insert (1.0 = unchanged, 0.2 to 2.0)")
    p.add_argument("--key-color", default="auto", help="fill green screen: key color. auto = green (default) or a color like #0047bb for blue")
    p.add_argument("--key-tolerance", type=float, default=0.5, help="fill green screen: 0 = saturated green only, 1 = also pale, dark or yellowish green (default 0.5)")
    p.add_argument("--gloss", type=float, default=0.5, help="fill green screen: how strongly reflections on the display remain over the insert (0 to 1, default 0.5)")
    p.add_argument("--sound", metavar="FILE", help="lip sync: the speech recording (audio or video with sound) the mouth should move to")
    p.add_argument("--start-step", type=int, default=2, help="lip sync: re-rendering starts at this of 4 steps (2 = new mouth and facial "
                                                             "expression, the image stays close to the original; 1 = freer, 3 = closer to the "
                                                             "original)")
    p.add_argument("--block-swap", type=int, help="lip sync: how many of the 40 blocks of the model are held in RAM instead of VRAM (default 20, "
                                                  "on cards up to 16 GB all of them; fewer = faster, needs more VRAM)")
    p.add_argument("--volume", type=float, help="sound effects: volume of the generated audio track (default 1.0)")
    p.add_argument("--steps", type=int, help="steps with MiniMax H3 (default 20)")
    p.add_argument("--seed", type=int)
    p.add_argument("--audio", choices=["keep", "new", "none", "mix"], help="keep = original sound (default), new = sound from the model, none = no "
                                                                           "sound. Sound effects: new = effects only (default), mix = add effects "
                                                                           "to the original sound")
    p.add_argument("--aspect", default="16:9", help="extend frame: target aspect ratio, e.g. 16:9, 9:16, 1:1, 21:9")
    p.add_argument("--position", choices=["center", "left", "right", "top", "bottom"], help="extend frame: where the video sits in the new frame (default center). "
                                                                                           "left and right go with a wider frame, top and bottom with a taller one")
    p.add_argument("--scale", type=float, default=2.0, help="upscale: factor (default 2)")
    p.add_argument("--color", default="lab", choices=["lab", "wavelet", "adain", "none"], help="upscale: color matching with the original")
    p.add_argument("--factor", type=int, default=2, choices=[2, 3, 4, 8], help="frame interpolation: how many frames are made from one (default 2)")
    p.add_argument("--slowmo", action="store_true", help="frame interpolation: keep the frame rate, the video gets slower accordingly (slow motion, no sound)")
    p.add_argument("--deflicker", type=float, default=1.0, help="deflicker: strength (default 1.0)")
    p.add_argument("--max-frames", type=int, default=1800, help="helper tools: at most this many frames")
    p.add_argument("--out", default="suprfox-output")
    p.add_argument("--timeout", type=int, default=7200)
    p.add_argument("--free", action="store_true", help="unload models from VRAM afterwards")
    p.add_argument("--dry-run", action="store_true")
    sp.add_parser("loras", help="list your own LoRAs (models/loras/suprfox)")
    p = sp.add_parser("caption", help="have a language model caption training images for a LoRA")
    p.add_argument("images", nargs="+", help="image files")
    p.add_argument("--kind", default="person", help="person, object or style: what the LoRA should learn (determines what the caption leaves out)")
    p.add_argument("--trigger", default="", help="trigger word under which the subject appears in the caption")
    p.add_argument("--captioner", default="uncensored", choices=["uncensored", "standard"],
                   help="uncensored (default) = uncensored Qwen 3.5 finetune, standard = the original Qwen 3.5; if the requested file is missing, "
                        "the script takes the other one")
    p.add_argument("--seed", type=int)
    p.add_argument("--out", default="suprfox-output")
    p.add_argument("--timeout", type=int, default=3600)
    p.add_argument("--dry-run", action="store_true")
    p = sp.add_parser("lora-train", help="train a LoRA (ComfyUI's own training nodes), result under models/loras/suprfox",
                      description="Trains a LoRA on the base version of a model family. The result runs with --lora NAME on all versions of that "
                                  "family. An existing LoRA with the same name is overwritten (the old file is kept as .bak).")
    p.add_argument("dataset", help="folder with images and .txt captions of the same name, or a JSON file [{\"file\", \"caption\"}]")
    p.add_argument("--name", required=True, help="name of the LoRA (letters, digits, _ and -)")
    p.add_argument("--model", default="zimage", help="model family: " + ", ".join(sorted(LORA_TRAIN)) + " (a model name such as qwen-turbo works too)")
    p.add_argument("--trigger", default="", help="trigger word, prepended to every caption that lacks it")
    p.add_argument("--steps", type=int, default=1000, help="training steps (default 1000)")
    p.add_argument("--rank", type=int, default=16, help="LoRA rank, 1 to 128 (default 16, higher = more detail, larger file)")
    p.add_argument("--lr", type=float, default=0.002, help="learning rate (default 0.002; the training node fixes alpha at 1, so about ten times higher than usual)")
    p.add_argument("--batch", type=int, default=1, help="images per step (default 1)")
    p.add_argument("--accumulate", type=int, default=1, help="steps over which gradients are accumulated")
    p.add_argument("--mp", type=float, default=1.0, help="resolution of the training images in megapixels (default 1.0, lower = faster)")
    p.add_argument("--flip", action="store_true", help="also use each image mirrored (not with text or one-sided features)")
    p.add_argument("--optimizer", default="AdamW", choices=["AdamW", "Adam", "SGD", "RMSprop"])
    p.add_argument("--loss", default="MSE", choices=["MSE", "L1", "Huber", "SmoothL1"])
    p.add_argument("--algorithm", default="LoRA", choices=["LoRA", "LoHa", "LoKr", "OFT"], help="algorithm (default LoRA)")
    p.add_argument("--resume", action="store_true", help="continue training the existing LoRA with the same name")
    p.add_argument("--bypass", action=argparse.BooleanOptionalAction, default=None, help="train the LoRA as a side branch (needed for quantized models)")
    p.add_argument("--checkpoint-depth", type=int, default=2,
                   help="depth of memory saving (gradient checkpointing). 1 covers only the whole model and saves nothing (Z-Image needed 38 GB "
                        "that way), 2 covers each block separately (default)")
    p.add_argument("--lora-dtype", choices=["fp32", "bf16"], help="number format of the LoRA weights during training (default fp32, bf16 for some quantized models)")
    p.add_argument("--offload", action="store_true", help="offload parts of the model during training (slower, for models over 24 GB)")
    p.add_argument("--seed", type=int)
    p.add_argument("--out", default="suprfox-output")
    p.add_argument("--timeout", type=int, default=6 * 3600)
    p.add_argument("--free", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p = sp.add_parser("upscale", help="upscale an image (SeedVR2 faithful or Z-Image-Turbo creative)",
                      description="Upscales an image. seedvr2 stays true to the original and sharpens in one step. zimage enlarges the image with "
                                  "Real-ESRGAN, then renders it again with Z-Image-Turbo and invents additional detail.")
    p.add_argument("image", help="the image to upscale")
    p.add_argument("--model", default="seedvr2", choices=sorted(UPSCALERS), help="seedvr2 = faithful to the original (default); zimage = creative, "
                                                                                 "invents additional detail")
    p.add_argument("--scale", type=float, help="scale factor relative to the original, e.g. 2 or 4 (default with seedvr2: 2)")
    p.add_argument("--mp", type=float, help="instead of --scale: output megapixels (default with zimage: 4, which is 2K)")
    p.add_argument("--prompt", default="", help="zimage only: description of the image, keeps it stable at higher --denoise (default: '%s')" % ZIMAGE_PROMPT)
    p.add_argument("--denoise", type=float, default=0.33, help="zimage only: how freely the model redraws. 0.15 to 0.25 stays close to the "
                                                               "original, 0.25 to 0.35 invents more detail, above 0.35 errors are likely (default "
                                                               "0.33)")
    p.add_argument("--steps", type=int, help="zimage only: steps (default 5)")
    p.add_argument("--color", default="lab", choices=["none", "lab", "wavelet", "adain"],
                   help="match the colors to the original after upscaling (default lab). Without matching (none), dark images in particular come out noticeably darker")
    p.add_argument("--seed", type=int)
    p.add_argument("--out", default="suprfox-output", help="target folder on this computer")
    p.add_argument("--timeout", type=int, default=1800)
    p.add_argument("--free", action="store_true", help="unload models from VRAM afterwards")
    p.add_argument("--dry-run", action="store_true", help="only print the graph, send nothing to ComfyUI")
    a = ap.parse_args()
    if a.cmd == "grade":                # purely local, ComfyUI is not needed
        return grade(a)
    kind = "video" if a.cmd in ("t2v", "i2v", "flf2v", "extend") else a.cmd if a.cmd in DEFAULT_MODELS else None
    if kind and not a.model:
        refs = [getattr(a, k, None) for k in ("ref", "ref_video", "ref_audio")] if a.cmd == "t2v" else []
        a.model = "h3-ref" if any(refs) else "h3" if kind == "video" and (getattr(a, "keyframe", None) or getattr(a, "control", None)) else default_model(kind)
    if a.cmd not in ("status", "free", "interrupt"):
        # "run" ties the steps of one call together (rewriting, tracking the selection, the actual job): SUPRfox shows them as a single entry
        META.update({"source": os.environ.get("STUDIO_SOURCE", "agent"), "job": os.environ.get("STUDIO_JOB"), "run": "%012x" % random.getrandbits(48), "cmd": a.cmd,
                     "model": "caption" if a.cmd == "caption" else LORA_TRAIN[a.model]["base"] if a.cmd == "lora-train" and a.model in LORA_TRAIN
                     else "drama3" if a.cmd == "speech" else "qwen3-asr" if a.cmd == "voice" else "bandit-v2" if a.cmd == "stems" else (a.engine or VEDIT_OPS[a.op][0]) if a.cmd == "vedit" else getattr(a, "model", "sam" if a.cmd in ("select", "vselect") else "ltx"), "prompt": (getattr(a, "prompt", "") or "")[:20000],
                     "args": {k: v for k, v in vars(a).items()
                              if k not in ("cmd", "prompt", "model", "out", "timeout", "dry_run", "free", "dataset", "video", "lyrics", "lyrics_file", "abc", "cover", "text_file", "voice", "voice_text", "voice_name", "clip", "context", "file") and v not in (None, False, [])}})
        if a.cmd == "speech":
            if a.text_file and os.path.isfile(a.text_file):
                META["prompt"] = read_text(a.text_file).strip()[:2000]
            names = [n.strip() for n in a.voice_name or []] + [""] * len(a.voice or [])
            voices = [name or os.path.splitext(os.path.basename(clip))[0] for clip, name in zip(a.voice or [], names) if clip.strip() not in ("-", "")]
            META["args"].update(voices=len(voices), voice_names=", ".join(voices)[:200])
        elif a.cmd == "music":              # so that the history can show and find them
            lyrics = "" if a.instrumental else (read_text(a.lyrics_file) if a.lyrics_file else (a.lyrics or "").replace("\\n", "\n")).strip()
            META["args"].update({"lyrics": lyrics[:5000]} if lyrics else {"instrumental": True})
        elif a.cmd == "voice":
            META["prompt"] = "Prepare voice"
        elif a.cmd == "stems":
            META["prompt"] = "Split stems: %s" % os.path.basename(a.file)
        if a.cmd == "lora-train":
            META["prompt"] = "LoRA '%s'%s" % (a.name, " (trigger word %s)" % a.trigger if a.trigger else "")
        elif a.cmd == "caption":
            META["prompt"] = "Caption %d image(s)" % len(a.images)
            META["args"]["images"] = len(a.images)

    if getattr(a, "rewrite", False) and a.cmd in REWRITE_CMDS and not getattr(a, "dry_run", False):
        better = prompt_rewrite(a)
        if better:
            a.prompt = better
            print("Prompt: " + better, flush=True)
    if a.cmd == "status":
        status(a)
    elif a.cmd == "free":
        post_json("/free", {"unload_models": True, "free_memory": True})
        print("VRAM freed.")
    elif a.cmd == "interrupt":
        post_json("/interrupt", {})
        print("Cancel request sent.")
    elif a.cmd == "layout":
        layout(a)
    elif a.cmd == "extend":
        extend(a)
    elif a.cmd == "music":
        music(a)
    elif a.cmd == "speech":
        speech(a)
    elif a.cmd == "voice":
        voice(a)
    elif a.cmd == "stems":
        stems(a)
    elif a.cmd in ("image", "edit", "inpaint"):
        image(a)
    elif a.cmd == "select":
        select(a)
    elif a.cmd == "vselect":
        vselect(a)
    elif a.cmd == "vedit":
        vedit(a)
    elif a.cmd == "loras":
        for name, path in user_loras():
            print("%s  (%s)" % (name, path))
    elif a.cmd == "caption":
        caption(a)
    elif a.cmd == "lora-train":
        lora_train(a)
    elif a.cmd == "upscale":
        upscale(a)
    else:
        run(a.cmd, a)


if __name__ == "__main__":
    try:
        main()
    except NoNode as e:
        die(no_node(e.args[0]))
