"""SUPRfox: speech features for InfiniteTalk with new transformers versions.

The MultiTalkWav2VecEmbeds node from ComfyUI-WanVideoWrapper reads the intermediate results of all layers of the Wav2Vec model
(hidden_states). Since transformers 5 the encoder no longer collects them itself, the pack gets None and aborts with
"'NoneType' object is not subscriptable". This node hooks into the layers of the loaded model and supplies the
intermediate results again. It changes nothing in the third-party pack and has no effect with old transformers versions.
"""


class SuprfoxWav2VecHidden:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"wav2vec_model": ("WAV2VECMODEL",)}}

    RETURN_TYPES = ("WAV2VECMODEL",)
    RETURN_NAMES = ("wav2vec_model",)
    FUNCTION = "patch"
    CATEGORY = "SUPRfox"

    def patch(self, wav2vec_model):
        encoder = getattr(wav2vec_model.get("model"), "encoder", None)
        if encoder is None or getattr(encoder, "_suprfox_hidden", False):
            return (wav2vec_model,)
        from transformers.modeling_outputs import BaseModelOutput
        original = encoder.forward

        def forward(hidden_states, *args, **kwargs):
            seen = []
            hooks = [layer.register_forward_hook(lambda m, i, o: seen.append(o[0] if isinstance(o, (tuple, list)) else o)) for layer in encoder.layers]
            try:
                out = original(hidden_states, *args, **kwargs)
            finally:
                for h in hooks:
                    h.remove()
            if isinstance(out, (tuple, list)) or getattr(out, "hidden_states", None) is not None or not seen:
                return out                               # old library: the intermediate results are already there
            # as before: first the input of the first layer, then the output of each layer (the pack takes everything from the second on)
            return BaseModelOutput(last_hidden_state=out.last_hidden_state, hidden_states=(seen[0],) + tuple(seen),
                                   attentions=getattr(out, "attentions", None))

        encoder.forward = forward
        encoder._suprfox_hidden = True
        return (wav2vec_model,)


NODE_CLASS_MAPPINGS = {"SuprfoxWav2VecHidden": SuprfoxWav2VecHidden}
NODE_DISPLAY_NAME_MAPPINGS = {"SuprfoxWav2VecHidden": "Speech features for lip sync, Wav2Vec (SUPRfox)"}
