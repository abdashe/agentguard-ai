"""Démarrage local à la demande, depuis la session Windows de l'utilisateur."""
import os
from pathlib import Path
import subprocess
import sys
import time

import httpx


HOST = "127.0.0.1:11434"
MODEL = "qwen2.5:0.5b"


def inventory(client):
    response = client.get("/api/tags")
    response.raise_for_status()
    return {entry["name"] for entry in response.json()["models"]}


def ensure_running(client):
    try:
        return inventory(client)
    except httpx.ConnectError:
        pass
    folder = Path(os.environ["LOCALAPPDATA"])
    exe = folder / "Programs/Ollama/ollama.exe"
    log_dir = folder / "AgentGuard"
    log_dir.mkdir(exist_ok=True)
    log = log_dir / "ollama-local.log"
    print("Démarrage d’Ollama sur", HOST, flush=True)
    with log.open("ab") as output:
        process = subprocess.Popen(
            [str(exe), "serve"], cwd=exe.parent,
            env=dict(os.environ, OLLAMA_HOST=HOST, OLLAMA_NO_CLOUD="1", OLLAMA_NOPRUNE="1"),
            creationflags=subprocess.CREATE_NO_WINDOW, stdin=subprocess.DEVNULL,
            stdout=output, stderr=subprocess.STDOUT,
        )
    for _ in range(30):
        time.sleep(0.5)
        try:
            return inventory(client)
        except httpx.ConnectError:
            if process.poll() is not None:
                break
    raise RuntimeError(f"Ollama ne répond pas. Consultez le journal {log}")


def check(client):
    if MODEL not in ensure_running(client):
        raise RuntimeError(f"Ollama répond mais le modèle {MODEL} est absent de son inventaire.")
    print("Test de Qwen en local…", flush=True)
    reply = client.post("/api/chat", timeout=120, json={
        "model": MODEL, "stream": False, "options": {"num_predict": 8, "temperature": 0},
        "messages": [{"role": "user", "content": "Réponds simplement OK."}],
    })
    if reply.is_error:
        raise RuntimeError(f"Erreur Ollama {reply.status_code} : {reply.text[:300]}")
    result = reply.json()
    if not result.get("done") or not result.get("message", {}).get("content", "").strip():
        raise RuntimeError("Qwen n’a produit aucune réponse.")
    print("Ollama et Qwen fonctionnent.")
    try:
        status = client.get("http://127.0.0.1:8000/api/v1/services", timeout=6)
        status.raise_for_status()
    except httpx.HTTPError:
        print("Le serveur AgentGuard ne répond pas. Démarrez FastAPI séparément.")
        return
    if status.json().get("ollama") != "ready":
        raise RuntimeError("Qwen répond mais AgentGuard ne le détecte pas encore.")
    print("AgentGuard a confirmé la connexion. Actualisez le tableau de bord.")


if __name__ == "__main__":
    try:
        with httpx.Client(base_url="http://" + HOST, trust_env=False, timeout=5) as local:
            check(local)
    except (OSError, httpx.HTTPError, RuntimeError, ValueError, KeyError, TypeError) as exc:
        print("Échec du diagnostic :", exc)
        sys.exit(1)
