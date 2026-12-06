# The box the Forge trains people's models in (tools/forge_worker.py builds it once, as "hyperion-forge").
# PyTorch with CUDA, Jupyter to run notebooks, and the usual training libraries. When it runs, it has no
# internet, so everything a request needs must be in here, in its upload, or in its data link.
FROM pytorch/pytorch:2.7.1-cuda12.8-cudnn9-runtime
RUN pip install --no-cache-dir \
        jupyter nbconvert ipykernel \
        numpy pandas scipy scikit-learn matplotlib \
        transformers datasets accelerate peft safetensors sentencepiece tokenizers \
        tqdm einops \
    && useradd -m -u 1000 trainer
USER trainer
WORKDIR /work/code
