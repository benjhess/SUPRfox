# All model files

Written by `tools/catalog.py docs` from `catalog/models.json`, checked against Hugging Face on 2026-12-26. `manage.py models add PACK` downloads the right ones for a card, in the exact revision linked here, and verifies size and checksum. This list is for looking things up, for installing by hand, or for finding what you already have.

The target folder is below ComfyUI's `models` folder, files below `custom_nodes` belong to a node pack in the ComfyUI folder. A number behind a pack is the smallest card (GB of VRAM) that gets this variant, without a number every card gets the file.

## `asr`

| File | GB | Source | Packs |
| --- | --- | --- | --- |
| `qwen3_asr_0.6b_bf16.safetensors` | 1.56 | [PedroMarinhoDev/Qwen3-ASR-ComfyUI](https://huggingface.co/PedroMarinhoDev/Qwen3-ASR-ComfyUI/blob/6ad8c9be026925839479a8d97749068a4202fbe9/qwen3_asr_0.6b_bf16.safetensors) | speech (8) |
| `qwen3_asr_1.7b_bf16.safetensors` | 4.08 | [PedroMarinhoDev/Qwen3-ASR-ComfyUI](https://huggingface.co/PedroMarinhoDev/Qwen3-ASR-ComfyUI/blob/6ad8c9be026925839479a8d97749068a4202fbe9/qwen3_asr_1.7b_bf16.safetensors) | speech (16) |

## `audio_encoders`

| File | GB | Source | Packs |
| --- | --- | --- | --- |
| `sheetsage2_bf16.safetensors` | 1.39 | [Comfy-Org/YuE2](https://huggingface.co/Comfy-Org/YuE2/blob/8be617d5d24ce2fc5bcc6e8951363d89fe3566f4/audio_encoders/sheetsage2_bf16.safetensors) | cover |

## `background_removal`

| File | GB | Source | Packs |
| --- | --- | --- | --- |
| `birefnet_v2_dis5k_bf16.safetensors` | 0.62 | [Comfy-Org/BiRefNet-v2](https://huggingface.co/Comfy-Org/BiRefNet-v2/blob/cdde562a53680d340ea4ce19dd645c9b4d5079ea/background_removal/birefnet_v2_dis5k_bf16.safetensors) | select |

## `checkpoints`

| File | GB | Source | Packs |
| --- | --- | --- | --- |
| `ace_music_v1_flash_int8_convrot.safetensors` | 6.92 | [Comfy-Org/ACE-Music-V1-Flash](https://huggingface.co/Comfy-Org/ACE-Music-V1-Flash/blob/1979a25ee34ef091fe5db38db08f4d6ad0649d0f/checkpoints/ace_music_v1_flash_int8_convrot.safetensors) | ace-flash |
| `sam3.1_multiplex_fp16.safetensors` | 1.75 | [Comfy-Org/sam3.1](https://huggingface.co/Comfy-Org/sam3.1/blob/7bb8374780a725b4353ed31f3a9395c9742b5621/checkpoints/sam3.1_multiplex_fp16.safetensors) | select |
| `yue2_3b_bf16.safetensors` | 7.80 | [Comfy-Org/YuE2](https://huggingface.co/Comfy-Org/YuE2/blob/8be617d5d24ce2fc5bcc6e8951363d89fe3566f4/checkpoints/yue2_3b_bf16.safetensors) | yue2 (16) |
| `yue2_3b_int8_convrot.safetensors` | 3.96 | [Comfy-Org/YuE2](https://huggingface.co/Comfy-Org/YuE2/blob/8be617d5d24ce2fc5bcc6e8951363d89fe3566f4/checkpoints/yue2_3b_int8_convrot.safetensors) | yue2 (8) |
| `yue2_rs_ftw_4.6b_v2_bf16.safetensors` | 9.81 | [goldhub/YuE2-RS-FTW-4.6B_v2](https://huggingface.co/goldhub/YuE2-RS-FTW-4.6B_v2/blob/9b479c6a6d4f73bc971635a51060a715dd79c220/comfyui/yue2_rs_ftw_4.6b_bf16.safetensors) | yue2-ftw |

## `clip_vision`

| File | GB | Source | Packs |
| --- | --- | --- | --- |
| `clip_vision_h.safetensors` | 1.26 | [Comfy-Org/Wan_2.1_ComfyUI_repackaged](https://huggingface.co/Comfy-Org/Wan_2.1_ComfyUI_repackaged/blob/ddc3310a3aea914622253a6ef0f14b114ef62f3d/split_files/clip_vision/clip_vision_h.safetensors) | lipsync |

## `custom_nodes/ComfyUI-MatAnyone/checkpoint`

| File | GB | Source | Packs |
| --- | --- | --- | --- |
| `matanyone2.pth` | 0.14 | [github.com](https://github.com/pq-yang/MatAnyone2/releases/download/v1.0.0/matanyone2.pth) | matte |

## `diffusers/GLM-Image`

| File | GB | Source | Packs |
| --- | --- | --- | --- |
| `model_index.json` | < 0.01 | [zai-org/GLM-Image](https://huggingface.co/zai-org/GLM-Image/blob/2c433cc0cbc293bde2ac8ca9624f279b5d23fcf4/model_index.json) | glm |

## `diffusers/GLM-Image/processor`

| File | GB | Source | Packs |
| --- | --- | --- | --- |
| `chat_template.jinja` | < 0.01 | [zai-org/GLM-Image](https://huggingface.co/zai-org/GLM-Image/blob/2c433cc0cbc293bde2ac8ca9624f279b5d23fcf4/processor/chat_template.jinja) | glm |
| `preprocessor_config.json` | < 0.01 | [zai-org/GLM-Image](https://huggingface.co/zai-org/GLM-Image/blob/2c433cc0cbc293bde2ac8ca9624f279b5d23fcf4/processor/preprocessor_config.json) | glm |
| `tokenizer.json` | 0.02 | [zai-org/GLM-Image](https://huggingface.co/zai-org/GLM-Image/blob/2c433cc0cbc293bde2ac8ca9624f279b5d23fcf4/processor/tokenizer.json) | glm |
| `tokenizer_config.json` | < 0.01 | [zai-org/GLM-Image](https://huggingface.co/zai-org/GLM-Image/blob/2c433cc0cbc293bde2ac8ca9624f279b5d23fcf4/processor/tokenizer_config.json) | glm |

## `diffusers/GLM-Image/scheduler`

| File | GB | Source | Packs |
| --- | --- | --- | --- |
| `scheduler_config.json` | < 0.01 | [zai-org/GLM-Image](https://huggingface.co/zai-org/GLM-Image/blob/2c433cc0cbc293bde2ac8ca9624f279b5d23fcf4/scheduler/scheduler_config.json) | glm |

## `diffusers/GLM-Image/text_encoder`

| File | GB | Source | Packs |
| --- | --- | --- | --- |
| `config.json` | < 0.01 | [zai-org/GLM-Image](https://huggingface.co/zai-org/GLM-Image/blob/2c433cc0cbc293bde2ac8ca9624f279b5d23fcf4/text_encoder/config.json) | glm |
| `model.safetensors` | 0.87 | [zai-org/GLM-Image](https://huggingface.co/zai-org/GLM-Image/blob/2c433cc0cbc293bde2ac8ca9624f279b5d23fcf4/text_encoder/model.safetensors) | glm |

## `diffusers/GLM-Image/tokenizer`

| File | GB | Source | Packs |
| --- | --- | --- | --- |
| `added_tokens.json` | < 0.01 | [zai-org/GLM-Image](https://huggingface.co/zai-org/GLM-Image/blob/2c433cc0cbc293bde2ac8ca9624f279b5d23fcf4/tokenizer/added_tokens.json) | glm |
| `special_tokens_map.json` | < 0.01 | [zai-org/GLM-Image](https://huggingface.co/zai-org/GLM-Image/blob/2c433cc0cbc293bde2ac8ca9624f279b5d23fcf4/tokenizer/special_tokens_map.json) | glm |
| `tokenizer_config.json` | < 0.01 | [zai-org/GLM-Image](https://huggingface.co/zai-org/GLM-Image/blob/2c433cc0cbc293bde2ac8ca9624f279b5d23fcf4/tokenizer/tokenizer_config.json) | glm |

## `diffusers/GLM-Image/transformer`

| File | GB | Source | Packs |
| --- | --- | --- | --- |
| `config.json` | < 0.01 | [zai-org/GLM-Image](https://huggingface.co/zai-org/GLM-Image/blob/2c433cc0cbc293bde2ac8ca9624f279b5d23fcf4/transformer/config.json) | glm |
| `diffusion_pytorch_model-00001-of-00003.safetensors` | 4.97 | [zai-org/GLM-Image](https://huggingface.co/zai-org/GLM-Image/blob/2c433cc0cbc293bde2ac8ca9624f279b5d23fcf4/transformer/diffusion_pytorch_model-00001-of-00003.safetensors) | glm |
| `diffusion_pytorch_model-00002-of-00003.safetensors` | 4.98 | [zai-org/GLM-Image](https://huggingface.co/zai-org/GLM-Image/blob/2c433cc0cbc293bde2ac8ca9624f279b5d23fcf4/transformer/diffusion_pytorch_model-00002-of-00003.safetensors) | glm |
| `diffusion_pytorch_model-00003-of-00003.safetensors` | 3.90 | [zai-org/GLM-Image](https://huggingface.co/zai-org/GLM-Image/blob/2c433cc0cbc293bde2ac8ca9624f279b5d23fcf4/transformer/diffusion_pytorch_model-00003-of-00003.safetensors) | glm |
| `diffusion_pytorch_model.safetensors.index.json` | < 0.01 | [zai-org/GLM-Image](https://huggingface.co/zai-org/GLM-Image/blob/2c433cc0cbc293bde2ac8ca9624f279b5d23fcf4/transformer/diffusion_pytorch_model.safetensors.index.json) | glm |

## `diffusers/GLM-Image/vae`

| File | GB | Source | Packs |
| --- | --- | --- | --- |
| `config.json` | < 0.01 | [zai-org/GLM-Image](https://huggingface.co/zai-org/GLM-Image/blob/2c433cc0cbc293bde2ac8ca9624f279b5d23fcf4/vae/config.json) | glm |
| `diffusion_pytorch_model.safetensors` | 0.81 | [zai-org/GLM-Image](https://huggingface.co/zai-org/GLM-Image/blob/2c433cc0cbc293bde2ac8ca9624f279b5d23fcf4/vae/diffusion_pytorch_model.safetensors) | glm |

## `diffusers/GLM-Image/vision_language_encoder`

| File | GB | Source | Packs |
| --- | --- | --- | --- |
| `config.json` | < 0.01 | [zai-org/GLM-Image](https://huggingface.co/zai-org/GLM-Image/blob/2c433cc0cbc293bde2ac8ca9624f279b5d23fcf4/vision_language_encoder/config.json) | glm |
| `generation_config.json` | < 0.01 | [zai-org/GLM-Image](https://huggingface.co/zai-org/GLM-Image/blob/2c433cc0cbc293bde2ac8ca9624f279b5d23fcf4/vision_language_encoder/generation_config.json) | glm |
| `model-00001-of-00004.safetensors` | 5.30 | [zai-org/GLM-Image](https://huggingface.co/zai-org/GLM-Image/blob/2c433cc0cbc293bde2ac8ca9624f279b5d23fcf4/vision_language_encoder/model-00001-of-00004.safetensors) | glm |
| `model-00002-of-00004.safetensors` | 5.30 | [zai-org/GLM-Image](https://huggingface.co/zai-org/GLM-Image/blob/2c433cc0cbc293bde2ac8ca9624f279b5d23fcf4/vision_language_encoder/model-00002-of-00004.safetensors) | glm |
| `model-00003-of-00004.safetensors` | 5.30 | [zai-org/GLM-Image](https://huggingface.co/zai-org/GLM-Image/blob/2c433cc0cbc293bde2ac8ca9624f279b5d23fcf4/vision_language_encoder/model-00003-of-00004.safetensors) | glm |
| `model-00004-of-00004.safetensors` | 4.33 | [zai-org/GLM-Image](https://huggingface.co/zai-org/GLM-Image/blob/2c433cc0cbc293bde2ac8ca9624f279b5d23fcf4/vision_language_encoder/model-00004-of-00004.safetensors) | glm |
| `model.safetensors.index.json` | < 0.01 | [zai-org/GLM-Image](https://huggingface.co/zai-org/GLM-Image/blob/2c433cc0cbc293bde2ac8ca9624f279b5d23fcf4/vision_language_encoder/model.safetensors.index.json) | glm |

## `diffusion_models`

| File | GB | Source | Packs |
| --- | --- | --- | --- |
| `drama3_w4a8experts_bf16.safetensors` | 24.60 | [PedroMarinhoDev/Drama-3-ComfyUI](https://huggingface.co/PedroMarinhoDev/Drama-3-ComfyUI/blob/28eee7f3ef71d7104de710ef956ecbaf793819f6/drama3_w4a8experts_bf16.safetensors) | speech |
| `ernie-image-turbo.safetensors` | 16.07 | [Comfy-Org/ERNIE-Image](https://huggingface.co/Comfy-Org/ERNIE-Image/blob/50509a88bc4fb9e89583a98605f4c81dc221eb8c/diffusion_models/ernie-image-turbo.safetensors) | ernie-turbo |
| `ernie-image.safetensors` | 16.07 | [Comfy-Org/ERNIE-Image](https://huggingface.co/Comfy-Org/ERNIE-Image/blob/50509a88bc4fb9e89583a98605f4c81dc221eb8c/diffusion_models/ernie-image.safetensors) | ernie |
| `flux2_dev_fp8mixed.safetensors` | 35.46 | [Comfy-Org/flux2-dev](https://huggingface.co/Comfy-Org/flux2-dev/blob/9630c1b4b6e690497ae0c19bb6b1b35d4ebedcb7/split_files/diffusion_models/flux2_dev_fp8mixed.safetensors) | flux2 |
| `flux3-image-klein-base-bf16.safetensors` | 11.08 | [black-forest-labs/flux-3-image-klein-comfy](https://huggingface.co/black-forest-labs/flux-3-image-klein-comfy/blob/09192d1abae1e57e1a2fcbc5b701cd1d9e2abd51/diffusion_models/flux3-image-klein-base-bf16.safetensors), terms to accept | klein-base (24) |
| `flux3-image-klein-base-int8-convrot.safetensors` | 5.81 | [black-forest-labs/flux-3-image-klein-comfy](https://huggingface.co/black-forest-labs/flux-3-image-klein-comfy/blob/09192d1abae1e57e1a2fcbc5b701cd1d9e2abd51/diffusion_models/flux3-image-klein-base-int8-convrot.safetensors), terms to accept | klein-base (8) |
| `flux3-image-klein-bf16.safetensors` | 11.10 | [black-forest-labs/flux-3-image-klein-comfy](https://huggingface.co/black-forest-labs/flux-3-image-klein-comfy/blob/09192d1abae1e57e1a2fcbc5b701cd1d9e2abd51/diffusion_models/flux3-image-klein-bf16.safetensors), terms to accept | klein (24) |
| `flux3-image-klein-int8-convrot.safetensors` | 5.83 | [black-forest-labs/flux-3-image-klein-comfy](https://huggingface.co/black-forest-labs/flux-3-image-klein-comfy/blob/09192d1abae1e57e1a2fcbc5b701cd1d9e2abd51/diffusion_models/flux3-image-klein-int8-convrot.safetensors), terms to accept | klein (8) |
| `ideogram4_fp8_scaled.safetensors` | 9.28 | [Comfy-Org/Ideogram-4](https://huggingface.co/Comfy-Org/Ideogram-4/blob/2aa6c75ce6d5fabded0ca4d0f76abbfaf8edc87d/diffusion_models/ideogram4_fp8_scaled.safetensors) | ideogram4 (16) |
| `ideogram4_nvfp4_mixed.safetensors` | 5.49 | [Comfy-Org/Ideogram-4](https://huggingface.co/Comfy-Org/Ideogram-4/blob/2aa6c75ce6d5fabded0ca4d0f76abbfaf8edc87d/diffusion_models/ideogram4_nvfp4_mixed.safetensors) | ideogram4 (8) |
| `ideogram4_unconditional_fp8_scaled.safetensors` | 9.28 | [Comfy-Org/Ideogram-4](https://huggingface.co/Comfy-Org/Ideogram-4/blob/2aa6c75ce6d5fabded0ca4d0f76abbfaf8edc87d/diffusion_models/ideogram4_unconditional_fp8_scaled.safetensors) | ideogram4 (16) |
| `ideogram4_unconditional_nvfp4_mixed.safetensors` | 5.49 | [Comfy-Org/Ideogram-4](https://huggingface.co/Comfy-Org/Ideogram-4/blob/2aa6c75ce6d5fabded0ca4d0f76abbfaf8edc87d/diffusion_models/ideogram4_unconditional_nvfp4_mixed.safetensors) | ideogram4 (8) |
| `ideogram_4.6_int8_convrot.safetensors` | 9.59 | [ideogram-ai/Ideogram-4.6-dev-Comfy](https://huggingface.co/ideogram-ai/Ideogram-4.6-dev-Comfy/blob/d93b2476272e07ca999f8931ed950b7d8691c2ac/diffusion_models/ideogram_4.6_int8_convrot.safetensors), terms to accept | ideogram46 |
| `krea2_noct_uncensored_v4_int8_convrot.safetensors` | 13.49 | [Noctaluna/Krea2-Noct-Uncensored](https://huggingface.co/Noctaluna/Krea2-Noct-Uncensored/blob/d93fbcb45e6f6995f2ecdd4edfdb1ef12db6e6e4/KreaNoct_V4_int8_convrot.safetensors) | krea-uncensored |
| `krea2_raw_fp8_scaled.safetensors` | 13.14 | [Comfy-Org/Krea-2](https://huggingface.co/Comfy-Org/Krea-2/blob/588feaf955b08b9ac4723eeb751752ab045dba71/diffusion_models/krea2_raw_fp8_scaled.safetensors) | krea-raw |
| `krea2_turbo_fp8_scaled.safetensors` | 13.14 | [Comfy-Org/Krea-2](https://huggingface.co/Comfy-Org/Krea-2/blob/588feaf955b08b9ac4723eeb751752ab045dba71/diffusion_models/krea2_turbo_fp8_scaled.safetensors) | krea (16) |
| `krea2_turbo_nvfp4.safetensors` | 7.67 | [Comfy-Org/Krea-2](https://huggingface.co/Comfy-Org/Krea-2/blob/588feaf955b08b9ac4723eeb751752ab045dba71/diffusion_models/krea2_turbo_nvfp4.safetensors) | krea (8) |
| `ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors` | 21.50 | [Lightricks/LTX-2.5](https://huggingface.co/Lightricks/LTX-2.5/blob/69ecadd4932572caf956135d41cbcdbd697aa442/diffusion_models/ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors), terms to accept | ltx (12) |
| `ltx-2.5-22b-distilled-transformer-nvfp4.safetensors` | 18.72 | [Lightricks/LTX-2.5](https://huggingface.co/Lightricks/LTX-2.5/blob/69ecadd4932572caf956135d41cbcdbd697aa442/diffusion_models/ltx-2.5-22b-distilled-transformer-nvfp4.safetensors), terms to accept | ltx (8) |
| `ltx25_uncensored_v1.1-fp8_scaled.safetensors` | 21.47 | [ChrisColeTech/LTX-2.5-uncensored-v1.1-FP8](https://huggingface.co/ChrisColeTech/LTX-2.5-uncensored-v1.1-FP8/blob/592aaa11f13a7e480169455aa885f58c42d89766/split/diffusion_models/ltx25_uncensored_v1.1-fp8_scaled.safetensors) | ltx-uncensored |
| `ming_image_0.2_design_int8_convrot.safetensors` | 6.18 | [Comfy-Org/Ming-Image](https://huggingface.co/Comfy-Org/Ming-Image/blob/6d403d8d73dcad7de33d60c856ceeb1e6a90e591/diffusion_models/ming_image_0.2_design_int8_convrot.safetensors) | ming |
| `minimax_h3_fl2va_pruned_int8_convrot.safetensors` | 20.97 | [Comfy-Org/MiniMax-H3](https://huggingface.co/Comfy-Org/MiniMax-H3/blob/7361244d1a5a44bb6d1b3e72b9b2fe3d7bba968e/diffusion_models/minimax_h3_fl2va_pruned_int8_convrot.safetensors) | h3 (32) |
| `minimax_h3_fl2va_pruned_w6a8.safetensors` | 15.98 | [Comfy-Org/MiniMax-H3](https://huggingface.co/Comfy-Org/MiniMax-H3/blob/7361244d1a5a44bb6d1b3e72b9b2fe3d7bba968e/diffusion_models/minimax_h3_fl2va_pruned_w6a8.safetensors) | h3 (8) |
| `minimax_h3_image_pruned_int8_convrot.safetensors` | 20.98 | [Comfy-Org/MiniMax-H3-Image](https://huggingface.co/Comfy-Org/MiniMax-H3-Image/blob/bacff39403ac8e4a4cb6e34d5a130455b3da3bf2/diffusion_models/minimax_h3_image_pruned_int8_convrot.safetensors) | h3image (24) |
| `minimax_h3_image_pruned_w4a8.safetensors` | 12.55 | [Comfy-Org/MiniMax-H3-Image](https://huggingface.co/Comfy-Org/MiniMax-H3-Image/blob/bacff39403ac8e4a4cb6e34d5a130455b3da3bf2/diffusion_models/minimax_h3_image_pruned_w4a8.safetensors) | h3image (8) |
| `minimax_h3_ref2va_pruned_int8_convrot.safetensors` | 20.97 | [Comfy-Org/MiniMax-H3](https://huggingface.co/Comfy-Org/MiniMax-H3/blob/7361244d1a5a44bb6d1b3e72b9b2fe3d7bba968e/diffusion_models/minimax_h3_ref2va_pruned_int8_convrot.safetensors) | h3-ref (32) |
| `minimax_h3_ref2va_pruned_w6a8.safetensors` | 15.98 | [Comfy-Org/MiniMax-H3](https://huggingface.co/Comfy-Org/MiniMax-H3/blob/7361244d1a5a44bb6d1b3e72b9b2fe3d7bba968e/diffusion_models/minimax_h3_ref2va_pruned_w6a8.safetensors) | h3-ref (8) |
| `minimax_music3_dit_fp16.safetensors` | 4.91 | [Comfy-Org/MiniMax-Music-3](https://huggingface.co/Comfy-Org/MiniMax-Music-3/blob/9e364ccd290a401561091fb441ed19cd7de92550/diffusion_models/minimax_music3_dit_fp16.safetensors) | minimax-music3 (16) |
| `minimax_music3_dit_int8_convrot.safetensors` | 2.50 | [Comfy-Org/MiniMax-Music-3](https://huggingface.co/Comfy-Org/MiniMax-Music-3/blob/9e364ccd290a401561091fb441ed19cd7de92550/diffusion_models/minimax_music3_dit_int8_convrot.safetensors) | minimax-music3 (8) |
| `moss_image_sft_bf16.safetensors` | 10.16 | [Comfy-Org/MOSS-Image](https://huggingface.co/Comfy-Org/MOSS-Image/blob/2929efe3cdd506c0a430bcfca70a9a8d805cc095/diffusion_models/moss_image_sft_bf16.safetensors) | moss (24) |
| `moss_image_sft_int8_convrot.safetensors` | 5.41 | [Comfy-Org/MOSS-Image](https://huggingface.co/Comfy-Org/MOSS-Image/blob/2929efe3cdd506c0a430bcfca70a9a8d805cc095/diffusion_models/moss_image_sft_int8_convrot.safetensors) | moss (8) |
| `qwen_image_2.1_bf16.safetensors` | 14.23 | [Comfy-Org/Qwen-Image-2.1](https://huggingface.co/Comfy-Org/Qwen-Image-2.1/blob/aacf31a6d48e707f352ecba714cee0680da3479b/diffusion_models/qwen_image_2.1_bf16.safetensors) | qwen (24) |
| `qwen_image_2.1_int8_convrot.safetensors` | 7.26 | [Comfy-Org/Qwen-Image-2.1](https://huggingface.co/Comfy-Org/Qwen-Image-2.1/blob/aacf31a6d48e707f352ecba714cee0680da3479b/diffusion_models/qwen_image_2.1_int8_convrot.safetensors) | qwen (8) |
| `qwen_image_2.1_turbo_bf16.safetensors` | 14.23 | [Comfy-Org/Qwen-Image-2.1](https://huggingface.co/Comfy-Org/Qwen-Image-2.1/blob/aacf31a6d48e707f352ecba714cee0680da3479b/diffusion_models/qwen_image_2.1_turbo_bf16.safetensors) | qwen-turbo (24) |
| `qwen_image_2.1_turbo_int8_convrot.safetensors` | 7.26 | [Comfy-Org/Qwen-Image-2.1](https://huggingface.co/Comfy-Org/Qwen-Image-2.1/blob/aacf31a6d48e707f352ecba714cee0680da3479b/diffusion_models/qwen_image_2.1_turbo_int8_convrot.safetensors) | qwen-turbo (8) |
| `qwen_image_2.1_uncensored_omni_step90000_bf16.safetensors` | 14.23 | [chatrlabs/Qwen-Image-2.1-Uncensored-Omni-Quantized](https://huggingface.co/chatrlabs/Qwen-Image-2.1-Uncensored-Omni-Quantized/blob/d0d74a2c0c902631e0865fc589d8ee4a6d52231a/qwen-image-2.1-step90000-BF16/diffusion_pytorch_model.safetensors) | qwen-uncensored |
| `seedvr2_7b_int8_convrot.safetensors` | 8.33 | [Comfy-Org/SeedVR2](https://huggingface.co/Comfy-Org/SeedVR2/blob/a31b4bb015e3c4c5e0f518cfbe071c808e3929ce/diffusion_models/seedvr2_7b_int8_convrot.safetensors) | upscale (16) |
| `seedvr2_7b_nvfp4.safetensors` | 4.76 | [Comfy-Org/SeedVR2](https://huggingface.co/Comfy-Org/SeedVR2/blob/a31b4bb015e3c4c5e0f518cfbe071c808e3929ce/diffusion_models/seedvr2_7b_nvfp4.safetensors) | upscale (8) |
| `void_pass1.safetensors` | 11.14 | [Comfy-Org/void-model](https://huggingface.co/Comfy-Org/void-model/blob/f9c9e565920002478ab9477f4c99c29c52d16db3/diffusion_models/void_pass1.safetensors) | void |
| `void_pass2.safetensors` | 11.14 | [Comfy-Org/void-model](https://huggingface.co/Comfy-Org/void-model/blob/f9c9e565920002478ab9477f4c99c29c52d16db3/diffusion_models/void_pass2.safetensors) | void |
| `Wan2_1-I2V-14B-480P_fp8_e4m3fn.safetensors` | 16.99 | [Kijai/WanVideo_comfy](https://huggingface.co/Kijai/WanVideo_comfy/blob/8260d429d19fd7a72304cad059160b95d843913f/Wan2_1-I2V-14B-480P_fp8_e4m3fn.safetensors) | lipsync |
| `Wan2_1-InfiniTetalk-Single_fp16.safetensors` | 5.13 | [Kijai/WanVideo_comfy](https://huggingface.co/Kijai/WanVideo_comfy/blob/8260d429d19fd7a72304cad059160b95d843913f/InfiniteTalk/Wan2_1-InfiniTetalk-Single_fp16.safetensors) | lipsync |
| `Wan2_1_kwai_recammaster_1_3B_step20000_bf16.safetensors` | 2.98 | [Kijai/WanVideo_comfy](https://huggingface.co/Kijai/WanVideo_comfy/blob/8260d429d19fd7a72304cad059160b95d843913f/Wan2_1_kwai_recammaster_1_3B_step20000_bf16.safetensors) | recam |
| `z_image_bf16.safetensors` | 12.31 | [Comfy-Org/z_image](https://huggingface.co/Comfy-Org/z_image/blob/94d47a468ec820d29a5dc09d4642539d76d49542/split_files/diffusion_models/z_image_bf16.safetensors) | zimage (24) |
| `z_image_int8_convrot.safetensors` | 6.20 | [Comfy-Org/z_image](https://huggingface.co/Comfy-Org/z_image/blob/94d47a468ec820d29a5dc09d4642539d76d49542/split_files/diffusion_models/z_image_int8_convrot.safetensors) | zimage (8) |
| `z_image_turbo_bf16.safetensors` | 12.31 | [Comfy-Org/z_image_turbo](https://huggingface.co/Comfy-Org/z_image_turbo/blob/6fc90a3b1b653e935a0d175e260736de25b84df5/split_files/diffusion_models/z_image_turbo_bf16.safetensors) | zimage-turbo (24) |
| `z_image_turbo_int8_convrot.safetensors` | 6.20 | [Comfy-Org/z_image_turbo](https://huggingface.co/Comfy-Org/z_image_turbo/blob/6fc90a3b1b653e935a0d175e260736de25b84df5/split_files/diffusion_models/z_image_turbo_int8_convrot.safetensors) | zimage-turbo (12) |
| `z_image_turbo_nvfp4.safetensors` | 4.51 | [Comfy-Org/z_image_turbo](https://huggingface.co/Comfy-Org/z_image_turbo/blob/6fc90a3b1b653e935a0d175e260736de25b84df5/split_files/diffusion_models/z_image_turbo_nvfp4.safetensors) | zimage-turbo (8) |

## `frame_interpolation`

| File | GB | Source | Packs |
| --- | --- | --- | --- |
| `film_net_fp16.safetensors` | 0.07 | [Comfy-Org/frame_interpolation](https://huggingface.co/Comfy-Org/frame_interpolation/blob/aa7009be4d1471ea0bac91d6fe4d7e4b637cbbfc/frame_interpolation/film_net_fp16.safetensors) | interpolate |
| `rife_v4.26.safetensors` | 0.02 | [Comfy-Org/frame_interpolation](https://huggingface.co/Comfy-Org/frame_interpolation/blob/aa7009be4d1471ea0bac91d6fe4d7e4b637cbbfc/frame_interpolation/rife_v4.26.safetensors) | interpolate |

## `geometry_estimation`

| File | GB | Source | Packs |
| --- | --- | --- | --- |
| `moge_3_vitg_fp16.safetensors` | 2.50 | [Comfy-Org/MoGe](https://huggingface.co/Comfy-Org/MoGe/blob/1484985258ba7ef45c314144fcf0e90924ffbf44/geometry_estimation/moge_3_vitg_fp16.safetensors) | vedit-h3 (24) |
| `moge_3_vitl_fp16.safetensors` | 0.74 | [Comfy-Org/MoGe](https://huggingface.co/Comfy-Org/MoGe/blob/1484985258ba7ef45c314144fcf0e90924ffbf44/geometry_estimation/moge_3_vitl_fp16.safetensors) | vedit-h3 (8) |

## `latent_upscale_models`

| File | GB | Source | Packs |
| --- | --- | --- | --- |
| `ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors` | 1.00 | [Lightricks/LTX-2.5](https://huggingface.co/Lightricks/LTX-2.5/blob/69ecadd4932572caf956135d41cbcdbd697aa442/latent_upscale_models/ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors), terms to accept | ltx, ltx-uncensored |

## `loras`

| File | GB | Source | Packs |
| --- | --- | --- | --- |
| `edit_anything_v2_ltx2.5.safetensors` | 2.47 | [Alissonerdx/EditAnything](https://huggingface.co/Alissonerdx/EditAnything/blob/2f4ea2f69772601ea7147d90c61dcc02b9f79050/edit_anything_v2_ltx2.5.safetensors) | vedit-ltx |
| `Flux2TurboComfyv2.safetensors` | 2.76 | [Comfy-Org/flux2-dev](https://huggingface.co/Comfy-Org/flux2-dev/blob/9630c1b4b6e690497ae0c19bb6b1b35d4ebedcb7/split_files/loras/Flux2TurboComfyv2.safetensors) | flux2 |
| `h3_character_swap_v1.5.safetensors` | 0.16 | [akatz-ai/MiniMax-H3-Character-Swap-LoRA](https://huggingface.co/akatz-ai/MiniMax-H3-Character-Swap-LoRA/blob/2bc2ba34ec8b9f5bee7bddf33aa1522b8534a60f/h3_character_swap_v1.5.safetensors) | vedit-h3 |
| `h3_image_character_swap_v1.safetensors` | 0.16 | [akatz-ai/MiniMax-H3-Image-Character-Swap-LoRA](https://huggingface.co/akatz-ai/MiniMax-H3-Image-Character-Swap-LoRA/blob/ddbf0193e2d7982e7c71ba8a119bfb981ebb4fd5/h3_image_character_swap_v1.safetensors) | h3image |
| `krea2_style_reference.safetensors` | 0.46 | [Comfy-Org/Krea-2](https://huggingface.co/Comfy-Org/Krea-2/blob/588feaf955b08b9ac4723eeb751752ab045dba71/loras/krea2_style_reference.safetensors) | krea, krea-uncensored |
| `lightx2v_I2V_14B_480p_cfg_step_distill_rank64_bf16.safetensors` | 0.74 | [Kijai/WanVideo_comfy](https://huggingface.co/Kijai/WanVideo_comfy/blob/8260d429d19fd7a72304cad059160b95d843913f/Lightx2v/lightx2v_I2V_14B_480p_cfg_step_distill_rank64_bf16.safetensors) | lipsync |
| `ltx-2.3-22b-ic-lora-in-outpainting-0.9.safetensors` | 1.31 | [Lightricks/LTX-2.3-22b-IC-LoRA-In-Outpainting](https://huggingface.co/Lightricks/LTX-2.3-22b-IC-LoRA-In-Outpainting/blob/2518b28f758b5fd9d21089400ea983187156e490/ltx-2.3-22b-ic-lora-in-outpainting-0.9.safetensors), terms to accept | vedit-ltx |
| `ltx-2.3-22b-lora-foley-v2a-1.0.safetensors` | 0.23 | [Lightricks/LTX-2.3-22b-LoRA-Foley-V2A](https://huggingface.co/Lightricks/LTX-2.3-22b-LoRA-Foley-V2A/blob/e51a6dec8aac4c5048f63061f1055b6ea4a0f98a/ltx-2.3-22b-lora-foley-v2a-1.0.safetensors), terms to accept | foley-ltx |
| `ltx-2.5-22b-ic-lora-clean-plate-1.0.safetensors` | 0.33 | [Lightricks/LTX-2.5-22b-IC-LoRA-Clean-Plate](https://huggingface.co/Lightricks/LTX-2.5-22b-IC-LoRA-Clean-Plate/blob/87056fa96550168c92f69a4df911a83d8b2e003a/ltx-2.5-22b-ic-lora-clean-plate-1.0.safetensors), terms to accept | vedit-ltx |
| `ltx-2.5-22b-ic-lora-day-to-night-0.9.safetensors` | 0.33 | [Lightricks/LTX-2.5-22b-IC-LoRA-Day-To-Night](https://huggingface.co/Lightricks/LTX-2.5-22b-IC-LoRA-Day-To-Night/blob/efacd584eb2275c1cbf82c3d80093c428d4382cd/ltx-2.5-22b-ic-lora-day-to-night-0.9.safetensors), terms to accept | vedit-ltx |
| `ltx-2.5-22b-ic-lora-layout-to-render-1.0.safetensors` | 1.31 | [Lightricks/LTX-2.5-22b-IC-LoRA-Layout-To-Render](https://huggingface.co/Lightricks/LTX-2.5-22b-IC-LoRA-Layout-To-Render/blob/892901ee494ccc0b19b0928c68c12c230fa3a06b/ltx-2.5-22b-ic-lora-layout-to-render-1.0.safetensors), terms to accept | ltx-layout |
| `MiniMax-H3_Ref2VA-LoRA-CrossView-Warp_v1_3500.safetensors` | 0.60 | [Cseti/MiniMax-H3_Ref2VA-LoRA-CrossView-Warp_v1](https://huggingface.co/Cseti/MiniMax-H3_Ref2VA-LoRA-CrossView-Warp_v1/blob/94dc2a07c5a3f7e10b7c1d053cc700762d15c35d/MiniMax-H3_Ref2VA-LoRA-CrossView-Warp_v1_3500.safetensors) | vedit-h3 |
| `minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors` | 1.96 | [Comfy-Org/MiniMax-H3](https://huggingface.co/Comfy-Org/MiniMax-H3/blob/7361244d1a5a44bb6d1b3e72b9b2fe3d7bba968e/loras/minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors) | h3 |
| `minimax_h3_ref2v_turbo_8step_v1.1_768p_comfyui_bf16.safetensors` | 1.96 | [lightx2v/Minimax-h3-Turbo](https://huggingface.co/lightx2v/Minimax-h3-Turbo/blob/ff0edf44b7a96e1b1b4a0c84287dfe9f6a7d133e/minimax_h3_ref2v_turbo_8step_v1.1_768p_comfyui_bf16.safetensors) | h3-ref |
| `minimax_h3_style_transfer_v1.0_r64.safetensors` | 0.62 | [Alissonerdx/Minimax-H3-ComfyUI](https://huggingface.co/Alissonerdx/Minimax-H3-ComfyUI/blob/f72c793d5daefac8fd5a8be6c46a94d1831124ef/loras/minimax_h3_style_transfer_v1.0_r64.safetensors) | vedit-h3 |
| `minimax_h3_vfx_edit_v1.0_r128.safetensors` | 1.24 | [Alissonerdx/Minimax-H3-ComfyUI](https://huggingface.co/Alissonerdx/Minimax-H3-ComfyUI/blob/f72c793d5daefac8fd5a8be6c46a94d1831124ef/loras/minimax_h3_vfx_edit_v1.0_r128.safetensors) | vedit-h3 |
| `moss_image_edit_lora_rank_64_bf16.safetensors` | 0.30 | [Comfy-Org/MOSS-Image](https://huggingface.co/Comfy-Org/MOSS-Image/blob/2929efe3cdd506c0a430bcfca70a9a8d805cc095/loras/moss_image_edit_lora_rank_64_bf16.safetensors) | moss |
| `moss_image_nsfw_uncensored_lora.safetensors` | 0.07 | [axiomofmind/Moss-image-nsfw-uncensored-lora](https://huggingface.co/axiomofmind/Moss-image-nsfw-uncensored-lora/blob/5f24e258ebb2a7d8aa77ee4940504dd57b54d5b9/MOSS-Image-NSFW-Uncensored-LoRA-ComfyUI.safetensors) | moss-uncensored |
| `qwen3vl_8b_ideogram_4.6_magic_prompt_lora_bf16.safetensors` | 0.84 | [ideogram-ai/Ideogram-4.6-dev-Comfy](https://huggingface.co/ideogram-ai/Ideogram-4.6-dev-Comfy/blob/d93b2476272e07ca999f8931ed950b7d8691c2ac/loras/qwen3vl_8b_ideogram_4.6_magic_prompt_lora_bf16.safetensors), terms to accept | ideogram46 |
| `qwen_image_2.1_omni_turbo_8step_fp32.safetensors` | 0.67 | [chatrlabs/Qwen-Image-2.1-Uncensored-Omni-LoRA-v0.1](https://huggingface.co/chatrlabs/Qwen-Image-2.1-Uncensored-Omni-LoRA-v0.1/blob/a0a789472436e4b350472cbcff63d8731324d2b4/chatrlabs-omni-turbo-8step-fp32.safetensors) | qwen-uncensored |
| `zimage_turbo_nsfw_master.safetensors` | 1.24 | [thutes-gbr25/NSFW-MASTER-Z-IMAGE-TURBO](https://huggingface.co/thutes-gbr25/NSFW-MASTER-Z-IMAGE-TURBO/blob/5414c6fc364836eb4bdbde3676087c0c2aea6781/NSFW_master_ZIT_000008766.safetensors) | zimage-uncensored |

## `mmaudio`

| File | GB | Source | Packs |
| --- | --- | --- | --- |
| `apple_DFN5B-CLIP-ViT-H-14-384_fp16.safetensors` | 1.97 | [Kijai/MMAudio_safetensors](https://huggingface.co/Kijai/MMAudio_safetensors/blob/5984623e6b436818c6ff287ef6eec93e3e05aa3f/apple_DFN5B-CLIP-ViT-H-14-384_fp16.safetensors) | foley |
| `mmaudio_large_44k_v2_fp16.safetensors` | 2.06 | [Kijai/MMAudio_safetensors](https://huggingface.co/Kijai/MMAudio_safetensors/blob/5984623e6b436818c6ff287ef6eec93e3e05aa3f/mmaudio_large_44k_v2_fp16.safetensors) | foley |
| `mmaudio_synchformer_fp16.safetensors` | 0.47 | [Kijai/MMAudio_safetensors](https://huggingface.co/Kijai/MMAudio_safetensors/blob/5984623e6b436818c6ff287ef6eec93e3e05aa3f/mmaudio_synchformer_fp16.safetensors) | foley |
| `mmaudio_vae_44k_fp16.safetensors` | 0.61 | [Kijai/MMAudio_safetensors](https://huggingface.co/Kijai/MMAudio_safetensors/blob/5984623e6b436818c6ff287ef6eec93e3e05aa3f/mmaudio_vae_44k_fp16.safetensors) | foley |

## `mmaudio/nvidia/bigvgan_v2_44khz_128band_512x`

| File | GB | Source | Packs |
| --- | --- | --- | --- |
| `bigvgan_generator.pt` | 0.49 | [nvidia/bigvgan_v2_44khz_128band_512x](https://huggingface.co/nvidia/bigvgan_v2_44khz_128band_512x/blob/95a9d1dcb12906c03edd938d77b9333d6ded7dfb/bigvgan_generator.pt) | foley |
| `config.json` | < 0.01 | [nvidia/bigvgan_v2_44khz_128band_512x](https://huggingface.co/nvidia/bigvgan_v2_44khz_128band_512x/blob/95a9d1dcb12906c03edd938d77b9333d6ded7dfb/config.json) | foley |

## `model_patches`

| File | GB | Source | Packs |
| --- | --- | --- | --- |
| `minimax_h3_fun_controlnet_union_2.0_pruned_int8_convrot.safetensors` | 4.53 | [Comfy-Org/MiniMax-H3](https://huggingface.co/Comfy-Org/MiniMax-H3/blob/7361244d1a5a44bb6d1b3e72b9b2fe3d7bba968e/model_patches/minimax_h3_fun_controlnet_union_2.0_pruned_int8_convrot.safetensors) | h3-control |
| `Z-Image-Turbo-Fun-Controlnet-Union-2.1-lite-2602-8steps.safetensors` | 2.02 | [alibaba-pai/Z-Image-Turbo-Fun-Controlnet-Union-2.1](https://huggingface.co/alibaba-pai/Z-Image-Turbo-Fun-Controlnet-Union-2.1/blob/5155fc56d17821007d6f62ac192c09e0f0e72016/Z-Image-Turbo-Fun-Controlnet-Union-2.1-lite-2602-8steps.safetensors) | zimage-control |

## `optical_flow`

| File | GB | Source | Packs |
| --- | --- | --- | --- |
| `raft_large_C_T_SKHT_V2-ff5fadd5.safetensors` | 0.02 | [Comfy-Org/void-model](https://huggingface.co/Comfy-Org/void-model/blob/f9c9e565920002478ab9477f4c99c29c52d16db3/optical_flow/raft_large_C_T_SKHT_V2-ff5fadd5.safetensors) | deflicker, void |

## `stems`

| File | GB | Source | Packs |
| --- | --- | --- | --- |
| `bandit_v2_multi.ckpt` | 0.45 | [zenodo.org](https://zenodo.org/api/records/12701995/files/checkpoint-multi.ckpt/content) | stems |

## `text_encoders`

| File | GB | Source | Packs |
| --- | --- | --- | --- |
| `ernie-image-prompt-enhancer.safetensors` | 6.88 | [Comfy-Org/ERNIE-Image](https://huggingface.co/Comfy-Org/ERNIE-Image/blob/50509a88bc4fb9e89583a98605f4c81dc221eb8c/text_encoders/ernie-image-prompt-enhancer.safetensors) | ernie-enhance, ernie-uncensored |
| `gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors` | 15.37 | [Lightricks/LTX-2.5](https://huggingface.co/Lightricks/LTX-2.5/blob/69ecadd4932572caf956135d41cbcdbd697aa442/text_encoders/gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors), terms to accept | ltx |
| `gemma4_12b_ltx25_uncensored-int8.safetensors` | 13.16 | [ChrisColeTech/LTX-2.5-uncensored-v1.1-FP8](https://huggingface.co/ChrisColeTech/LTX-2.5-uncensored-v1.1-FP8/blob/592aaa11f13a7e480169455aa885f58c42d89766/split/text_encoders/gemma4_12b_ltx25_uncensored-int8.safetensors) | ltx-uncensored |
| `gemma4_e2b_it_int8_convrot.safetensors` | 5.20 | [Comfy-Org/gemma-4](https://huggingface.co/Comfy-Org/gemma-4/blob/63d0f7c476756b88910170c1df75e2384ea1af31/text_encoders/gemma4_e2b_it_int8_convrot.safetensors) | ltx-enhance |
| `ming_image_0.2_ling_mini_2.0_int8_convrot.safetensors` | 19.51 | [Comfy-Org/Ming-Image](https://huggingface.co/Comfy-Org/Ming-Image/blob/6d403d8d73dcad7de33d60c856ceeb1e6a90e591/text_encoders/ming_image_0.2_ling_mini_2.0_int8_convrot.safetensors) | ming (24) |
| `ming_image_0.2_ling_mini_2.0_w4a8.safetensors` | 12.81 | [Comfy-Org/Ming-Image](https://huggingface.co/Comfy-Org/Ming-Image/blob/6d403d8d73dcad7de33d60c856ceeb1e6a90e591/text_encoders/ming_image_0.2_ling_mini_2.0_w4a8.safetensors) | ming (8) |
| `minimax_music3_text_encoder_pruned_bf16.safetensors` | 16.71 | [Comfy-Org/MiniMax-Music-3](https://huggingface.co/Comfy-Org/MiniMax-Music-3/blob/9e364ccd290a401561091fb441ed19cd7de92550/text_encoders/minimax_music3_text_encoder_pruned_bf16.safetensors) | minimax-music3 (24) |
| `minimax_music3_text_encoder_pruned_int8_convrot.safetensors` | 9.20 | [Comfy-Org/MiniMax-Music-3](https://huggingface.co/Comfy-Org/MiniMax-Music-3/blob/9e364ccd290a401561091fb441ed19cd7de92550/text_encoders/minimax_music3_text_encoder_pruned_int8_convrot.safetensors) | minimax-music3 (8) |
| `ministral-3-3b.safetensors` | 7.72 | [Comfy-Org/ERNIE-Image](https://huggingface.co/Comfy-Org/ERNIE-Image/blob/50509a88bc4fb9e89583a98605f4c81dc221eb8c/text_encoders/ministral-3-3b.safetensors) | ernie, ernie-turbo |
| `mistral_3_small_flux2_fp4_mixed.safetensors` | 12.28 | [Comfy-Org/flux2-dev](https://huggingface.co/Comfy-Org/flux2-dev/blob/9630c1b4b6e690497ae0c19bb6b1b35d4ebedcb7/split_files/text_encoders/mistral_3_small_flux2_fp4_mixed.safetensors) | flux2 (8) |
| `mistral_3_small_flux2_fp8.safetensors` | 18.03 | [Comfy-Org/flux2-dev](https://huggingface.co/Comfy-Org/flux2-dev/blob/9630c1b4b6e690497ae0c19bb6b1b35d4ebedcb7/split_files/text_encoders/mistral_3_small_flux2_fp8.safetensors) | flux2 (24) |
| `qwen3.5_9b_flux3_prompt_upsampler_w4a8.safetensors` | 6.72 | [black-forest-labs/flux-3-image-klein-comfy](https://huggingface.co/black-forest-labs/flux-3-image-klein-comfy/blob/09192d1abae1e57e1a2fcbc5b701cd1d9e2abd51/text_encoders/qwen3.5_9b_flux3_prompt_upsampler_w4a8.safetensors), terms to accept | klein-enhance |
| `qwen3.5_9b_int8_convrot.safetensors` | 9.75 | [Comfy-Org/MOSS-Image](https://huggingface.co/Comfy-Org/MOSS-Image/blob/2929efe3cdd506c0a430bcfca70a9a8d805cc095/text_encoders/qwen3.5_9b_int8_convrot.safetensors) | moss (16), rewrite (16) |
| `qwen3.5_9b_uncensored_fp8_e4m3fn.safetensors` | 9.41 | [prithivMLmods/Qwen3.5-9B-Uncensored-ComfyUI](https://huggingface.co/prithivMLmods/Qwen3.5-9B-Uncensored-ComfyUI/blob/63fd25142847beb87204a15a7da795fb27c13c0b/text_encoders/qwen3.5_9b_uncensored_fp8_e4m3fn.safetensors) | rewrite-uncensored (8) |
| `qwen3.5_9b_uncensored_int8_convrot.safetensors` | 12.35 | [prithivMLmods/Qwen3.5-9B-Uncensored-ComfyUI](https://huggingface.co/prithivMLmods/Qwen3.5-9B-Uncensored-ComfyUI/blob/63fd25142847beb87204a15a7da795fb27c13c0b/text_encoders/qwen3.5_9b_uncensored_int8_convrot.safetensors) | rewrite-uncensored (16) |
| `qwen3.5_9b_w4a8_gptq.safetensors` | 7.34 | [Comfy-Org/MOSS-Image](https://huggingface.co/Comfy-Org/MOSS-Image/blob/2929efe3cdd506c0a430bcfca70a9a8d805cc095/text_encoders/qwen3.5_9b_w4a8_gptq.safetensors) | moss (8), rewrite (8) |
| `qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors` | 15.69 | [Comfy-Org/MiniMax-H3](https://huggingface.co/Comfy-Org/MiniMax-H3/blob/7361244d1a5a44bb6d1b3e72b9b2fe3d7bba968e/text_encoders/qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors) | h3image, h3, h3-ref |
| `qwen3vl_4b_int8_convrot.safetensors` | 4.86 | [Comfy-Org/Krea-2](https://huggingface.co/Comfy-Org/Krea-2/blob/588feaf955b08b9ac4723eeb751752ab045dba71/text_encoders/qwen3vl_4b_int8_convrot.safetensors) | klein, klein-base, krea, krea-raw, krea-uncensored |
| `qwen3vl_8b_int8_convrot.safetensors` | 9.35 | [Comfy-Org/Qwen-Image-2.1](https://huggingface.co/Comfy-Org/Qwen-Image-2.1/blob/aacf31a6d48e707f352ecba714cee0680da3479b/text_encoders/qwen3vl_8b_int8_convrot.safetensors) | qwen (16), qwen-turbo (16), ideogram4 (16), ideogram46 (16), qwen-uncensored (16) |
| `qwen3vl_8b_w4a8.safetensors` | 6.31 | [Comfy-Org/Qwen-Image-2.1](https://huggingface.co/Comfy-Org/Qwen-Image-2.1/blob/aacf31a6d48e707f352ecba714cee0680da3479b/text_encoders/qwen3vl_8b_w4a8.safetensors) | qwen (8), qwen-turbo (8), ideogram4 (8), ideogram46 (8), qwen-uncensored (8) |
| `qwen_3_4b.safetensors` | 8.04 | [Comfy-Org/z_image_turbo](https://huggingface.co/Comfy-Org/z_image_turbo/blob/6fc90a3b1b653e935a0d175e260736de25b84df5/split_files/text_encoders/qwen_3_4b.safetensors) | zimage-turbo (24), zimage (24) |
| `qwen_3_4b_abliterated_v1.safetensors` | 8.04 | [BennyDaBall/Qwen3-4b-Z-Image-Turbo-AbliteratedV1](https://huggingface.co/BennyDaBall/Qwen3-4b-Z-Image-Turbo-AbliteratedV1/blob/f3b6fc678771ca5a983c9dd4d5946f666c14c467/model.safetensors) | zimage-uncensored |
| `qwen_3_4b_fp4_mixed.safetensors` | 3.48 | [Comfy-Org/z_image_turbo](https://huggingface.co/Comfy-Org/z_image_turbo/blob/6fc90a3b1b653e935a0d175e260736de25b84df5/split_files/text_encoders/qwen_3_4b_fp4_mixed.safetensors) | zimage-turbo (8), zimage (8) |
| `qwen_3_4b_fp8_mixed.safetensors` | 5.63 | [Comfy-Org/z_image_turbo](https://huggingface.co/Comfy-Org/z_image_turbo/blob/6fc90a3b1b653e935a0d175e260736de25b84df5/split_files/text_encoders/qwen_3_4b_fp8_mixed.safetensors) | zimage-turbo (12), zimage (12) |
| `t5xxl_fp16.safetensors` | 9.79 | [Comfy-Org/void-model](https://huggingface.co/Comfy-Org/void-model/blob/f9c9e565920002478ab9477f4c99c29c52d16db3/text_encoders/t5xxl_fp16.safetensors) | void |
| `umt5_xxl_fp8_e4m3fn_scaled.safetensors` | 6.74 | [Comfy-Org/Wan_2.1_ComfyUI_repackaged](https://huggingface.co/Comfy-Org/Wan_2.1_ComfyUI_repackaged/blob/ddc3310a3aea914622253a6ef0f14b114ef62f3d/split_files/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors) | lipsync, recam |

## `text_encoders/build`

| File | GB | Source | Packs |
| --- | --- | --- | --- |
| `ernie_abliterated_pe.safetensors` | 6.86 | [ponpoke/ERNIE-Image-Abliterated](https://huggingface.co/ponpoke/ERNIE-Image-Abliterated/blob/9b7fa868f831729c8fc44781818537c4b8865409/abliterated_pe/model.safetensors), terms to accept | ernie-uncensored |
| `ernie_abliterated_te.safetensors` | 6.86 | [ponpoke/ERNIE-Image-Abliterated](https://huggingface.co/ponpoke/ERNIE-Image-Abliterated/blob/9b7fa868f831729c8fc44781818537c4b8865409/abliterated_text_encoder/model.safetensors), terms to accept | ernie-uncensored |

## `upscale_models`

| File | GB | Source | Packs |
| --- | --- | --- | --- |
| `RealESRGAN_x4plus.safetensors` | 0.07 | [Comfy-Org/Real-ESRGAN_repackaged](https://huggingface.co/Comfy-Org/Real-ESRGAN_repackaged/blob/5fd49b7b278836f48af63ecd314d0f98ab336105/RealESRGAN_x4plus.safetensors) | upscale |

## `vae`

| File | GB | Source | Packs |
| --- | --- | --- | --- |
| `ae.safetensors` | 0.34 | [Comfy-Org/z_image_turbo](https://huggingface.co/Comfy-Org/z_image_turbo/blob/6fc90a3b1b653e935a0d175e260736de25b84df5/split_files/vae/ae.safetensors) | zimage-turbo, zimage |
| `cogvideox_vae.safetensors` | 0.43 | [Comfy-Org/void-model](https://huggingface.co/Comfy-Org/void-model/blob/f9c9e565920002478ab9477f4c99c29c52d16db3/vae/cogvideox_vae.safetensors) | void |
| `drama3_codec.safetensors` | 1.57 | [PedroMarinhoDev/Drama-3-ComfyUI](https://huggingface.co/PedroMarinhoDev/Drama-3-ComfyUI/blob/28eee7f3ef71d7104de710ef956ecbaf793819f6/drama3_codec.safetensors) | speech |
| `flux2-vae.safetensors` | 0.34 | [Comfy-Org/MOSS-Image](https://huggingface.co/Comfy-Org/MOSS-Image/blob/2929efe3cdd506c0a430bcfca70a9a8d805cc095/vae/flux2-vae.safetensors) | klein, klein-base, ideogram4, ideogram46, ernie, ernie-turbo, flux2 |
| `flux2-vae_small.safetensors` | 0.25 | [Comfy-Org/MOSS-Image](https://huggingface.co/Comfy-Org/MOSS-Image/blob/2929efe3cdd506c0a430bcfca70a9a8d805cc095/vae/flux2-vae_small.safetensors) | moss |
| `ltx-2.5-audio-vae-bf16.safetensors` | 0.36 | [Lightricks/LTX-2.5](https://huggingface.co/Lightricks/LTX-2.5/blob/69ecadd4932572caf956135d41cbcdbd697aa442/vae/ltx-2.5-audio-vae-bf16.safetensors), terms to accept | ltx, ltx-uncensored |
| `ltx-2.5-video-vae-bf16.safetensors` | 1.47 | [Lightricks/LTX-2.5](https://huggingface.co/Lightricks/LTX-2.5/blob/69ecadd4932572caf956135d41cbcdbd697aa442/vae/ltx-2.5-video-vae-bf16.safetensors), terms to accept | ltx, ltx-uncensored |
| `ming_image_vae_bf16.safetensors` | 0.25 | [Comfy-Org/Ming-Image](https://huggingface.co/Comfy-Org/Ming-Image/blob/6d403d8d73dcad7de33d60c856ceeb1e6a90e591/vae/ming_image_vae_bf16.safetensors) | ming |
| `minimax_h3_audio_vae_fp32.safetensors` | 0.61 | [Comfy-Org/MiniMax-H3](https://huggingface.co/Comfy-Org/MiniMax-H3/blob/7361244d1a5a44bb6d1b3e72b9b2fe3d7bba968e/vae/minimax_h3_audio_vae_fp32.safetensors) | h3, h3-ref |
| `minimax_h3_image_vae_fp16.safetensors` | 1.17 | [Comfy-Org/MiniMax-H3-Image](https://huggingface.co/Comfy-Org/MiniMax-H3-Image/blob/bacff39403ac8e4a4cb6e34d5a130455b3da3bf2/vae/minimax_h3_image_vae_fp16.safetensors) | h3image |
| `minimax_h3_video_vae_int8_convrot.safetensors` | 2.81 | [Comfy-Org/MiniMax-H3](https://huggingface.co/Comfy-Org/MiniMax-H3/blob/7361244d1a5a44bb6d1b3e72b9b2fe3d7bba968e/vae/minimax_h3_video_vae_int8_convrot.safetensors) | h3, h3-ref |
| `minimax_music3_dav.safetensors` | 0.22 | [Comfy-Org/MiniMax-Music-3](https://huggingface.co/Comfy-Org/MiniMax-Music-3/blob/9e364ccd290a401561091fb441ed19cd7de92550/vae/minimax_music3_dav.safetensors) | minimax-music3 |
| `qwen_image_2.1_vae_bf16.safetensors` | 0.68 | [Comfy-Org/Qwen-Image-2.1](https://huggingface.co/Comfy-Org/Qwen-Image-2.1/blob/aacf31a6d48e707f352ecba714cee0680da3479b/vae/qwen_image_2.1_vae_bf16.safetensors) | qwen, qwen-turbo, qwen-uncensored |
| `qwen_image_vae.safetensors` | 0.25 | [Comfy-Org/Krea-2](https://huggingface.co/Comfy-Org/Krea-2/blob/588feaf955b08b9ac4723eeb751752ab045dba71/vae/qwen_image_vae.safetensors) | krea, krea-raw, krea-uncensored |
| `seedvr2_ema_vae_fp16.safetensors` | 0.50 | [Comfy-Org/SeedVR2](https://huggingface.co/Comfy-Org/SeedVR2/blob/a31b4bb015e3c4c5e0f518cfbe071c808e3929ce/vae/seedvr2_ema_vae_fp16.safetensors) | upscale |
| `Wan2_1_VAE_bf16.safetensors` | 0.25 | [Kijai/WanVideo_comfy](https://huggingface.co/Kijai/WanVideo_comfy/blob/8260d429d19fd7a72304cad059160b95d843913f/Wan2_1_VAE_bf16.safetensors) | lipsync, recam |

## `wav2vec2`

| File | GB | Source | Packs |
| --- | --- | --- | --- |
| `wav2vec2-chinese-base_fp16.safetensors` | 0.19 | [Kijai/wav2vec2_safetensors](https://huggingface.co/Kijai/wav2vec2_safetensors/blob/87847d3bc53702afda44078249e7c33e867827c4/wav2vec2-chinese-base_fp16.safetensors) | lipsync |
