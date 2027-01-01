# Triage MA en local

Utiliser Python 3.12 et Docker Compose depuis la racine. Les commandes Bash
fonctionnent sous WSL2. Les poids, les index et GUIDE restent hors de Git.

## Qwen sur CPU

Le serveur charge la base officielle Q4_K_M et applique le LoRA à l'inférence.
Les poids restent séparés. Cette configuration doit être mesurée indépendamment
du benchmark NF4 sur T4. Le classifieur est réservé au triage.

Créer un environnement Python dédié à la conversion. Les téléchargements sont
épinglés et la conversion vérifie les empreintes du benchmark et les valeurs
des 504 tenseurs. Conserver les conditions de licence de Qwen et les droits
d'accès aux artefacts de l'équipe.

```bash
python -m venv .local/convert
source .local/convert/bin/activate
python -m pip install -r scripts/requirements-ma-gguf.txt
mkdir -p .local/models/ma
curl -fL --retry 3 -C - -o .local/models/ma/base.gguf https://huggingface.co/Qwen/Qwen2.5-3B-Instruct-GGUF/resolve/7dabda4d13d513e3e842b20f0d435c732f172cbe/qwen2.5-3b-instruct-q4_k_m.gguf
python scripts/prepare_ma_model.py outputs/qwen-full-20261225-010724-157784
deactivate
```

Remplacer le dernier argument par le dossier de l'adaptateur disponible sur la
machine. Pour le récupérer avec la CLI Hugging Face dans l'environnement du projet,
utiliser la commande suivante puis passer `.local/guide-adapter` au convertisseur.

```bash
hf download project1deeplearning/cybersoc-qwen2.5-3b-guide-qlora adapter_config.json adapter_model.safetensors --revision c22f4de655b6f4be1a2f1bdfaa2f96fda9e80548 --local-dir .local/guide-adapter
```
