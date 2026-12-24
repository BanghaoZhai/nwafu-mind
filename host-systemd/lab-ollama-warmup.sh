#!/usr/bin/env bash
set -euo pipefail

log() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] [lab-ollama-warmup] $*"
}

for i in $(seq 1 60); do
    if docker exec ollama ollama list >/dev/null 2>&1; then
        break
    fi
    if [ "$i" -eq 60 ]; then
        log "ERROR: ollama container not ready after 120s"
        exit 1
    fi
    sleep 2
done

# Always re-enforce 150W power limit whenever Ollama service is active
# (covers direct systemctl start lab-ollama-warmup.service and 30-min timer self-heal,
#  without interfering when Ollama & warmup timer are stopped for experiments)
if command -v nvidia-smi >/dev/null 2>&1; then
    CUR_PL="$(nvidia-smi --query-gpu=power.limit --format=csv,noheader,nounits 2>/dev/null | head -n1 | cut -d. -f1 || true)"
    if [[ "${CUR_PL:-0}" =~ ^[0-9]+$ ]] && [ "$CUR_PL" -gt 150 ]; then
        log "Detected RTX 4090 power limit ${CUR_PL}W (>150W) while Ollama is active; re-locking to 150W..."
        /usr/bin/nvidia-smi -pm 1 >/dev/null 2>&1 || true
        /usr/bin/nvidia-smi -c DEFAULT >/dev/null 2>&1 || true
        /usr/bin/nvidia-smi -pl 150 >/dev/null 2>&1 || true
    fi
fi

ollama_post() {
    local path="$1"
    local body="$2"
    docker exec ollama bash -c "
        exec 3<>/dev/tcp/127.0.0.1/11434
        printf 'POST %s HTTP/1.1\r\nHost: 127.0.0.1:11434\r\nContent-Type: application/json\r\nContent-Length: %d\r\nConnection: close\r\n\r\n%s' '$path' ${#body} '$body' >&3
        cat <&3
    "
}

PS_OUT="$(docker exec ollama ollama ps 2>/dev/null || true)"

# 1. Main reasoning model: qwen2.5:14b (32K ctx, q8_0 KV cache)
if echo "$PS_OUT" | grep -qE '^qwen2\.5:14b[[:space:]].*Forever'; then
    log "qwen2.5:14b is already pinned Forever in VRAM; skipping."
else
    log "Preloading qwen2.5:14b + warming CUDA graph (num_ctx=32768, num_predict=1, keep_alive=-1)..."
    RESP="$(ollama_post '/api/generate' '{"model":"qwen2.5:14b","prompt":"hi","stream":false,"keep_alive":-1,"options":{"num_ctx":32768,"num_predict":1}}')"
    if echo "$RESP" | head -n 1 | grep -q '200 OK'; then
        log "qwen2.5:14b weights + CUDA graph warmed successfully."
    else
        log "ERROR preloading qwen2.5:14b: $(echo "$RESP" | head -n 5)"
        exit 1
    fi
fi

# 2. Hidden multimodal vision engine: qwen2.5vl:7b (4K ctx for OCR/chart)
if echo "$PS_OUT" | grep -qE '^qwen2\.5vl:7b[[:space:]].*Forever'; then
    log "qwen2.5vl:7b is already pinned Forever in VRAM; skipping."
else
    log "Preloading qwen2.5vl:7b + warming CUDA graph (num_ctx=4096, num_predict=1, keep_alive=-1)..."
    RESP_VL="$(ollama_post '/api/generate' '{"model":"qwen2.5vl:7b","prompt":"hi","stream":false,"keep_alive":-1,"options":{"num_ctx":4096,"num_predict":1}}')"
    if echo "$RESP_VL" | head -n 1 | grep -q '200 OK'; then
        log "qwen2.5vl:7b weights + CUDA graph warmed successfully."
    else
        log "WARN preloading qwen2.5vl:7b: $(echo "$RESP_VL" | head -n 5)"
    fi
fi

# 3. Embedding engine: bge-m3:latest
if echo "$PS_OUT" | grep -qE '^bge-m3:latest[[:space:]].*Forever'; then
    log "bge-m3:latest is already pinned Forever in VRAM; skipping."
else
    log "Preloading bge-m3:latest into RTX 4090 VRAM (keep_alive=-1)..."
    RESP2="$(ollama_post '/api/embed' '{"model":"bge-m3:latest","input":"warmup","keep_alive":-1}')"
    if echo "$RESP2" | head -n 1 | grep -q '200 OK'; then
        log "bge-m3:latest preloaded successfully."
    else
        log "WARN preloading bge-m3:latest: $(echo "$RESP2" | head -n 5)"
    fi
fi

log "Current Ollama VRAM state:"
docker exec ollama ollama ps
